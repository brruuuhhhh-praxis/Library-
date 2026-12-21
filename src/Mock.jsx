import React, { useEffect, useRef, useState } from 'react';
import { supabase } from './lib/supabase.js';
import Markdown from './Markdown.jsx';
import './mock.css';

const LET = ['A', 'B', 'C', 'D', 'E'];
function getMe() {
  try {
    const m = JSON.parse(localStorage.getItem('ss-member') || 'null');
    return m && m.status === 'active' && m.mobile && m.reg_no ? { mobile: m.mobile, reg_no: m.reg_no, name: m.full_name } : null;
  } catch { return null; }
}
const mmss = (s) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
const parseHash = () => {
  const h = window.location.hash.replace(/^#\/mock\/?/, '');
  if (h.startsWith('r/')) return { view: 'review', id: h.slice(2).split('?')[0] };
  if (/^[0-9a-f-]{36}/i.test(h)) return { view: 'run', id: h.slice(0, 36) };
  return { view: 'list' };
};

export default function Mock() {
  const [route, setRoute] = useState(parseHash());
  useEffect(() => {
    const f = () => { setRoute(parseHash()); window.scrollTo(0, 0); };
    window.addEventListener('hashchange', f);
    return () => window.removeEventListener('hashchange', f);
  }, []);
  const me = getMe();
  if (!me) {
    const go = () => { try { sessionStorage.setItem('ss-after-login', window.location.hash || '#/mock'); } catch { /* ignore */ } window.location.hash = '/login'; };
    return <main className="mk"><section className="mk-card mk-gate">
      <h1>मॉक टेस्ट और प्रैक्टिस सेट</h1>
      <p className="sub">ये सुविधा केवल लाइब्रेरी के सदस्यों के लिए है। सदस्य लॉगिन करें (मोबाइल नंबर + Registration Number)।</p>
      <button type="button" className="mk-btn" onClick={go}>सदस्य लॉगिन करें</button>
    </section></main>;
  }
  const call = (fn, args) => supabase.rpc(fn, { p_mobile: me.mobile, p_reg_no: me.reg_no, ...args });
  if (route.view === 'run') return <Run key={route.id} setId={route.id} call={call} />;
  if (route.view === 'review') return <Review key={route.id} id={route.id} call={call} />;
  return <List call={call} />;
}

function List({ call }) {
  const [sets, setSets] = useState(null);
  const [att, setAtt] = useState([]);
  const [err, setErr] = useState('');
  useEffect(() => {
    call('mock_list_sets', {}).then(({ data, error }) => { if (error) { setErr(error.message); setSets([]); } else setSets(data || []); });
    call('mock_my_attempts', {}).then(({ data }) => setAtt(data || []));
  }, []); // eslint-disable-line
  return <main className="mk">
    <h1>मॉक टेस्ट और प्रैक्टिस सेट</h1>
    <p className="sub">सेट चुनें, टेस्ट दें और अंत में हर प्रश्न की व्याख्या देखें।</p>
    {err && <div className="mk-err">{err}</div>}
    {sets === null && <p>लोड हो रहा है…</p>}
    {sets && !sets.length && !err && <div className="mk-card">अभी कोई सेट नहीं है। जल्द ही जुड़ेंगे।</div>}
    <div className="mk-grid">
      {(sets || []).map((s) => <article className="mk-card mk-set" key={s.id}>
        {s.exam && <span className="mk-pill">{s.exam}</span>}
        <h3>{s.title}</h3>
        <div className="mk-meta"><span>{s.q_count} प्रश्न</span>{s.duration_min && <span>⏱ {s.duration_min} मिनट</span>}{Number(s.negative) > 0 && <span>− {s.negative} नेगेटिव</span>}{s.subject && <span>{s.subject}</span>}</div>
        {s.my_attempts > 0 && <div className="mk-meta"><span>आपके प्रयास: {s.my_attempts}</span><span>सर्वश्रेष्ठ: {Number(s.my_best)}</span></div>}
        <a className="mk-btn" href={`#/mock/${s.id}`}>{s.my_attempts > 0 ? 'दोबारा दें' : 'शुरू करें'}</a>
      </article>)}
    </div>
    {att.length > 0 && <section className="mk-card"><h2>आपके पिछले प्रयास</h2>
      {att.slice(0, 12).map((a) => <div className="mk-row" key={a.id} style={{ justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid rgba(255,255,255,.1)' }}>
        <span><b>{a.set_title}</b><br /><small>{new Date(a.created_at).toLocaleString('hi-IN')} · {a.mode === 'practice' ? 'प्रैक्टिस' : 'टेस्ट'}</small></span>
        <span><b>{Number(a.score)}/{a.total}</b> <a className="mk-btn alt" style={{ minHeight: 36, padding: '0 12px' }} href={`#/mock/r/${a.id}`}>समाधान</a></span>
      </div>)}
    </section>}
  </main>;
}

function ReviewList({ review }) {
  const [f, setF] = useState('all');
  const list = review.filter((r) => f === 'all' || (f === 'wrong' && r.picked !== null && r.picked !== r.correct) || (f === 'skip' && r.picked === null));
  return <>
    <div className="mk-tabs">
      {[['all', 'सभी'], ['wrong', 'गलत'], ['skip', 'छूटे']].map(([k, l]) => <button key={k} className={f === k ? 'on' : ''} onClick={() => setF(k)}>{l}</button>)}
    </div>
    {list.map((r) => <article className="mk-card" key={r.id}>
      <div className="mk-qno">प्रश्न {r.position}{r.topic ? ` · ${r.topic}` : ''}</div>
      <div className="mk-q art-body"><Markdown text={r.question} /></div>
      <div className="mk-opts">
        {r.options.map((o, i) => {
          const cls = i === r.correct ? 'ok' : (i === r.picked ? 'bad' : '');
          return <div key={i} className={`mk-opt ${cls}`}><b>{LET[i]}</b><span>{o}{i === r.correct ? '  ✓ सही' : ''}{i === r.picked && i !== r.correct ? '  ✗ आपका उत्तर' : ''}</span></div>;
        })}
      </div>
      {r.picked === null && <p className="sub">आपने यह प्रश्न छोड़ा था।</p>}
      {r.explanation && <div className="mk-exp art-body"><h4>व्याख्या</h4><Markdown text={r.explanation} /></div>}
    </article>)}
    {!list.length && <p className="sub">इस श्रेणी में कोई प्रश्न नहीं है।</p>}
  </>;
}

function ResultView({ res, onBack }) {
  const acc = res.total ? Math.round((res.correct / res.total) * 100) : 0;
  return <main className="mk">
    <h1>{res.set_title}</h1>
    <section className="mk-card">
      <div className="mk-score">{Number(res.score)} <small style={{ fontSize: '1.1rem', opacity: .7 }}>/ {res.total}</small></div>
      <div className="mk-bar"><i style={{ width: `${acc}%` }} /></div>
      <div className="mk-stats">
        <div className="mk-stat"><strong style={{ color: '#3ecf8e' }}>{res.correct}</strong>सही</div>
        <div className="mk-stat"><strong style={{ color: '#ff6b6b' }}>{res.wrong}</strong>गलत</div>
        <div className="mk-stat"><strong>{res.skipped}</strong>छूटे</div>
        <div className="mk-stat"><strong>{acc}%</strong>सटीकता</div>
        {res.seconds != null && <div className="mk-stat"><strong>{mmss(res.seconds)}</strong>समय</div>}
      </div>
      {Number(res.negative) > 0 && <p className="sub">हर गलत उत्तर पर {res.negative} अंक कटे हैं।</p>}
      <div className="mk-row"><a className="mk-btn alt" href="#/mock" onClick={onBack}>सभी सेट</a></div>
    </section>
    <h2>समाधान और व्याख्या</h2>
    <ReviewList review={res.review} />
  </main>;
}

function Review({ id, call }) {
  const [res, setRes] = useState(null);
  const [err, setErr] = useState('');
  useEffect(() => { call('mock_get_attempt', { p_attempt: id }).then(({ data, error }) => (error ? setErr(error.message) : setRes(data))); }, []); // eslint-disable-line
  if (err) return <main className="mk"><div className="mk-err">{err}</div><a className="mk-btn alt" href="#/mock">वापस</a></main>;
  if (!res) return <main className="mk"><p>लोड हो रहा है…</p></main>;
  return <ResultView res={res} />;
}

function Run({ setId, call }) {
  const KEY = `ss-mock-run:${setId}`;
  const [set, setSet] = useState(null);
  const [err, setErr] = useState('');
  const [phase, setPhase] = useState('loading');
  const [mode, setMode] = useState('test');
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState({});
  const [marked, setMarked] = useState({});
  const [fb, setFb] = useState({});
  const [startedAt, setStartedAt] = useState(0);
  const [now, setNow] = useState(Date.now());
  const [result, setResult] = useState(null);
  const [pal, setPal] = useState(false);
  const busy = useRef(false);

  useEffect(() => {
    call('mock_get_set', { p_set: setId }).then(({ data, error }) => {
      if (error) { setErr(error.message); return; }
      setSet(data);
      try {
        const saved = JSON.parse(localStorage.getItem(KEY) || 'null');
        if (saved && saved.startedAt) { setMode(saved.mode); setIdx(saved.idx || 0); setAnswers(saved.answers || {}); setMarked(saved.marked || {}); setStartedAt(saved.startedAt); setPhase('run'); return; }
      } catch { /* ignore */ }
      setPhase('intro');
    });
  }, []); // eslint-disable-line

  useEffect(() => {
    if (phase !== 'run') return undefined;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [phase]);
  useEffect(() => {
    if (phase === 'run') { try { localStorage.setItem(KEY, JSON.stringify({ mode, idx, answers, marked, startedAt })); } catch { /* ignore */ } }
  }, [phase, mode, idx, answers, marked, startedAt]); // eslint-disable-line

  const qs = set ? set.questions : [];
  const durSec = set && set.duration_min ? set.duration_min * 60 : 0;
  const elapsed = startedAt ? Math.floor((now - startedAt) / 1000) : 0;
  const remaining = mode === 'test' && durSec ? Math.max(0, durSec - elapsed) : null;

  useEffect(() => { if (phase === 'run' && remaining === 0) submit(true); }, [remaining, phase]); // eslint-disable-line

  function start(m) { setMode(m); setStartedAt(Date.now()); setNow(Date.now()); setIdx(0); setAnswers({}); setMarked({}); setFb({}); setPhase('run'); }

  async function choose(q, oi) {
    if (mode === 'practice') {
      if (fb[q.id]) return;
      setAnswers((a) => ({ ...a, [q.id]: oi }));
      const { data, error } = await call('mock_check_answer', { p_question: q.id, p_option: oi });
      if (!error && data) setFb((f) => ({ ...f, [q.id]: data }));
    } else {
      setAnswers((a) => ({ ...a, [q.id]: oi }));
    }
  }
  function clearAns(q) { setAnswers((a) => { const n = { ...a }; delete n[q.id]; return n; }); }

  async function submit(auto) {
    if (busy.current) return;
    const left = qs.length - Object.keys(answers).length;
    if (!auto && !window.confirm(left > 0 ? `${left} प्रश्न छूटे हैं। फिर भी जमा करें?` : 'टेस्ट जमा करें?')) return;
    busy.current = true;
    const { data, error } = await call('mock_submit', { p_set: setId, p_answers: answers, p_seconds: elapsed, p_mode: mode });
    if (error) { setErr(error.message); busy.current = false; return; }
    try { localStorage.removeItem(KEY); } catch { /* ignore */ }
    setResult(data); setPhase('result');
  }
  function quit() { if (window.confirm('यह प्रयास छोड़ दें? प्रगति मिट जाएगी।')) { try { localStorage.removeItem(KEY); } catch { /* ignore */ } window.location.hash = '/mock'; } }

  if (err) return <main className="mk"><div className="mk-err">{err}</div><a className="mk-btn alt" href="#/mock">वापस</a></main>;
  if (phase === 'loading' || !set) return <main className="mk"><p>लोड हो रहा है…</p></main>;
  if (phase === 'result' && result) return <ResultView res={result} />;

  if (phase === 'intro') {
    return <main className="mk">
      <a href="#/mock" className="sub">← सभी सेट</a>
      <h1>{set.title}</h1>
      <section className="mk-card">
        <div className="mk-meta"><span>{qs.length} प्रश्न</span>{set.duration_min && <span>⏱ {set.duration_min} मिनट</span>}{Number(set.negative) > 0 && <span>हर गलत उत्तर पर − {set.negative}</span>}</div>
        <p>अपना तरीका चुनें:</p>
        <div className="mk-grid">
          <div className="mk-card"><h3>🎯 टेस्ट मोड</h3><p className="sub">टाइमर के साथ असली परीक्षा जैसा। नतीजा और व्याख्या अंत में।</p><button className="mk-btn" onClick={() => start('test')}>टेस्ट शुरू करें</button></div>
          <div className="mk-card"><h3>📘 प्रैक्टिस मोड</h3><p className="sub">हर प्रश्न का उत्तर देते ही सही उत्तर और व्याख्या तुरंत दिखेगी। कोई टाइमर नहीं।</p><button className="mk-btn gold" onClick={() => start('practice')}>प्रैक्टिस शुरू करें</button></div>
        </div>
      </section>
    </main>;
  }

  const q = qs[idx];
  const picked = answers[q.id];
  const f = fb[q.id];
  const low = remaining !== null && remaining <= 60;
  return <main className="mk">
    <div className="mk-top">
      <button className="mk-btn alt" style={{ minHeight: 38, padding: '0 12px' }} onClick={() => setPal(!pal)}>{pal ? 'प्रश्न' : 'सूची'} ({Object.keys(answers).length}/{qs.length})</button>
      {remaining !== null ? <span className={`mk-timer${low ? ' low' : ''}`}>{mmss(remaining)}</span> : <span className="mk-timer">{mmss(elapsed)}</span>}
      <button className="mk-btn" style={{ minHeight: 38, padding: '0 14px' }} onClick={() => submit(false)}>जमा करें</button>
    </div>

    {pal ? <section className="mk-card"><h2>प्रश्न सूची</h2>
      <div className="mk-pal">{qs.map((x, i) => <button key={x.id} className={`${answers[x.id] !== undefined ? 'ans' : ''} ${marked[x.id] ? 'mark' : ''} ${i === idx ? 'cur' : ''}`} onClick={() => { setIdx(i); setPal(false); }}>{i + 1}</button>)}</div>
      <p className="sub">पीला = उत्तर दिया · बैंगनी = रिव्यू के लिए चिह्नित</p>
    </section> : <section className="mk-card">
      <div className="mk-qno">प्रश्न {idx + 1} / {qs.length}{q.topic ? ` · ${q.topic}` : ''}</div>
      <div className="mk-q art-body"><Markdown text={q.question} /></div>
      <div className="mk-opts">
        {q.options.map((o, i) => {
          let cls = picked === i ? 'sel' : '';
          if (mode === 'practice' && f) cls = i === f.correct ? 'ok' : (picked === i ? 'bad' : '');
          return <button key={i} type="button" className={`mk-opt ${cls}`} disabled={mode === 'practice' && Boolean(f)} onClick={() => choose(q, i)}><b>{LET[i]}</b><span>{o}</span></button>;
        })}
      </div>
      {mode === 'practice' && f && <div className="mk-exp art-body"><h4>{f.is_correct ? '✓ सही उत्तर' : `✗ सही उत्तर: ${LET[f.correct]}`}</h4>{f.explanation ? <Markdown text={f.explanation} /> : null}</div>}
      <div className="mk-row" style={{ marginTop: 12 }}>
        <button className="mk-btn alt" disabled={idx === 0} onClick={() => setIdx(idx - 1)}>← पिछला</button>
        <button className="mk-btn" disabled={idx === qs.length - 1} onClick={() => setIdx(idx + 1)}>अगला →</button>
        {mode === 'test' && <>
          <button className="mk-btn alt" onClick={() => setMarked((m) => ({ ...m, [q.id]: !m[q.id] }))}>{marked[q.id] ? '★ रिव्यू हटाएँ' : '☆ रिव्यू के लिए'}</button>
          {picked !== undefined && <button className="mk-btn alt" onClick={() => clearAns(q)}>उत्तर हटाएँ</button>}
        </>}
      </div>
    </section>}
    <p style={{ textAlign: 'center' }}><button className="mk-btn alt" style={{ minHeight: 36 }} onClick={quit}>प्रयास छोड़ें</button></p>
  </main>;
}
