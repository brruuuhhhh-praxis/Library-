import React, { useEffect, useState } from 'react';
import { ArrowLeft, ClipboardPaste, Copy } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import Markdown from './Markdown.jsx';
import { CATEGORIES, parseBulk } from './bulkParse.js';
import CaPublished from './CaPublished.jsx';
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
          title: it.title.trim().slice(0, 200), summary: plain(it.content).slice(0, 180) || null, body: it.meta ? `> ${it.meta}\n\n${it.content}` : it.content, status: 'published',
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
      <CaPublished />
    </>}
  </main>;
}
