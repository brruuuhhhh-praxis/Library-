import React, { useState } from 'react';
import { supabase } from './lib/supabase.js';
import { LIBRARY_FEE } from './libraryConfig.js';
import './admin-seat.css';

export default function AdminAcceptDialog({ record, onClose, onDone }) {
  const [method, setMethod] = useState('cash');
  const [amount, setAmount] = useState(String(LIBRARY_FEE));
  const [txn, setTxn] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function accept(e) {
    e.preventDefault(); setError('');
    const t = txn.trim().toUpperCase();
    if (method === 'upi' && !/^[A-Z0-9]{6,30}$/.test(t)) return setError('Transaction ID / UTR सही लिखें (6 से 30 अक्षर/अंक)।');
    setBusy(true);
    const { error: err } = await supabase.rpc('admin_approve_registration', {
      p_registration_id: record.id, p_amount: Number(amount), p_method: method, p_utr: method === 'upi' ? t : null,
    });
    if (err) { setBusy(false); return setError(err.message); }
    try {
      const registrationNo = `SS-${String(record.created_at || '').slice(0, 4)}-${String(record.id).replaceAll('-', '').slice(0, 8).toUpperCase()}`;
      await supabase.functions.invoke('send-seat-confirmation', { body: { registration_id: record.id, registration_no: registrationNo } });
    } catch (e2) { console.error(e2); }
    setBusy(false); onDone();
  }

  return <div className="accept-overlay" role="dialog" aria-modal="true">
    <form className="accept-card" onSubmit={accept}>
      <h3>{record.full_name} · सीट #{record.seat_no}</h3>
      <p>पेमेंट मिलने के बाद ही Accept करें। इससे सदस्य सक्रिय होगा और 1 महीने की फीस दर्ज होगी।</p>
      <label>पेमेंट कैसे मिला?<select value={method} onChange={e => setMethod(e.target.value)}><option value="cash">Cash</option><option value="upi">फोन पर UPI / Online</option></select></label>
      <label>राशि (₹)<input type="number" min="1" value={amount} onChange={e => setAmount(e.target.value)} required /></label>
      {method === 'upi' && <label>Transaction ID / UTR *<input value={txn} onChange={e => setTxn(e.target.value)} maxLength="30" placeholder="जैसे 412345678901" required /></label>}
      {error && <div className="booking-error" role="alert">{error}</div>}
      <div className="row">
        <button className="booking-submit" type="submit" disabled={busy}>{busy ? 'हो रहा है…' : '✓ Accept करें'}</button>
        <button className="booking-print" type="button" onClick={onClose} disabled={busy}>रद्द करें</button>
      </div>
    </form>
  </div>;
}
