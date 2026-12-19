#!/usr/bin/env python3
"""Daily current affairs v2.
Sources (RSS + DIPR) -> rule-based pre-filter -> Gemini Hindi summaries + exam tags -> validation -> Supabase.
If Gemini is missing/fails, rule-based extractive summaries are published instead (no AI).
Only items dated the previous India calendar day are used. Nothing is invented: every row keeps its source link.
"""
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
POOL = {"national": 45, "rajasthan": 35, "international": 20}
DEVANAGARI = re.compile(r"[\u0900-\u097F]")

# Extra Hindi feeds (a feed that fails or is empty is just logged and skipped).
EXTRA_FEEDS = [
    {"url": "https://feeds.bbci.co.uk/hindi/india/rss.xml", "name": "BBC हिंदी / भारत", "category": "national"},
    {"url": "https://feeds.bbci.co.uk/hindi/international/rss.xml", "name": "BBC हिंदी / अंतरराष्ट्रीय", "category": "international"},
    {"url": "https://news.un.org/feed/subscribe/hi/news/all/rss.xml", "name": "UN News हिंदी", "category": "international"},
    {"url": "https://rss.dw.com/xml/rss-hi-all", "name": "DW हिंदी", "category": "international"},
    {"url": "https://api.livehindustan.com/feeds/rss/national/rssfeed.xml", "name": "हिन्दुस्तान / राष्ट्रीय", "category": "national"},
    {"url": "https://api.livehindustan.com/feeds/rss/business/rssfeed.xml", "name": "हिन्दुस्तान / बिज़नेस", "category": "national"},
]

