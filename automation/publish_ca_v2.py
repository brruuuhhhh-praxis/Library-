#!/usr/bin/env python3
"""Daily current-affairs NOTES (v3). Sources (RSS + DIPR) -> rule pre-filter -> Gemini (exam-style notes + tags)
-> validation -> Supabase. If Gemini fails, rule-based extractive notes are published (no AI).
Nothing is invented: every row keeps its source link."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from publish_current_affairs import FEEDS, IST, fetch_dipr, http_get, log, parse_feed, rest_request  # noqa: E402

MODEL = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
EXAMS = ["UPSC", "RPSC", "RSSB", "SSC", "RRB"]
TARGETS = {"national": 7, "rajasthan": 5, "international": 3}
POOL = {"national": 80, "rajasthan": 50, "international": 40}
TOPICS = ["राजव्यवस्था", "अर्थव्यवस्था", "अंतरराष्ट्रीय संबंध", "विज्ञान-तकनीक", "पर्यावरण", "रक्षा", "खेल",
          "पुरस्कार-नियुक्ति", "रिपोर्ट-सूचकांक", "रेलवे-परिवहन", "योजना", "राजस्थान विशेष", "अन्य"]
DEVANAGARI = re.compile(r"[\u0900-\u097F]")

EXTRA_FEEDS = [
    {"url": "https://feeds.bbci.co.uk/hindi/india/rss.xml", "name": "BBC हिंदी / भारत", "category": "national"},
    {"url": "https://feeds.bbci.co.uk/hindi/international/rss.xml", "name": "BBC हिंदी / अंतरराष्ट्रीय", "category": "international"},
    {"url": "https://news.un.org/feed/subscribe/hi/news/all/rss.xml", "name": "UN News हिंदी", "category": "international"},
    {"url": "https://rss.dw.com/xml/rss-hi-all", "name": "DW हिंदी", "category": "international"},
    {"url": "https://api.livehindustan.com/feeds/rss/national/rssfeed.xml", "name": "हिन्दुस्तान / राष्ट्रीय", "category": "national"},
    {"url": "https://api.livehindustan.com/feeds/rss/business/rssfeed.xml", "name": "हिन्दुस्तान / बिज़नेस", "category": "national"},
    # Rajasthan (extra sources; a dead feed is just logged and skipped)
    {"url": "https://www.thehindu.com/news/national/rajasthan/feeder/default.rss", "name": "The Hindu / Rajasthan", "category": "rajasthan"},
    {"url": "https://indianexpress.com/section/cities/jaipur/feed/", "name": "The Indian Express / Jaipur", "category": "rajasthan"},
    {"url": "https://timesofindia.indiatimes.com/rssfeeds/3012535.cms", "name": "Times of India / Jaipur", "category": "rajasthan"},
    {"url": "https://www.amarujala.com/rss/rajasthan.xml", "name": "अमर उजाला / राजस्थान", "category": "rajasthan"},
]

# ---------------- rule-based relevance ----------------
GROUPS = {
    "policy": (2, ["scheme", "policy", "bill", "act", "amendment", "cabinet", "approves", "approved", "launches", "launched", "mission", "guidelines", "notification"],
               ["योजना", "नीति", "विधेयक", "अधिनियम", "संशोधन", "कैबिनेट", "मंजूरी", "शुभारंभ", "अभियान", "मिशन", "दिशानिर्देश", "अधिसूचना"]),
    "law": (2, ["supreme court", "high court", "constitution", "constitutional", "verdict", "election commission", "parliament", "lok sabha", "rajya sabha"],
            ["सुप्रीम कोर्ट", "उच्चतम न्यायालय", "उच्च न्यायालय", "हाईकोर्ट", "संविधान", "फैसला", "निर्वाचन आयोग", "संसद", "लोकसभा", "राज्यसभा"]),
    "economy": (2, ["rbi", "repo", "gdp", "inflation", "budget", "gst", "exports", "imports", "fiscal", "sebi", "nabard", "bank", "msme"],
                ["रिजर्व बैंक", "रिज़र्व बैंक", "रेपो", "जीडीपी", "मुद्रास्फीति", "महंगाई", "बजट", "जीएसटी", "निर्यात", "आयात", "राजकोषीय", "सेबी", "नाबार्ड", "बैंक"]),
    "report": (2, ["report", "index", "ranking", "ranked", "survey", "census"],
               ["रिपोर्ट", "सूचकांक", "रैंकिंग", "रैंक", "सर्वेक्षण", "जनगणना", "आंकड़े"]),
    "intl": (2, ["united nations", "world health organization", "imf", "world bank", "g20", "brics", "asean", "quad", "nato", "agreement", "treaty", "summit", "mou", "bilateral", "sanctions"],
             ["संयुक्त राष्ट्र", "विश्व स्वास्थ्य संगठन", "आईएमएफ", "विश्व बैंक", "जी20", "ब्रिक्स", "आसियान", "क्वाड", "नाटो", "समझौता", "संधि", "शिखर सम्मेलन", "द्विपक्षीय", "प्रतिबंध"]),
    "science": (2, ["isro", "drdo", "satellite", "nasa", "space", "vaccine", "quantum", "semiconductor", "research"],
                ["इसरो", "डीआरडीओ", "उपग्रह", "अंतरिक्ष", "टीका", "वैक्सीन", "अनुसंधान", "सेमीकंडक्टर", "क्वांटम"]),
    "env": (2, ["climate", "wildlife", "tiger", "national park", "biodiversity", "pollution", "wetland", "ramsar", "emission"],
            ["जलवायु", "वन्यजीव", "बाघ", "राष्ट्रीय उद्यान", "जैव विविधता", "प्रदूषण", "आर्द्रभूमि", "रामसर", "उत्सर्जन"]),
    "defence": (2, ["missile", "defence", "exercise", "navy", "army", "air force", "warship"],
                ["मिसाइल", "रक्षा", "युद्धाभ्यास", "सैन्य अभ्यास", "नौसेना", "सेना", "वायुसेना", "युद्धपोत"]),
    "awards": (2, ["award", "awarded", "appointed", "appoints", "takes charge", "sworn in", "elected", "winner", "medal", "champion", "trophy", "record"],
               ["पुरस्कार", "सम्मान", "नियुक्त", "कार्यभार", "शपथ", "निर्वाचित", "विजेता", "पदक", "स्वर्ण", "चैंपियन", "रिकॉर्ड"]),
    "static": (2, ["inaugurated", "inaugurates", "hosts", "world cup", "gold medal", "international day", "world day", "released", "unveils", "gi tag"],
               ["उद्घाटन", "मेजबान", "विश्व कप", "दिवस", "पुस्तक", "विमोचन", "थीम", "जीआई टैग"]),
    "rail": (2, ["railway", "railways", "vande bharat", "metro", "bullet train"],
             ["रेल", "वंदे भारत", "मेट्रो", "बुलेट ट्रेन"]),
    "rajasthan": (1, ["rajasthan", "jaipur", "jodhpur", "udaipur"],
                  ["राजस्थान", "जयपुर", "जोधपुर", "उदयपुर", "बीकानेर", "कोटा", "अजमेर", "मारवाड़", "मेवाड़"]),
}
NEG = (["ipl", "bollywood", "film", "actor", "actress", "box office", "murder", "arrested", "road accident", "viral", "wedding", "horoscope", "celebrity",
        "slams", "hits out", "alleges", "accuses", "rally"],
       ["आईपीएल", "बॉलीवुड", "फिल्म", "अभिनेता", "अभिनेत्री", "हत्या", "गिरफ्तार", "सड़क हादसा", "दुर्घटना", "वायरल", "शादी", "राशिफल", "सेलिब्रिटी",
        "पलटवार", "आरोप", "निशाना", "रैली", "भाषण"])
TOPIC_OF = [("policy", "योजना"), ("law", "राजव्यवस्था"), ("economy", "अर्थव्यवस्था"), ("report", "रिपोर्ट-सूचकांक"), ("intl", "अंतरराष्ट्रीय संबंध"),
            ("science", "विज्ञान-तकनीक"), ("env", "पर्यावरण"), ("defence", "रक्षा"), ("awards", "पुरस्कार-नियुक्ति"), ("rail", "रेलवे-परिवहन"), ("rajasthan", "राजस्थान विशेष")]


def _rx(words):
    return re.compile(r"\b(?:" + "|".join(re.escape(k) for k in words) + r")\b", re.I) if words else None


def _hit(rx, hi, text):
    return bool(rx and rx.search(text)) or any(h in text for h in hi)


COMPILED = {name: (w_, _rx(en), hi) for name, (w_, en, hi) in GROUPS.items()}
NEG_RX = (_rx(NEG[0]), NEG[1])
GOV_HINTS = ("PIB", "RBI", "रिज़र्व", "सूचना एवं जनसम्पर्क", "UN News")


def score_item(item: dict) -> tuple[int, set]:
    title, desc = item["source_title"], item["source_description"]
    score, groups = 0, set()
    for name, (wt, rx, hi) in COMPILED.items():
        if _hit(rx, hi, title):
            score += wt + 1; groups.add(name)
        elif _hit(rx, hi, desc):
            score += wt; groups.add(name)
    if _hit(NEG_RX[0], NEG_RX[1], title):
        score -= 4
    elif _hit(NEG_RX[0], NEG_RX[1], desc):
        score -= 2
    if any(h in item["source_name"] for h in GOV_HINTS):
        score += 2
    if DEVANAGARI.search(title):
        score += 1
    if item["category"] == "rajasthan":
        score += 1
    return score, groups


def exams_for(category: str, score: int, groups: set) -> list[str]:
    out = set()
    if category == "rajasthan":
        out |= {"RPSC", "RSSB"}
    else:
        out.add("UPSC")
        if score >= 4:
            out.add("RPSC")
        if groups & {"awards", "science", "intl", "defence", "report", "static", "env"}:
            out |= {"SSC", "RRB"}
        if "rail" in groups:
            out.add("RRB")
    return [e for e in EXAMS if e in out]


def topic_for(category: str, groups: set) -> str:
    for g, t in TOPIC_OF:
        if g in groups and g != "rajasthan":
            return t
    return "राजस्थान विशेष" if category == "rajasthan" else "अन्य"


def tokens(text: str) -> set:
    return set(re.findall(r"\w+", text.lower()))


def similar(a: set, b: set) -> bool:
    return bool(a and b) and len(a & b) / len(a | b) > 0.6


def summarize(title: str, desc: str, max_words: int) -> str:
    t = re.sub(r"\s+", " ", desc or "").strip()
    if t.startswith(title[:40]):
        t = t[len(title):].strip(" -–—:|")
    t = re.sub(r"(?i)the post .*? appeared first on .*$", "", t)
    t = re.sub(r"(?i)\b(read more|continue reading|click here)\b.*$", "", t).strip()
    sents = [s.strip() for s in re.split(r"(?<=[।.!?])\s+", t) if len(s.split()) >= 4]
    out, words = [], 0
    for s in sents:
        n = len(s.split())
        if out and words + n > max_words:
            break
        out.append(s); words += n
        if words >= max_words * 0.6:
            break
    text = " ".join(out)
    parts = text.split()
    if len(parts) > max_words:
        text = " ".join(parts[:max_words]) + "…"
    return text if len(text.split()) >= 18 else ""


# ---------------- Gemini ----------------
PROMPT_HEAD = """तुम "श्री जी लाइब्रेरी" के RPSC, RSSB, UPSC, SSC और RRB के विद्यार्थियों के लिए करंट अफेयर्स छाँटने वाले सख़्त संपादक हो। विद्यार्थियों की शिकायत है कि उन्हें खबरें दी जा रही हैं और समय बर्बाद होता है। इसलिए: कम, लेकिन केवल वही जो परीक्षा में पूछा जा सकता है।

