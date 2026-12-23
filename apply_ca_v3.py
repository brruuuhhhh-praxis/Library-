#!/usr/bin/env python3
"""Shree Ji Library: Current Affairs v3 (replaces automation/publish_ca_v2.py and the page).
- Output = exam-style current-affairs NOTES (topic + key facts), not news reports
- SSC / RRB tags are guaranteed by rules (union with Gemini tags)
- Rajasthan: more sources, last-3-days window, 7-day repeat check, safety top-up
Run from project root:  python apply_ca_v3.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
if not (ROOT / 'automation' / 'publish_current_affairs.py').exists() or not (ROOT / 'src' / 'CurrentAffairs.jsx').exists():
    sys.exit('Project folder (~/shri-shyam-library) ke andar chalao.')

def w(path, text, backup=False):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    if backup and p.exists():
        shutil.copy(p, str(p) + '.before-ca-v3')
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

w('supabase/migrations/202612190008_current_affairs_notes.sql', r'''
-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
alter table public.current_affairs
  add column if not exists exams text[] not null default '{}'::text[],
  add column if not exists topic text,
  add column if not exists key_points text[] not null default '{}'::text[];

notify pgrst, 'reload schema';
''')

w('automation/publish_ca_v2.py', r'''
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
TARGETS = {"national": 15, "rajasthan": 10, "international": 5}
POOL = {"national": 45, "rajasthan": 40, "international": 20}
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
PROMPT_HEAD = """तुम "श्री जी लाइब्रेरी" के RPSC, RSSB, UPSC, SSC और RRB के करंट-अफेयर्स संपादक हो। तुम्हें खबरें नहीं, परीक्षा के लिए "करंट अफेयर्स नोट्स" बनाने हैं।

करंट अफेयर्स नोट क्या है:
- खबर में कौन क्या बोला, राजनीतिक बयानबाज़ी, आरोप-प्रत्यारोप, विरोध-प्रदर्शन, अपराध/दुर्घटना, राय/विश्लेषण नहीं होता।
- नोट में केवल परीक्षा में पूछे जा सकने वाले तथ्य होते हैं: क्या हुआ, कौन/किस संस्था-मंत्रालय ने, कहाँ, कब, कितना (संख्या/राशि/रैंक), योजना का उद्देश्य और लाभार्थी, नियुक्ति (किसे, किस पद पर), पुरस्कार (किसे, किस क्षेत्र में), रिपोर्ट/सूचकांक (किसने जारी किया, भारत/राजस्थान की स्थिति), सम्मेलन/समझौता (कहाँ, किसके बीच, विषय), खेल (विजेता/मेजबान), विज्ञान मिशन, रक्षा अभ्यास, रेलवे परियोजना, राजस्थान की योजना/परियोजना/पुरस्कार/जीआई टैग/मेले आदि।

चयन:
- जिस खबर में परीक्षा-योग्य ठोस तथ्य न हो, उसे छोड़ दो।
- लक्ष्य (अधिकतम): national 15, rajasthan 10, international 5। राजस्थान की श्रेणी की योग्य खबरें दी गई हैं तो उनमें से कोटा ज़रूर भरो। योग्य खबरें कम हों तो कम रखो; कुछ भी गढ़ो मत।
- SSC और RRB के लिए नियुक्ति, पुरस्कार, खेल, सम्मेलन/समझौते, रक्षा अभ्यास, रेलवे, विज्ञान मिशन, रिपोर्ट/रैंक, महत्वपूर्ण दिवस और उद्घाटन वाली खबरें उपलब्ध हों तो ज़रूर शामिल करो।
- एक ही घटना की duplicate खबर केवल एक बार लो।

