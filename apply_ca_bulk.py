#!/usr/bin/env python3
"""Shree Ji Library: Bulk Current Affairs Uploader (prototype).
Admin pastes 8-50 ChatGPT-written articles in ONE box -> parser splits them -> preview/edit/delete/change category
-> publish all: each article gets its own page (#/issues/<id>) with category, date, slug.
Format:  === ARTICLE START ===  /  TITLE:  /  CATEGORY:  /  CONTENT:  /  === ARTICLE END ===
(the older "ARTICLE 1 / शीर्षक: / श्रेणी: / कंटेंट:" format also works)
Run from project root AFTER apply_issues_pages.py:  python apply_ca_bulk.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/App.jsx', 'src/Issues.jsx', 'src/ArticlesAdmin.jsx', 'src/Markdown.jsx'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Pehle apply_issues_pages.py chalao.')

def w(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def _backup(p):
    bak = Path(str(p) + '.before-cabulk')
    if not bak.exists():
        shutil.copy(p, bak)

def patch(path, old, new, marker, optional=False):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        if optional:
            print('skip (not found):', path, old[:60]); return
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    _backup(p)
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

def patch_any(path, cands, extra, marker):
    """cands: anchors in order of preference; new text = anchor + extra."""
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    for old in cands:
        if t.count(old) == 1:
            _backup(p)
            p.write_text(t.replace(old, old + extra), encoding='utf-8')
            print('patched', path)
            return
    sys.exit(f'ERROR {path}: koi anchor nahi mila -> {cands[0][:60]!r}')

# ---------- SQL ----------
w('supabase/migrations/202612190012_articles_bulk.sql', r'''
-- Run once in Supabase Dashboard > SQL Editor (safe to re-run). Needs migration 0010 (library_articles) first.
alter table public.library_articles
  add column if not exists kind text not null default 'issue' check (kind in ('issue', 'current_affairs')),
  add column if not exists category text,
  add column if not exists slug text,
  add column if not exists content_hash text,
  add column if not exists pub_date date;

create unique index if not exists library_articles_slug_uniq on public.library_articles (slug) where slug is not null;
create unique index if not exists library_articles_hash_uniq on public.library_articles (content_hash) where content_hash is not null;
create index if not exists library_articles_ca_idx on public.library_articles (pub_date desc, published_at desc)
  where kind = 'current_affairs' and status = 'published';

notify pgrst, 'reload schema';
''')

# ---------- parser (pure JS) ----------
w('src/bulkParse.js', r'''
// Splits pasted text into articles. Works for ChatGPT output (labels may be **bold**).
export const CATEGORIES = ['भारतीय राजव्यवस्था', 'अर्थव्यवस्था', 'अंतरराष्ट्रीय संबंध', 'पर्यावरण', 'विज्ञान एवं प्रौद्योगिकी', 'सामाजिक न्याय', 'आंतरिक सुरक्षा', 'भूगोल', 'राजस्थान', 'पुरस्कार एवं खेल', 'अन्य'];

const RULES = [
  [/राजस्थान|rajasthan/i, 'राजस्थान'],
  [/राजव्यवस्था|polity|governance|संविधान|न्यायपालिका/i, 'भारतीय राजव्यवस्था'],
  [/अर्थ|economy|economic|बैंकिंग|बजट/i, 'अर्थव्यवस्था'],
  [/अंतर.?राष्ट्रीय|international|विदेश|कूटनीति/i, 'अंतरराष्ट्रीय संबंध'],
  [/पर्यावरण|environment|ecology|जलवायु/i, 'पर्यावरण'],
  [/विज्ञान|प्रौद्योगिकी|तकनीक|science|tech|अंतरिक्ष/i, 'विज्ञान एवं प्रौद्योगिकी'],
  [/सामाजिक|social|कल्याण/i, 'सामाजिक न्याय'],
  [/सुरक्षा|security|defence|रक्षा|आतंक/i, 'आंतरिक सुरक्षा'],
  [/भूगोल|geography/i, 'भूगोल'],
  [/पुरस्कार|खेल|sport|award/i, 'पुरस्कार एवं खेल'],
];

export function normalizeCategory(raw) {
  const s = String(raw || '').trim();
  const exact = CATEGORIES.find((c) => c === s);
  if (exact) return { category: exact, known: true };
  for (const [re, cat] of RULES) if (re.test(s)) return { category: cat, known: true };
  return { category: 'अन्य', known: false };
}

const LABEL = (names) => new RegExp('^\\s*[*#_>\\s]*(?:' + names + ')[*_\\s]*[:：][*_\\s]*(.*?)[*_\\s]*$', 'i');
const TITLE_RE = LABEL('TITLE|शीर्षक');
const CAT_RE = LABEL('CATEGORY|श्रेणी|विषय');
const DATE_RE = LABEL('DATE|तारीख|दिनांक');
const CONTENT_RE = new RegExp('^\\s*[*#_>\\s]*(?:CONTENT|कंटेंट|सामग्री|विवरण)[*_\\s]*[:：][*_\\s]*(.*)$', 'i');

function blocksOf(text) {
  const t = String(text || '').replace(/\r\n?/g, '\n');
  const out = [];
  const re = /={2,}\s*ARTICLE\s*START\s*={2,}([\s\S]*?)={2,}\s*ARTICLE\s*END\s*={2,}/gi;
  let m;
  while ((m = re.exec(t))) out.push(m[1]);
  if (out.length) return out;
  // older format: lines like "ARTICLE 1"
  const parts = t.split(/^\s*[*#_\s]*ARTICLE\s*\d+[*_\s]*:?\s*$/gim).map((x) => x.trim()).filter(Boolean);
  return parts;
}

export function parseBulk(text) {
  const articles = [];
  const warnings = [];
  blocksOf(text).forEach((block, idx) => {
    const lines = block.split('\n');
    let title = '', cat = '', date = '';
    const content = [];
    let inContent = false;
    for (const line of lines) {
      if (inContent) { content.push(line); continue; }
      let m;
      if (!title && (m = TITLE_RE.exec(line))) { title = m[1].trim(); continue; }
      if (!cat && (m = CAT_RE.exec(line))) { cat = m[1].trim(); continue; }
      if (!date && (m = DATE_RE.exec(line))) { const d = /(\d{4}-\d{2}-\d{2})/.exec(m[1]); if (d) date = d[1]; continue; }
      if ((m = CONTENT_RE.exec(line))) { inContent = true; if (m[1].trim()) content.push(m[1]); continue; }
      if (title && cat && line.trim()) { inContent = true; content.push(line); } // no CONTENT: label
      // other lines before CONTENT (notes, blank) are ignored
    }
    const body = content.join('\n').trim();
    const { category, known } = normalizeCategory(cat);
    const problems = [];
    if (title.length < 3) problems.push('शीर्षक नहीं मिला');
    if (title.length > 200) problems.push('शीर्षक बहुत लंबा है');
    if (body.length < 10) problems.push('कंटेंट बहुत छोटा या खाली है');
    if (!known) warnings.push(`आर्टिकल ${idx + 1}: श्रेणी "${cat || 'खाली'}" पहचानी नहीं गई, "अन्य" रखी गई है।`);
    articles.push({ title, category, content: body, date, problems });
  });
  return { articles, warnings };
}
''')

# ---------- admin page ----------
w('src/CaBulk.jsx', r'''
import React, { useEffect, useState } from 'react';
import { ArrowLeft, ClipboardPaste, Copy } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import Markdown from './Markdown.jsx';
import { CATEGORIES, parseBulk } from './bulkParse.js';
import './Booking.css';
import './articles.css';

const istDate = () => new Date(Date.now() + 5.5 * 3600000).toISOString().slice(0, 10);
const norm = (s) => String(s || '').replace(/\s+/g, ' ').trim().toLowerCase();
async function sha(text) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');
}
const plain = (md) => md.replace(/!\[[^\]]*\]\([^)]*\)/g, ' ').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/^\s*[-•]\s+/gm, '').replace(/[#*_>`|]/g, ' ').replace(/\s+/g, ' ').trim();
const BADGE = { ready: 'तैयार', saving: 'भेजा जा रहा है…', done: 'प्रकाशित ✓', failed: 'त्रुटि ✗', dup: 'डुप्लिकेट' };

const PROMPT = `आज (${'[तारीख]'}) के UPSC, RPSC, RSSB, SSC और RRB के लिए सबसे महत्वपूर्ण 8 करंट अफेयर्स लिखो।
हर आर्टिकल बिल्कुल इसी फॉर्मेट में दो (कोई और भूमिका/समापन नहीं):

=== ARTICLE START ===
TITLE: [शीर्षक]
CATEGORY: [इनमें से एक: ${CATEGORIES.join(' / ')}]

CONTENT:
[Markdown में पूरा विवरण: ## उप-शीर्षक, bullet बिंदु, **महत्वपूर्ण शब्द**, ज़रूरत हो तो तालिका]
## परीक्षा में कोण
[2-3 बिंदु और 2 वन-लाइनर]
=== ARTICLE END ===

नियम: केवल प्रमाणित तथ्य (तारीख और स्रोत सहित), सरल हिंदी, महत्वपूर्ण शब्दों के साथ कोष्ठक में अंग्रेज़ी। जिस बात की पुष्टि न हो उसे "[अपुष्ट]" लिखो।`;

export default function CaBulk({ onHome }) {
  const [session, setSession] = useState(undefined);
  const [text, setText] = useState('');
  const [date, setDate] = useState(istDate());
  const [items, setItems] = useState([]);
  const [warn, setWarn] = useState([]);
  const [open, setOpen] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!supabase) { setSession(null); return undefined; }
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data: l } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => l.subscription.unsubscribe();
  }, []);

  const upd = (key, patch) => setItems((list) => list.map((x) => (x.key === key ? { ...x, ...patch } : x)));
  const remove = (key) => setItems((list) => list.filter((x) => x.key !== key));

  async function paste() {
    try { setText(await navigator.clipboard.readText()); setError(''); } catch { setError('पेस्ट की अनुमति नहीं मिली। बॉक्स को दबाकर रखें और "Paste" चुनें।'); }
  }
  async function copyPrompt() {
    try { await navigator.clipboard.writeText(PROMPT.replace('[तारीख]', date)); setMsg('प्रॉम्प्ट कॉपी हो गया। इसे ChatGPT में चिपकाएँ; जवाब में ChatGPT का "Copy" बटन दबाकर यहाँ पेस्ट करें (इससे bold/तालिका बची रहती है)।'); } catch { setError('कॉपी नहीं हुआ।'); }
  }

  async function preview() {
    setError(''); setMsg('');
    const { articles, warnings } = parseBulk(text);
    setWarn(warnings);
    if (!articles.length) { setItems([]); setError('कोई आर्टिकल नहीं मिला। "=== ARTICLE START ===" से "=== ARTICLE END ===" वाला फॉर्मेट जाँचें।'); return; }
    let existing = [];
    if (supabase) {
      const { data } = await supabase.from('library_articles').select('title,pub_date,content_hash').eq('kind', 'current_affairs').order('pub_date', { ascending: false }).limit(1000);
      existing = data || [];
    }
    const hashes = new Set(existing.map((r) => r.content_hash));
    const titles = new Set(existing.map((r) => `${r.pub_date}|${norm(r.title)}`));
    const seen = new Set();
    const out = [];
    for (let i = 0; i < articles.length; i++) {
      const a = articles[i];
      const d = a.date || date;
      const hash = await sha(norm(`${a.title}\n${a.content}`));
      const dup = hashes.has(hash) || titles.has(`${d}|${norm(a.title)}`) || seen.has(hash);
      seen.add(hash);
      out.push({ key: `${i}-${hash.slice(0, 8)}`, ...a, date: d, dup, selected: !dup && a.problems.length === 0, status: dup ? 'dup' : 'ready', error: a.problems.join(', ') });
    }
    setItems(out);
  }

  async function publish(retryOnly) {
    const targets = items.filter((x) => x.selected && (retryOnly ? x.status === 'failed' : x.status === 'ready' || x.status === 'failed'));
    if (!targets.length) { setError('प्रकाशित करने के लिए कोई आर्टिकल चुना नहीं है।'); return; }
    setBusy(true); setError(''); setMsg('');
    for (const it of targets) {
      if (it.title.trim().length < 3 || it.content.trim().length < 10) { upd(it.key, { status: 'failed', error: 'शीर्षक या कंटेंट बहुत छोटा है' }); continue; }
      upd(it.key, { status: 'saving', error: '' });
      try {
        const hash = await sha(norm(`${it.title}\n${it.content}`));
        const row = {
          title: it.title.trim().slice(0, 200), summary: plain(it.content).slice(0, 180) || null, body: it.content, status: 'published',
          published_at: new Date().toISOString(), kind: 'current_affairs', category: it.category,
          slug: `ca-${it.date.replaceAll('-', '')}-${hash.slice(0, 8)}`, content_hash: hash, pub_date: it.date,
        };
        const { error: err } = await supabase.from('library_articles').insert(row);
        if (!err) upd(it.key, { status: 'done', error: '' });
        else if (err.code === '23505') upd(it.key, { status: 'dup', selected: false, error: 'यह लेख पहले से मौजूद है।' });
        else upd(it.key, { status: 'failed', error: err.message });
      } catch (ex) { upd(it.key, { status: 'failed', error: String(ex.message || ex) }); }
    }
    setBusy(false);
  }

  const n = (s) => items.filter((x) => x.status === s).length;
  const selectedReady = items.filter((x) => x.selected && (x.status === 'ready' || x.status === 'failed')).length;

  return <main className="booking-page">
    <header className="booking-topbar"><button type="button" className="booking-back" onClick={onHome}><ArrowLeft size={17} /> होमपेज</button></header>
    <section className="booking-hero"><h1>Bulk Current Affairs Upload</h1><p>ChatGPT से बने सारे आर्टिकल एक साथ चिपकाएँ। हर आर्टिकल अपना अलग पेज बनेगा।</p></section>
    {!isSupabaseConfigured || session === null ? <div className="booking-form"><p>पहले <a href="#/admin">एडमिन लॉगिन</a> करें, फिर यहाँ वापस आएँ।</p></div>
      : session === undefined ? <div className="booking-empty-state">जाँच हो रही है…</div> : <>
      <div className="booking-form art-editor">
        <div className="art-toolbar">
          <button type="button" className="booking-print" onClick={copyPrompt}><Copy size={15} /> ChatGPT के लिए प्रॉम्प्ट कॉपी करें</button>
          <button type="button" className="booking-print" onClick={paste}><ClipboardPaste size={15} /> Paste Content</button>
        </div>
        <label>सभी आर्टिकल की तारीख (हर आर्टिकल में DATE: 2026-12-20 लिखकर अलग भी दे सकते हैं)<input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
        <textarea value={text} onChange={(e) => setText(e.target.value)} placeholder={'=== ARTICLE START ===\nTITLE: ...\nCATEGORY: ...\n\nCONTENT:\n...\n=== ARTICLE END ==='} />
        {error && <div className="booking-error" role="alert">{error}</div>}
        {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
        <div className="booking-actions"><button className="booking-submit" type="button" onClick={preview} disabled={busy}>Preview Articles</button></div>
      </div>

      {warn.length > 0 && <div className="booking-form">{warn.map((w, i) => <p key={i} className="booking-privacy">⚠ {w}</p>)}</div>}

      {items.length > 0 && <div className="booking-form">
        <h3>{items.length} आर्टिकल मिले</h3>
        <p className="booking-privacy">तैयार {n('ready')} · प्रकाशित {n('done')} · डुप्लिकेट {n('dup')} · त्रुटि {n('failed')}</p>
        <div className="art-admin-list">
          {items.map((it, i) => <div className="art-admin-row" key={it.key} style={{ display: 'block' }}>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <input type="checkbox" checked={it.selected} disabled={it.status === 'done' || it.status === 'saving'} onChange={(e) => upd(it.key, { selected: e.target.checked })} />
              <b>{i + 1}.</b>
              <span>{BADGE[it.status]}</span>
              <button type="button" className="booking-print" onClick={() => setOpen(open === it.key ? '' : it.key)}>{open === it.key ? 'बंद करें' : 'देखें / संपादित करें'}</button>
              <button type="button" className="booking-print" disabled={it.status === 'saving'} onClick={() => remove(it.key)}>हटाएँ</button>
            </div>
            <div className="booking-fields" style={{ marginTop: 8 }}>
              <label className="booking-field-wide">शीर्षक<input value={it.title} onChange={(e) => upd(it.key, { title: e.target.value })} /></label>
              <label>श्रेणी<select value={it.category} onChange={(e) => upd(it.key, { category: e.target.value })}>{CATEGORIES.map((c) => <option key={c}>{c}</option>)}</select></label>
              <label>तारीख<input type="date" value={it.date} onChange={(e) => upd(it.key, { date: e.target.value })} /></label>
            </div>
            {it.error && <p className="booking-privacy" style={{ color: '#b3202e' }}>{it.error}</p>}
            {open === it.key && <>
              <textarea value={it.content} onChange={(e) => upd(it.key, { content: e.target.value })} style={{ width: '100%', minHeight: 200, fontSize: 16 }} />
              <div className="art-preview art-body"><Markdown text={it.content} /></div>
            </>}
          </div>)}
        </div>
        <div className="booking-actions">
          <button className="booking-submit" type="button" disabled={busy || !selectedReady} onClick={() => publish(false)}>{busy ? 'प्रकाशित हो रहे हैं…' : `चुने हुए ${selectedReady} प्रकाशित करें`}</button>
          {n('failed') > 0 && <button className="booking-print" type="button" disabled={busy} onClick={() => publish(true)}>असफल दोबारा भेजें ({n('failed')})</button>}
          <a className="booking-print" href="#/current-affairs">समसामयिकी पेज देखें</a>
        </div>
      </div>}
    </>}
  </main>;
}
''')

# ---------- public list ----------
w('src/CaArticles.jsx', r'''
import React, { useEffect, useMemo, useState } from 'react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import './ca-feed.css';
import './articles.css';

const short = (d) => new Date(d + 'T00:00:00').toLocaleDateString('hi-IN', { day: 'numeric', month: 'short' });
const fmt = (d) => new Date(d + 'T00:00:00').toLocaleDateString('hi-IN', { day: 'numeric', month: 'long', year: 'numeric' });

export default function CaArticles({ standalone }) {
  const [rows, setRows] = useState(null);
  const [date, setDate] = useState('');
  const [cat, setCat] = useState('all');

  useEffect(() => {
    if (!isSupabaseConfigured) { setRows([]); return; }
    supabase.from('library_articles').select('id,title,summary,category,pub_date')
      .eq('kind', 'current_affairs').eq('status', 'published')
      .order('pub_date', { ascending: false }).order('published_at', { ascending: false }).limit(400)
      .then(({ data, error }) => { const r = error ? [] : (data || []); setRows(r); setDate(r[0]?.pub_date || ''); });
  }, []);

  const dates = useMemo(() => [...new Set((rows || []).map((r) => r.pub_date))].slice(0, 14), [rows]);
  const day = (rows || []).filter((r) => r.pub_date === date);
  const cats = [...new Set(day.map((r) => r.category).filter(Boolean))];
  const list = day.filter((r) => cat === 'all' || r.category === cat);

  if (!rows || !rows.length) {
    return standalone ? <main className="ca2"><p className="ca2-note">{rows === null ? 'लोड हो रहा है…' : 'अभी कोई लेख नहीं है।'}</p></main> : null;
  }
  const body = <section>
    <h2 className="ca2-day">विस्तृत समसामयिकी लेख</h2>
    <div className="ca2-dates" role="tablist" aria-label="तारीख चुनें">
      {dates.map((d) => <button key={d} role="tab" aria-selected={d === date} className={d === date ? 'on' : ''} onClick={() => { setDate(d); setCat('all'); }}>{short(d)}</button>)}
    </div>
    <p className="art-meta">{fmt(date)} · {day.length} लेख</p>
    <div className="ca2-tabs" aria-label="श्रेणी चुनें">
      <button className={cat === 'all' ? 'on' : ''} onClick={() => setCat('all')}>सभी <i>{day.length}</i></button>
      {cats.map((c) => <button key={c} className={cat === c ? 'on' : ''} onClick={() => setCat(c)}>{c} <i>{day.filter((r) => r.category === c).length}</i></button>)}
    </div>
    <div className="ca2-list">
      {list.map((r) => <article className="ca2-card" key={r.id}>
        <a className="art-card" href={`#/issues/${r.id}`}>
          {r.category && <span className="ca2-tag">{r.category}</span>}
          <h3>{r.title}</h3>
          {r.summary && <p>{r.summary}…</p>}
        </a>
      </article>)}
    </div>
  </section>;
  return standalone ? <main className="ca2">{body}</main> : body;
}
''')

# ---------- wire: App ----------
A = 'src/App.jsx'
patch_any(A, ["const CaManual = lazy(() => import('./CaManual.jsx'));", "const ArticlesAdmin = lazy(() => import('./ArticlesAdmin.jsx'));"],
          "\nconst CaBulk = lazy(() => import('./CaBulk.jsx'));\nconst CaArticles = lazy(() => import('./CaArticles.jsx'));", 'CaBulk = lazy')
patch_any(A, ["  if (route.startsWith('/ca-manual')) return '/ca-manual';", "  if (route.startsWith('/articles-admin')) return '/articles-admin';"],
          "\n  if (route.startsWith('/ca-bulk')) return '/ca-bulk';\n  if (route.startsWith('/ca-articles')) return '/ca-articles';", "startsWith('/ca-bulk')) return")
# route lines: new routes are inserted BEFORE the anchor line, so build them as prefix
p = ROOT / A
t = p.read_text(encoding='utf-8')
if "route === '/ca-bulk'" in t:
    print('skip (already patched):', A, "route === '/ca-bulk'")
else:
    new_routes = ("  if (route === '/ca-bulk') return <><SiteHeader page=\"admin\" /><Suspense fallback={<RouteLoading />}><CaBulk onHome={home} /></Suspense></>;\n"
                  "  if (route === '/ca-articles') return <><SiteHeader page=\"current-affairs\" /><Suspense fallback={<RouteLoading />}><CaArticles standalone /></Suspense></>;\n")
    for anchor in ("  if (route === '/ca-manual') return", "  if (route === '/articles-admin') return"):
        if t.count(anchor) == 1:
            _backup(p)
            p.write_text(t.replace(anchor, new_routes + anchor), encoding='utf-8')
            print('patched', A)
            break
    else:
        sys.exit('ERROR App.jsx: route anchor nahi mila')
patch_any(A, ["!first.startsWith('/ca-manual')", "!first.startsWith('/articles-admin')"],
          " && !first.startsWith('/ca-bulk') && !first.startsWith('/ca-articles')", "first.startsWith('/ca-bulk')")

# ---------- wire: admin link ----------
patch_any('src/Admin.jsx', ['<a className="booking-print" href="#/ca-manual">समसामयिकी जोड़ें</a>',
                            '<a className="booking-print" href="#/articles-admin">मुद्दे / लेख</a>',
                            '<div className="admin-toolbar-actions">'],
          '<a className="booking-print" href="#/ca-bulk">बल्क अपलोड</a>', 'href="#/ca-bulk"')

# ---------- wire: keep "issues" lists clean, nicer article header ----------
patch('src/Issues.jsx', ".eq('status', 'published').order('published_at', { ascending: false }).limit(100)",
      ".eq('status', 'published').eq('kind', 'issue').order('published_at', { ascending: false }).limit(100)", "eq('kind', 'issue')")
patch('src/ArticlesAdmin.jsx', ".select('id,title,status,published_at,created_at').order('created_at', { ascending: false })",
      ".select('id,title,status,published_at,created_at').eq('kind', 'issue').order('created_at', { ascending: false })", "eq('kind', 'issue')")
patch('src/Issues.jsx', "<p className=\"art-meta\">{a.status === 'draft' ? 'ड्राफ्ट (केवल एडमिन को दिख रहा है)' : fmt(a.published_at)}</p>",
      "<p className=\"art-meta\">{a.category && <b>{a.category} · </b>}{a.status === 'draft' ? 'ड्राफ्ट (केवल एडमिन को दिख रहा है)' : fmt(a.pub_date ? `${a.pub_date}T00:00:00` : a.published_at)}</p>", 'a.category && <b>')
patch('src/Issues.jsx', "<a href=\"#/issues\" style={{ display: 'inline-flex', gap: 6, alignItems: 'center', color: 'inherit' }}><ArrowLeft size={16} /> सभी मुद्दे</a>",
      "<a href={a && a.kind === 'current_affairs' ? '#/current-affairs' : '#/issues'} style={{ display: 'inline-flex', gap: 6, alignItems: 'center', color: 'inherit' }}><ArrowLeft size={16} /> {a && a.kind === 'current_affairs' ? 'समसामयिकी' : 'सभी मुद्दे'}</a>", "a.kind === 'current_affairs' ? '#/current-affairs'")

# ---------- wire: show the articles on the Current Affairs page ----------
patch('src/CurrentAffairs.jsx', "import './ca-feed.css';", "import './ca-feed.css';\nimport CaArticles from './CaArticles.jsx';", 'import CaArticles', optional=True)
patch('src/CurrentAffairs.jsx', '{rows === null && <p className="ca2-note">समसामयिकी लोड हो रही है…</p>}',
      '<CaArticles />\n      {rows === null && <p className="ca2-note">समसामयिकी लोड हो रही है…</p>}', '<CaArticles />', optional=True)

print('\nDONE. 1) 0012 SQL Supabase mein run karo  2) npm run build  3) git push')
print('Admin: #/admin login -> "बल्क अपलोड" ya #/ca-bulk.  Public: समसामयिकी पेज par "विस्तृत समसामयिकी लेख" (ya #/ca-articles)')
