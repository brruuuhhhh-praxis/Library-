import React, { useEffect, useState } from 'react';
import { ArrowLeft, LogOut } from 'lucide-react';
import { isSupabaseConfigured, supabase } from './lib/supabase.js';
import PayBox from './PayBox.jsx';
import './Booking.css';
import './member.css';

const KEY = 'ss-member';
export function getMember() { try { return JSON.parse(localStorage.getItem(KEY) || 'null'); } catch { return null; } }
const STATUS = { pending: 'रजिस्ट्रेशन प्राप्त · भुगतान / सत्यापन बाकी', active: 'सदस्यता सक्रिय', cancelled: 'सदस्यता रद्द' };
const PAY = { submitted: 'जाँच में', verified: 'स्वीकृत', rejected: 'अस्वीकृत' };

export default function MemberLogin({ onHome }) {
  const [member, setMember] = useState(getMember);
  const [mobile, setMobile] = useState('');
  const [regNo, setRegNo] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [pays, setPays] = useState([]);

  async function refresh(m) {
    if (!supabase || !m?.mobile) return;
    const [rowRes, payRes] = await Promise.all([
      supabase.rpc('member_login', { p_mobile: m.mobile, p_reg_no: m.reg_no }),
      supabase.rpc('member_payments', { p_mobile: m.mobile, p_reg_no: m.reg_no }),
    ]);
    const row = Array.isArray(rowRes.data) ? rowRes.data[0] : rowRes.data;
    if (row && row.status !== 'active') { localStorage.removeItem(KEY); setMember(null); setPays([]); return; }
    if (row) { const next = { ...m, ...row }; localStorage.setItem(KEY, JSON.stringify(next)); setMember(next); }
    setPays(Array.isArray(payRes.data) ? payRes.data : []);
  }
  useEffect(() => { if (member?.mobile) refresh(member); /* eslint-disable-next-line */ }, [member?.reg_no]);

  async function login(e) {
    e.preventDefault(); setError('');
    if (!isSupabaseConfigured || !supabase) { setError('लॉगिन अभी चालू नहीं है।'); return; }
    setBusy(true);
    try {
      const { data, error: err } = await supabase.rpc('member_login', { p_mobile: mobile, p_reg_no: regNo });
      if (err) throw err;
      const row = Array.isArray(data) ? data[0] : data;
      if (!row) { setError('मोबाइल नंबर या Registration Number गलत है। फॉर्म / ID Card पर लिखा नंबर देखें।'); return; }
      if (row.status !== 'active') {
        setError(row.status === 'pending' ? 'आपका रजिस्ट्रेशन अभी एडमिन की मंजूरी का इंतज़ार कर रहा है। मंजूरी के बाद लॉगिन हो पाएगा।' : 'यह सदस्यता सक्रिय नहीं है। कृपया लाइब्रेरी से संपर्क करें।');
        return;
      }
      const m = { ...row, reg_no: regNo.trim().toUpperCase(), mobile: mobile.trim() };
      localStorage.setItem(KEY, JSON.stringify(m)); setMember(m);
      try { const back = sessionStorage.getItem('ss-after-login'); if (back) { sessionStorage.removeItem('ss-after-login'); window.location.hash = back.replace(/^#/, ''); } } catch { /* ignore */ }
    } catch { setError('लॉगिन नहीं हो पाया। इंटरनेट जाँचकर फिर प्रयास करें।'); }
    finally { setBusy(false); }
  }
  function logout() { localStorage.removeItem(KEY); setMember(null); setPays([]); }

  const paidTill = pays.filter(p => p.status === 'verified' && p.period_end).map(p => p.period_end).sort().pop();

  return <main className="booking-page">
    <header className="booking-topbar"><button type="button" className="booking-back" onClick={onHome}><ArrowLeft size={17} /> होमपेज</button></header>
    <section className="booking-hero"><h1>सदस्य लॉगिन</h1><p>रजिस्ट्रेशन के समय मिला मोबाइल नंबर और Registration Number डालें।</p></section>
    {member ? <div className="booking-form member-card">
      <h2>नमस्ते, {member.full_name}</h2>
      <div className="member-grid">
        <div><span>Registration No.</span><b>{member.reg_no}</b></div>
        <div><span>सीट</span><b>{member.seat_no ? `#${member.seat_no}` : '—'}</b></div>
        <div><span>स्थिति</span><b>{STATUS[member.status] || member.status}</b></div>
        <div><span>जॉइनिंग</span><b>{member.joining_date || '—'}</b></div>
        <div><span>फीस जमा है</span><b>{paidTill ? `${paidTill} तक` : 'भुगतान बाकी'}</b></div>
      </div>
      <p className="pay-hint">फीस का नवीनीकरण (Renew) लाइब्रेरी एडमिन करेंगे। फीस की तारीख खत्म होने से पहले लाइब्रेरी में Cash या QR से भुगतान करें।</p>
      {pays.length > 0 && <div className="pay-history"><h3>भुगतान इतिहास</h3>{pays.map((p, i) => <div key={i}><span>{new Date(p.created_at).toLocaleDateString('en-IN')}</span><b>₹{p.amount}</b><span>{PAY[p.status] || p.status}{p.period_end ? ` · ${p.period_end} तक` : ''}</span></div>)}</div>}
      <div className="booking-actions">
        <a className="booking-submit" href="#/study">👥 ग्रुप स्टडी</a>
        <a className="booking-submit" href="#/mock">🎯 मॉक टेस्ट / प्रैक्टिस सेट</a>
        <a className="booking-submit" href="#/reviews">रिव्यू / फीडबैक लिखें</a>
        <button type="button" className="booking-print" onClick={logout}><LogOut size={16} /> लॉगआउट</button>
      </div>
    </div> : <form className="booking-form" onSubmit={login}>
      <div className="booking-fields">
        <label>मोबाइल नंबर *<input type="tel" inputMode="numeric" value={mobile} onChange={e => setMobile(e.target.value)} required maxLength="16" autoComplete="tel" placeholder="रजिस्ट्रेशन वाला नंबर" /></label>
        <label>Registration Number *<input value={regNo} onChange={e => setRegNo(e.target.value)} required maxLength="20" placeholder="जैसे SS-2026-1A2B3C4D" /></label>
      </div>
      {error && <div className="booking-error" role="alert">{error}</div>}
      <div className="booking-actions"><button className="booking-submit" type="submit" disabled={busy}>{busy ? 'जाँच हो रही है…' : 'लॉगिन करें'}</button></div>
      <p className="booking-privacy">Registration Number नहीं मिला? लाइब्रेरी में अपना फॉर्म / ID Card देखें या संपर्क करें।</p>
    </form>}
  </main>;
}