कठोर छँटाई:
- हर खबर को importance (1 से 5) दो: 5 = लगभग पक्का परीक्षा-प्रश्न, 4 = अच्छी संभावना, 3 या कम = सामान्य खबर। केवल importance 4 या 5 वाली खबरें लौटाओ। संदेह हो तो छोड़ दो।
- अधिकतम: national 7, international 3, rajasthan 5। संख्या पूरी करने के लिए कमज़ोर खबर कभी मत लो; योग्य खबरें कम हों तो कम रखो, शून्य भी चलेगा।
- लो: केंद्र/राज्य सरकार के नए निर्णय और योजनाएँ (नाम, मंत्रालय, लाभार्थी), कानून/संशोधन, महत्वपूर्ण न्यायालय के फैसले, RBI/अर्थव्यवस्था के निर्णय और आँकड़े, रिपोर्ट/सूचकांक (किसने जारी किया, भारत/राजस्थान की रैंक), भारत से जुड़े अंतरराष्ट्रीय समझौते/सम्मेलन, UN/WHO/IMF आदि के निर्णय, विज्ञान/अंतरिक्ष/रक्षा की उपलब्धियाँ, संवैधानिक या महत्वपूर्ण पदों पर नियुक्तियाँ, राष्ट्रीय-अंतरराष्ट्रीय पुरस्कार, बड़े खेल आयोजन के विजेता/मेजबान, महत्वपूर्ण दिवस, रेलवे की बड़ी परियोजनाएँ, राजस्थान की योजनाएँ/नीतियाँ/बजट/नियुक्तियाँ/पुरस्कार/जीआई टैग/बड़ी परियोजनाएँ।
- छोड़ो: बयानबाज़ी, राजनीति, आरोप-प्रत्यारोप, रैली/दौरा/मुलाकात, अपराध/दुर्घटना, स्थानीय या शहर की खबर, सेलिब्रिटी, रोज़ की रूटीन खबर, राय/विश्लेषण, और वह हर खबर जिसमें याद रखने लायक ठोस तथ्य न हो।
- एक ही घटना की duplicate खबर केवल एक बार लो।

