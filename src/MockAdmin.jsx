import React, { useEffect, useState } from 'react';
import { ArrowLeft, Copy } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import Markdown from './Markdown.jsx';
import { EXAMS, buildPrompt, parseQuestions, questionIssues } from './mockParse.js';
import './Booking.css';
import './articles.css';

export default function MockAdmin({ onHome }) {
  const [session, setSession] = useState(undefined);
  const [pp, setPp] = useState({ exam: 'UPSC', topic: '', count: 25, easy: 30, medium: 50, hard: 20 });
  const [meta, setMeta] = useState({ title: '', exam: 'UPSC', subject: '', duration: '', negative: '0.25', status: 'published' });
  const [text, setText] = useState('');
  const [qs, setQs] = useState([]);
  const [sets, setSets] = useState([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!supabase) { setSession(null); return undefined; }
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data: l } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => l.subscription.unsubscribe();
  }, []);
  useEffect(() => { if (session) loadSets(); }, [session]);

  async function loadSets() {
    const { data, error: err } = await supabase.from('mock_sets').select('id,title,exam,status,created_at,mock_questions(count)').order('created_at', { ascending: false }).limit(60);
    if (err) setError('सेट नहीं खुले। mock tests वाली SQL चलाई है और एडमिन लॉगिन है या नहीं जाँचें।'); else setSets(data || []);
  }
  const setP = (e) => setPp((p) => ({ ...p, [e.target.name]: e.target.value }));
  const setM = (e) => setMeta((p) => ({ ...p, [e.target.name]: e.target.value }));
  const upd = (i, patch) => setQs((l) => l.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  async function copyPrompt() {
    try { await navigator.clipboard.writeText(buildPrompt(pp)); setMsg('प्रॉम्प्ट कॉपी हो गया। ChatGPT में चिपकाएँ। 100 प्रश्न चाहिए तो 25-25 के चार बैच माँगें।'); setError(''); } catch { setError('कॉपी नहीं हुआ।'); }
  }
  async function paste() { try { setText(await navigator.clipboard.readText()); } catch { setError('पेस्ट की अनुमति नहीं मिली। बॉक्स को दबाकर रखें और Paste चुनें।'); } }
  function preview() {
    setError(''); setMsg('');
    const { questions } = parseQuestions(text);
    if (!questions.length) { setQs([]); setError('कोई प्रश्न नहीं मिला। "=== Q START ===" से "=== Q END ===" वाला फॉर्मेट जाँचें।'); return; }
    setQs(questions);
    if (!meta.duration) setMeta((m) => ({ ...m, duration: String(Math.max(5, Math.round(questions.length * 0.8))) }));
  }

  const live = qs.filter((q) => !q.removed);
  const good = live.filter((q) => questionIssues(q).length === 0);

  async function publish() {
    setError(''); setMsg('');
    if (meta.title.trim().length < 3) { setError('सेट का नाम लिखें।'); return; }
    if (!good.length) { setError('प्रकाशित करने लायक कोई सही प्रश्न नहीं है।'); return; }
    setBusy(true);
    const { data: s, error: e1 } = await supabase.from('mock_sets').insert({
      title: meta.title.trim(), exam: meta.exam || null, subject: meta.subject.trim() || null,
      duration_min: meta.duration ? Number(meta.duration) : null, negative: Number(meta.negative), status: meta.status,
    }).select('id').single();
    if (e1) { setBusy(false); setError(e1.message); return; }
    for (let i = 0; i < good.length; i += 40) {
      const rows = good.slice(i, i + 40).map((q, j) => ({ set_id: s.id, position: i + j + 1, question: q.question, options: q.options, correct: q.correct, explanation: q.explanation || null, topic: q.topic || null }));
      const { error: e2 } = await supabase.from('mock_questions').insert(rows);
      if (e2) { await supabase.from('mock_sets').delete().eq('id', s.id); setBusy(false); setError(`प्रश्न सेव नहीं हुए (${e2.message}). सेट रद्द कर दिया गया।`); return; }
    }
    setBusy(false);
    setMsg(`सेट बन गया: ${good.length} प्रश्न${live.length - good.length ? ` (${live.length - good.length} प्रश्न समस्या के कारण छोड़े गए)` : ''}।`);
    setQs([]); setText(''); setMeta((m) => ({ ...m, title: '', duration: '' })); loadSets();
  }
  async function toggleSet(s) {
    const { error: err } = await supabase.from('mock_sets').update({ status: s.status === 'published' ? 'draft' : 'published' }).eq('id', s.id);
    if (err) setError(err.message); else loadSets();
  }
  async function delSet(s) {
    if (!window.confirm(`"${s.title}" हमेशा के लिए हटाना है? इसके सारे प्रयास भी मिट जाएँगे।`)) return;
    const { error: err } = await supabase.from('mock_sets').delete().eq('id', s.id);
    if (err) setError(err.message); else loadSets();
  }

  return <main className="booking-page">
    <header className="booking-topbar"><button type="button" className="booking-back" onClick={onHome}><ArrowLeft size={17} /> होमपेज</button></header>
    <section className="booking-hero"><h1>मॉक टेस्ट / प्रैक्टिस सेट (एडमिन)</h1><p>प्रॉम्प्ट बनाओ, ChatGPT से प्रश्न लिखवाओ, यहाँ चिपकाओ और टेस्ट बनाओ।</p></section>
    {!isSupabaseConfigured || session === null ? <div className="booking-form"><p>पहले <a href="#/admin">एडमिन लॉगिन</a> करें, फिर यहाँ वापस आएँ।</p></div>
      : session === undefined ? <div className="booking-empty-state">जाँच हो रही है…</div> : <>
      <div className="booking-form">
        <h3>चरण 1: ChatGPT के लिए प्रॉम्प्ट</h3>
        <div className="booking-fields">
          <label>परीक्षा<select name="exam" value={pp.exam} onChange={setP}>{EXAMS.map((x) => <option key={x}>{x}</option>)}</select></label>
          <label>प्रश्न कितने (एक बार में)<input name="count" type="number" min="5" max="50" value={pp.count} onChange={setP} /></label>
          <label className="booking-field-wide">विषय / टॉपिक<input name="topic" value={pp.topic} onChange={setP} placeholder="जैसे: भारतीय संविधान - मौलिक अधिकार" /></label>
          <label>आसान %<input name="easy" type="number" value={pp.easy} onChange={setP} /></label>
          <label>मध्यम %<input name="medium" type="number" value={pp.medium} onChange={setP} /></label>
          <label>कठिन %<input name="hard" type="number" value={pp.hard} onChange={setP} /></label>
        </div>
        <div className="booking-actions"><button className="booking-submit" type="button" onClick={copyPrompt}><Copy size={15} /> प्रॉम्प्ट कॉपी करें</button></div>
        <details><summary>प्रॉम्प्ट देखें</summary><pre style={{ whiteSpace: 'pre-wrap', fontSize: 12 }}>{buildPrompt(pp)}</pre></details>
      </div>

      <div className="booking-form art-editor">
        <h3>चरण 2: ChatGPT का जवाब चिपकाएँ</h3>
        <div className="booking-fields">
          <label className="booking-field-wide">सेट का नाम *<input name="title" value={meta.title} onChange={setM} placeholder="जैसे: मौलिक अधिकार - प्रैक्टिस सेट 1" /></label>
          <label>परीक्षा<select name="exam" value={meta.exam} onChange={setM}>{EXAMS.map((x) => <option key={x}>{x}</option>)}</select></label>
          <label>विषय<input name="subject" value={meta.subject} onChange={setM} /></label>
          <label>समय (मिनट)<input name="duration" type="number" min="1" value={meta.duration} onChange={setM} placeholder="खाली = बिना टाइमर" /></label>
          <label>नेगेटिव मार्किंग<select name="negative" value={meta.negative} onChange={setM}><option value="0">कोई नहीं</option><option value="0.25">0.25</option><option value="0.33">0.33</option><option value="0.5">0.5</option></select></label>
          <label>स्थिति<select name="status" value={meta.status} onChange={setM}><option value="published">प्रकाशित (सदस्यों को दिखे)</option><option value="draft">ड्राफ्ट</option></select></label>
        </div>
        <div className="art-toolbar"><button type="button" className="booking-print" onClick={paste}>Paste</button></div>
        <textarea value={text} onChange={(e) => setText(e.target.value)} placeholder={'=== Q START ===\nQUESTION: ...\nA) ...\nB) ...\nC) ...\nD) ...\nANSWER: B\nEXPLANATION: ...\n=== Q END ==='} />
        {error && <div className="booking-error" role="alert">{error}</div>}
        {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
        <div className="booking-actions"><button className="booking-submit" type="button" onClick={preview}>प्रीव्यू करें</button></div>
      </div>

      {live.length > 0 && <div className="booking-form">
        <h3>प्रीव्यू: {live.length} प्रश्न, {good.length} सही, {live.length - good.length} में समस्या</h3>
        <div className="art-admin-list">
          {qs.map((q, i) => (q.removed ? null : <div className="art-admin-row" key={i} style={{ display: 'block' }}>
            <b>{i + 1}.</b> {questionIssues(q).length > 0 && <span style={{ color: '#b3202e' }}>⚠ {questionIssues(q).join(', ')}</span>}
            <div className="art-body"><Markdown text={q.question} /></div>
            {q.options.map((o, oi) => <label key={oi} style={{ display: 'flex', gap: 8, alignItems: 'flex-start', margin: '4px 0' }}>
              <input type="radio" name={`c${i}`} checked={q.correct === oi} onChange={() => upd(i, { correct: oi })} /><span><b>{'ABCDE'[oi]})</b> {o}</span>
            </label>)}
            <textarea value={q.explanation} onChange={(e) => upd(i, { explanation: e.target.value })} rows={3} style={{ width: '100%', fontSize: 14 }} placeholder="व्याख्या" />
            <button type="button" className="booking-print" onClick={() => upd(i, { removed: true })}>हटाएँ</button>
          </div>))}
        </div>
        <div className="booking-actions"><button className="booking-submit" type="button" disabled={busy} onClick={publish}>{busy ? 'बन रहा है…' : `सेट बनाएँ (${good.length} प्रश्न)`}</button></div>
      </div>}

      <div className="booking-form"><h3>बनाए हुए सेट</h3>
        <div className="art-admin-list">
          {sets.map((s) => <div className="art-admin-row" key={s.id}>
            <span><b>{s.title}</b><br /><small>{s.exam || ''} · {(s.mock_questions && s.mock_questions[0] && s.mock_questions[0].count) || 0} प्रश्न · {s.status === 'published' ? 'प्रकाशित' : 'ड्राफ्ट'}</small></span>
            <span><button type="button" className="booking-print" onClick={() => toggleSet(s)}>{s.status === 'published' ? 'छुपाएँ' : 'प्रकाशित करें'}</button> <button type="button" className="booking-print" onClick={() => delSet(s)}>हटाएँ</button></span>
          </div>)}
          {!sets.length && <p>अभी कोई सेट नहीं।</p>}
        </div>
      </div>
    </>}
  </main>;
}
