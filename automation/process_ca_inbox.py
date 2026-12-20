#!/usr/bin/env python3
"""Admin-added current affairs: the admin supplies the facts, AI only adds value
(headline, short summary, key points, exam angle, topic) and tags exams. Nothing is added from outside the admin's text."""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import publish_ca_v2 as ca  # noqa: E402

PROMPT = """तुम "श्री जी लाइब्रेरी" के RPSC, RSSB, UPSC, SSC और RRB के विद्यार्थियों के संपादक हो। नीचे एडमिन ने खुद एक खबर/तथ्य दिया है। तुम्हारा काम केवल उसमें value addition करना है: उसे परीक्षा-उपयोगी नोट में बदलो और परीक्षा के अनुसार टैग करो। खबर चुनना या हटाना तुम्हारा काम नहीं है।

नियम:
- केवल दिए गए पाठ के तथ्य, तारीख, आँकड़े और नाम लिखो। अपनी ओर से कोई नई संख्या, तारीख या नाम मत जोड़ो।
- headline: संक्षिप्त हिंदी (अंग्रेज़ी पाठ हो तो अनुवाद; नाम और संस्थाएँ सही)।
- summary: 15 से 35 शब्द, 1-2 वाक्य।
- key_points: 2 से 4 बिंदु "शीर्षक: तथ्य" रूप में, हर बिंदु 90 अक्षर तक; headline दोहराने वाले बिंदु मत लिखो।
- exam_hook: परीक्षा से जोड़ने वाली एक पंक्ति (अधिकतम 35 शब्द): स्थिर (static) तथ्य (अनुच्छेद/कानून का अर्थ, संस्था का मुख्यालय/वर्ष, योजना का मंत्रालय) या एक संभावित प्रश्न-उत्तर। केवल वही जिस पर पूरा भरोसा हो; ज़रा भी संदेह हो तो "" रखो।
- topic: इनमें से एक: राजव्यवस्था, अर्थव्यवस्था, अंतरराष्ट्रीय संबंध, विज्ञान-तकनीक, पर्यावरण, रक्षा, खेल, पुरस्कार-नियुक्ति, रिपोर्ट-सूचकांक, रेलवे-परिवहन, योजना, राजस्थान विशेष, अन्य।
- exams: UPSC, RPSC, RSSB, SSC, RRB में से जो परीक्षाएँ इस खबर से जुड़ी हैं। राजस्थान की खबर: RPSC, RSSB। राष्ट्रीय/अंतरराष्ट्रीय नीति, अर्थव्यवस्था, राजव्यवस्था: UPSC और RPSC। तथ्य-आधारित (नियुक्ति, पुरस्कार, खेल, सम्मेलन, रक्षा, विज्ञान, रेलवे, रैंक): SSC और RRB भी।
- केवल valid JSON: {"headline":"...","summary":"...","key_points":["..."],"exam_hook":"","topic":"...","exams":["UPSC"]}

एडमिन द्वारा दी गई खबर:
"""


def enrich(r: dict, gem_key: str, edition: dt.date, now: dt.datetime) -> dict:
    payload = {"category": r["category"], "source": r["source_name"], "text": r["raw_text"][:6000]}
    data = ca.call_gemini(PROMPT + json.dumps(payload, ensure_ascii=False), gem_key, ca.EDITOR_MODELS)
    if not isinstance(data, dict):
        raise ValueError("AI ka jawab sahi format mein nahi tha")
    headline, summary = ca.clean(data.get("headline")), ca.clean(data.get("summary"))
    if not (8 <= len(headline) <= 180 and 8 <= len(summary.split()) <= 70):
        raise ValueError("AI ka headline/summary theek lambai ka nahi tha")
    raw_pts = [ca.clean(x)[:90] for x in (data.get("key_points") or []) if isinstance(x, str) and ca.clean(x)]
    kp = (ca.informative_points(raw_pts, headline) or raw_pts)[:4]
    hook = ca.clean(data.get("exam_hook"))[:260]
    probe = {"source_title": headline, "source_description": r["raw_text"][:1500], "source_name": r["source_name"], "category": r["category"]}
    score, groups = ca.score_item(probe)
    tagged = {e for e in (data.get("exams") or []) if e in ca.EXAMS}
    exams = [e for e in ca.EXAMS if e in tagged | set(ca.exams_for(r["category"], score, groups))]
    topic = data.get("topic") if data.get("topic") in ca.TOPICS else ca.topic_for(r["category"], groups)
    item = {"event_date": r["event_date"], "category": r["category"], "source_name": r["source_name"], "source_url": r["source_url"]}
    row = ca.make_row(item, headline, summary, exams, 0, edition, now, topic, kp, hook)
    if not r.get("auto_publish", True):
        row["status"], row["published_at"] = "draft", None
    return row


def main() -> int:
    sb = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    gem = os.getenv("GEMINI_API_KEY", "").strip()
    if not sb or not key:
        ca.log("ERROR SUPABASE secrets missing")
        return 2
    status, body = ca.rest_request(f"{sb}/rest/v1/current_affairs_inbox?status=eq.new&select=*&order=created_at.asc&limit=10", key)
    if status < 200 or status >= 300:
        ca.log(f"ERROR inbox read failed: HTTP {status} {body[:300]} (0011 SQL chalayi hai?)")
        return 3
    rows = json.loads(body)
    if not rows:
        ca.log("Inbox khali hai. Kuch karna nahi.")
        return 0
    if not gem:
        ca.log("ERROR GEMINI_API_KEY secret missing")
        return 2
    now = dt.datetime.now(ca.IST)
    edition = now.date()
    ok = bad = 0
    for r in rows:
        try:
            row = enrich(r, gem, edition, now)
            endpoint = f"{sb}/rest/v1/current_affairs?on_conflict=edition_date%2Ccategory%2Cheadline%2Csource_url"
            st, bd = ca.rest_request(endpoint, key, method="POST", payload=[row], prefer="resolution=merge-duplicates,return=minimal")
            if st < 200 or st >= 300:
                raise RuntimeError(f"publish failed HTTP {st}: {bd[:200]}")
            patch = {"status": "done", "error": None, "processed_at": now.isoformat()}
            ok += 1
        except Exception as exc:  # noqa: BLE001
            patch = {"status": "error", "error": str(exc)[:300], "processed_at": now.isoformat()}
            bad += 1
            ca.log(f"WARN inbox {r.get('id')}: {exc}")
        ca.rest_request(f"{sb}/rest/v1/current_affairs_inbox?id=eq.{r['id']}", key, method="PATCH", payload=patch, prefer="return=minimal")
    ca.log(f"Inbox processed: {ok} done, {bad} error")
    return 0


if __name__ == "__main__":
    sys.exit(main())
