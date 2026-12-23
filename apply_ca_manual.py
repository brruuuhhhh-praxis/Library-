#!/usr/bin/env python3
"""Shree Ji Library: admin adds current affairs MANUALLY; AI only adds value (summary, key points,
exam angle, topic) and tags exams (UPSC/RPSC/RSSB/SSC/RRB).
- Admin page:  #/ca-manual  (paste news/facts -> AI queue, OR fill everything yourself and publish directly)
- GitHub Action (every ~20 min, or run by hand) processes the queue with Gemini and publishes
Run from project root AFTER apply_ca_v6.py and apply_issues_pages.py:  python apply_ca_manual.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/App.jsx', 'src/Admin.jsx', 'automation/publish_ca_v2.py'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Pehle pichhle patch chalao.')
if 'informative_points' not in (ROOT / 'automation/publish_ca_v2.py').read_text(encoding='utf-8'):
    sys.exit('automation/publish_ca_v2.py purana hai. Pehle apply_ca_v6.py chalao.')

def w(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def patch(path, old, new, marker, optional=False):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        if optional:
            print('skip (not found):', path, old[:50]); return
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    bak = Path(str(p) + '.before-camanual')
    if not bak.exists():
        shutil.copy(p, bak)
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

# ---------- SQL ----------
w('supabase/migrations/202612190011_ca_manual_inbox.sql', r'''
-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
create table if not exists public.current_affairs_inbox (
  id uuid primary key default gen_random_uuid(),
  raw_text text not null check (char_length(raw_text) between 20 and 8000),
  source_name text not null check (char_length(source_name) between 2 and 100),
  source_url text not null check (source_url ~* '^https?://[^[:space:]]+$'),
  category text not null check (category in ('national', 'international', 'rajasthan')),
  event_date date not null,
  auto_publish boolean not null default true,
  status text not null default 'new' check (status in ('new', 'done', 'error')),
  error text,
  created_at timestamptz not null default now(),
  processed_at timestamptz
);
create index if not exists current_affairs_inbox_status_idx on public.current_affairs_inbox (status, created_at);

alter table public.current_affairs_inbox enable row level security;
revoke all on public.current_affairs_inbox from public, anon, authenticated;
grant select, insert, update, delete on public.current_affairs_inbox to authenticated;
drop policy if exists "Admins manage inbox" on public.current_affairs_inbox;
create policy "Admins manage inbox" on public.current_affairs_inbox
  for all to authenticated using (public.is_library_admin()) with check (public.is_library_admin());

notify pgrst, 'reload schema';
''')

# ---------- Processor ----------
w('automation/process_ca_inbox.py', r'''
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
''')

w('.github/workflows/current-affairs-inbox.yml', r'''
name: Process Admin Current Affairs Inbox

on:
  schedule:
    - cron: "*/20 * * * *"
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: ca-inbox
  cancel-in-progress: false

jobs:
  process:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Process inbox
        env:
          SUPABASE_URL: ${{ secrets.SUPABASE_URL }}
          SUPABASE_SERVICE_ROLE_KEY: ${{ secrets.SUPABASE_SERVICE_ROLE_KEY }}
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          GEMINI_MODEL: gemini-3.5-flash-lite
          GEMINI_FALLBACK_MODELS: gemini-3.5-flash
          GEMINI_EDITOR_MODELS: gemini-3.5-flash,gemini-3.5-flash-lite
        run: python automation/process_ca_inbox.py
''')

# ---------- Admin page ----------
w('src/CaManual.jsx', r'''
import React, { useEffect, useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import './Booking.css';
import './articles.css';

const EXAMS = ['UPSC', 'RPSC', 'RSSB', 'SSC', 'RRB'];
const TOPICS = ['राजव्यवस्था', 'अर्थव्यवस्था', 'अंतरराष्ट्रीय संबंध', 'विज्ञान-तकनीक', 'पर्यावरण', 'रक्षा', 'खेल', 'पुरस्कार-नियुक्ति', 'रिपोर्ट-सूचकांक', 'रेलवे-परिवहन', 'योजना', 'राजस्थान विशेष', 'अन्य'];
const CATS = [['national', 'राष्ट्रीय'], ['international', 'अंतरराष्ट्रीय'], ['rajasthan', 'राजस्थान']];
const CAT_LABEL = Object.fromEntries(CATS);
const RUN_URL = 'https://github.com/brruuuhhhh-praxis/Library-/actions/workflows/current-affairs-inbox.yml';
const istDate = (off = 0) => new Date(Date.now() + 5.5 * 3600000 + off * 86400000).toISOString().slice(0, 10);
const blank = () => ({ mode: 'ai', raw: '', source_name: '', source_url: '', category: 'national', event_date: istDate(0), publish: true, headline: '', summary: '', points: '', hook: '', topic: 'अन्य', exams: [] });
const STATE = { new: 'AI की कतार में', done: 'पूरा', error: 'त्रुटि' };

export default function CaManual({ onHome }) {
  const [session, setSession] = useState(undefined);
  const [f, setF] = useState(blank());
  const [inbox, setInbox] = useState([]);
  const [items, setItems] = useState([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!supabase) { setSession(null); return undefined; }
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data: l } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => l.subscription.unsubscribe();
  }, []);
  useEffect(() => { if (session) load(); }, [session]);

  async function load() {
    const a = await supabase.from('current_affairs_inbox').select('id,source_name,category,status,error,raw_text,created_at').order('created_at', { ascending: false }).limit(15);
    if (a.error) setError('कतार नहीं खुली। 0011 वाली SQL चलाई है और एडमिन लॉगिन है या नहीं जाँचें।'); else setInbox(a.data || []);
    const b = await supabase.from('current_affairs').select('id,headline,category,status,edition_date,exams').gte('edition_date', istDate(-7)).order('edition_date', { ascending: false }).order('priority', { ascending: true }).limit(60);
    if (!b.error) setItems(b.data || []);
  }
  const set = (e) => setF((p) => ({ ...p, [e.target.name]: e.target.value }));
  const toggleExam = (x) => setF((p) => ({ ...p, exams: p.exams.includes(x) ? p.exams.filter((y) => y !== x) : [...p.exams, x] }));

  async function submit(e) {
    e.preventDefault(); setError(''); setMsg('');
    const name = f.source_name.trim() || 'श्री जी लाइब्रेरी संपादकीय';
    let url = f.source_url.trim();
    if (url && !/^https?:\/\/\S+$/.test(url)) { setError('स्रोत लिंक http:// या https:// से शुरू होना चाहिए।'); return; }
    if (!url) url = window.location.origin + window.location.pathname;
    setBusy(true);
    let err;
    if (f.mode === 'ai') {
      if (f.raw.trim().length < 20) { setBusy(false); setError('खबर/तथ्य कम से कम 20 अक्षर के लिखें।'); return; }
      ({ error: err } = await supabase.from('current_affairs_inbox').insert({ raw_text: f.raw.trim(), source_name: name, source_url: url, category: f.category, event_date: f.event_date, auto_publish: f.publish }));
    } else {
      if (f.headline.trim().length < 8 || f.summary.trim().length < 10 || !f.exams.length) { setBusy(false); setError('शीर्षक, सारांश और कम से कम एक परीक्षा चुनें।'); return; }
      ({ error: err } = await supabase.from('current_affairs').insert({
        edition_date: istDate(0), event_date: f.event_date, category: f.category, headline: f.headline.trim(), one_liner: f.summary.trim(),
        source_name: name, source_url: url, quiz_questions: [], priority: 0, status: f.publish ? 'published' : 'draft',
        published_at: f.publish ? new Date().toISOString() : null, exams: f.exams, topic: f.topic,
        key_points: f.points.split('\n').map((s) => s.trim()).filter(Boolean).slice(0, 5), exam_hook: f.hook.trim() || null,
      }));
    }
    setBusy(false);
    if (err) { setError(err.message); return; }
    setMsg(f.mode === 'ai' ? 'कतार में जुड़ गया। अगले 20 मिनट में AI इसे नोट बनाकर प्रकाशित कर देगा (नीचे बटन से अभी भी चलवा सकते हैं)।' : (f.publish ? 'प्रकाशित हो गया।' : 'ड्राफ्ट सेव हो गया।'));
    setF({ ...blank(), mode: f.mode, category: f.category });
    load();
  }
  async function togglePublish(it) {
    const next = it.status === 'published' ? 'draft' : 'published';
    const { error: err } = await supabase.from('current_affairs').update({ status: next, published_at: next === 'published' ? new Date().toISOString() : null }).eq('id', it.id);
    if (err) setError(err.message); else load();
  }
  async function delItem(id) {
    if (!window.confirm('यह खबर हटानी है?')) return;
    const { error: err } = await supabase.from('current_affairs').delete().eq('id', id);
    if (err) setError(err.message); else load();
  }
  async function retry(id) { await supabase.from('current_affairs_inbox').update({ status: 'new', error: null }).eq('id', id); load(); }
  async function delInbox(id) { await supabase.from('current_affairs_inbox').delete().eq('id', id); load(); }

  return <main className="booking-page">
    <header className="booking-topbar"><button type="button" className="booking-back" onClick={onHome}><ArrowLeft size={17} /> होमपेज</button></header>
    <section className="booking-hero"><h1>समसामयिकी जोड़ें (एडमिन)</h1><p>खबर/तथ्य आप डालें। AI उसमें सारांश, बिंदु और परीक्षा का कोण जोड़कर परीक्षा के अनुसार छाँट देगा।</p></section>
    {!isSupabaseConfigured || session === null ? <div className="booking-form"><p>पहले <a href="#/admin">एडमिन लॉगिन</a> करें, फिर यहाँ वापस आएँ।</p></div>
      : session === undefined ? <div className="booking-empty-state">जाँच हो रही है…</div> : <>
      <form className="booking-form art-editor" onSubmit={submit}>
        <div className="art-toolbar">
          <button type="button" className={f.mode === 'ai' ? 'booking-submit' : 'booking-print'} onClick={() => setF((p) => ({ ...p, mode: 'ai' }))}>AI से नोट बनवाएँ</button>
          <button type="button" className={f.mode === 'manual' ? 'booking-submit' : 'booking-print'} onClick={() => setF((p) => ({ ...p, mode: 'manual' }))}>मैं खुद भरूँगा</button>
        </div>
        <div className="booking-fields">
          <label>श्रेणी<select name="category" value={f.category} onChange={set}>{CATS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
          <label>घटना की तारीख<input type="date" name="event_date" value={f.event_date} onChange={set} /></label>
          <label>स्रोत का नाम<input name="source_name" value={f.source_name} onChange={set} maxLength="100" placeholder="जैसे PIB, The Hindu" /></label>
          <label>स्रोत का लिंक (वैकल्पिक)<input name="source_url" value={f.source_url} onChange={set} placeholder="https://..." /></label>
        </div>
        {f.mode === 'ai'
          ? <label className="booking-field-wide">खबर / तथ्य (जैसा मिला वैसा चिपकाएँ)<textarea name="raw" rows="9" value={f.raw} onChange={set} placeholder="खबर का पूरा पाठ या मुख्य तथ्य यहाँ चिपकाएँ। AI केवल इसी के तथ्य लेगा, अपनी ओर से नया तथ्य नहीं जोड़ेगा।" /></label>
          : <div className="booking-fields">
            <label className="booking-field-wide">शीर्षक *<input name="headline" value={f.headline} onChange={set} maxLength="180" /></label>
            <label className="booking-field-wide">सारांश (1-2 वाक्य) *<textarea name="summary" rows="3" value={f.summary} onChange={set} maxLength="600" /></label>
            <label className="booking-field-wide">मुख्य बिंदु (हर पंक्ति में एक)<textarea name="points" rows="4" value={f.points} onChange={set} placeholder={'लागत: ₹3,588 करोड़\nलक्ष्य: मार्च 2027'} /></label>
            <label className="booking-field-wide">परीक्षा में (वैकल्पिक)<input name="hook" value={f.hook} onChange={set} maxLength="260" /></label>
            <label>विषय<select name="topic" value={f.topic} onChange={set}>{TOPICS.map((t) => <option key={t}>{t}</option>)}</select></label>
            <div className="booking-field-wide">परीक्षा चुनें * {EXAMS.map((x) => <label key={x} style={{ display: 'inline-flex', gap: 4, marginRight: 12 }}><input type="checkbox" checked={f.exams.includes(x)} onChange={() => toggleExam(x)} /> {x}</label>)}</div>
          </div>}
        <label style={{ display: 'flex', gap: 8, alignItems: 'center' }}><input type="checkbox" checked={f.publish} onChange={(e) => setF((p) => ({ ...p, publish: e.target.checked }))} /> सीधे प्रकाशित करें (बंद करने पर ड्राफ्ट बनेगा)</label>
        {error && <div className="booking-error" role="alert">{error}</div>}
        {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
        <div className="booking-actions"><button className="booking-submit" type="submit" disabled={busy}>{busy ? 'रुकिए…' : f.mode === 'ai' ? 'AI कतार में जोड़ें' : 'सेव करें'}</button>
          <a className="booking-print" href={RUN_URL} target="_blank" rel="noopener noreferrer">अभी AI से प्रोसेस करवाएँ</a></div>
      </form>

      <div className="booking-form"><h3>AI की कतार</h3><div className="art-admin-list">
        {inbox.map((r) => <div className="art-admin-row" key={r.id}>
          <span><b>{STATE[r.status]}</b> · {CAT_LABEL[r.category]} · {r.raw_text.slice(0, 60)}…{r.error && <><br /><small>{r.error}</small></>}</span>
          <span>{r.status === 'error' && <button type="button" className="booking-print" onClick={() => retry(r.id)}>फिर कोशिश</button>} <button type="button" className="booking-print" onClick={() => delInbox(r.id)}>हटाएँ</button></span>
        </div>)}
        {!inbox.length && <p>कतार खाली है।</p>}
      </div></div>

      <div className="booking-form"><h3>पिछले 7 दिन की खबरें</h3><div className="art-admin-list">
        {items.map((it) => <div className="art-admin-row" key={it.id}>
          <span><b>{it.headline}</b><br /><small>{it.edition_date} · {CAT_LABEL[it.category]} · {it.status === 'published' ? 'प्रकाशित' : 'ड्राफ्ट'} · {(it.exams || []).join(', ')}</small></span>
          <span><button type="button" className="booking-print" onClick={() => togglePublish(it)}>{it.status === 'published' ? 'छुपाएँ' : 'प्रकाशित करें'}</button> <button type="button" className="booking-print" onClick={() => delItem(it.id)}>हटाएँ</button></span>
        </div>)}
        {!items.length && <p>अभी कुछ नहीं।</p>}
      </div></div>
    </>}
  </main>;
}
''')

# ---------- wire into App / Admin ----------
A = 'src/App.jsx'
patch(A, "const ArticlesAdmin = lazy(() => import('./ArticlesAdmin.jsx'));",
      "const ArticlesAdmin = lazy(() => import('./ArticlesAdmin.jsx'));\nconst CaManual = lazy(() => import('./CaManual.jsx'));", 'CaManual = lazy')
patch(A, "  if (route.startsWith('/articles-admin')) return '/articles-admin';",
      "  if (route.startsWith('/articles-admin')) return '/articles-admin';\n  if (route.startsWith('/ca-manual')) return '/ca-manual';", "startsWith('/ca-manual')) return")
patch(A, "  if (route === '/articles-admin') return",
      "  if (route === '/ca-manual') return <><SiteHeader page=\"admin\" /><Suspense fallback={<RouteLoading />}><CaManual onHome={home} /></Suspense></>;\n  if (route === '/articles-admin') return", "route === '/ca-manual'")
patch(A, "!first.startsWith('/articles-admin')", "!first.startsWith('/articles-admin') && !first.startsWith('/ca-manual')", "first.startsWith('/ca-manual')")
patch('src/Admin.jsx', '<a className="booking-print" href="#/articles-admin">मुद्दे / लेख</a>',
      '<a className="booking-print" href="#/articles-admin">मुद्दे / लेख</a><a className="booking-print" href="#/ca-manual">समसामयिकी जोड़ें</a>', 'href="#/ca-manual"', optional=True)

print('\nDONE. 1) 0011 SQL (inbox) Supabase mein run karo  2) python -m py_compile automation/process_ca_inbox.py && npm run build  3) git push')
print('Admin: #/admin login -> "समसामयिकी जोड़ें" ya #/ca-manual')