हर नोट:
- केवल स्रोत में दिए तथ्य, तारीख, आँकड़े और नाम लिखो। जो स्रोत में नहीं है वह मत जोड़ो।
- headline: संक्षिप्त हिंदी (अंग्रेज़ी स्रोत हो तो अनुवाद करो; नाम और संस्थाएँ सही लिखो)।
- summary: 25 से 55 शब्द, 2-3 छोटे वाक्य, केवल तथ्य।
- key_points: 3 से 4 छोटे बिंदु "शीर्षक: तथ्य" रूप में (जैसे "कहाँ: ब्रुसेल्स", "किसके बीच: भारत-EU", "उद्देश्य: ..."), हर बिंदु 90 अक्षर तक।
- topic: इनमें से एक: राजव्यवस्था, अर्थव्यवस्था, अंतरराष्ट्रीय संबंध, विज्ञान-तकनीक, पर्यावरण, रक्षा, खेल, पुरस्कार-नियुक्ति, रिपोर्ट-सूचकांक, रेलवे-परिवहन, योजना, राजस्थान विशेष, अन्य।
- exams: UPSC, RPSC, RSSB, SSC, RRB में से जो लागू हों। राजस्थान की खबर: RPSC, RSSB। राष्ट्रीय/अंतरराष्ट्रीय नीति, अर्थव्यवस्था, राजव्यवस्था: UPSC (और RPSC)। तथ्य-आधारित खबरें (नियुक्ति, पुरस्कार, खेल, सम्मेलन, रक्षा, विज्ञान, रेलवे, रैंक): SSC और RRB भी।
- URL मत लिखो। source_id ज्यों-का-त्यों रखो। priority 1 (सबसे ज़रूरी) से 100।
- केवल valid JSON लौटाओ, markdown नहीं: {"items":[{"source_id":"S001","headline":"...","summary":"...","key_points":["कहाँ: ...","किसके बीच: ..."],"topic":"अंतरराष्ट्रीय संबंध","exams":["UPSC","SSC"],"priority":1}]}