हर नोट छोटा और तेज़ पढ़ने लायक हो:
- केवल स्रोत में दिए तथ्य, तारीख, आँकड़े और नाम लिखो। अनुमान या अपनी जानकारी मत जोड़ो।
- headline: संक्षिप्त हिंदी (अंग्रेज़ी स्रोत हो तो अनुवाद करो; नाम और संस्थाएँ सही लिखो)।
- summary: 15 से 35 शब्द, 1-2 वाक्य।
- key_points: 2 से 4 बिंदु "शीर्षक: तथ्य" रूप में, हर बिंदु 70 अक्षर तक (जैसे "योजना: ...", "मंत्रालय: ...", "लाभार्थी: ...", "कहाँ: ...", "रैंक: ...", "किसे: ...")।
- topic: इनमें से एक: राजव्यवस्था, अर्थव्यवस्था, अंतरराष्ट्रीय संबंध, विज्ञान-तकनीक, पर्यावरण, रक्षा, खेल, पुरस्कार-नियुक्ति, रिपोर्ट-सूचकांक, रेलवे-परिवहन, योजना, राजस्थान विशेष, अन्य।
- exams: UPSC, RPSC, RSSB, SSC, RRB में से जो लागू हों। राजस्थान की खबर: RPSC, RSSB। राष्ट्रीय/अंतरराष्ट्रीय नीति, अर्थव्यवस्था, राजव्यवस्था: UPSC (और RPSC)। तथ्य-आधारित खबरें (नियुक्ति, पुरस्कार, खेल, सम्मेलन, रक्षा, विज्ञान, रेलवे, रैंक): SSC और RRB भी।
- URL मत लिखो। source_id ज्यों-का-त्यों रखो।
- केवल valid JSON लौटाओ, markdown नहीं: {"items":[{"source_id":"S001","importance":5,"headline":"...","summary":"...","key_points":["योजना: ...","लाभार्थी: ..."],"topic":"योजना","exams":["UPSC","SSC"]}]}

