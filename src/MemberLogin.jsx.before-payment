import React, { useState } from 'react';
import { ArrowLeft, LogOut } from 'lucide-react';
import { isSupabaseConfigured, supabase } from './lib/supabase.js';
import './Booking.css';
import './member.css';

const KEY = 'ss-member';
export function getMember() { try { return JSON.parse(localStorage.getItem(KEY) || 'null'); } catch { return null; } }
function validTill(iso) {
  if (!iso) return '';
  const [y, m, d] = iso.split('-').map(Number);
  const t = new Date(y, m, Math.min(d, new Date(y, m + 1, 0).getDate()));
  t.setDate(t.getDate() - 1);
  return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')}`;
}
const STATUS = { pending: 'रजिस्ट्रेशन प्राप्त · भुगतान / सत्यापन बाकी' };

export default function MemberLogin({ onHome }) {
  const [member, setMember] = useState(getMember);
  const [mobile, setMobile] = useState('');
  const [regNo, setRegNo] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function login(e) {
    e.preventDefault(); setError('');
    if (!isSupabaseConfigured || !supabase) { setError('लॉगिन अभी चालू नहीं है।'); return; }
    setBusy(true);
    try {
      const { data, error: err } = await supabase.rpc('member_login', { p_mobile: mobile, p_reg_no: regNo });
      if (err) throw err;
      const row = Array.isArray(data) ? data[0] : data;
      if (!row) { setError('मोबाइल नंबर या Registration Number गलत है। फॉर्म / ID Card पर लिखा नंबर देखें।'); return; }
      const m = { ...row, reg_no: regNo.trim().toUpperCase() };
      localStorage.setItem(KEY, JSON.stringify(m)); setMember(m);
    } catch { setError('लॉगिन नहीं हो पाया। इंटरनेट जाँचकर फिर प्रयास करें।'); }
    finally { setBusy(false); }
  }
  function logout() { localStorage.removeItem(KEY); setMember(null); }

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
        <div><span>इस महीने की वैधता</span><b>{validTill(member.joining_date) || '—'} तक</b></div>
      </div>
      <div className="booking-actions">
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
