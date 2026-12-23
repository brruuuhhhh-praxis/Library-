#!/usr/bin/env python3
"""Shree Ji Library: Current Affairs v4 = "kam, par sirf zaroori".
- Gemini must rate every item 1-5 for exam-probability; only 4-5 are published (no quota padding)
- Daily cap: 7 national + 3 international + 5 Rajasthan (max 15), only if truly important
- Rule pre-filter is stricter; cards show headline + 2-4 key facts, detail is collapsed
Run from project root AFTER apply_ca_v3.py:  python apply_ca_v4.py   then   npm run build
"""
from pathlib import Path
import re, shutil, sys

ROOT = Path('.')
P = ROOT / 'automation' / 'publish_ca_v2.py'
J = ROOT / 'src' / 'CurrentAffairs.jsx'
if not P.exists() or not J.exists():
    sys.exit('Pehle apply_ca_v3.py chalao (automation/publish_ca_v2.py chahiye).')

t = P.read_text(encoding='utf-8')
if 'importance' in t:
    print('skip pipeline (already v4)')
else:
    shutil.copy(P, str(P) + '.before-ca-v4')

    def sub_once(text, old, new, label):
        if text.count(old) != 1:
            sys.exit(f'ERROR pipeline: "{label}" text not found exactly once')
        return text.replace(old, new)

    t = sub_once(t, 'TARGETS = {"national": 15, "rajasthan": 10, "international": 5}',
                 'TARGETS = {"national": 7, "rajasthan": 5, "international": 3}', 'TARGETS')
    t = sub_once(t, 'if s < 2 or len(kept) >= size:',
                 'if s < (3 if cat == "rajasthan" else 4) or len(kept) >= size:', 'pool threshold')
    t = sub_once(t, 'if len(rows) < 8:', 'if len(rows) < 4:', 'min rows')
    t = sub_once(t, 'if raj < 5:', 'if raj < 3:', 'raj topup')
    t = sub_once(t, 'limit=5 - raj', 'limit=3 - raj', 'raj limit')

    NEW_PROMPT = r'''PROMPT_HEAD = """तुम "श्री जी लाइब्रेरी" के RPSC, RSSB, UPSC, SSC और RRB के विद्यार्थियों के लिए करंट अफेयर्स छाँटने वाले सख़्त संपादक हो। विद्यार्थियों की शिकायत है कि उन्हें खबरें दी जा रही हैं और समय बर्बाद होता है। इसलिए: कम, लेकिन केवल वही जो परीक्षा में पूछा जा सकता है।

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
"""'''
    t, n = re.subn(r'PROMPT_HEAD = """.*?स्रोत खबरें:\n"""', lambda m: NEW_PROMPT, t, count=1, flags=re.S)
    if n != 1:
        sys.exit('ERROR pipeline: PROMPT_HEAD block not found')

    NEW_AI = r'''def ai_rows(pool: list[dict], key: str, edition: dt.date, now: dt.datetime) -> list[dict]:
    for i, it in enumerate(pool, start=1):
        it["source_id"] = f"S{i:03d}"
    compact = [{"source_id": it["source_id"], "category": it["category"], "source_name": it["source_name"],
                "title": it["source_title"][:300], "description": it["source_description"][:800]} for it in pool]
    data = call_gemini(PROMPT_HEAD + json.dumps(compact, ensure_ascii=False), key)
    items = data.get("items", []) if isinstance(data, dict) else []
    allowed = {it["source_id"]: it for it in pool}
    ranked = []
    for story in items:
        if not isinstance(story, dict):
            continue
        try:
            imp = int(story.get("importance", 0))
        except (TypeError, ValueError):
            imp = 0
        if imp < 4:
            continue
        ranked.append((-imp, story))
    ranked.sort(key=lambda x: x[0])  # most important first (stable)
    counts = {c: 0 for c in TARGETS}
    seen, rows = set(), []
    for _, story in ranked:
        sid = story.get("source_id")
        if sid not in allowed or sid in seen:
            continue
        it = allowed[sid]
        cat = it["category"]
        if counts[cat] >= TARGETS[cat]:
            continue
        headline, summary = clean(story.get("headline")), clean(story.get("summary"))
        if not (8 <= len(headline) <= 180 and 8 <= len(summary.split()) <= 60):
            log(f"WARN length check failed for {sid}; ignored")
            continue
        score, groups = score_item(it)
        tagged = {e for e in (story.get("exams") or []) if e in EXAMS}
        exams = [e for e in EXAMS if e in tagged | set(exams_for(cat, score, groups))]
        topic = story.get("topic") if story.get("topic") in TOPICS else topic_for(cat, groups)
        kp_raw = story.get("key_points") if isinstance(story.get("key_points"), list) else []
        kp = [clean(x)[:90] for x in kp_raw if isinstance(x, str) and clean(x)][:4]
        rows.append(make_row(it, headline, summary, exams, len(rows) + 1, edition, now, topic, kp))
        seen.add(sid); counts[cat] += 1
    log(f"Gemini returned {len(items)} items; kept importance>=4: " + ", ".join(f"{c}={counts[c]}/{TARGETS[c]}" for c in TARGETS))
    return rows


'''
    t, n = re.subn(r'def ai_rows\(.*?\n\n\ndef fallback_rows\(', lambda m: NEW_AI + 'def fallback_rows(', t, count=1, flags=re.S)
    if n != 1:
        sys.exit('ERROR pipeline: ai_rows block not found')
    P.write_text(t, encoding='utf-8')
    print('patched automation/publish_ca_v2.py')

