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
