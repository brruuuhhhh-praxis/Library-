import React, { useState } from 'react';
import { Copy } from 'lucide-react';
import { supabase } from './lib/supabase.js';
import { LIBRARY_FEE, UPI_ID, UPI_PAYEE } from './libraryConfig.js';
import './admin-seat.css';

export default function PayBox({ mobile, regNo, onDone }) {
  const [utr, setUtr] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const link = `upi://pay?pa=${UPI_ID}&pn=${encodeURIComponent(UPI_PAYEE)}&am=${LIBRARY_FEE}&cu=INR&tn=${encodeURIComponent('Library fee ' + regNo)}`;

  async function copy() { try { await navigator.clipboard.writeText(UPI_ID); setMsg('UPI ID कॉपी हो गई।'); } catch { setMsg(`UPI ID: ${UPI_ID}`); } }
  async function send(e) {
    e.preventDefault(); setError(''); setMsg('');
    if (!supabase) { setError('अभी चालू नहीं है।'); return; }
    setBusy(true);
    const { error: err } = await supabase.rpc('member_submit_payment', { p_mobile: mobile, p_reg_no: regNo, p_utr: utr });
    setBusy(false);
    if (err) { setError(err.message || 'UTR जमा नहीं हुआ।'); return; }
    setUtr(''); setMsg('धन्यवाद! UTR मिल गया। लाइब्रेरी जाँचकर आपकी सदस्यता सक्रिय करेगी।');
    if (onDone) onDone();
  }

  return <div className="pay-box">
    <h3>फीस भुगतान · ₹{LIBRARY_FEE} / महीना</h3>
    <div className="pay-actions">
      <a className="booking-submit" href={link}>UPI ऐप से ₹{LIBRARY_FEE} भरें</a>
      <button type="button" className="booking-print" onClick={copy}><Copy size={15} /> UPI ID कॉपी करें</button>
    </div>
    <p className="pay-hint">UPI ID: <b>{UPI_ID}</b>। बटन सिर्फ फोन में चलता है। न चले तो ऊपर की UPI ID पर ₹{LIBRARY_FEE} भेजें और टिप्पणी में अपना Registration Number ({regNo}) लिखें।</p>
    <form onSubmit={send} className="pay-form">
      <label>पेमेंट के बाद UTR / Transaction ID (UPI ऐप में 12 अंक)<input value={utr} onChange={e => setUtr(e.target.value)} required minLength="6" maxLength="30" placeholder="जैसे 412345678901" /></label>
      <button className="booking-submit" type="submit" disabled={busy}>{busy ? 'भेजा जा रहा है…' : 'UTR जमा करें'}</button>
    </form>
    {error && <div className="booking-error" role="alert">{error}</div>}
    {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
  </div>;
}
