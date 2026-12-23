#!/usr/bin/env python3
"""Shree Ji Library patch: after admin Accept, a ready-made WhatsApp approval message
(to the member's mobile, from the library's own WhatsApp) opens with one tap. No API / no cost.
Run from project root AFTER apply_admin_manual_payment.py:
    python apply_whatsapp_approval_msg.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/AdminAcceptDialog.jsx', 'src/AdminSeatPanel.jsx'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Pehle apply_admin_manual_payment.py chalao.')

def w(path, text, backup=False):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    if backup and p.exists():
        shutil.copy(p, str(p) + '.before-wamsg')
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def patch(path, old, new, marker):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    shutil.copy(p, str(p) + '.before-wamsg')
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

w('src/whatsappMsg.js', r'''
import { LIBRARY_NAME } from './libraryConfig.js';

export function waNumber(mobile) {
  const d = String(mobile || '').replace(/\D/g, '');
  if (d.length === 10) return '91' + d;
  if (d.length === 11 && d.startsWith('0')) return '91' + d.slice(1);
  return d;
}
export function regNoOf(r) {
  return `SS-${String(r.created_at || '').slice(0, 4)}-${String(r.id).replaceAll('-', '').slice(0, 8).toUpperCase()}`;
}
export function validTill(iso) {
  if (!iso) return '';
  const [y, m, d] = iso.split('-').map(Number);
  const t = new Date(y, m, Math.min(d, new Date(y, m + 1, 0).getDate()));
  t.setDate(t.getDate() - 1);
  return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')}`;
}
export function approvalLink(record, { amount, till } = {}) {
  const lines = [
    `नमस्ते ${record.full_name} जी,`,
    `${LIBRARY_NAME} में आपका रजिस्ट्रेशन स्वीकार हो गया है। ✅`,
    `सीट नंबर: ${record.seat_no}`,
    `Registration No.: ${regNoOf(record)}`,
  ];
  if (amount) lines.push(`फीस जमा: ₹${amount}${till ? ` (${till} तक)` : ''}`);
  lines.push('वेबसाइट पर मोबाइल नंबर और Registration Number से सदस्य लॉगिन करें।', 'धन्यवाद 🙏', `- ${LIBRARY_NAME}`);
  return `https://wa.me/${waNumber(record.mobile)}?text=${encodeURIComponent(lines.join('\n'))}`;
}
''')

w('src/AdminAcceptDialog.jsx', r'''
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
''', backup=True)

# Seat panel: resend link for active members
S = 'src/AdminSeatPanel.jsx'
patch(S, "import AdminPayments from './AdminPayments.jsx';",
      "import AdminPayments from './AdminPayments.jsx';\nimport { approvalLink } from './whatsappMsg.js';", "approvalLink } from")
patch(S, "{!record && <button type=\"button\" className=\"booking-print\" disabled={busy} onClick={() => onToggleSeat(seat)}>",
      "{record?.status === 'active' && <a className=\"booking-print\" href={approvalLink(record)} target=\"_blank\" rel=\"noopener noreferrer\">WhatsApp संदेश भेजें</a>}\n        {!record && <button type=\"button\" className=\"booking-print\" disabled={busy} onClick={() => onToggleSeat(seat)}>", "approvalLink(record)")

print('\nDONE. npm run build  &&  git push   (koi SQL nahi chalani)')
