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