स्रोत खबरें:
"""


def _call_gemini_once(prompt: str, key: str, model: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model, safe='')}:generateContent"
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 24000},
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "x-goog-api-key": key, "User-Agent": "ShriShyamLibrary-CurrentAffairsBot/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Gemini HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:600]}") from exc
    parts = data["candidates"][0]["content"]["parts"]
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought")).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return json.loads(text)


EDITOR_MODELS = [m.strip() for m in (os.getenv("GEMINI_EDITOR_MODELS") or "gemini-3.5-flash,gemini-3.5-flash-lite").split(",") if m.strip()]
FALLBACK_MODELS = [m.strip() for m in (os.getenv("GEMINI_FALLBACK_MODELS") or "gemini-3.5-flash").split(",") if m.strip()]


def call_gemini(prompt: str, key: str, models: list[str] | None = None) -> dict:
    import time
    last: Exception | None = None
    for model in (models or ([MODEL] + [m for m in FALLBACK_MODELS if m != MODEL])):
        for attempt in range(4):
            try:
                return _call_gemini_once(prompt, key, model)
            except RuntimeError as exc:
                last = exc
                found = re.match(r"Gemini HTTP (\d+)", str(exc))
                code = int(found.group(1)) if found else 0
                if code in (429, 500, 502, 503, 504) and attempt < 3:
                    wait = 20 * (2 ** attempt)
                    log(f"WARN Gemini {model} HTTP {code}; retry in {wait}s ({attempt + 1}/3)")
                    time.sleep(wait)
                    continue
                log(f"WARN Gemini {model} failed: {str(exc)[:200]}")
                break
            except (ValueError, KeyError, IndexError) as exc:  # bad/blocked JSON: one more try
                last = exc
                log(f"WARN Gemini {model} bad response: {exc}")
                if attempt < 1:
                    continue
                break
    raise RuntimeError(f"all Gemini models failed: {last}")


def clean(value: object) -> str:
    value = str(value or "")
    value = re.sub(r"https?://\S+|www\.\S+", "", value, flags=re.I)
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    return re.sub(r"\s+", " ", value).strip()


def make_row(item, headline, summary, exams, priority, edition, now, topic="अन्य", key_points=None, exam_hook="") -> dict:
    return {
        "edition_date": edition.isoformat(), "event_date": item["event_date"], "category": item["category"],
        "headline": headline[:200], "one_liner": summary[:690], "source_name": item["source_name"][:100],
        "source_url": item["source_url"], "quiz_questions": [], "priority": priority, "status": "published",
        "published_at": now.isoformat(), "exams": exams, "topic": topic, "key_points": key_points or [], "exam_hook": exam_hook or None,
    }


SCREEN_PROMPT = """तुम "श्री जी लाइब्रेरी" के RPSC, RSSB, UPSC, SSC और RRB के विद्यार्थियों के मुख्य संपादक हो। नीचे आज की कई खबरों की सूची है (id, श्रेणी, स्रोत, शीर्षक, संक्षिप्त झलक)। तुम्हारा काम है उनमें से केवल वे खबरें छाँटना जिनसे परीक्षा में प्रश्न बनने की अच्छी संभावना है।

