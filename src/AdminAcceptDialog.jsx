import React, { useState } from 'react';
import { supabase } from './lib/supabase.js';
import { LIBRARY_FEE } from './libraryConfig.js';
import { approvalLink, regNoOf, validTill } from './whatsappMsg.js';
import './admin-seat.css';

export default function AdminAcceptDialog({ record, onClose, onDone }) {
  const [method, setMethod] = useState('cash');
  const [amount, setAmount] = useState(String(LIBRARY_FEE));
  const [txn, setTxn] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [accepted, setAccepted] = useState(false);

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
      await supabase.functions.invoke('send-seat-confirmation', { body: { registration_id: record.id, registration_no: regNoOf(record) } });
    } catch (e2) { console.error(e2); }
    setBusy(false); setAccepted(true);
  }

  if (accepted) return <div className="accept-overlay" role="dialog" aria-modal="true">
    <div className="accept-card">
      <h3>✅ {record.full_name} स्वीकार हो गए</h3>
      <p>अब सदस्य को WhatsApp पर मंजूरी का संदेश भेज दें। बटन दबाने पर संदेश तैयार खुलेगा, बस Send दबाना है।</p>
      <div className="row">
        <a className="booking-submit" href={approvalLink(record, { amount: Number(amount), till: validTill(record.joining_date) })} target="_blank" rel="noopener noreferrer">WhatsApp पर मंजूरी संदेश भेजें</a>
        <button className="booking-print" type="button" onClick={onDone}>बंद करें</button>
      </div>
    </div>
  </div>;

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
