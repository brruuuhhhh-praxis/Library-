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