# ---------- Page ----------
shutil.copy(J, str(J) + '.before-ca-v4')
J.write_text(r'''
import React, { useEffect, useMemo, useState } from 'react';
import { ArrowUpRight, CalendarDays } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import './ca-feed.css';

const CATS = [['all', 'सभी'], ['national', 'राष्ट्रीय'], ['international', 'अंतरराष्ट्रीय'], ['rajasthan', 'राजस्थान']];
const LABEL = { national: 'राष्ट्रीय', international: 'अंतरराष्ट्रीय', rajasthan: 'राजस्थान' };
const EXAMS = ['UPSC', 'RPSC', 'RSSB', 'SSC', 'RRB'];
const DEFAULT_EXAMS = { national: ['UPSC', 'RPSC'], international: ['UPSC'], rajasthan: ['RPSC', 'RSSB'] };
const MAX_PER_DAY = 20;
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
  const day = (rows || []).filter((r) => r.edition_date === date).slice(0, MAX_PER_DAY);
  const inExam = (r) => exam === 'all' || examsOf(r).includes(exam);
  const list = day.filter((r) => (cat === 'all' || r.category === cat) && inExam(r));
  const catCount = (c) => day.filter((r) => (c === 'all' || r.category === c) && inExam(r)).length;
  const examCount = (e) => day.filter((r) => (cat === 'all' || r.category === cat) && (e === 'all' || examsOf(r).includes(e))).length;

  return (
    <main className="ca2">
      <section className="ca2-head">
        <h1>रोज़ की समसामयिकी</h1>
        <p>सिर्फ वही, जो परीक्षा के लिए ज़रूरी है। UPSC, RPSC, RSSB, SSC और RRB के लिए रोज़ के चुने हुए नोट्स, कुछ ही मिनट में पढ़ने लायक।</p>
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
        <h2 className="ca2-day">{fmt(date)} · {day.length} ज़रूरी नोट्स</h2>
        <div className="ca2-tabs" aria-label="परीक्षा चुनें">
          {['all', ...EXAMS].map((e) => <button key={e} className={e === exam ? 'on' : ''} onClick={() => setExam(e)}>{e === 'all' ? 'सभी परीक्षा' : e} <i>{examCount(e)}</i></button>)}
        </div>
        <div className="ca2-tabs" aria-label="श्रेणी चुनें">
          {CATS.map(([k, l]) => <button key={k} className={k === cat ? 'on' : ''} onClick={() => setCat(k)}>{l} <i>{catCount(k)}</i></button>)}
        </div>
        <div className="ca2-list">
          {list.map((r) => {
            const points = r.key_points && r.key_points.length > 0;
            return (
              <article className="ca2-card" key={r.id}>
                <p style={{ margin: 0 }}><span className="ca2-tag" style={{ marginRight: 6 }}>{LABEL[r.category]}</span>{r.topic && <span className="ca2-tag">{r.topic}</span>}</p>
                <h3>{r.headline}</h3>
                {points ? (
                  <>
                    <ul style={{ margin: '8px 0', paddingLeft: 18 }}>{r.key_points.map((k, i) => <li key={i}>{k}</li>)}</ul>
                    <details><summary>थोड़ा विस्तार</summary><p>{r.one_liner}</p></details>
                  </>
                ) : <p>{r.one_liner}</p>}
                <p>{examsOf(r).map((e) => <span className="ca2-tag" key={e} style={{ marginRight: 6 }}>{e}</span>)}</p>
                <a href={r.source_url} target="_blank" rel="noopener noreferrer">{r.source_name} <ArrowUpRight size={15} /></a>
              </article>
            );
          })}
          {!list.length && <p className="ca2-note">इस चयन में इस दिन कोई ज़रूरी अपडेट नहीं है।</p>}
        </div>
      </>)}
    </main>
  );
}
'''.lstrip('\n'), encoding='utf-8')
print('wrote src/CurrentAffairs.jsx')

print('\nDONE. python -m py_compile automation/publish_ca_v2.py && npm run build && git push')
print('Phir Actions > Publish Daily Current Affairs v2 > Run workflow (naya, chhota edition ban jayega).')
