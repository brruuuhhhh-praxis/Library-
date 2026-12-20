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
      .eq('status', 'published').eq('kind', 'issue').order('published_at', { ascending: false }).limit(100)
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
    <p><a href={a && a.kind === 'current_affairs' ? '#/current-affairs' : '#/issues'} style={{ display: 'inline-flex', gap: 6, alignItems: 'center', color: 'inherit' }}><ArrowLeft size={16} /> {a && a.kind === 'current_affairs' ? 'समसामयिकी' : 'सभी मुद्दे'}</a></p>
    {a === undefined && <p className="ca2-note">लोड हो रहा है…</p>}
    {a === null && <p className="ca2-note">यह लेख नहीं मिला।</p>}
    {a && <>
      <h1>{a.title}</h1>
      <p className="art-meta">{a.category && <b>{a.category} · </b>}{a.status === 'draft' ? 'ड्राफ्ट (केवल एडमिन को दिख रहा है)' : fmt(a.pub_date ? `${a.pub_date}T00:00:00` : a.published_at)}</p>
      {a.cover_url && <img className="art-cover" src={a.cover_url} alt="" />}
      <div className="art-body"><Markdown text={a.body} /></div>
      <div className="art-actions"><a href={share} target="_blank" rel="noopener noreferrer"><Share2 size={16} /> WhatsApp पर शेयर करें</a></div>
    </>}
  </main>;
}
