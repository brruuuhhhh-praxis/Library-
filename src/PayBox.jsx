import React, { useState } from 'react';
import { Copy } from 'lucide-react';
import { supabase } from './lib/supabase.js';
import { LIBRARY_FEE, LIBRARY_NAME, UPI_ID, UPI_PAYEE, PAYMENT_GATEWAY_ENABLED } from './libraryConfig.js';
import './admin-seat.css';

function loadCheckout() {
  return new Promise((resolve, reject) => {
    if (window.Razorpay) return resolve();
    const s = document.createElement('script');
    s.src = 'https://checkout.razorpay.com/v1/checkout.js';
    s.onload = () => resolve();
    s.onerror = () => reject(new Error('पेमेंट पेज लोड नहीं हुआ। इंटरनेट जाँचें।'));
    document.body.appendChild(s);
  });
}

export default function PayBox({ mobile, regNo, onDone }) {
  const [utr, setUtr] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const link = `upi://pay?pa=${UPI_ID}&pn=${encodeURIComponent(UPI_PAYEE)}&am=${LIBRARY_FEE}&cu=INR&tn=${encodeURIComponent('Library fee ' + regNo)}`;

  async function payOnline() {
    setError(''); setMsg(''); setBusy(true);
    try {
      if (!supabase) throw new Error('अभी चालू नहीं है।');
      const { data, error: err } = await supabase.functions.invoke('create-payment-order', { body: { mobile, reg_no: regNo } });
      if (err) { let m = ''; try { m = (await err.context.json()).error; } catch { /* ignore */ } throw new Error(m || 'ऑनलाइन भुगतान अभी शुरू नहीं हो सका।'); }
      if (data?.error) throw new Error(data.error);
      await loadCheckout();
      const rz = new window.Razorpay({
        key: data.key_id, amount: data.amount, currency: 'INR', order_id: data.order_id,
        name: LIBRARY_NAME, description: `Library fee ${regNo}`, prefill: { contact: mobile }, theme: { color: '#b3202e' },
        handler: () => {
          setMsg('भुगतान मिल गया! कुछ सेकंड में आपकी सदस्यता अपडेट हो जाएगी।');
          if (onDone) { setTimeout(onDone, 3000); setTimeout(onDone, 10000); }
        },
      });
      rz.on('payment.failed', () => setError('भुगतान सफल नहीं हुआ। कृपया फिर प्रयास करें।'));
      rz.open();
    } catch (e) { setError(e.message || 'भुगतान शुरू नहीं हो सका।'); }
    finally { setBusy(false); }
  }

  async function copy() { try { await navigator.clipboard.writeText(UPI_ID); setMsg('UPI ID कॉपी हो गई।'); } catch { setMsg(`UPI ID: ${UPI_ID}`); } }
  async function sendUtr(e) {
    e.preventDefault(); setError(''); setMsg('');
    if (!supabase) { setError('अभी चालू नहीं है।'); return; }
    setBusy(true);
    const { error: err } = await supabase.rpc('member_submit_payment', { p_mobile: mobile, p_reg_no: regNo, p_utr: utr });
    setBusy(false);
    if (err) { setError(err.message || 'UTR जमा नहीं हुआ।'); return; }
    setUtr(''); setMsg('धन्यवाद! UTR मिल गया। लाइब्रेरी जाँचकर आपकी सदस्यता सक्रिय करेगी।');
    if (onDone) onDone();
  }

  const manual = <>
    <div className="pay-actions">
      <a className="booking-submit" href={link}>UPI ऐप से ₹{LIBRARY_FEE} भरें</a>
      <button type="button" className="booking-print" onClick={copy}><Copy size={15} /> UPI ID कॉपी करें</button>
    </div>
    <p className="pay-hint">UPI ID: <b>{UPI_ID}</b>। बटन सिर्फ फोन में चलता है। न चले तो इस UPI ID पर ₹{LIBRARY_FEE} भेजें और टिप्पणी में Registration Number ({regNo}) लिखें।</p>
    <form onSubmit={sendUtr} className="pay-form">
      <label>पेमेंट के बाद UTR / Transaction ID (UPI ऐप में 12 अंक)<input value={utr} onChange={e => setUtr(e.target.value)} required minLength="6" maxLength="30" placeholder="जैसे 412345678901" /></label>
      <button className="booking-submit" type="submit" disabled={busy}>{busy ? 'भेजा जा रहा है…' : 'UTR जमा करें'}</button>
    </form>
  </>;

  return <div className="pay-box">
    <h3>फीस भुगतान · ₹{LIBRARY_FEE} / महीना</h3>
    {PAYMENT_GATEWAY_ENABLED ? <>
      <button type="button" className="booking-submit" onClick={payOnline} disabled={busy}>{busy ? 'खुल रहा है…' : `ऑनलाइन भुगतान करें (UPI / कार्ड) ₹${LIBRARY_FEE}`}</button>
      <p className="pay-hint">भुगतान होते ही सदस्यता अपने-आप सक्रिय हो जाती है।</p>
      <details><summary>या UPI ID / UTR से भुगतान करें</summary>{manual}</details>
    </> : manual}
    {error && <div className="booking-error" role="alert">{error}</div>}
    {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
  </div>;
}