हर खबर को importance दो (1 से 5): 5 = लगभग पक्का प्रश्न, 4 = अच्छी संभावना, 3 या कम = सामान्य खबर। केवल importance 4 या 5 वाली खबरें लौटाओ।

अच्छी खबर (लो): सरकार/मंत्रिमंडल के नए निर्णय और योजनाएँ (नाम, लागत, लाभार्थी, लक्ष्य), नए कानून/संशोधन, ऐसे न्यायालयी फैसले जिनसे नया कानूनी सिद्धांत या व्याख्या बनी हो, RBI/अर्थव्यवस्था के निर्णय और आँकड़े, रिपोर्ट/सूचकांक (किसने जारी किया, भारत/राजस्थान की रैंक), भारत से जुड़े समझौते और सम्मेलन (कहाँ, किसके बीच, क्या तय हुआ), UN/WHO/IMF के निर्णय, विज्ञान-अंतरिक्ष-रक्षा की उपलब्धियाँ, महत्वपूर्ण पदों पर नियुक्तियाँ, पुरस्कार, बड़े खेल आयोजन के विजेता/मेजबान, महत्वपूर्ण दिवस, बड़ी परियोजनाएँ (लागत, लक्ष्य-तिथि, जिला), राजस्थान की योजनाएँ/नीतियाँ/बजट/नियुक्तियाँ/पुरस्कार/जीआई टैग।
कमज़ोर खबर (छोड़ो): नियमित बैठक या समीक्षा जिसमें कोई निर्णय या आँकड़ा नहीं, किसी एक व्यक्ति का निजी मुकदमा/तलाक/ज़मानत, बयानबाज़ी, राजनीति, आरोप-प्रत्यारोप, दौरा/मुलाकात, अपराध/दुर्घटना/साइबर ठगी, स्थानीय घटना, यूनियन की हड़ताल/धमकी, सेलिब्रिटी, राय/विश्लेषण, रूटीन खबर।

उदाहरण:
- "171वीं राज्य स्तरीय बैंकर्स समिति की बैठक" → importance 2 (नियमित बैठक, कोई निर्णय नहीं), छोड़ो।
- "सुप्रीम कोर्ट ने सेना अधिकारी को तलाक दिया" → importance 2-3 (निजी मामला), छोड़ो; पर अगर कोर्ट ने नया सिद्धांत तय किया हो तो 4।
- "दौसा को ईसरदा बाँध से पेयजल, लागत 3,588 करोड़, लक्ष्य मार्च 2027" → importance 4-5, लो।
- "बैंक पर साइबर हमला, 92 करोड़ निकाले" → importance 2, छोड़ो।

अधिकतम संख्या: national 12, international 6, rajasthan 9। संख्या पूरी करने के लिए कमज़ोर खबर कभी मत लो; शून्य भी चलेगा। एक ही घटना की duplicate में सबसे अच्छा स्रोत लो।
केवल valid JSON लौटाओ: {"picks":[{"source_id":"S001","importance":5}]}

खबरें:
"""

WRITE_PROMPT = """तुम "श्री जी लाइब्रेरी" के RPSC, RSSB, UPSC, SSC और RRB के विद्यार्थियों के लिए करंट अफेयर्स नोट्स लिखने वाले अनुभवी संपादक हो। नीचे चुनी हुई खबरें हैं (पूरे स्रोत-पाठ के साथ)। हर खबर का एक परीक्षा-उपयोगी नोट लिखो। विद्यार्थियों को खबर नहीं, याद करने योग्य तथ्य चाहिए।

