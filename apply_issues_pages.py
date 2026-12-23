#!/usr/bin/env python3
"""Shree Ji Library: "मुद्दे" (Issues / Explainers) section.
- Public:  #/issues (list)  and  #/issues/<id> (article with images, WhatsApp share)
- Admin:   #/articles-admin  -> paste AI-written text (markdown from ChatGPT/Gemini works), upload photos, publish
- Images go to Supabase Storage bucket "article-images" (resized in the browser to keep them small)
Run from project root AFTER the earlier patches:  python apply_issues_pages.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/App.jsx', 'src/SiteHeader.jsx', 'src/Admin.jsx'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Project folder (~/shri-shyam-library) ke andar chalao.')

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
    bak = Path(str(p) + '.before-issues')
    if not bak.exists():
        shutil.copy(p, bak)
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

# ---------- SQL ----------
w('supabase/migrations/202612190010_articles.sql', r'''
-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
create table if not exists public.library_articles (
  id uuid primary key default gen_random_uuid(),
  title text not null check (char_length(title) between 3 and 200),
  summary text check (summary is null or char_length(summary) <= 400),
  body text not null check (char_length(body) between 10 and 60000),
  cover_url text,
  status text not null default 'draft' check (status in ('draft', 'published')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  published_at timestamptz
);
create index if not exists library_articles_pub_idx on public.library_articles (published_at desc) where status = 'published';

alter table public.library_articles enable row level security;
grant select on public.library_articles to anon, authenticated;
grant insert, update, delete on public.library_articles to authenticated;

drop policy if exists "Public reads published articles" on public.library_articles;
create policy "Public reads published articles" on public.library_articles
  for select to anon, authenticated
  using (status = 'published' or (auth.uid() is not null and public.is_library_admin()));
drop policy if exists "Admins insert articles" on public.library_articles;
create policy "Admins insert articles" on public.library_articles
  for insert to authenticated with check (public.is_library_admin());
drop policy if exists "Admins update articles" on public.library_articles;
create policy "Admins update articles" on public.library_articles
  for update to authenticated using (public.is_library_admin()) with check (public.is_library_admin());
drop policy if exists "Admins delete articles" on public.library_articles;
create policy "Admins delete articles" on public.library_articles
  for delete to authenticated using (public.is_library_admin());

-- Image storage (public read, admin-only upload/delete)
insert into storage.buckets (id, name, public) values ('article-images', 'article-images', true)
  on conflict (id) do nothing;
drop policy if exists "Public read article images" on storage.objects;
create policy "Public read article images" on storage.objects
  for select to anon, authenticated using (bucket_id = 'article-images');
drop policy if exists "Admins upload article images" on storage.objects;
create policy "Admins upload article images" on storage.objects
  for insert to authenticated with check (bucket_id = 'article-images' and public.is_library_admin());
drop policy if exists "Admins delete article images" on storage.objects;
create policy "Admins delete article images" on storage.objects
  for delete to authenticated using (bucket_id = 'article-images' and public.is_library_admin());

notify pgrst, 'reload schema';
''')

# ---------- markdown parser (pure JS, no JSX) ----------
w('src/markdownParse.js', r'''
// Small, safe markdown subset (what ChatGPT / Gemini produce): headings, bold, italic, lists, quotes, tables, links, images.
const INLINE_RE = /(!\[([^\]]*)\]\((https:\/\/[^\s)]+)\))|(\[([^\]]+)\]\((https?:\/\/[^\s)]+|mailto:[^\s)]+)\))|(\*\*([^*]+)\*\*)|(\*([^*\s][^*]*)\*)|(`([^`]+)`)/;

export function parseInline(text) {
  const out = [];
  let rest = String(text || '');
  while (rest) {
    const m = INLINE_RE.exec(rest);
    if (!m) { out.push({ t: 'text', s: rest }); break; }
    if (m.index > 0) out.push({ t: 'text', s: rest.slice(0, m.index) });
    if (m[1]) out.push({ t: 'img', alt: m[2], src: m[3] });
    else if (m[4]) out.push({ t: 'link', s: m[5], href: m[6] });
    else if (m[7]) out.push({ t: 'b', s: m[8] });
    else if (m[9]) out.push({ t: 'i', s: m[10] });
    else if (m[11]) out.push({ t: 'code', s: m[12] });
    rest = rest.slice(m.index + m[0].length);
  }
  return out;
}

const UL = /^\s*[-*•]\s+/;
const OL = /^\s*\d+[.)]\s+/;
const QUOTE = /^\s*>\s?/;
const TABLE = /^\s*\|.*\|\s*$/;
const HEAD = /^(#{1,4})\s+(.*)$/;
const HR = /^(-{3,}|\*{3,})\s*$/;
const isBlockStart = (l) => HEAD.test(l) || HR.test(l) || QUOTE.test(l) || UL.test(l) || OL.test(l) || TABLE.test(l);

export function parseBlocks(text) {
  const lines = String(text || '').replace(/\r\n?/g, '\n').split('\n');
  const blocks = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    let m;
    if ((m = HEAD.exec(line))) { blocks.push({ t: 'h', n: m[1].length, s: m[2].trim() }); i++; continue; }
    if (HR.test(line)) { blocks.push({ t: 'hr' }); i++; continue; }
    if (QUOTE.test(line)) {
      const buf = [];
      while (i < lines.length && QUOTE.test(lines[i])) { buf.push(lines[i].replace(QUOTE, '')); i++; }
      blocks.push({ t: 'quote', s: buf.join(' ') }); continue;
    }
    if (UL.test(line)) {
      const items = [];
      while (i < lines.length && UL.test(lines[i])) { items.push(lines[i].replace(UL, '')); i++; }
      blocks.push({ t: 'ul', items }); continue;
    }
    if (OL.test(line)) {
      const items = [];
      while (i < lines.length && OL.test(lines[i])) { items.push(lines[i].replace(OL, '')); i++; }
      blocks.push({ t: 'ol', items }); continue;
    }
    if (TABLE.test(line)) {
      const rows = [];
      while (i < lines.length && TABLE.test(lines[i])) {
        const cells = lines[i].trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
        if (!cells.every((c) => /^:?-{2,}:?$/.test(c))) rows.push(cells);
        i++;
      }
      if (rows.length) blocks.push({ t: 'table', head: rows[0], rows: rows.slice(1) });
      continue;
    }
    const buf = [line];
    i++;
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i])) { buf.push(lines[i]); i++; }
    blocks.push({ t: 'p', s: buf.join(' ') });
  }
  return blocks;
}
''')

w('src/Markdown.jsx', r'''
import React from 'react';
import { parseBlocks, parseInline } from './markdownParse.js';

function Inline({ text }) {
  return parseInline(text).map((n, i) => {
    if (n.t === 'img') return <img key={i} src={n.src} alt={n.alt} loading="lazy" className="art-img" />;
    if (n.t === 'link') return <a key={i} href={n.href} target="_blank" rel="noopener noreferrer">{n.s}</a>;
    if (n.t === 'b') return <strong key={i}>{n.s}</strong>;
    if (n.t === 'i') return <em key={i}>{n.s}</em>;
    if (n.t === 'code') return <code key={i}>{n.s}</code>;
    return <React.Fragment key={i}>{n.s}</React.Fragment>;
  });
}

export default function Markdown({ text }) {
  return <>{parseBlocks(text).map((b, i) => {
    if (b.t === 'h') { const Tag = `h${Math.min(b.n + 1, 5)}`; return <Tag key={i}><Inline text={b.s} /></Tag>; }
    if (b.t === 'hr') return <hr key={i} />;
    if (b.t === 'quote') return <blockquote key={i}><Inline text={b.s} /></blockquote>;
    if (b.t === 'ul') return <ul key={i}>{b.items.map((s, j) => <li key={j}><Inline text={s} /></li>)}</ul>;
    if (b.t === 'ol') return <ol key={i}>{b.items.map((s, j) => <li key={j}><Inline text={s} /></li>)}</ol>;
    if (b.t === 'table') return <div className="art-table" key={i}><table><thead><tr>{b.head.map((c, j) => <th key={j}><Inline text={c} /></th>)}</tr></thead><tbody>{b.rows.map((r, j) => <tr key={j}>{r.map((c, k) => <td key={k}><Inline text={c} /></td>)}</tr>)}</tbody></table></div>;
    return <p key={i}><Inline text={b.s} /></p>;
  })}</>;
}
''')

w('src/articles.css', r'''
.art-body{line-height:1.8;font-size:1.02rem;overflow-wrap:anywhere}
.art-body h2,.art-body h3,.art-body h4,.art-body h5{margin:1.4em 0 .5em;line-height:1.35}
.art-body p{margin:.7em 0}
.art-body ul,.art-body ol{padding-left:1.3em;margin:.7em 0}
.art-body li{margin:.3em 0}
.art-body blockquote{margin:1em 0;padding:.4em 1em;border-left:4px solid #b3202e;background:rgba(128,128,128,.12);border-radius:0 8px 8px 0}
.art-body hr{border:0;border-top:1px solid rgba(128,128,128,.4);margin:1.4em 0}
.art-body code{background:rgba(128,128,128,.2);padding:1px 5px;border-radius:5px}
.art-body a{color:#ff7a85;text-decoration:underline}
.art-img{display:block;max-width:100%;height:auto;margin:12px auto;border-radius:12px}
.art-table{overflow-x:auto;margin:1em 0}
.art-table table{border-collapse:collapse;min-width:100%}
.art-table th,.art-table td{border:1px solid rgba(128,128,128,.5);padding:6px 10px;text-align:left;vertical-align:top}
.art-table th{background:rgba(128,128,128,.18)}
.art-cover{width:100%;max-height:320px;object-fit:cover;border-radius:14px;margin:8px 0 14px}
.art-meta{opacity:.7;font-size:.9rem;margin:4px 0 10px}
.art-actions{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0}
.art-actions a{display:inline-flex;align-items:center;gap:6px;padding:9px 14px;border-radius:999px;border:1px solid rgba(255,255,255,.3);text-decoration:none;color:inherit}
.art-card{display:grid;gap:8px;text-decoration:none;color:inherit}
.art-card img{width:100%;max-height:200px;object-fit:cover;border-radius:12px}
.art-admin-list{display:grid;gap:10px;margin:12px 0}
.art-admin-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;padding:10px 12px;border:1px solid rgba(128,128,128,.4);border-radius:12px}
.art-toolbar{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.art-editor textarea{width:100%;min-height:340px;font-size:16px;line-height:1.6}
.art-preview{padding:12px;border:1px dashed rgba(128,128,128,.6);border-radius:12px;min-height:200px}
''')

w('src/Issues.jsx', r'''
import React, { useEffect, useState } from 'react';
import { ArrowLeft, Share2 } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import Markdown from './Markdown.jsx';
import './ca-feed.css';
import './articles.css';

const fmt = (iso) => (iso ? new Date(iso).toLocaleDateString('hi-IN', { day: 'numeric', month: 'long', year: 'numeric' }) : '');
const idFromHash = () => { const m = /^#\/issues\/([0-9a-f-]{36})/i.exec(window.location.hash); return m ? m[1] : ''; };

export default function Issues() {
  const [id, setId] = useState(idFromHash());
  useEffect(() => {
    const f = () => setId(idFromHash());
    window.addEventListener('hashchange', f);
    return () => window.removeEventListener('hashchange', f);
  }, []);
  return id ? <Article id={id} /> : <List />;
}

function List() {
  const [rows, setRows] = useState(null);
  useEffect(() => {
    window.scrollTo(0, 0);
    if (!isSupabaseConfigured) { setRows([]); return; }
    supabase.from('library_articles').select('id,title,summary,cover_url,published_at')
      .eq('status', 'published').order('published_at', { ascending: false }).limit(100)
      .then(({ data }) => setRows(data || []));
  }, []);
  return <main className="ca2">
    <section className="ca2-head"><h1>मुद्दे और विश्लेषण</h1><p>परीक्षा के लिए ज़रूरी बड़े मुद्दों की आसान भाषा में समझ: पृष्ठभूमि, मुख्य बिंदु और संभावित प्रश्न।</p></section>
    {rows === null && <p className="ca2-note">लोड हो रहा है…</p>}
    {rows && !rows.length && <p className="ca2-note">अभी कोई लेख नहीं है। जल्द ही जुड़ेंगे।</p>}
    <div className="ca2-list">
      {(rows || []).map((r) => <article className="ca2-card" key={r.id}>
        <a className="art-card" href={`#/issues/${r.id}`}>
          {r.cover_url && <img src={r.cover_url} alt="" loading="lazy" />}
          <h3>{r.title}</h3>
          {r.summary && <p>{r.summary}</p>}
          <span className="art-meta">{fmt(r.published_at)}</span>
        </a>
      </article>)}
    </div>
  </main>;
}

function Article({ id }) {
  const [a, setA] = useState(undefined);
  useEffect(() => {
    window.scrollTo(0, 0);
    if (!isSupabaseConfigured) { setA(null); return; }
    supabase.from('library_articles').select('*').eq('id', id).maybeSingle().then(({ data }) => setA(data || null));
  }, [id]);
  const share = a ? `https://wa.me/?text=${encodeURIComponent(`${a.title}\n${window.location.href}`)}` : '#';
  return <main className="ca2">
    <p><a href="#/issues" style={{ display: 'inline-flex', gap: 6, alignItems: 'center', color: 'inherit' }}><ArrowLeft size={16} /> सभी मुद्दे</a></p>
    {a === undefined && <p className="ca2-note">लोड हो रहा है…</p>}
    {a === null && <p className="ca2-note">यह लेख नहीं मिला।</p>}
    {a && <>
      <h1>{a.title}</h1>
      <p className="art-meta">{a.status === 'draft' ? 'ड्राफ्ट (केवल एडमिन को दिख रहा है)' : fmt(a.published_at)}</p>
      {a.cover_url && <img className="art-cover" src={a.cover_url} alt="" />}
      <div className="art-body"><Markdown text={a.body} /></div>
      <div className="art-actions"><a href={share} target="_blank" rel="noopener noreferrer"><Share2 size={16} /> WhatsApp पर शेयर करें</a></div>
    </>}
  </main>;
}
''')

w('src/ArticlesAdmin.jsx', r'''
import React, { useEffect, useRef, useState } from 'react';
import { ArrowLeft, Copy, Image as ImageIcon } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import Markdown from './Markdown.jsx';
import './Booking.css';
import './articles.css';

const BUCKET = 'article-images';
const blank = { id: null, title: '', summary: '', body: '', cover_url: '', status: 'draft', published_at: null };

const promptFor = (topic) => `आप UPSC, RPSC, RSSB, SSC और RRB के विद्यार्थियों के लिए करंट अफेयर्स विशेषज्ञ हैं।
विषय: ${topic || '[यहाँ मुद्दा लिखें]'}

इस विषय पर सरल हिंदी में Markdown प्रारूप में लेख लिखें:
# शीर्षक
## पृष्ठभूमि (मुद्दा कैसे शुरू हुआ)
## क्या है / मुख्य बिंदु (bullet में, संख्या/तारीख/अनुच्छेद सहित)
## पक्ष और विपक्ष (दोनों तरफ के तर्क, तटस्थ)
## परीक्षा में कोण (Prelims और Mains के लिए)
## याद रखने वाले वन-लाइनर (5)
## संभावित प्रश्न (5 MCQ, उत्तर सहित)

नियम: केवल प्रमाणित तथ्य लिखें, राजनीतिक झुकाव न रखें। ताज़ा तथ्यों के साथ तारीख और स्रोत का नाम लिखें। जिस बात की पुष्टि न हो उसे "[अपुष्ट]" लिखें। महत्वपूर्ण शब्दों के साथ कोष्ठक में अंग्रेज़ी शब्द दें।`;

async function shrink(file) {
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, 1400 / bmp.width);
    const c = document.createElement('canvas');
    c.width = Math.round(bmp.width * scale); c.height = Math.round(bmp.height * scale);
    c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
    return await new Promise((res) => c.toBlob((b) => res(b), 'image/jpeg', 0.82));
  } catch { return file.size < 4_000_000 ? file : null; }
}

export default function ArticlesAdmin({ onHome }) {
  const [session, setSession] = useState(undefined);
  const [list, setList] = useState([]);
  const [f, setF] = useState(blank);
  const [preview, setPreview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const taRef = useRef(null);

  useEffect(() => {
    if (!supabase) { setSession(null); return undefined; }
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data: l } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => l.subscription.unsubscribe();
  }, []);
  useEffect(() => { if (session) load(); }, [session]);

  async function load() {
    const { data, error: err } = await supabase.from('library_articles').select('id,title,status,published_at,created_at').order('created_at', { ascending: false });
    if (err) setError('लेख नहीं खुले। articles वाली SQL चलाई है और एडमिन लॉगिन है या नहीं जाँचें।'); else setList(data || []);
  }
  async function open(id) {
    setError(''); setMsg('');
    const { data } = await supabase.from('library_articles').select('*').eq('id', id).maybeSingle();
    if (data) { setF({ ...blank, ...data, summary: data.summary || '', cover_url: data.cover_url || '' }); setPreview(false); window.scrollTo(0, 0); }
  }
  const set = (e) => setF((p) => ({ ...p, [e.target.name]: e.target.value }));

  async function upload(file) {
    const blob = await shrink(file);
    if (!blob) throw new Error('फोटो छोटी करके फिर चुनें (4 MB से कम)।');
    const path = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}.jpg`;
    const { error: err } = await supabase.storage.from(BUCKET).upload(path, blob, { contentType: 'image/jpeg', cacheControl: '31536000' });
    if (err) throw new Error('फोटो अपलोड नहीं हुई। articles वाली SQL (storage) चलाई है या नहीं जाँचें।');
    return supabase.storage.from(BUCKET).getPublicUrl(path).data.publicUrl;
  }
  async function addBodyImage(e) {
    const file = e.target.files?.[0]; e.target.value = '';
    if (!file) return;
    setBusy(true); setError('');
    try {
      const url = await upload(file);
      const alt = window.prompt('फोटो का छोटा विवरण (वैकल्पिक)') || '';
      const ta = taRef.current; const pos = ta ? ta.selectionStart : f.body.length;
      const ins = `\n\n![${alt.replace(/[\[\]]/g, '')}](${url})\n\n`;
      setF((p) => ({ ...p, body: p.body.slice(0, pos) + ins + p.body.slice(pos) }));
    } catch (er) { setError(er.message); } finally { setBusy(false); }
  }
  async function setCover(e) {
    const file = e.target.files?.[0]; e.target.value = '';
    if (!file) return;
    setBusy(true); setError('');
    try { const url = await upload(file); setF((p) => ({ ...p, cover_url: url })); } catch (er) { setError(er.message); } finally { setBusy(false); }
  }
  async function copyPrompt() {
    const text = promptFor(f.title);
    try { await navigator.clipboard.writeText(text); setMsg('प्रॉम्प्ट कॉपी हो गया। इसे ChatGPT / Gemini में चिपकाएँ, फिर उसका जवाब नीचे लेख में चिपकाएँ।'); } catch { setError('कॉपी नहीं हुआ।'); }
  }

  async function save(status) {
    setError(''); setMsg('');
    if (f.title.trim().length < 3 || f.body.trim().length < 10) { setError('शीर्षक और लेख लिखें।'); return; }
    setBusy(true);
    const row = {
      title: f.title.trim(), summary: f.summary.trim() || null, body: f.body, cover_url: f.cover_url || null, status,
      updated_at: new Date().toISOString(),
      published_at: status === 'published' ? (f.published_at || new Date().toISOString()) : null,
    };
    const res = f.id ? await supabase.from('library_articles').update(row).eq('id', f.id).select('id').maybeSingle()
                     : await supabase.from('library_articles').insert(row).select('id').maybeSingle();
    setBusy(false);
    if (res.error) { setError(res.error.message || 'सेव नहीं हुआ।'); return; }
    setMsg(status === 'published' ? 'प्रकाशित हो गया।' : 'ड्राफ्ट सेव हो गया।');
    if (res.data?.id) setF((p) => ({ ...p, id: res.data.id, status, published_at: row.published_at }));
    load();
  }
  async function remove(id) {
    if (!window.confirm('यह लेख हमेशा के लिए हटाना है?')) return;
    const { error: err } = await supabase.from('library_articles').delete().eq('id', id);
    if (err) { setError(err.message); return; }
    if (f.id === id) setF(blank);
    load();
  }

  return <main className="booking-page">
    <header className="booking-topbar"><button type="button" className="booking-back" onClick={onHome}><ArrowLeft size={17} /> होमपेज</button></header>
    <section className="booking-hero"><h1>मुद्दे / लेख (एडमिन)</h1><p>किसी भी मुद्दे पर AI से लिखवाकर यहाँ चिपकाएँ, फोटो जोड़ें और प्रकाशित करें।</p></section>
    {!isSupabaseConfigured || session === null ? <div className="booking-form"><p>पहले <a href="#/admin">एडमिन लॉगिन</a> करें, फिर यहाँ वापस आएँ।</p></div>
      : session === undefined ? <div className="booking-empty-state">जाँच हो रही है…</div> : <>
      <div className="booking-form art-editor">
        <div className="booking-fields">
          <label className="booking-field-wide">शीर्षक *<input name="title" value={f.title} onChange={set} maxLength="200" placeholder="जैसे: परिसीमन विधेयक: क्या है और क्यों विवाद" /></label>
          <label className="booking-field-wide">छोटा सारांश (सूची में दिखेगा)<input name="summary" value={f.summary} onChange={set} maxLength="400" /></label>
        </div>
        <div className="art-toolbar">
          <button type="button" className="booking-print" onClick={copyPrompt}><Copy size={15} /> AI के लिए प्रॉम्प्ट कॉपी करें</button>
          <label className="booking-print" style={{ cursor: 'pointer' }}><ImageIcon size={15} /> कवर फोटो<input type="file" accept="image/*" hidden onChange={setCover} /></label>
          <label className="booking-print" style={{ cursor: 'pointer' }}><ImageIcon size={15} /> लेख में फोटो जोड़ें<input type="file" accept="image/*" hidden onChange={addBodyImage} /></label>
          <button type="button" className="booking-print" onClick={() => setPreview((p) => !p)}>{preview ? 'संपादन' : 'प्रीव्यू'}</button>
        </div>
        {f.cover_url && <p>कवर: <img src={f.cover_url} alt="" style={{ maxWidth: 160, borderRadius: 8, verticalAlign: 'middle' }} /> <button type="button" className="booking-print" onClick={() => setF((p) => ({ ...p, cover_url: '' }))}>हटाएँ</button></p>}
        {preview ? <div className="art-preview art-body"><Markdown text={f.body} /></div>
          : <textarea ref={taRef} name="body" value={f.body} onChange={set} placeholder="AI का लिखा लेख यहाँ चिपकाएँ (Markdown चलेगा: #, ##, -, **bold**, तालिका)। फोटो जोड़ने के लिए कर्सर रखकर ऊपर बटन दबाएँ।" />}
        {error && <div className="booking-error" role="alert">{error}</div>}
        {msg && <div className="booking-success" role="status"><span>{msg}{f.id && <> <a href={`#/issues/${f.id}`}>लेख देखें</a></>}</span></div>}
        <div className="booking-actions">
          <button className="booking-submit" type="button" disabled={busy} onClick={() => save('published')}>{busy ? 'रुकिए…' : 'प्रकाशित करें'}</button>
          <button className="booking-print" type="button" disabled={busy} onClick={() => save('draft')}>ड्राफ्ट सेव करें</button>
          <button className="booking-print" type="button" onClick={() => { setF(blank); setMsg(''); setError(''); }}>नया लेख</button>
        </div>
        <p className="booking-privacy">AI कभी-कभी गलत तथ्य लिख देता है। प्रकाशित करने से पहले तारीख, संख्या और नाम खुद जाँच लें।</p>
      </div>
      <div className="booking-form">
        <h3>सभी लेख</h3>
        <div className="art-admin-list">
          {list.map((a) => <div className="art-admin-row" key={a.id}>
            <span><b>{a.title}</b> · {a.status === 'published' ? 'प्रकाशित' : 'ड्राफ्ट'}</span>
            <span><button type="button" className="booking-print" onClick={() => open(a.id)}>खोलें</button> <button type="button" className="booking-print" onClick={() => remove(a.id)}>हटाएँ</button></span>
          </div>)}
          {!list.length && <p>अभी कोई लेख नहीं।</p>}
        </div>
      </div>
    </>}
  </main>;
}
''')

# ---------- wire into App / header / admin ----------
A = 'src/App.jsx'
patch(A, "const Reviews = lazy(() => import('./Reviews.jsx'));",
      "const Reviews = lazy(() => import('./Reviews.jsx'));\nconst Issues = lazy(() => import('./Issues.jsx'));\nconst ArticlesAdmin = lazy(() => import('./ArticlesAdmin.jsx'));", 'ArticlesAdmin = lazy')
patch(A, "  if (route.startsWith('/reviews')) return '/reviews';",
      "  if (route.startsWith('/reviews')) return '/reviews';\n  if (route.startsWith('/articles-admin')) return '/articles-admin';\n  if (route.startsWith('/issues')) return '/issues';", "startsWith('/issues')) return '/issues'")
patch(A, "  if (route === '/about') return",
      "  if (route === '/issues') return <><SiteHeader page=\"issues\" /><Suspense fallback={<RouteLoading />}><Issues /></Suspense></>;\n"
      "  if (route === '/articles-admin') return <><SiteHeader page=\"admin\" /><Suspense fallback={<RouteLoading />}><ArticlesAdmin onHome={home} /></Suspense></>;\n"
      "  if (route === '/about') return", "route === '/issues'")
# shared article links must open directly (not be reset to Home on first visit)
patch(A, "!first.startsWith('/ca-admin')",
      "!first.startsWith('/ca-admin') && !first.startsWith('/issues') && !first.startsWith('/articles-admin')", "first.startsWith('/issues')")

patch('src/SiteHeader.jsx',
      "<a className={page === 'contact' ? 'active' : ''} href=\"#/contact\" onClick={closeMenu}>Contact Us</a>",
      "<a className={page === 'issues' ? 'active' : ''} href=\"#/issues\" onClick={closeMenu}>मुद्दे</a>\n          <a className={page === 'contact' ? 'active' : ''} href=\"#/contact\" onClick={closeMenu}>Contact Us</a>", 'href="#/issues"')

patch('src/Admin.jsx', '<div className="admin-toolbar-actions">',
      '<div className="admin-toolbar-actions"><a className="booking-print" href="#/articles-admin">मुद्दे / लेख</a>', 'href="#/articles-admin"', optional=True)

print('\nDONE. 1) 0010 SQL Supabase SQL Editor mein run karo  2) npm run build  3) git push')
print('Admin: pehle #/admin par login, phir admin panel ke "मुद्दे / लेख" button se ya #/articles-admin kholo.')
