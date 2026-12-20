import React, { useEffect, useState } from 'react';
import { supabase } from './lib/supabase.js';
import { LIBRARY_FEE } from './libraryConfig.js';
import './admin-seat.css';

const ST = { submitted: 'जाँच बाकी', verified: 'स्वीकृत', rejected: 'अस्वीकृत' };
const nz = (v) => (String(v ?? '').trim() || null);

export default function AdminPayments({ record, onRefresh }) {
  const [rows, setRows] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [f, setF] = useState({ amount: String(LIBRARY_FEE), method: 'cash', utr: '', months: '1', note: '' });
  const set = (e) => setF(p => ({ ...p, [e.target.name]: e.target.value }));

  async function load() {
    const { data, error: err } = await supabase.from('library_fee_payments')
      .select('id,amount,method,utr,status,months,period_start,period_end,note,created_at')
      .eq('registration_id', record.id).neq('status', 'created').order('created_at', { ascending: false });
    if (err) setError('पेमेंट नहीं खुले। payments वाली SQL migration चलाई है या नहीं जाँचें।'); else setRows(data || []);
  }
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [record.id]);

  async function verify(p, approve) {
    setBusy(true); setError('');
    const { error: err } = await supabase.rpc('admin_verify_payment', { p_payment_id: p.id, p_approve: approve, p_months: 1, p_amount: null });
    setBusy(false);
    if (err) return setError(err.message);
    await load(); onRefresh();
  }
  async function add(e) {
    e.preventDefault(); setBusy(true); setError('');
    const { error: err } = await supabase.rpc('admin_record_payment', {
      p_registration_id: record.id, p_amount: Number(f.amount), p_method: f.method, p_utr: nz(f.utr), p_months: Number(f.months), p_note: nz(f.note),
    });
    setBusy(false);
    if (err) return setError(err.message);
    setF(p => ({ ...p, utr: '', note: '' })); await load(); onRefresh();
  }
  async function quickRenew() {
    if (!window.confirm(`₹${LIBRARY_FEE} Cash मिला? 1 महीने का Renewal दर्ज होगा।`)) return;
    setBusy(true); setError('');
    const { error: err } = await supabase.rpc('admin_record_payment', {
      p_registration_id: record.id, p_amount: LIBRARY_FEE, p_method: 'cash', p_utr: null, p_months: 1, p_note: 'renewal',
    });
    setBusy(false);
    if (err) return setError(err.message);
    await load(); onRefresh();
  }
  const paidTill = rows.filter(r => r.status === 'verified' && r.period_end).map(r => r.period_end).sort().pop();

  return <div className="seat-payments">
    <h4>फीस भुगतान · अभी जमा: <b>{paidTill ? `${paidTill} तक` : 'कुछ नहीं'}</b></h4>
    {rows.length === 0 ? <p className="pay-hint">अभी कोई पेमेंट दर्ज नहीं है।</p> : <div className="pay-history">{rows.map(r => <div key={r.id}>
      <span>{new Date(r.created_at).toLocaleDateString('en-IN')}</span><b>₹{r.amount} · {r.method.toUpperCase()}</b>
      <span>{ST[r.status]}{r.utr ? ` · UTR ${r.utr}` : ''}{r.period_end ? ` · ${r.period_end} तक` : ''}</span>
      {r.status === 'submitted' && <span className="seat-actions"><button type="button" className="booking-print" disabled={busy} onClick={() => verify(r, true)}>✓ स्वीकार (1 महीना)</button><button type="button" className="booking-print" disabled={busy} onClick={() => verify(r, false)}>✕ अस्वीकार</button></span>}
    </div>)}</div>}
    <div className="seat-actions"><button type="button" className="booking-submit" disabled={busy} onClick={quickRenew}>Renew 1 महीना · ₹{LIBRARY_FEE} Cash</button></div>
    <p className="pay-hint">Online (QR) renewal हो तो नीचे तरीका UPI चुनकर Transaction ID लिखें।</p>
    <form onSubmit={add} className="pay-form">
      <div className="booking-fields">
        <label>राशि (₹)<input name="amount" type="number" min="1" value={f.amount} onChange={set} required /></label>
        <label>तरीका<select name="method" value={f.method} onChange={set}><option value="cash">Cash</option><option value="upi">UPI</option><option value="other">Other</option></select></label>
        <label>कितने महीने<select name="months" value={f.months} onChange={set}>{[1, 2, 3, 4, 5, 6, 12].map(m => <option key={m}>{m}</option>)}</select></label>
        <label>UTR (UPI हो तो)<input name="utr" value={f.utr} onChange={set} maxLength="30" /></label>
        <label className="booking-field-wide">नोट<input name="note" value={f.note} onChange={set} maxLength="200" /></label>
      </div>
      <button className="booking-print" type="submit" disabled={busy}>Renew / पेमेंट दर्ज करें</button>
    </form>
    {error && <div className="booking-error" role="alert">{error}</div>}
  </div>;
}