अब भी जाँचो: यदि किसी खबर में, पूरा पाठ पढ़ने के बाद, याद रखने लायक ठोस तथ्य नहीं निकलते, तो उसे लौटाओ ही मत। importance (4 या 5) फिर से तय करो।

हर नोट:
- headline: संक्षिप्त, तथ्य-केंद्रित हिंदी (अंग्रेज़ी स्रोत हो तो अनुवाद; नाम और संस्थाएँ सही)।
- summary: 15 से 35 शब्द, 1-2 वाक्य; क्या हुआ और क्यों महत्वपूर्ण।
- key_points: 2 से 4 बिंदु, "शीर्षक: तथ्य" रूप में। हर बिंदु में नया तथ्य हो: संख्या, राशि, नाम, पद, तारीख, स्थान, लक्ष्य, लाभार्थी, अवधि, रैंक, किसने जारी किया। ऐसे बिंदु मत लिखो जो headline दोहराते हों या खुद-ब-खुद स्पष्ट हों (जैसे "न्यायालय: उच्चतम न्यायालय", "देश: तुर्किये", "स्थान: जयपुर" जब headline में पहले से हो)। हर बिंदु 90 अक्षर तक।
- exam_hook: परीक्षा से जोड़ने वाली एक पंक्ति (अधिकतम 35 शब्द): या तो इस खबर से जुड़ा स्थिर (static) तथ्य, जैसे अनुच्छेद/कानून का अर्थ, संस्था का मुख्यालय या वर्ष, योजना का मंत्रालय, परियोजना की नदी/जिला; या एक संभावित प्रश्न-उत्तर। इसमें केवल वही स्थिर तथ्य लिखो जिन पर तुम्हें पूरा भरोसा है। ज़रा भी संदेह हो तो exam_hook खाली "" रखो। खबर की नई जानकारी (संख्या, तारीख, नाम) अपनी ओर से कभी मत जोड़ो; वह केवल स्रोत से आए।
- topic: इनमें से एक: राजव्यवस्था, अर्थव्यवस्था, अंतरराष्ट्रीय संबंध, विज्ञान-तकनीक, पर्यावरण, रक्षा, खेल, पुरस्कार-नियुक्ति, रिपोर्ट-सूचकांक, रेलवे-परिवहन, योजना, राजस्थान विशेष, अन्य।
- exams: UPSC, RPSC, RSSB, SSC, RRB में से जो लागू हों। राजस्थान की खबर: RPSC, RSSB। राष्ट्रीय/अंतरराष्ट्रीय नीति, अर्थव्यवस्था, राजव्यवस्था: UPSC (और RPSC)। तथ्य-आधारित खबरें (नियुक्ति, पुरस्कार, खेल, सम्मेलन, रक्षा, विज्ञान, रेलवे, रैंक): SSC और RRB भी।
- केवल स्रोत के तथ्य; URL नहीं; source_id ज्यों-का-त्यों।
- केवल valid JSON: {"items":[{"source_id":"S001","importance":5,"headline":"...","summary":"...","key_points":["लागत: ₹3,588 करोड़","लक्ष्य: मार्च 2027"],"exam_hook":"...","topic":"योजना","exams":["RPSC","RSSB"]}]}