# ---------------- rule-based relevance ----------------
GROUPS = {
    "policy": (2, ["scheme", "policy", "bill", "act", "amendment", "cabinet", "approves", "approved", "launches", "launched", "mission", "guidelines", "notification"],
               ["योजना", "नीति", "विधेयक", "अधिनियम", "संशोधन", "कैबिनेट", "मंजूरी", "शुभारंभ", "अभियान", "मिशन", "दिशानिर्देश", "अधिसूचना"]),
    "law": (2, ["supreme court", "high court", "constitution", "constitutional", "verdict", "election commission", "parliament", "lok sabha", "rajya sabha"],
            ["सुप्रीम कोर्ट", "उच्चतम न्यायालय", "उच्च न्यायालय", "हाईकोर्ट", "संविधान", "फैसला", "निर्वाचन आयोग", "संसद", "लोकसभा", "राज्यसभा"]),
    "economy": (2, ["rbi", "repo", "gdp", "inflation", "budget", "gst", "exports", "imports", "fiscal", "sebi", "nabard", "bank", "msme"],
                ["रिजर्व बैंक", "रिज़र्व बैंक", "रेपो", "जीडीपी", "मुद्रास्फीति", "महंगाई", "बजट", "जीएसटी", "निर्यात", "आयात", "राजकोषीय", "सेबी", "नाबार्ड", "बैंक"]),
    "report": (2, ["report", "index", "ranking", "survey", "census"],
               ["रिपोर्ट", "सूचकांक", "रैंकिंग", "सर्वेक्षण", "जनगणना", "आंकड़े"]),
    "intl": (2, ["united nations", "world health organization", "imf", "world bank", "g20", "brics", "asean", "quad", "nato", "agreement", "treaty", "summit", "mou", "bilateral", "sanctions"],
             ["संयुक्त राष्ट्र", "विश्व स्वास्थ्य संगठन", "आईएमएफ", "विश्व बैंक", "जी20", "ब्रिक्स", "आसियान", "क्वाड", "नाटो", "समझौता", "संधि", "शिखर सम्मेलन", "द्विपक्षीय", "प्रतिबंध"]),
    "science": (2, ["isro", "drdo", "satellite", "nasa", "space", "vaccine", "quantum", "semiconductor", "research"],
                ["इसरो", "डीआरडीओ", "उपग्रह", "अंतरिक्ष", "टीका", "वैक्सीन", "अनुसंधान", "सेमीकंडक्टर", "क्वांटम"]),
    "env": (2, ["climate", "wildlife", "tiger", "national park", "biodiversity", "pollution", "wetland", "ramsar", "emission"],
            ["जलवायु", "वन्यजीव", "बाघ", "राष्ट्रीय उद्यान", "जैव विविधता", "प्रदूषण", "आर्द्रभूमि", "रामसर", "उत्सर्जन"]),
    "defence": (2, ["missile", "defence", "exercise", "navy", "army", "air force", "warship"],
                ["मिसाइल", "रक्षा", "युद्धाभ्यास", "सैन्य अभ्यास", "नौसेना", "सेना", "वायुसेना", "युद्धपोत"]),
    "awards": (2, ["award", "appointed", "appoints", "elected", "winner", "medal", "champion", "trophy", "record"],
               ["पुरस्कार", "सम्मान", "नियुक्त", "निर्वाचित", "विजेता", "पदक", "स्वर्ण", "चैंपियन", "रिकॉर्ड"]),
    "rail": (2, ["railway", "railways", "vande bharat", "metro", "bullet train"],
             ["रेल", "वंदे भारत", "मेट्रो", "बुलेट ट्रेन"]),
    "rajasthan": (1, ["rajasthan", "jaipur", "jodhpur", "udaipur"],
                  ["राजस्थान", "जयपुर", "जोधपुर", "उदयपुर", "बीकानेर", "कोटा", "अजमेर", "मारवाड़", "मेवाड़"]),
}
NEG = (["ipl", "bollywood", "film", "actor", "actress", "box office", "murder", "arrested", "road accident", "viral", "wedding", "horoscope", "celebrity"],
       ["आईपीएल", "बॉलीवुड", "फिल्म", "अभिनेता", "अभिनेत्री", "हत्या", "गिरफ्तार", "सड़क हादसा", "दुर्घटना", "वायरल", "शादी", "राशिफल", "सेलिब्रिटी"])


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
        if groups & {"awards", "science", "intl", "defence", "report"}:
            out |= {"SSC", "RRB"}
        if "rail" in groups:
            out.add("RRB")
    return [e for e in EXAMS if e in out]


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
PROMPT_HEAD = """तुम "श्री जी लाइब्रेरी" के RPSC, RSSB, UPSC, SSC और RRB करंट-अफेयर्स संपादक हो। नीचे दिए स्रोतों में से केवल परीक्षा-उपयोगी खबरें चुनो और स्पष्ट हिंदी में लिखो।

नियम:
- लक्ष्य (अधिकतम): national 15, rajasthan 10, international 5। योग्य खबरें कम हों तो कम रखो। कुछ भी गढ़ो मत।
- केवल स्रोत में दिए तथ्य, तारीख, आँकड़े और नाम लिखो। जो स्रोत में नहीं है वह मत जोड़ो।
- सामान्य भाषण, दौरे, औपचारिक मुलाकात, सेलिब्रिटी, अपराध/दुर्घटना और रोज़मर्रा की हल्की खबरें छोड़ दो। नीति, कानून, अर्थव्यवस्था, रिपोर्ट/सूचकांक, समझौते, विज्ञान, पर्यावरण, रक्षा, पुरस्कार/नियुक्ति, खेल उपलब्धि, रेलवे और राजस्थान की योजनाओं को प्राथमिकता दो।
- एक ही घटना की duplicate खबर केवल एक बार लो।
- headline: संक्षिप्त हिंदी (अंग्रेज़ी स्रोत हो तो अनुवाद करो, नाम और संस्थाएँ सही लिखो)। summary: 40 से 65 शब्द की हिंदी, 2-3 वाक्य: क्या हुआ, किससे/कहाँ संबंधित, मुख्य संख्या/तारीख/प्रभाव। URL मत लिखो।
- exams: UPSC, RPSC, RSSB, SSC, RRB में से जो लागू हों। राजस्थान की खबर: RPSC, RSSB। राष्ट्रीय/अंतरराष्ट्रीय नीति, अर्थव्यवस्था, राजव्यवस्था: UPSC (और RPSC)। पुरस्कार, नियुक्ति, खेल, विज्ञान, सम्मेलन/समझौते, रक्षा अभ्यास, रिपोर्ट/सूचकांक: SSC और RRB। रेलवे से जुड़ी खबर: RRB।
- source_id ज्यों-का-त्यों रखो। priority 1 (सबसे ज़रूरी) से 100 तक।
- केवल valid JSON लौटाओ, markdown नहीं: {"items":[{"source_id":"S001","headline":"...","summary":"...","exams":["UPSC"],"priority":1}]}

स्रोत खबरें:
"""


def call_gemini(prompt: str, key: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(MODEL, safe='')}:generateContent"
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 20000},
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "x-goog-api-key": key, "User-Agent": "ShriShyamLibrary-CurrentAffairsBot/2.0"})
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


def make_row(item: dict, headline: str, summary: str, exams: list, priority: int, edition: dt.date, now: dt.datetime) -> dict:
    return {
        "edition_date": edition.isoformat(), "event_date": item["event_date"], "category": item["category"],
        "headline": headline[:200], "one_liner": summary[:690], "source_name": item["source_name"][:100],
        "source_url": item["source_url"], "quiz_questions": [], "priority": priority, "status": "published",
        "published_at": now.isoformat(), "exams": exams,
    }


