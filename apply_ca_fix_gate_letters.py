#!/usr/bin/env python3
"""Shree Ji Library: (1) fix bulk-upload display, (2) Current Affairs + Issues only for logged-in members (test phase),
(3) hero background with rotating letters (क ख ग.. / A B C.. / a b c.. / 0 1 2..).
Run from project root AFTER apply_ca_bulk.py:  python apply_ca_fix_gate_letters.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/App.jsx', 'src/CaBulk.jsx', 'src/bulkParse.js', 'src/articles.css', 'src/libraryConfig.js'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Pehle apply_ca_bulk.py chalao.')

def w(path, text, backup=False):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    if backup and p.exists() and not Path(str(p) + '.before-fixgate').exists():
        shutil.copy(p, str(p) + '.before-fixgate')
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def patch(path, old, new, marker, optional=False):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        if optional:
            print('skip (not found):', path, old[:60]); return
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    bak = Path(str(p) + '.before-fixgate')
    if not bak.exists():
        shutil.copy(p, bak)
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

# ---------- SQL: repair already-uploaded rows ----------
w('supabase/migrations/202612190013_ca_repair.sql', r'''
-- Run once in Supabase Dashboard > SQL Editor.
-- Fixes articles uploaded with the old parser: moves the lines before "CONTENT:" into a small quote line,
-- removes the "CONTENT:" word and rebuilds the short summary.
update public.library_articles
set
  body = case
    when length(trim(split_part(body, 'CONTENT:', 1))) > 0
      then '> ' || regexp_replace(trim(split_part(body, 'CONTENT:', 1)), E'\\s*\\n\\s*', ' · ', 'g')
           || E'\n\n' || trim(substr(body, position('CONTENT:' in body) + 8))
    else trim(substr(body, position('CONTENT:' in body) + 8))
  end,
  summary = left(regexp_replace(regexp_replace(trim(substr(body, position('CONTENT:' in body) + 8)), '[#*_>`|]', ' ', 'g'), '\s+', ' ', 'g'), 180),
  content_hash = null
where kind = 'current_affairs' and position('CONTENT:' in body) > 0;
''')

# ---------- parser v2 ----------
w('src/bulkParse.js', r'''
// Splits pasted text into articles. Works for ChatGPT output (labels may be **bold**).
export const CATEGORIES = ['भारतीय राजव्यवस्था', 'अर्थव्यवस्था', 'अंतरराष्ट्रीय संबंध', 'पर्यावरण', 'विज्ञान एवं प्रौद्योगिकी', 'सामाजिक न्याय', 'आंतरिक सुरक्षा', 'भूगोल', 'कृषि एवं ग्रामीण विकास', 'शिक्षा एवं स्वास्थ्य', 'प्रशासन एवं पंचायती राज', 'राजस्थान', 'पुरस्कार एवं खेल', 'अन्य'];

const RULES = [
  [/राजस्थान|rajasthan/i, 'राजस्थान'],
  [/राजव्यवस्था|polity|governance|संविधान|न्यायपालिका|सर्वोच्च न्यायालय|सुप्रीम कोर्ट/i, 'भारतीय राजव्यवस्था'],
  [/अर्थव्यवस्था|economy|economic|बैंकिंग|बजट|रिज़र्व बैंक|रिजर्व बैंक|rbi|gdp/i, 'अर्थव्यवस्था'],
  [/अंतर.?राष्ट्रीय|international|विदेश|कूटनीति|brics|ब्रिक्स|संयुक्त राष्ट्र/i, 'अंतरराष्ट्रीय संबंध'],
  [/पर्यावरण|environment|ecology|जलवायु|वन्यजीव/i, 'पर्यावरण'],
  [/विज्ञान|प्रौद्योगिकी|तकनीक|science|tech|अंतरिक्ष|इसरो/i, 'विज्ञान एवं प्रौद्योगिकी'],
  [/कृषि|खेती|किसान|agricultur|farm|बागवानी|पशुपालन|ग्रामीण|फसल|उद्यान/i, 'कृषि एवं ग्रामीण विकास'],
  [/शिक्षा|education|स्कूल|बोर्ड|परीक्षा|स्वास्थ्य|health|चिकित्सा|अस्पताल/i, 'शिक्षा एवं स्वास्थ्य'],
  [/पंचायत|प्रशासन|चुनाव|निर्वाचन|नगर निगम|नगर पालिका|जिला प्रमुख/i, 'प्रशासन एवं पंचायती राज'],
  [/सामाजिक|social|कल्याण/i, 'सामाजिक न्याय'],
  [/सुरक्षा|security|defence|रक्षा|आतंक|सेना/i, 'आंतरिक सुरक्षा'],
  [/भूगोल|geography/i, 'भूगोल'],
  [/पुरस्कार|खेल|sport|award|सम्मान/i, 'पुरस्कार एवं खेल'],
];
const PLACES = /जयपुर|जोधपुर|उदयपुर|बीकानेर|कोटा|अजमेर|बूंदी|भरतपुर|अलवर|सीकर|झुंझुनूं|नागौर|पाली|जैसलमेर|बाड़मेर|श्रीगंगानगर|हनुमानगढ़|चूरू|दौसा|करौली|टोंक|बारां|झालावाड़|सवाई माधोपुर|राजसमंद|चित्तौड़गढ़|भीलवाड़ा|प्रतापगढ़|डूंगरपुर|बांसवाड़ा|सिरोही|जालोर|धौलपुर/;

function firstRule(s) {
  for (const [re, cat] of RULES) if (re.test(s)) return cat;
  return '';
}

export function normalizeCategory(raw) {
  const s = String(raw || '').trim();
  if (CATEGORIES.includes(s)) return { category: s, known: true };
  const hit = firstRule(s);
  return hit ? { category: hit, known: true } : { category: 'अन्य', known: false };
}

// Best guess from title + start of the text (used when the category is missing/unknown)
export function inferCategory(text) {
  const s = String(text || '');
  const head = s.slice(0, 200);
  return firstRule(head) || (PLACES.test(s) ? 'राजस्थान' : '') || firstRule(s) || 'अन्य';
}

const LABEL = (names) => new RegExp('^\\s*[*#_>\\s]*(?:' + names + ')[*_\\s]*[:：][*_\\s]*(.*?)[*_\\s]*$', 'i');
const TITLE_RE = LABEL('TITLE|शीर्षक');
const CAT_RE = LABEL('CATEGORY|श्रेणी|विषय');
const DATE_RE = LABEL('DATE|तारीख|दिनांक');
const CONTENT_RE = new RegExp('^\\s*[*#_>\\s]*(?:CONTENT|कंटेंट|सामग्री|विवरण)[*_\\s]*[:：][*_\\s]*(.*)$', 'i');
const META_LINE = /^[^:：]{1,40}[:：]\s*\S/; // "स्थान: जयपुर", "प्रकाशन: 19 दिसंबर 2026"

function blocksOf(text) {
  const t = String(text || '').replace(/\r\n?/g, '\n');
  const out = [];
  const re = /={2,}\s*ARTICLE\s*START\s*={2,}([\s\S]*?)={2,}\s*ARTICLE\s*END\s*={2,}/gi;
  let m;
  while ((m = re.exec(t))) out.push(m[1]);
  if (out.length) return out;
  return t.split(/^\s*[*#_\s]*ARTICLE\s*\d+[*_\s]*:?\s*$/gim).map((x) => x.trim()).filter(Boolean);
}

export function parseBulk(text) {
  const articles = [];
  const warnings = [];
  blocksOf(text).forEach((block, idx) => {
    const lines = block.split('\n');
    const hasContentLabel = lines.some((l) => CONTENT_RE.test(l));
    let title = '', cat = '', date = '';
    const meta = [];
    const content = [];
    let inContent = false;
    for (const line of lines) {
      if (inContent) { content.push(line); continue; }
      let m;
      if (!title && (m = TITLE_RE.exec(line))) { title = m[1].trim(); continue; }
      if (!cat && (m = CAT_RE.exec(line))) { cat = m[1].trim(); continue; }
      if (!date && (m = DATE_RE.exec(line))) { const d = /(\d{4}-\d{2}-\d{2})/.exec(m[1]); if (d) date = d[1]; continue; }
      if ((m = CONTENT_RE.exec(line))) { inContent = true; if (m[1].trim()) content.push(m[1]); continue; }
      if (!line.trim()) continue;
      if (hasContentLabel) {
        // lines before "CONTENT:" (तारीख / स्थान / संदर्भ ...) are kept as a small info line, never as content
        if (title && META_LINE.test(line.trim())) meta.push(line.trim().replace(/^[*_>\s-]+|[*_\s]+$/g, ''));
        continue;
      }
      if (title) { inContent = true; content.push(line); } // no CONTENT: label at all
    }
    const body = content.join('\n').trim();
    let { category, known } = normalizeCategory(cat);
    if (!known) {
      const guess = inferCategory(`${title} ${body.slice(0, 300)}`);
      warnings.push(`आर्टिकल ${idx + 1}: श्रेणी "${cat || 'खाली'}" पहचानी नहीं गई; ${guess === 'अन्य' ? '"अन्य" रखी गई है' : `अनुमान से "${guess}" रखी गई है`}।`);
      category = guess;
    }
    const problems = [];
    if (title.length < 3) problems.push('शीर्षक नहीं मिला');
    if (title.length > 200) problems.push('शीर्षक बहुत लंबा है');
    if (body.length < 10) problems.push('कंटेंट बहुत छोटा या खाली है');
    articles.push({ title, category, content: body, meta: meta.join(' · '), date, problems });
  });
  return { articles, warnings };
}
''', backup=True)

# ---------- published-articles manager ----------
w('src/CaPublished.jsx', r'''
import React, { useEffect, useState } from 'react';
import { supabase } from './lib/supabase.js';
import { CATEGORIES, inferCategory } from './bulkParse.js';
import './Booking.css';
import './articles.css';

export default function CaPublished() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState('');
  const [msg, setMsg] = useState('');

  async function load() {
    const { data, error: err } = await supabase.from('library_articles').select('id,title,category,pub_date,status,body')
      .eq('kind', 'current_affairs').order('pub_date', { ascending: false }).order('published_at', { ascending: false }).limit(80);
    if (err) setError('प्रकाशित लेख नहीं खुले। 0012 वाली SQL चलाई है या नहीं जाँचें।'); else { setRows(data || []); setError(''); }
  }
  useEffect(() => { load(); }, []);

  async function setCat(id, category) {
    const { error: err } = await supabase.from('library_articles').update({ category }).eq('id', id);
    if (err) setError(err.message); else setRows((r) => r.map((x) => (x.id === id ? { ...x, category } : x)));
  }
  async function toggle(row) {
    const next = row.status === 'published' ? 'draft' : 'published';
    const { error: err } = await supabase.from('library_articles').update({ status: next, published_at: next === 'published' ? new Date().toISOString() : null }).eq('id', row.id);
    if (err) setError(err.message); else load();
  }
  async function del(id) {
    if (!window.confirm('यह लेख हमेशा के लिए हटाना है?')) return;
    const { error: err } = await supabase.from('library_articles').delete().eq('id', id);
    if (err) setError(err.message); else load();
  }
  async function autoFix() {
    let n = 0;
    for (const r of rows.filter((x) => !x.category || x.category === 'अन्य')) {
      const g = inferCategory(`${r.title} ${(r.body || '').slice(0, 400)}`);
      if (g !== 'अन्य') {
        const { error: err } = await supabase.from('library_articles').update({ category: g }).eq('id', r.id);
        if (!err) n++;
      }
    }
    setMsg(`${n} लेखों की श्रेणी सुधारी गई।`);
    load();
  }

  return <div className="booking-form">
    <h3>प्रकाशित समसामयिकी लेख (पिछले 80)</h3>
    <div className="art-toolbar"><button type="button" className="booking-print" onClick={autoFix}>"अन्य" श्रेणियाँ अपने-आप सुधारें</button></div>
    {error && <div className="booking-error" role="alert">{error}</div>}
    {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
    <div className="art-admin-list">
      {rows.map((r) => <div className="art-admin-row" key={r.id} style={{ display: 'block' }}>
        <b>{r.title}</b>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', marginTop: 6 }}>
          <small>{r.pub_date} · {r.status === 'published' ? 'प्रकाशित' : 'ड्राफ्ट'}</small>
          <select value={r.category || 'अन्य'} onChange={(e) => setCat(r.id, e.target.value)}>{CATEGORIES.map((c) => <option key={c}>{c}</option>)}</select>
          <a className="booking-print" href={`#/issues/${r.id}`}>खोलें</a>
          <button type="button" className="booking-print" onClick={() => toggle(r)}>{r.status === 'published' ? 'छुपाएँ' : 'प्रकाशित करें'}</button>
          <button type="button" className="booking-print" onClick={() => del(r.id)}>हटाएँ</button>
        </div>
      </div>)}
      {!rows.length && <p>अभी कोई लेख नहीं।</p>}
    </div>
  </div>;
}
''')

patch('src/CaBulk.jsx', "import { CATEGORIES, parseBulk } from './bulkParse.js';",
      "import { CATEGORIES, parseBulk } from './bulkParse.js';\nimport CaPublished from './CaPublished.jsx';", 'import CaPublished')
patch('src/CaBulk.jsx', "{warn.length > 0 && <div className=\"booking-form\">",
      "{warn.length > 0 && <div className=\"booking-form\">", 'ZZZ-never', optional=True)  # no-op placeholder (keeps structure explicit)
patch('src/CaBulk.jsx', "body: it.content, status: 'published',",
      "body: it.meta ? `> ${it.meta}\\n\\n${it.content}` : it.content, status: 'published',", 'it.meta ?')
# show the published manager at the bottom of the page
patch('src/CaBulk.jsx', "    </>}\n  </main>;\n}", "      <CaPublished />\n    </>}\n  </main>;\n}", '<CaPublished />')

# ---------- card layout fix ----------
css = ROOT / 'src' / 'articles.css'
ct = css.read_text(encoding='utf-8')
if 'a.art-card' not in ct:
    css.write_text(ct.rstrip('\n') + r'''

/* list cards: title / excerpt stacked (ca-feed.css was turning the link into a row) */
.ca2-card a.art-card{display:grid !important;grid-template-columns:1fr;gap:8px;align-items:start;justify-content:stretch}
.ca2-card a.art-card h3{margin:0}
.ca2-card a.art-card p{margin:0;opacity:.85}
.ca2-card a.art-card .ca2-tag{justify-self:start}
''', encoding='utf-8')
    print('patched src/articles.css')

# ---------- members-only gate ----------
cfg = ROOT / 'src' / 'libraryConfig.js'
cc = cfg.read_text(encoding='utf-8')
if 'CONTENT_MEMBERS_ONLY' not in cc:
    cfg.write_text(cc.rstrip('\n') + r'''

// Testing phase: Current Affairs + Issues only for logged-in members (and admins).
// Jab sab theek chale: false karke push karo -> sabke liye public.
export const CONTENT_MEMBERS_ONLY = true;
''', encoding='utf-8')
    print('patched src/libraryConfig.js')

w('src/MemberGate.jsx', r'''
import React, { useEffect, useState } from 'react';
import { supabase } from './lib/supabase.js';
import { CONTENT_MEMBERS_ONLY } from './libraryConfig.js';
import './ca-feed.css';

function memberActive() {
  try { const m = JSON.parse(localStorage.getItem('ss-member') || 'null'); return Boolean(m && m.status === 'active'); } catch { return false; }
}

export default function MemberGate({ children }) {
  const [ok, setOk] = useState(() => !CONTENT_MEMBERS_ONLY || memberActive());
  const [checking, setChecking] = useState(!ok);

  useEffect(() => {
    if (ok) return undefined;
    let alive = true;
    (supabase ? supabase.auth.getSession() : Promise.resolve({ data: {} })).then(({ data }) => {
      if (!alive) return;
      if (data && data.session) setOk(true); // admins can always see (for testing)
      setChecking(false);
    });
    return () => { alive = false; };
  }, [ok]);

  if (ok) return children;
  if (checking) return <main className="ca2"><p className="ca2-note">जाँच हो रही है…</p></main>;
  const goLogin = () => { try { sessionStorage.setItem('ss-after-login', window.location.hash || '#/'); } catch { /* ignore */ } window.location.hash = '/login'; };
  return <main className="ca2">
    <section className="ca2-head">
      <h1>सदस्यों के लिए</h1>
      <p>समसामयिकी और मुद्दे अभी केवल लाइब्रेरी के सदस्यों के लिए खुले हैं। देखने के लिए सदस्य लॉगिन करें (मोबाइल नंबर + Registration Number)।</p>
    </section>
    <div className="ca2-list"><article className="ca2-card">
      <p><button type="button" className="ca2-tag" style={{ cursor: 'pointer', fontSize: '1rem', padding: '10px 18px' }} onClick={goLogin}>सदस्य लॉगिन करें</button></p>
      <p>सदस्य नहीं हैं? <a href="#/register">रजिस्ट्रेशन करें</a></p>
    </article></div>
  </main>;
}
''')

# ---------- rotating letters hero background ----------
w('src/HeroLetters.jsx', r'''
import { useEffect } from 'react';

const HINDI = 'अआइईउऊएऐओऔकखगघचछजझटठडढणतथदधनपफबभमयरलवशषसह';
const GLYPHS = [...HINDI, ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ', ...'abcdefghijklmnopqrstuvwxyz', ...'0123456789'];
const COLORS = ['255,92,104', '245,196,81', '255,255,255', '255,150,110'];
const HERO_SELECTORS = ['.ss-hero', '.hero', 'section[class*="hero"]', '[class*="hero"]', 'main > section'];

// Floating, slowly spinning letters (क ख ग.. A B C.. a b c.. 0 1 2..) behind the home hero section.
export default function HeroLetters() {
  useEffect(() => {
    let raf = 0; let finder = 0; let canvas = null; let hero = null; let ro = null; let io = null;
    let ctx = null; let w = 0; let h = 0; let dpr = 1; let last = 0; let visible = true; let letters = []; let font = 'sans-serif';
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const pick = (a) => a[Math.floor(Math.random() * a.length)];
    const make = (spread) => ({
      ch: pick(GLYPHS), x: Math.random() * w, y: spread ? Math.random() * h : h + 40, size: 16 + Math.random() * 34,
      vx: (Math.random() - 0.5) * 0.25, vy: -(0.12 + Math.random() * 0.4), rot: Math.random() * Math.PI * 2,
      vr: (Math.random() - 0.5) * 0.025, a: 0.10 + Math.random() * 0.2, c: pick(COLORS),
    });

    function resize() {
      if (!hero || !canvas) return;
      w = hero.clientWidth; h = hero.clientHeight; dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.round(w * dpr)); canvas.height = Math.max(1, Math.round(h * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const want = Math.max(24, Math.min(70, Math.round((w * h) / 14000)));
      while (letters.length < want) letters.push(make(true));
      letters.length = want;
      if (reduce) draw(0, true);
    }
    function draw(t, still) {
      ctx.clearRect(0, 0, w, h);
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      for (const l of letters) {
        if (!still) {
          l.x += l.vx; l.y += l.vy; l.rot += l.vr;
          if (l.y < -50) Object.assign(l, make(false), { x: Math.random() * w });
          if (l.x < -50) l.x = w + 40; else if (l.x > w + 50) l.x = -40;
        }
        ctx.save(); ctx.translate(l.x, l.y); ctx.rotate(l.rot);
        ctx.fillStyle = `rgba(${l.c},${l.a})`; ctx.font = `${l.size}px ${font}`; ctx.fillText(l.ch, 0, 0); ctx.restore();
      }
    }
    function loop(t) {
      raf = requestAnimationFrame(loop);
      if (!visible || document.hidden || t - last < 33) return; // ~30 fps, paused when off-screen
      last = t; draw(t, false);
    }
    function attach(found) {
      hero = found;
      if (getComputedStyle(hero).position === 'static') hero.style.position = 'relative';
      canvas = document.createElement('canvas');
      canvas.setAttribute('aria-hidden', 'true');
      canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:1;';
      hero.appendChild(canvas);
      ctx = canvas.getContext('2d');
      font = `${getComputedStyle(hero).fontFamily || 'sans-serif'}, "Noto Sans Devanagari", sans-serif`;
      resize();
      ro = new ResizeObserver(resize); ro.observe(hero);
      io = new IntersectionObserver((e) => { visible = e[0].isIntersecting; }, { threshold: 0.01 }); io.observe(hero);
      if (!reduce) raf = requestAnimationFrame(loop);
    }

    let tries = 0;
    finder = window.setInterval(() => {
      tries += 1;
      for (const sel of HERO_SELECTORS) {
        const el = document.querySelector(sel);
        if (el && el.clientWidth > 150 && el.clientHeight > 150) { window.clearInterval(finder); attach(el); return; }
      }
      if (tries > 30) { window.clearInterval(finder); console.warn('HeroLetters: hero section nahi mili'); }
    }, 300);

    return () => {
      window.clearInterval(finder); cancelAnimationFrame(raf);
      if (ro) ro.disconnect(); if (io) io.disconnect();
      if (canvas && canvas.parentNode) canvas.parentNode.removeChild(canvas);
    };
  }, []);
  return null;
}
''')

# ---------- wire into App / MemberLogin ----------
A = 'src/App.jsx'
patch(A, "import SiteHeader from './SiteHeader.jsx';",
      "import SiteHeader from './SiteHeader.jsx';\nimport MemberGate from './MemberGate.jsx';\nimport HeroLetters from './HeroLetters.jsx';", 'import MemberGate')
patch(A, "<CurrentAffairs onHome={home} />", "<MemberGate><CurrentAffairs onHome={home} /></MemberGate>", '<MemberGate><CurrentAffairs')
patch(A, "<Issues />", "<MemberGate><Issues /></MemberGate>", '<MemberGate><Issues')
patch(A, "<CaArticles standalone />", "<MemberGate><CaArticles standalone /></MemberGate>", '<MemberGate><CaArticles')
patch(A, '  return <><SiteHeader page="home" /><Home page="home" /></>;',
      '  return <><SiteHeader page="home" /><Home page="home" /><HeroLetters /></>;', '<HeroLetters />')

patch('src/MemberLogin.jsx', "      localStorage.setItem(KEY, JSON.stringify(m)); setMember(m);",
      "      localStorage.setItem(KEY, JSON.stringify(m)); setMember(m);\n"
      "      try { const back = sessionStorage.getItem('ss-after-login'); if (back) { sessionStorage.removeItem('ss-after-login'); window.location.hash = back.replace(/^#/, ''); } } catch { /* ignore */ }",
      'ss-after-login', optional=True)

print('\nDONE. 1) 0013 repair SQL Supabase mein run karo  2) npm run build  3) git push')