चुनी हुई खबरें:
"""


def wtokens(text: str) -> set:
    return set(re.findall(r"[\w\u0900-\u097F]+", (text or "").lower()))


def informative_points(points: list[str], headline: str) -> list[str]:
    head = wtokens(headline)
    out = []
    for p in points:
        label, sep, value = p.partition(":")
        val, lab = (value, label) if sep and value.strip() else (p, "")
        vt = wtokens(val)
        if not vt or vt <= (head | wtokens(lab)):
            continue  # repeats the headline / adds nothing
        out.append(p)
    return out


def ai_rows(pool: list[dict], key: str, edition: dt.date, now: dt.datetime) -> list[dict]:
    for i, it in enumerate(pool, start=1):
        it["source_id"] = f"S{i:03d}"
    allowed = {it["source_id"]: it for it in pool}

    # ---- stage 1: screen all headlines ----
    lines = [{"id": it["source_id"], "cat": it["category"], "src": it["source_name"],
              "title": it["source_title"][:220], "gist": it["source_description"][:160]} for it in pool]
    screen = call_gemini(SCREEN_PROMPT + json.dumps(lines, ensure_ascii=False), key, EDITOR_MODELS)
    picks = []
    for p in (screen.get("picks", []) if isinstance(screen, dict) else []):
        if not isinstance(p, dict):
            continue
        try:
            imp = int(p.get("importance", 0))
        except (TypeError, ValueError):
            imp = 0
        if p.get("source_id") in allowed and imp >= 4:
            picks.append((-imp, p["source_id"]))
    picks.sort(key=lambda x: x[0])
    buf = {c: int(TARGETS[c] * 1.5) + 1 for c in TARGETS}  # a few extra, stage 2 may drop weak ones
    taken = {c: 0 for c in TARGETS}
    chosen, seen_ids = [], set()
    for _, sid in picks:
        it = allowed[sid]
        if sid in seen_ids or taken[it["category"]] >= buf[it["category"]]:
            continue
        seen_ids.add(sid); taken[it["category"]] += 1; chosen.append(it)
    log(f"Screen: {len(pool)} headlines -> {len(chosen)} picked (" + ", ".join(f"{c}={taken[c]}" for c in TARGETS) + ")")
    if not chosen:
        return []

    # ---- stage 2: write notes from full text ----
    src = [{"source_id": it["source_id"], "category": it["category"], "source_name": it["source_name"],
            "title": it["source_title"][:300], "description": it["source_description"][:1500]} for it in chosen]
    data = call_gemini(WRITE_PROMPT + json.dumps(src, ensure_ascii=False), key, EDITOR_MODELS)
    items = data.get("items", []) if isinstance(data, dict) else []
    ranked = []
    for story in items:
        if not isinstance(story, dict):
            continue
        try:
            imp = int(story.get("importance", 0))
        except (TypeError, ValueError):
            imp = 0
        if imp >= 4:
            ranked.append((-imp, story))
    ranked.sort(key=lambda x: x[0])
    counts = {c: 0 for c in TARGETS}
    seen, rows = set(), []
    for _, story in ranked:
        sid = story.get("source_id")
        if sid not in allowed or sid in seen or sid not in seen_ids:
            continue
        it = allowed[sid]
        cat = it["category"]
        if counts[cat] >= TARGETS[cat]:
            continue
        headline, summary = clean(story.get("headline")), clean(story.get("summary"))
        if not (8 <= len(headline) <= 180 and 8 <= len(summary.split()) <= 60):
            log(f"WARN length check failed for {sid}; ignored")
            continue
        kp_raw = story.get("key_points") if isinstance(story.get("key_points"), list) else []
        kp = informative_points([clean(x)[:90] for x in kp_raw if isinstance(x, str) and clean(x)], headline)[:4]
        hook = clean(story.get("exam_hook"))[:260]
        if len(kp) < 2 and not (kp and hook):
            log(f"WARN too little substance in {sid}; dropped")
            continue
        score, groups = score_item(it)
        tagged = {e for e in (story.get("exams") or []) if e in EXAMS}
        exams = [e for e in EXAMS if e in tagged | set(exams_for(cat, score, groups))]
        topic = story.get("topic") if story.get("topic") in TOPICS else topic_for(cat, groups)
        rows.append(make_row(it, headline, summary, exams, len(rows) + 1, edition, now, topic, kp, hook))
        seen.add(sid); counts[cat] += 1
    log(f"Editor kept: " + ", ".join(f"{c}={counts[c]}/{TARGETS[c]}" for c in TARGETS))
    return rows


def fallback_rows(pool: list[dict], edition: dt.date, now: dt.datetime, only: str | None = None, limit: int | None = None, skip_urls: set | None = None) -> list[dict]:
    rows = []
    skip_urls = skip_urls or set()
    for cat, target in TARGETS.items():
        if only and cat != only:
            continue
        cap = limit if limit is not None else target
        picked = 0
        for it in [x for x in pool if x["category"] == cat and x["source_url"] not in skip_urls]:
            if picked >= cap:
                break
            gov = any(h in it["source_name"] for h in GOV_HINTS)
            summary = summarize(it["source_title"], it["source_description"], 70 if gov else 50)
            title = clean(it["source_title"])
            if not summary or len(title) < 8:
                continue
            score, groups = score_item(it)
            rows.append(make_row(it, title, summary, exams_for(cat, score, groups), len(rows) + 1, edition, now, topic_for(cat, groups), []))
            picked += 1
        log(f"Fallback (no AI) {cat}: {picked}/{cap}")
    return rows


def build_pool(candidates: list[dict]) -> list[dict]:
    pool = []
    for cat, size in POOL.items():
        scored = sorted(((score_item(it)[0], it) for it in candidates if it["category"] == cat), key=lambda x: -x[0])
        kept, seen_titles = [], []
        for s, it in scored:
            if s < 0 or len(kept) >= size:
                continue
            tk = tokens(it["source_title"])
            if any(similar(tk, t) for t in seen_titles):
                continue
            seen_titles.append(tk); kept.append(it)
        log(f"Pool {cat}: {len(kept)} of {len(scored)} candidates")
        pool += kept
    return pool


def collect(target: dt.date) -> list[dict]:
    cands: list[dict] = []
    for feed in FEEDS + EXTRA_FEEDS:
        try:
            payload = http_get(feed["url"])
            days = [target - dt.timedelta(days=i) for i in range(3)] if feed["category"] == "rajasthan" else [target]
            n = 0
            for d in days:
                got = parse_feed(payload, feed, d)
                cands += got; n += len(got)
            log(f"Feed {feed['name']}: {n}")
        except Exception as exc:  # noqa: BLE001
            log(f"WARN feed failed {feed['name']}: {exc}")
    for d in (target, target - dt.timedelta(days=1)):
        try:
            got = fetch_dipr(d)
            cands += got
            log(f"DIPR Rajasthan {d}: {len(got)}")
        except Exception as exc:  # noqa: BLE001
            log(f"WARN DIPR failed {d}: {exc}")
    return cands


def main() -> int:
    sb_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    sb_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    gem_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not sb_url or not sb_key:
        log("ERROR SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY secrets missing")
        return 2
    now = dt.datetime.now(IST)
    edition = now.date()
    target = edition - dt.timedelta(days=1)
    log(f"Edition {edition} | news date {target} | model {MODEL} | gemini key {'yes' if gem_key else 'NO'}")

    uniq, seen = [], set()
    for it in collect(target):
        if it["source_url"] not in seen:
            seen.add(it["source_url"]); uniq.append(it)
    log("Candidates by category: " + ", ".join(f"{c}={sum(1 for i in uniq if i['category'] == c)}" for c in TARGETS))

    since = (edition - dt.timedelta(days=7)).isoformat()
    q = urllib.parse.urlencode({"edition_date": f"gte.{since}", "select": "source_url,edition_date"})
    status, body = rest_request(f"{sb_url}/rest/v1/current_affairs?{q}", sb_key)
    if status < 200 or status >= 300:
        log(f"ERROR Supabase check failed: HTTP {status} {body[:400]}")
        return 3
    prior = [r for r in json.loads(body) if isinstance(r, dict)]
    existing = {r.get("source_url") for r in prior}
    if sum(1 for r in prior if r.get("edition_date") == edition.isoformat()) >= 5:
        log(f"Edition {edition} already published. Nothing to do.")
        return 0
    uniq = [it for it in uniq if it["source_url"] not in existing]

    pool = build_pool(uniq)
    if not pool:
        log("No relevant source items found. Nothing published (nothing is invented).")
        return 0

    rows: list[dict] = []
    ai_ok = False
    if gem_key:
        try:
            rows = ai_rows(pool, gem_key, edition, now)
            ai_ok = True
        except Exception as exc:  # noqa: BLE001
            log(f"WARN Gemini failed: {exc}")
    if not ai_ok and len(rows) < 4:
        if os.getenv("ALLOW_FALLBACK") == "1":
            log("Using rule-based fallback (no AI) notes.")
            rows = fallback_rows(pool, edition, now)
        else:
            log("ERROR Gemini notes could not be created. Nothing published (no English-news fallback). The next scheduled run will retry.")
            return 6
    else:
        raj = sum(1 for r in rows if r["category"] == "rajasthan")
        if raj < 3 and os.getenv("ALLOW_FALLBACK") == "1":
            extra = fallback_rows(pool, edition, now, only="rajasthan", limit=3 - raj, skip_urls={r["source_url"] for r in rows})
            log(f"Rajasthan top-up (no AI): +{len(extra)}")
            rows += extra
    if not rows:
        log("Nothing valid to publish.")
        return 0

    endpoint = f"{sb_url}/rest/v1/current_affairs?on_conflict=edition_date%2Ccategory%2Cheadline%2Csource_url"
    status, body = rest_request(endpoint, sb_key, method="POST", payload=rows, prefer="resolution=merge-duplicates,return=representation")
    if status < 200 or status >= 300:
        log(f"ERROR Supabase publish failed: HTTP {status} {body[:800]}  (0008 SQL run ki hai?)")
        return 5
    log(f"SUCCESS: {len(rows)} notes published for {edition}. " + ", ".join(f"{c}={sum(1 for r in rows if r['category'] == c)}" for c in TARGETS)
        + " | exams: " + ", ".join(f"{e}={sum(1 for r in rows if e in r['exams'])}" for e in EXAMS))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