def ai_rows(pool: list[dict], key: str, edition: dt.date, now: dt.datetime) -> list[dict]:
    for i, it in enumerate(pool, start=1):
        it["source_id"] = f"S{i:03d}"
    compact = [{"source_id": it["source_id"], "category": it["category"], "source_name": it["source_name"],
                "title": it["source_title"][:300], "description": it["source_description"][:700]} for it in pool]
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
        if not (8 <= len(headline) <= 180 and 20 <= len(summary.split()) <= 95):
            log(f"WARN length check failed for {sid}; ignored")
            continue
        score, groups = score_item(it)
        tagged = [e for e in (story.get("exams") or []) if e in EXAMS]
        exams = [e for e in EXAMS if e in tagged] or exams_for(cat, score, groups)
        try:
            pr = max(1, min(100, int(story.get("priority", 50))))
        except (TypeError, ValueError):
            pr = 50
        rows.append(make_row(it, headline, summary, exams, pr, edition, now))
        seen.add(sid); counts[cat] += 1
    log("Gemini rows: " + ", ".join(f"{c}={counts[c]}/{TARGETS[c]}" for c in TARGETS))
    return rows


def fallback_rows(pool: list[dict], edition: dt.date, now: dt.datetime) -> list[dict]:
    rows = []
    for cat, target in TARGETS.items():
        picked = 0
        for it in [x for x in pool if x["category"] == cat]:  # pool is already score-sorted
            if picked >= target:
                break
            gov = any(h in it["source_name"] for h in GOV_HINTS)
            summary = summarize(it["source_title"], it["source_description"], 70 if gov else 50)
            title = clean(it["source_title"])
            if not summary or len(title) < 8:
                continue
            score, groups = score_item(it)
            rows.append(make_row(it, title, summary, exams_for(cat, score, groups), len(rows) + 1, edition, now))
            picked += 1
        log(f"Fallback (no AI) {cat}: {picked}/{target}")
    return rows


def build_pool(candidates: list[dict]) -> list[dict]:
    pool = []
    for cat, size in POOL.items():
        scored = []
        for it in candidates:
            if it["category"] != cat:
                continue
            s, _ = score_item(it)
            scored.append((s, it))
        scored.sort(key=lambda x: -x[0])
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

    candidates: list[dict] = []
    for feed in FEEDS + EXTRA_FEEDS:
        try:
            got = parse_feed(http_get(feed["url"]), feed, target)
            candidates += got
            log(f"Feed {feed['name']}: {len(got)}")
        except Exception as exc:  # noqa: BLE001
            log(f"WARN feed failed {feed['name']}: {exc}")
    dipr = fetch_dipr(target)
    candidates += dipr
    log(f"DIPR Rajasthan: {len(dipr)}")

    uniq, seen = [], set()
    for it in candidates:
        if it["source_url"] not in seen:
            seen.add(it["source_url"]); uniq.append(it)

    q = urllib.parse.urlencode({"edition_date": f"eq.{edition.isoformat()}", "select": "source_url"})
    status, body = rest_request(f"{sb_url}/rest/v1/current_affairs?{q}", sb_key)
    if status < 200 or status >= 300:
        log(f"ERROR Supabase check failed: HTTP {status} {body[:400]}")
        return 3
    existing = {r.get("source_url") for r in json.loads(body) if isinstance(r, dict)}
    uniq = [it for it in uniq if it["source_url"] not in existing]

    pool = build_pool(uniq)
    if not pool:
        log("No relevant source items found for yesterday. Nothing published (nothing is invented).")
        return 0

    rows: list[dict] = []
    if gem_key:
        try:
            rows = ai_rows(pool, gem_key, edition, now)
        except Exception as exc:  # noqa: BLE001
            log(f"WARN Gemini failed: {exc}")
    if len(rows) < 8:
        log("Using rule-based fallback (no AI) summaries.")
        rows = fallback_rows(pool, edition, now)
    if not rows:
        log("Nothing valid to publish.")
        return 0

    endpoint = f"{sb_url}/rest/v1/current_affairs?on_conflict=edition_date%2Ccategory%2Cheadline%2Csource_url"
    status, body = rest_request(endpoint, sb_key, method="POST", payload=rows, prefer="resolution=merge-duplicates,return=representation")
    if status < 200 or status >= 300:
        log(f"ERROR Supabase publish failed: HTTP {status} {body[:800]}  (exams column ki SQL run ki hai?)")
        return 5
    log(f"SUCCESS: {len(rows)} stories published for {edition}. " + ", ".join(f"{c}={sum(1 for r in rows if r['category'] == c)}" for c in TARGETS))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
