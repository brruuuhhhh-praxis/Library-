import React, { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Star } from 'lucide-react';
import { isSupabaseConfigured, supabase } from './lib/supabase.js';
import { getMember } from './MemberLogin.jsx';
import './Booking.css';
import './member.css';

function Stars({ value, onChange }) {
  return <span className="rv-stars" role={onChange ? 'radiogroup' : 'img'} aria-label={`${value} / 5`}>
    {[1, 2, 3, 4, 5].map(n => onChange
      ? <button type="button" key={n} onClick={() => onChange(n)} aria-label={`${n} star`} aria-pressed={value === n}><Star size={26} className={n <= value ? 'on' : ''} /></button>
      : <Star key={n} size={16} className={n <= value ? 'on' : ''} />)}
  </span>;
}

export default function Reviews({ onHome }) {
  const member = getMember();
  const [list, setList] = useState([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({ display_name: member?.full_name || '', kind: 'review', rating: 5, comment: '' });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const avg = useMemo(() => list.length ? (list.reduce((s, r) => s + (r.rating || 0), 0) / list.length).toFixed(1) : null, [list]);

  useEffect(() => {
    (async () => {
      if (!isSupabaseConfigured || !supabase) { setLoading(false); return; }
      const { data } = await supabase.from('library_reviews').select('id,display_name,rating,comment,created_at').order('created_at', { ascending: false }).limit(50);
      setList(Array.isArray(data) ? data : []); setLoading(false);
    })();
  }, []);

  async function submit(e) {
    e.preventDefault(); setError(''); setMsg('');
    if (!isSupabaseConfigured || !supabase) { setError('अभी चालू नहीं है।'); return; }
    setBusy(true);
    const { error: err } = await supabase.from('library_reviews').insert({
      registration_id: member?.id || null, display_name: form.display_name.trim(), kind: form.kind,
      rating: form.kind === 'review' ? form.rating : null, comment: form.comment.trim(),
    });
    setBusy(false);
    if (err) { setError('जमा नहीं हो पाया। नाम (2+ अक्षर) और संदेश (3 से 600 अक्षर) जाँचें।'); return; }
    setForm(p => ({ ...p, comment: '' }));
    setMsg(form.kind === 'review' ? 'धन्यवाद! आपका रिव्यू एडमिन की जाँच के बाद वेबसाइट पर दिखेगा।' : 'धन्यवाद! आपका फीडबैक लाइब्रेरी तक पहुँच गया है।');
  }

  return <main className="booking-page">
    <header className="booking-topbar"><button type="button" className="booking-back" onClick={onHome}><ArrowLeft size={17} /> होमपेज</button></header>
    <section className="booking-hero"><h1>रिव्यू और फीडबैक</h1><p>{avg ? <>औसत रेटिंग <b>{avg}/5</b> · {list.length} रिव्यू</> : 'सदस्यों की राय यहाँ दिखेगी।'}</p></section>
    <form className="booking-form" onSubmit={submit}>
      <div className="booking-fields">
        <label>आपका नाम *<input value={form.display_name} onChange={e => setForm(p => ({ ...p, display_name: e.target.value }))} required minLength="2" maxLength="60" /></label>
        <label>प्रकार<select value={form.kind} onChange={e => setForm(p => ({ ...p, kind: e.target.value }))}><option value="review">रिव्यू (सबको दिखेगा)</option><option value="feedback">निजी फीडबैक / सुझाव (सिर्फ लाइब्रेरी को)</option></select></label>
        {form.kind === 'review' && <label className="booking-field-wide">रेटिंग<Stars value={form.rating} onChange={n => setForm(p => ({ ...p, rating: n }))} /></label>}
        <label className="booking-field-wide">आपका संदेश *<textarea rows="4" value={form.comment} onChange={e => setForm(p => ({ ...p, comment: e.target.value }))} required minLength="3" maxLength="600" placeholder="लाइब्रेरी का अनुभव, सुझाव या शिकायत लिखें" /></label>
      </div>
      {error && <div className="booking-error" role="alert">{error}</div>}
      {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
      <div className="booking-actions"><button className="booking-submit" type="submit" disabled={busy}>{busy ? 'भेजा जा रहा है…' : 'भेजें'}</button></div>
    </form>
    <section className="rv-list" aria-label="सदस्यों के रिव्यू">
      {loading ? <p>लोड हो रहा है…</p> : list.length === 0 ? <p>अभी कोई रिव्यू नहीं है। पहला रिव्यू आप लिखें।</p> :
        list.map(r => <article key={r.id} className="rv-item"><header><strong>{r.display_name}</strong><Stars value={r.rating || 0} /></header><p>{r.comment}</p></article>)}
    </section>
  </main>;
}
