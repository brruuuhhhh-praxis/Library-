import React, { useCallback, useEffect, useRef, useState } from 'react';
import { supabase } from './lib/supabase.js';
import { computePhase, hm, mmss } from './studyTimer.js';
import { beep, startNoise } from './studySound.js';
import './study.css';

const PRESETS = [[25, 5, 'पोमोडोरो 25 / 5'], [50, 10, 'डीप वर्क 50 / 10'], [90, 15, 'मैराथन 90 / 15']];
const EMOJIS = ['🔥', '👏', '💪', '⭐', '☕'];
const QUOTES = [
  'आज की मेहनत ही कल का हस्ताक्षर है।',
  'एक-एक पन्ना, एक-एक दिन, एक दिन मंज़िल।',
  'फोन दूर, लक्ष्य पास।',
  'अनुशासन वही करता है जो मन कल पर टालता है।',
  'अभी थकान है, कल गर्व होगा।',
  'सब साथ पढ़ रहे हैं, आप भी डटे रहिए।',
  'छोटी जीत रोज़: एक और राउंड पूरा।',
  'सफलता रोज़ के 1% सुधार का नाम है।',
];
const DAILY_GOAL_SEC = 2 * 3600;

function getMe() {
  try {
    const m = JSON.parse(localStorage.getItem('ss-member') || 'null');
    return m && m.status === 'active' && m.mobile && m.reg_no ? { mobile: m.mobile, reg_no: m.reg_no } : null;
  } catch { return null; }
}
const codeFromHash = () => { const m = /^#\/study\/([A-Za-z0-9]{4,8})/.exec(window.location.hash); return m ? m[1].toUpperCase() : ''; };
const readJson = (k, d) => { try { return JSON.parse(localStorage.getItem(k) || '') || d; } catch { return d; } };
const remember = (code, name) => {
  const list = readJson('ss-study-rooms', []).filter((r) => r.code !== code);
  list.unshift({ code, name });
  try { localStorage.setItem('ss-study-rooms', JSON.stringify(list.slice(0, 6))); } catch { /* ignore */ }
};

export default function GroupStudy() {
  const [code, setCode] = useState(codeFromHash());
  useEffect(() => {
    const f = () => setCode(codeFromHash());
    window.addEventListener('hashchange', f);
    document.body.classList.add('gs-immersive');
    return () => { window.removeEventListener('hashchange', f); document.body.classList.remove('gs-immersive'); };
  }, []);
  const me = getMe();
  if (!me) {
    const go = () => { try { sessionStorage.setItem('ss-after-login', window.location.hash || '#/study'); } catch { /* ignore */ } window.location.hash = '/login'; };
    return <div className="gs-lobby"><div className="gs-stars" aria-hidden="true" />
      <h1>ग्रुप <em>स्टडी</em></h1>
      <p className="gs-sub">ये सुविधा केवल लाइब्रेरी के सदस्यों के लिए है। सदस्य लॉगिन करें (मोबाइल नंबर + Registration Number)।</p>
      <button type="button" className="gs-btn" onClick={go}>सदस्य लॉगिन करें</button>
    </div>;
  }
  const call = (fn, args) => supabase.rpc(fn, { p_mobile: me.mobile, p_reg_no: me.reg_no, ...args });
  return code ? <Room key={code} code={code} call={call} /> : <Lobby call={call} />;
}

function Lobby({ call }) {
  const [name, setName] = useState('');
  const [preset, setPreset] = useState(0);
  const [join, setJoin] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const recent = readJson('ss-study-rooms', []);

  async function create(e) {
    e.preventDefault(); setErr(''); setBusy(true);
    const [f, b] = PRESETS[preset];
    const { data, error } = await call('gs_create_room', { p_name: name, p_focus: f, p_break: b });
    setBusy(false);
    if (error) { setErr(error.message); return; }
    remember(data, name.trim());
    window.location.hash = `/study/${data}`;
  }
  async function joinCode(e) {
    e.preventDefault(); setErr(''); setBusy(true);
    const { data, error } = await call('gs_join', { p_code: join });
    setBusy(false);
    if (error) { setErr(error.message); return; }
    remember(data.code, data.name);
    window.location.hash = `/study/${data.code}`;
  }
  return <div className="gs-lobby">
    <div className="gs-stars" aria-hidden="true" />
    <a className="gs-chip" href="#/login">← वापस</a>
    <h1>ग्रुप <em>स्टडी</em></h1>
    <p className="gs-sub">सब एक ही टाइमर पर, एक साथ पढ़ें। साथियों को देखें, हौसला बढ़ाएँ, आज का टॉप-10 और अपनी स्ट्रीक देखें। केवल लाइब्रेरी के सदस्यों के लिए।</p>
    {err && <div className="gs-err">{err}</div>}
    <div className="gs-cards">
      <section className="gs-card gs-hall">
        <h2>🏛 ओपन स्टडी हॉल</h2>
        <p>हमेशा चालू: 50 मिनट फोकस, 10 मिनट ब्रेक का लगातार चक्र। जब चाहें जुड़ें, किसी होस्ट की ज़रूरत नहीं।</p>
        <a className="gs-btn gold" href="#/study/HALL">अभी जुड़ें</a>
      </section>
      <form className="gs-card" onSubmit={create}>
        <h2>➕ अपना रूम बनाएँ</h2>
        <p>दोस्तों के साथ प्राइवेट रूम। टाइमर आप चलाएँगे।</p>
        <input className="gs-in" value={name} onChange={(e) => setName(e.target.value)} maxLength="60" placeholder="रूम का नाम (जैसे: RAS मंडली)" required />
        <div className="gs-chips" style={{ marginBottom: 12 }}>{PRESETS.map((p, i) => <button type="button" key={p[2]} className={`gs-chip${preset === i ? ' on' : ''}`} onClick={() => setPreset(i)}>{p[2]}</button>)}</div>
        <button className="gs-btn" type="submit" disabled={busy}>रूम बनाएँ</button>
      </form>
      <form className="gs-card" onSubmit={joinCode}>
        <h2>🔑 कोड से जुड़ें</h2>
        <p>दोस्त ने जो 6 अक्षर का कोड भेजा है, वो डालें।</p>
        <input className="gs-in" value={join} onChange={(e) => setJoin(e.target.value.toUpperCase())} maxLength="8" placeholder="जैसे: K7M2QX" required />
        <button className="gs-btn" type="submit" disabled={busy}>जुड़ें</button>
        {recent.length > 0 && <><p style={{ margin: '14px 0 6px' }}>हाल के रूम:</p><div className="gs-chips">{recent.map((r) => <a key={r.code} className="gs-chip" href={`#/study/${r.code}`}>{r.name} · {r.code}</a>)}</div></>}
      </form>
    </div>
  </div>;
}

function Room({ code, call }) {
  const [st, setSt] = useState(null);
  const [now, setNow] = useState(Date.now());
  const [away, setAway] = useState(false);
  const [goal, setGoal] = useState('');
  const [err, setErr] = useState('');
  const [needJoin, setNeedJoin] = useState(false);
  const [zen, setZen] = useState(false);
  const [fs, setFs] = useState(false);
  const [wake, setWake] = useState(false);
  const [sound, setSound] = useState('off');
  const [vol, setVol] = useState(0.35);
  const [beepOn, setBeepOn] = useState(true);
  const [floats, setFloats] = useState([]);
  const [todos, setTodos] = useState(() => readJson('ss-study-todo', []));
  const [todoText, setTodoText] = useState('');
  const offsetRef = useRef(0);
  const awayRef = useRef(false);
  const phaseRef = useRef('idle');
  const lastPhase = useRef('idle');
  const seen = useRef(null);
  const goalLoaded = useRef(false);
  const soundRef = useRef(null);
  const wakeRef = useRef(null);

  const addFloats = (list) => {
    setFloats((f) => [...f, ...list.map((c) => ({ key: String(c.id), emoji: c.emoji, from: c.from, left: 8 + Math.random() * 78 }))]);
    setTimeout(() => setFloats((f) => f.filter((x) => !list.some((c) => String(c.id) === x.key))), 4200);
  };

  const poll = useCallback(async (goalArg) => {
    const status = awayRef.current ? 'away' : (phaseRef.current === 'break' ? 'break' : 'studying');
    const { data, error } = await call('gs_state', { p_code: code, p_status: status, p_goal: goalArg === undefined ? null : goalArg });
    if (error) { if (/जुड़ें/.test(error.message)) setNeedJoin(true); else setErr(error.message); return; }
    setErr(''); setNeedJoin(false); setSt(data);
    offsetRef.current = data.server_now_ms - Date.now();
    if (!goalLoaded.current) { goalLoaded.current = true; setGoal(data.me.goal || ''); }
    const ids = (data.cheers || []).map((c) => c.id);
    if (seen.current === null) seen.current = ids.length ? Math.max(...ids) : 0;
    else {
      const fresh = (data.cheers || []).filter((c) => c.id > seen.current);
      if (fresh.length) { seen.current = Math.max(...fresh.map((c) => c.id)); addFloats(fresh); }
    }
  }, [code]); // eslint-disable-line

  useEffect(() => {
    poll();
    const a = setInterval(() => poll(), 8000);
    const b = setInterval(() => setNow(Date.now() + offsetRef.current), 250);
    return () => { clearInterval(a); clearInterval(b); };
  }, [poll]);

  const room = st ? st.room : null;
  const ph = room ? computePhase(room, now) : { phase: 'idle', remain: 0, total: 1, round: 0, frac: 0 };
  phaseRef.current = ph.phase;

  useEffect(() => {
    if (lastPhase.current !== ph.phase) {
      const was = lastPhase.current;
      lastPhase.current = ph.phase;
      if ((was === 'focus' || was === 'break') && (ph.phase === 'focus' || ph.phase === 'break') && beepOn) beep();
    }
  }, [ph.phase]); // eslint-disable-line

  useEffect(() => {
    const old = document.title;
    return () => { document.title = old; };
  }, []);
  useEffect(() => {
    if (room && ph.phase !== 'idle') document.title = `${mmss(ph.remain)} · ${ph.phase === 'focus' ? 'फोकस' : 'ब्रेक'} | श्री जी लाइब्रेरी`;
  }, [Math.ceil(ph.remain), ph.phase]); // eslint-disable-line

  useEffect(() => {
    if (sound === 'off') return undefined;
    const c = startNoise(sound, vol);
    soundRef.current = c;
    return () => { if (c) c.stop(); soundRef.current = null; };
  }, [sound]); // eslint-disable-line
  useEffect(() => { if (soundRef.current) soundRef.current.setVolume(vol); }, [vol]);

  useEffect(() => {
    const f = () => setFs(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', f);
    return () => document.removeEventListener('fullscreenchange', f);
  }, []);
  useEffect(() => () => { if (wakeRef.current) { try { wakeRef.current.release(); } catch { /* ignore */ } } }, []);

  const toggleFs = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => setErr('इस ब्राउज़र में फुल-स्क्रीन नहीं चली।'));
  };
  async function toggleWake() {
    if (wake) { try { await wakeRef.current.release(); } catch { /* ignore */ } wakeRef.current = null; setWake(false); return; }
    try {
      if (!navigator.wakeLock) throw new Error('x');
      wakeRef.current = await navigator.wakeLock.request('screen');
      wakeRef.current.addEventListener('release', () => setWake(false));
      setWake(true);
    } catch { setErr('इस डिवाइस पर "स्क्रीन चालू रखें" उपलब्ध नहीं है।'); }
  }
  async function control(action, f, b) {
    const { error } = await call('gs_control', { p_code: code, p_action: action, p_focus: f ?? null, p_break: b ?? null });
    if (error) setErr(error.message); else poll();
  }
  async function cheer(e) { await call('gs_cheer', { p_code: code, p_emoji: e }); poll(); }
  function toggleAway() { awayRef.current = !awayRef.current; setAway(awayRef.current); poll(); }
  async function joinNow() { const { error } = await call('gs_join', { p_code: code }); if (error) setErr(error.message); else poll(); }
  async function leave() { await call('gs_leave', { p_code: code }); window.location.hash = '/study'; }
  const saveTodos = (list) => { setTodos(list); try { localStorage.setItem('ss-study-todo', JSON.stringify(list)); } catch { /* ignore */ } };
  const share = room ? `https://wa.me/?text=${encodeURIComponent(`चलो साथ पढ़ें! श्री जी लाइब्रेरी ग्रुप स्टडी: ${room.name}\nकोड: ${room.code}\n${window.location.origin}${window.location.pathname}#/study/${room.code}`)}` : '#';

  if (needJoin) {
    return <div className="gs-lobby"><div className="gs-stars" aria-hidden="true" /><h1>रूम <em>{code}</em></h1>
      <p className="gs-sub">इस रूम से जुड़ने के लिए नीचे दबाएँ।</p>
      <button className="gs-btn" onClick={joinNow}>जुड़ें</button> <a className="gs-btn alt" href="#/study">वापस</a>
      {err && <div className="gs-err">{err}</div>}</div>;
  }
  if (!st) {
    return <div className="gs-lobby"><div className="gs-stars" aria-hidden="true" />{err ? <><div className="gs-err">{err}</div><a className="gs-btn alt" href="#/study">वापस</a></> : <p>रूम खुल रहा है…</p>}</div>;
  }

  const isHall = room.kind === 'hall';
  const R = 170;
  const C = 2 * Math.PI * R;
  const theme = ph.phase === 'break' ? 'is-break' : '';
  const label = ph.phase === 'focus' ? 'फोकस समय' : ph.phase === 'break' ? 'ब्रेक: थोड़ा आराम' : (isHall ? 'हॉल शुरू हो रहा है…' : (room.is_host ? 'शुरू करने के लिए नीचे दबाएँ' : 'होस्ट के शुरू करने का इंतज़ार'));
  const quote = QUOTES[(ph.round + room.code.length) % QUOTES.length];
  const goalPct = Math.min(100, Math.round((st.me.today_sec / DAILY_GOAL_SEC) * 100));

  return <div className={`gs-room ${theme}${zen ? ' zen' : ''}`}>
    <div className="gs-stars" aria-hidden="true" />
    {floats.map((f) => <div key={f.key} className="gs-float" style={{ left: `${f.left}%` }}>{f.emoji}<small>{f.from}</small></div>)}
    <header className="gs-bar">
      <div><h1>{room.name}</h1><small style={{ opacity: .7 }}>कोड {room.code} · {st.members.length} साथी ऑनलाइन</small></div>
      <div className="gs-row">
        {!isHall && <a className="gs-btn alt sm" href={share} target="_blank" rel="noopener noreferrer">WhatsApp पर बुलाएँ</a>}
        <button className="gs-btn alt sm" onClick={() => setZen(!zen)}>{zen ? 'पैनल दिखाएँ' : 'ज़ेन मोड'}</button>
        <button className="gs-btn alt sm" onClick={toggleFs}>{fs ? 'फुल-स्क्रीन बंद' : '⛶ फुल-स्क्रीन'}</button>
        <button className="gs-btn alt sm" onClick={leave}>बाहर निकलें</button>
      </div>
    </header>

    <section className="gs-stage">
      <div className="gs-phase">{label}</div>
      <div className="gs-ring">
        <svg viewBox="0 0 400 400" aria-hidden="true">
          <defs><linearGradient id="gsgrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stopColor="var(--a)" /><stop offset="100%" stopColor="var(--a2)" /></linearGradient></defs>
          <circle className="trk" cx="200" cy="200" r={R} />
          <circle className="bar" cx="200" cy="200" r={R} strokeDasharray={C} strokeDashoffset={C * (1 - (ph.phase === 'idle' ? 0 : ph.frac))} />
        </svg>
        <div className="gs-in-ring"><div className="gs-time">{mmss(ph.phase === 'idle' ? room.focus_min * 60 : ph.remain)}</div>{ph.round > 0 && <div className="gs-round">राउंड {ph.round}</div>}</div>
      </div>
      <p className="gs-quote">{ph.phase === 'break' ? 'पानी पिएँ, आँखें बंद करें, थोड़ा टहलें।' : quote}</p>

      <div className="gs-actions">
        {!isHall && room.is_host && (room.running
          ? <button className="gs-btn alt" onClick={() => control('stop')}>⏹ रोकें</button>
          : <button className="gs-btn gold" onClick={() => control('start')}>▶ टाइमर शुरू करें</button>)}
        <button className={`gs-btn ${away ? 'gold' : 'alt'}`} onClick={toggleAway}>{away ? '▶ मैं वापस आ गया' : '⏸ मैं कुछ देर दूर हूँ'}</button>
      </div>
      {!isHall && room.is_host && <div className="gs-chips">{PRESETS.map((p) => <button key={p[2]} className={`gs-chip${room.focus_min === p[0] ? ' on' : ''}`} onClick={() => control('preset', p[0], p[1])}>{p[2]}</button>)}</div>}

      <input className="gs-in gs-goal" value={goal} maxLength="80" placeholder="🎯 अभी मेरा लक्ष्य (जैसे: संविधान के 20 पेज)"
        onChange={(e) => setGoal(e.target.value)} onBlur={() => poll(goal.trim())} onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }} />
      <div className="gs-cheers" aria-label="साथियों का हौसला बढ़ाएँ">{EMOJIS.map((e) => <button key={e} onClick={() => cheer(e)} aria-label={`भेजें ${e}`}>{e}</button>)}</div>
      {err && <div className="gs-err">{err}</div>}
    </section>

    <aside className="gs-side">
      <details className="gs-panel" open>
        <summary>👥 साथी ({st.members.length})</summary>
        {st.members.map((m, i) => <div className="gs-mem" key={i}>
          <span className="gs-av">{(m.name || '?').slice(0, 1)}<i className={m.status} /></span>
          <span><b>{m.name}{m.me ? ' (आप)' : ''}</b><small>{m.goal || (m.status === 'studying' ? 'पढ़ रहे हैं' : m.status === 'break' ? 'ब्रेक पर' : 'थोड़ी देर दूर')}</small></span>
        </div>)}
      </details>
      <details className="gs-panel" open>
        <summary>🔥 मेरी स्थिति</summary>
        <div className="gs-stat"><div><strong>{hm(st.me.today_sec)}</strong>आज का फोकस</div><div><strong>{st.me.streak} दिन</strong>स्ट्रीक (रोज़ 20+ मिनट)</div></div>
        <div className="gs-bar-p"><i style={{ width: `${goalPct}%` }} /></div>
        <small>आज का लक्ष्य 2 घंटे: {goalPct}% पूरा</small>
      </details>
      <details className="gs-panel">
        <summary>🏆 आज के टॉप 10</summary>
        {st.board.length === 0 && <small>अभी किसी का फोकस दर्ज नहीं हुआ। पहले बनिए!</small>}
        {st.board.map((b, i) => <div className={`gs-rank${b.me ? ' me' : ''}`} key={i}><span>{i + 1}. {b.name}</span><span>{hm(b.sec)}</span></div>)}
      </details>
      <details className="gs-panel">
        <summary>🎧 फोकस साउंड</summary>
        <div className="gs-chips">{[['off', 'बंद'], ['brown', 'गहरा शोर'], ['rain', 'बारिश जैसा'], ['white', 'सफ़ेद शोर']].map(([k, l]) => <button key={k} className={`gs-chip${sound === k ? ' on' : ''}`} onClick={() => setSound(k)}>{l}</button>)}</div>
        <p><input type="range" min="0.05" max="1" step="0.05" value={vol} onChange={(e) => setVol(Number(e.target.value))} style={{ width: '100%' }} aria-label="आवाज़" /></p>
        <label style={{ display: 'flex', gap: 8 }}><input type="checkbox" checked={beepOn} onChange={(e) => setBeepOn(e.target.checked)} /> फोकस/ब्रेक बदलने पर बीप</label>
        <label style={{ display: 'flex', gap: 8, marginTop: 6 }}><input type="checkbox" checked={wake} onChange={toggleWake} /> स्क्रीन चालू रखें</label>
      </details>
      <details className="gs-panel">
        <summary>✅ आज की टू-डू ({todos.filter((t) => !t.d).length})</summary>
        {todos.map((t, i) => <div className={`gs-todo${t.d ? ' done' : ''}`} key={i}>
          <input type="checkbox" checked={t.d} onChange={() => saveTodos(todos.map((x, j) => (j === i ? { ...x, d: !x.d } : x)))} /><span>{t.t}</span>
          <button onClick={() => saveTodos(todos.filter((_, j) => j !== i))} aria-label="हटाएँ">✕</button>
        </div>)}
        <form onSubmit={(e) => { e.preventDefault(); if (todoText.trim()) { saveTodos([...todos, { t: todoText.trim().slice(0, 80), d: false }]); setTodoText(''); } }} style={{ display: 'flex', gap: 8, marginTop: 8 }}>
          <input className="gs-in" style={{ margin: 0 }} value={todoText} onChange={(e) => setTodoText(e.target.value)} placeholder="नया काम जोड़ें" />
          <button className="gs-btn sm" type="submit">+</button>
        </form>
      </details>
    </aside>
  </div>;
}