स्रोत खबरें:
"""


def call_gemini(prompt: str, key: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(MODEL, safe='')}:generateContent"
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


def clean(value: object) -> str:
    value = str(value or "")
    value = re.sub(r"https?://\S+|www\.\S+", "", value, flags=re.I)
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    return re.sub(r"\s+", " ", value).strip()


def make_row(item, headline, summary, exams, priority, edition, now, topic="अन्य", key_points=None) -> dict:
    return {
        "edition_date": edition.isoformat(), "event_date": item["event_date"], "category": item["category"],
        "headline": headline[:200], "one_liner": summary[:690], "source_name": item["source_name"][:100],
        "source_url": item["source_url"], "quiz_questions": [], "priority": priority, "status": "published",
        "published_at": now.isoformat(), "exams": exams, "topic": topic, "key_points": key_points or [],
    }


def ai_rows(pool: list[dict], key: str, edition: dt.date, now: dt.datetime) -> list[dict]:
    for i, it in enumerate(pool, start=1):
        it["source_id"] = f"S{i:03d}"
    compact = [{"source_id": it["source_id"], "category": it["category"], "source_name": it["source_name"],
                "title": it["source_title"][:300], "description": it["source_description"][:800]} for it in pool]
    data = call_gemini(PROMPT_HEAD + json.dumps(compact, ensure_ascii=False), key)
    items = data.get("items", []) if isinstance(data, dict) else []
    allowed = {it["source_id"]: it for it in pool}
    counts = {c: 0 for c in TARGETS}
    seen, rows = set(), []
    for story in items:
        if not isinstance(story, dict):
            continue
        sid = story.get("source_id")
        if sid not in allowed or sid in seen:
            continue
        it = allowed[sid]
        cat = it["category"]
        if counts[cat] >= TARGETS[cat]:
            continue
        headline, summary = clean(story.get("headline")), clean(story.get("summary"))
        if not (8 <= len(headline) <= 180 and 15 <= len(summary.split()) <= 95):
            log(f"WARN length check failed for {sid}; ignored")
            continue
        score, groups = score_item(it)
        tagged = {e for e in (story.get("exams") or []) if e in EXAMS}
        exams = [e for e in EXAMS if e in tagged | set(exams_for(cat, score, groups))]  # union: SSC/RRB never silently dropped
        topic = story.get("topic") if story.get("topic") in TOPICS else topic_for(cat, groups)
        kp_raw = story.get("key_points") if isinstance(story.get("key_points"), list) else []
        kp = [clean(x)[:120] for x in kp_raw if isinstance(x, str) and clean(x)][:5]
        try:
            pr = max(1, min(100, int(story.get("priority", 50))))
        except (TypeError, ValueError):
            pr = 50
        rows.append(make_row(it, headline, summary, exams, pr, edition, now, topic, kp))
        seen.add(sid); counts[cat] += 1
    log("Gemini rows: " + ", ".join(f"{c}={counts[c]}/{TARGETS[c]}" for c in TARGETS))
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
            if s < 2 or len(kept) >= size:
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
    q = urllib.parse.urlencode({"edition_date": f"gte.{since}", "select": "source_url"})
    status, body = rest_request(f"{sb_url}/rest/v1/current_affairs?{q}", sb_key)
    if status < 200 or status >= 300:
        log(f"ERROR Supabase check failed: HTTP {status} {body[:400]}")
        return 3
    existing = {r.get("source_url") for r in json.loads(body) if isinstance(r, dict)}
    uniq = [it for it in uniq if it["source_url"] not in existing]

    pool = build_pool(uniq)
    if not pool:
        log("No relevant source items found. Nothing published (nothing is invented).")
        return 0

    rows: list[dict] = []
    if gem_key:
        try:
            rows = ai_rows(pool, gem_key, edition, now)
        except Exception as exc:  # noqa: BLE001
            log(f"WARN Gemini failed: {exc}")
    if len(rows) < 8:
        log("Using rule-based fallback (no AI) notes.")
        rows = fallback_rows(pool, edition, now)
    else:
        raj = sum(1 for r in rows if r["category"] == "rajasthan")
        if raj < 5:
            extra = fallback_rows(pool, edition, now, only="rajasthan", limit=5 - raj, skip_urls={r["source_url"] for r in rows})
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
''', backup=True)

w('src/CurrentAffairs.jsx', r'''
import React, { useEffect, useMemo, useState } from 'react';
import { ArrowUpRight, CalendarDays } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import './ca-feed.css';

const CATS = [['all', 'सभी'], ['national', 'राष्ट्रीय'], ['international', 'अंतरराष्ट्रीय'], ['rajasthan', 'राजस्थान']];
const LABEL = { national: 'राष्ट्रीय', international: 'अंतरराष्ट्रीय', rajasthan: 'राजस्थान' };
const EXAMS = ['UPSC', 'RPSC', 'RSSB', 'SSC', 'RRB'];
const DEFAULT_EXAMS = { national: ['UPSC', 'RPSC'], international: ['UPSC'], rajasthan: ['RPSC', 'RSSB'] };
const examsOf = (r) => (r.exams && r.exams.length ? r.exams : DEFAULT_EXAMS[r.category] || []);
const fmt = (d) => new Date(d + 'T00:00:00').toLocaleDateString('hi-IN', { day: 'numeric', month: 'long', year: 'numeric' });
const short = (d) => new Date(d + 'T00:00:00').toLocaleDateString('hi-IN', { day: 'numeric', month: 'short' });
const BASE_COLS = 'id,edition_date,category,headline,one_liner,source_name,source_url,priority';

export default function CurrentAffairs() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState('');
  const [date, setDate] = useState('');
  const [cat, setCat] = useState('all');
  const [exam, setExam] = useState('all');

  useEffect(() => {
    window.scrollTo(0, 0);
    if (!isSupabaseConfigured) { setRows([]); return undefined; }
    let alive = true;
    const run = (cols) => supabase.from('current_affairs').select(cols).eq('status', 'published')
      .order('edition_date', { ascending: false }).order('priority', { ascending: true }).limit(500);
    run(BASE_COLS + ',exams,topic,key_points')
      .then((res) => (res.error ? run(BASE_COLS + ',exams') : res))
      .then((res) => (res.error ? run(BASE_COLS) : res))
      .then(({ data, error: err }) => {
        if (!alive) return;
        if (err) { setError('समसामयिकी अभी लोड नहीं हो पाई। थोड़ी देर बाद फिर कोशिश करें।'); setRows([]); return; }
        setRows(data || []);
        setDate(data?.[0]?.edition_date || '');
      });
    return () => { alive = false; };
  }, []);

  const dates = useMemo(() => [...new Set((rows || []).map((r) => r.edition_date))].slice(0, 14), [rows]);
  const day = (rows || []).filter((r) => r.edition_date === date);
  const inExam = (r) => exam === 'all' || examsOf(r).includes(exam);
  const list = day.filter((r) => (cat === 'all' || r.category === cat) && inExam(r));
  const catCount = (c) => day.filter((r) => (c === 'all' || r.category === c) && inExam(r)).length;
  const examCount = (e) => day.filter((r) => (cat === 'all' || r.category === cat) && (e === 'all' || examsOf(r).includes(e))).length;

  return (
    <main className="ca2">
      <section className="ca2-head">
        <h1>रोज़ की समसामयिकी</h1>
        <p>UPSC, RPSC, RSSB, SSC और RRB के लिए परीक्षा-उपयोगी करंट अफेयर्स नोट्स: सिर्फ ज़रूरी तथ्य, याद रखने वाले बिंदु और स्रोत का लिंक।</p>
      </section>

      {rows === null && <p className="ca2-note">समसामयिकी लोड हो रही है…</p>}
      {error && <p className="ca2-note ca2-err">{error}</p>}
      {rows && !rows.length && !error && (
        <div className="ca2-empty"><CalendarDays size={30} /><h2>आज की समसामयिकी जल्द आएगी</h2><p>रोज़ सुबह नए अपडेट यहाँ जुड़ते हैं। थोड़ी देर बाद फिर देखें।</p></div>
      )}

      {rows && rows.length > 0 && (<>
        <div className="ca2-dates" role="tablist" aria-label="तारीख चुनें">
          {dates.map((d) => <button key={d} role="tab" aria-selected={d === date} className={d === date ? 'on' : ''} onClick={() => { setDate(d); setCat('all'); setExam('all'); }}>{short(d)}</button>)}
        </div>
        <h2 className="ca2-day">{fmt(date)}</h2>
        <div className="ca2-tabs" aria-label="परीक्षा चुनें">
          {['all', ...EXAMS].map((e) => <button key={e} className={e === exam ? 'on' : ''} onClick={() => setExam(e)}>{e === 'all' ? 'सभी परीक्षा' : e} <i>{examCount(e)}</i></button>)}
        </div>
        <div className="ca2-tabs" aria-label="श्रेणी चुनें">
          {CATS.map(([k, l]) => <button key={k} className={k === cat ? 'on' : ''} onClick={() => setCat(k)}>{l} <i>{catCount(k)}</i></button>)}
        </div>
        <div className="ca2-list">
          {list.map((r) => (
            <article className="ca2-card" key={r.id}>
              <p style={{ margin: 0 }}><span className="ca2-tag" style={{ marginRight: 6 }}>{LABEL[r.category]}</span>{r.topic && <span className="ca2-tag">{r.topic}</span>}</p>
              <h3>{r.headline}</h3>
              <p>{r.one_liner}</p>
              {r.key_points && r.key_points.length > 0 && (
                <ul style={{ margin: '8px 0', paddingLeft: 18 }}>
                  {r.key_points.map((k, i) => <li key={i}>{k}</li>)}
                </ul>
              )}
              <p>{examsOf(r).map((e) => <span className="ca2-tag" key={e} style={{ marginRight: 6 }}>{e}</span>)}</p>
              <a href={r.source_url} target="_blank" rel="noopener noreferrer">{r.source_name} <ArrowUpRight size={15} /></a>
            </article>
          ))}
          {!list.length && <p className="ca2-note">इस चयन में इस दिन कोई अपडेट नहीं है।</p>}
        </div>
      </>)}
    </main>
  );
}
''', backup=True)

print('\nDONE.')
print('1) 0008 SQL Supabase SQL Editor mein run karo')
print('2) python -m py_compile automation/publish_ca_v2.py && npm run build')
print('3) git add automation src supabase/migrations && git commit -m "Current affairs v3" && git push')
print('4) Actions > Publish Daily Current Affairs v2 > Run workflow, phir log dekho')
