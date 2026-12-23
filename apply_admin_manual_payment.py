#!/usr/bin/env python3
"""Shree Ji Library patch (replaces apply_cash_qr_flow.py):
- Website = ONLY the registration form (no QR / UPI / payment on the website).
- Admin Accept dialog: admin records how the member paid (Cash / phone UPI + Transaction ID).
- Admin renewal (1 month), fee-due view, member login only after admin approval.
Run from project root AFTER apply_payment_system.py:   python apply_admin_manual_payment.py   then   npm run build
Safe even if apply_cash_qr_flow.py was already run (it cleans that up).
"""
from pathlib import Path
import re, shutil, sys

ROOT = Path('.')
for need in ('src/Admin.jsx', 'src/AdminSeatPanel.jsx', 'src/AdminPayments.jsx', 'src/MemberLogin.jsx', 'src/Registration.jsx'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Pehle pichhle patch (member_login_reviews, admin_seat_manager, payment_system) chalao.')

def w(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def _save(p, t):
    bak = Path(str(p) + '.before-manualpay')
    if not bak.exists():
        shutil.copy(p, bak)
    p.write_text(t, encoding='utf-8')

def patch(path, old, new, marker, optional=False):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker and marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        if optional:
            print('skip (not present):', path, old[:50]); return
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    _save(p, t.replace(old, new)); print('patched', path)

def patch_re(path, pattern, new, flags=0):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    t2, n = re.subn(pattern, lambda m: new, t, count=1, flags=flags)
    if n == 0:
        print('skip (not present):', path, pattern[:50]); return
    _save(p, t2); print('patched', path)

# ---------- SQL ----------
w('supabase/migrations/202612190006_manual_payment_admin.sql', r'''
-- Run once in Supabase Dashboard > SQL Editor (safe to re-run). Needs migration 0003 (payments) first.
-- Admin "Accept": activates the registration AND records the first month's payment (cash / phone UPI).
create or replace function public.admin_approve_registration(
  p_registration_id uuid, p_amount integer, p_method text, p_utr text)
returns void language plpgsql security definer set search_path = public as $$
declare r public.library_registrations%rowtype; start_d date; u text;
begin
  if auth.uid() is null or not public.is_library_admin() then
    raise exception 'Library admin access required';
  end if;
  select * into r from public.library_registrations where id = p_registration_id for update;
  if not found then raise exception 'Registration not found'; end if;
  if r.status <> 'pending' then raise exception 'Only pending registrations can be accepted'; end if;

  u := nullif(upper(trim(coalesce(p_utr, ''))), '');
  if u is not null and u !~ '^[A-Z0-9]{6,30}$' then
    raise exception 'Transaction ID / UTR सही नहीं है।';
  end if;

  start_d := public.library_next_period_start(p_registration_id);
  insert into public.library_payments
    (registration_id, amount, method, utr, status, months, period_start, period_end, note, verified_by, verified_at)
  values (p_registration_id, coalesce(p_amount, 450),
          case when p_method in ('upi','cash','other') then p_method else 'cash' end, u, 'verified', 1,
          start_d, (start_d + make_interval(months => 1))::date - 1, 'registration accepted', auth.uid(), now());

  update public.library_registrations set status = 'active' where id = p_registration_id and status = 'pending';
  insert into public.library_admin_audit_log (action, registration_id, seat_no, old_status, new_status)
  values ('registration_confirmed', r.id, r.seat_no, r.status, 'active');
exception when unique_violation then
  raise exception 'यह Transaction ID पहले ही दर्ज है। जाँचें।';
end; $$;
revoke all on function public.admin_approve_registration(uuid, integer, text, text) from public, anon;
grant execute on function public.admin_approve_registration(uuid, integer, text, text) to authenticated;

-- ===== FAMILY ADMINS (optional, run by you only) =====
-- 1) Supabase > Authentication > Users > Add user (email + password, tick "Auto confirm").
-- 2) Then run (replace the email):
-- insert into public.library_admins (user_id)
--   select id from auth.users where email = 'family-member@example.com' on conflict do nothing;
-- Remove access later:
-- delete from public.library_admins where user_id = (select id from auth.users where email = 'family-member@example.com');
''')

# ---------- CSS ----------
css = ROOT / 'src' / 'admin-seat.css'
ct = css.read_text(encoding='utf-8') if css.exists() else ''
if '.accept-overlay' not in ct:
    css.write_text(ct.rstrip('\n') + r'''

.fee-due{color:#b3202e;font-weight:600}
.accept-overlay{position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:80;display:grid;place-items:center;padding:16px}
.accept-card{background:#fff;color:#222;border-radius:16px;padding:18px;width:100%;max-width:420px;max-height:90vh;overflow:auto;display:grid;gap:12px}
.accept-card h3{margin:0}
.accept-card p{margin:0;font-size:14px;opacity:.8}
.accept-card label{display:grid;gap:4px;font-size:14px}
.accept-card input,.accept-card select{width:100%;padding:10px;border:1px solid #bbb;border-radius:10px;font-size:16px;background:#fff;color:#222}
.accept-card .row{display:flex;gap:8px;flex-wrap:wrap}
''', encoding='utf-8')
    print('patched src/admin-seat.css')

# ---------- Accept dialog ----------
w('src/AdminAcceptDialog.jsx', r'''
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
''')

# ---------- Registration.jsx: website = registration only ----------
R = 'src/Registration.jsx'
patch(R, "extra: { ...extra, payment_mode: pay.mode, ...(pay.mode === 'online' ? { txn_id: pay.txn.trim().toUpperCase() } : {}) } };",
      "...(REGISTRATION_EXTRA_FIELDS.length ? { extra } : {}) };", None, optional=True)
patch(R, "\n  const [pay, setPay] = useState({ mode: 'cash', txn: '' });", "", None, optional=True)
patch_re(R, r'<div className="pay-box">\s*<h3>फीस भुगतान · ₹\{LIBRARY_FEE\} / महीना</h3>\s*<label>भुगतान का तरीका.*?मंजूरी के बाद ही सदस्य लॉगिन चलेगा।</p>\s*</div>', '', re.S)
patch(R, "{receipt && <PayBox mobile={form.mobile} regNo={receipt.registration_no} />}", "", None, optional=True)
patch(R, "सदस्य लॉगिन: मोबाइल नंबर + यही Registration Number।",
      "एडमिन की मंजूरी के बाद सदस्य लॉगिन: मोबाइल नंबर + यही Registration Number।", 'एडमिन की मंजूरी के बाद सदस्य लॉगिन', optional=True)

# ---------- MemberLogin.jsx: login only after approval, no payment on website ----------
M = 'src/MemberLogin.jsx'
patch(M, "      const m = { ...row, reg_no: regNo.trim().toUpperCase(), mobile: mobile.trim() };",
r'''      if (row.status !== 'active') {
        setError(row.status === 'pending' ? 'आपका रजिस्ट्रेशन अभी एडमिन की मंजूरी का इंतज़ार कर रहा है। मंजूरी के बाद लॉगिन हो पाएगा।' : 'यह सदस्यता सक्रिय नहीं है। कृपया लाइब्रेरी से संपर्क करें।');
        return;
      }
      const m = { ...row, reg_no: regNo.trim().toUpperCase(), mobile: mobile.trim() };''', "row.status !== 'active'")
patch(M, "if (row) { const next = { ...m, ...row };",
      "if (row && row.status !== 'active') { localStorage.removeItem(KEY); setMember(null); setPays([]); return; }\n    if (row) { const next = { ...m, ...row };", "setPays([]); return; }")
patch(M, "{member.mobile ? <PayBox mobile={member.mobile} regNo={member.reg_no} onDone={() => refresh(member)} /> : <p>भुगतान के लिए एक बार लॉगआउट करके फिर लॉगिन करें।</p>}",
      "<p className=\"pay-hint\">फीस का भुगतान और नवीनीकरण (Renew) लाइब्रेरी में Cash या फोन से होता है, और एडमिन उसे दर्ज करते हैं।</p>",
      'नवीनीकरण (Renew)', optional=True)

# ---------- AdminPayments.jsx: quick renewal ----------
P = 'src/AdminPayments.jsx'
patch(P, "  const paidTill = rows.filter(",
r'''  async function quickRenew() {
    if (!window.confirm(`₹${LIBRARY_FEE} Cash मिला? 1 महीने का Renewal दर्ज होगा।`)) return;
    setBusy(true); setError('');
    const { error: err } = await supabase.rpc('admin_record_payment', {
      p_registration_id: record.id, p_amount: LIBRARY_FEE, p_method: 'cash', p_utr: null, p_months: 1, p_note: 'renewal',
    });
    setBusy(false);
    if (err) return setError(err.message);
    await load(); onRefresh();
  }
  const paidTill = rows.filter(''', 'async function quickRenew')
patch(P, '<form onSubmit={add} className="pay-form">',
      '<div className="seat-actions"><button type="button" className="booking-submit" disabled={busy} onClick={quickRenew}>Renew 1 महीना · ₹{LIBRARY_FEE} Cash</button></div>\n    <p className="pay-hint">फोन से UPI मिला हो तो नीचे तरीका UPI चुनकर Transaction ID लिखें।</p>\n    <form onSubmit={add} className="pay-form">', 'onClick={quickRenew}')
patch(P, ">पेमेंट दर्ज करें</button>", ">Renew / पेमेंट दर्ज करें</button>", 'Renew / पेमेंट दर्ज करें')

# ---------- Admin panel ----------
patch('src/AdminSeatPanel.jsx', "✓ Confirm</button>", "✓ Accept (पेमेंट मिला)</button>", 'Accept (पेमेंट मिला)')

A = 'src/Admin.jsx'
patch(A, "import AdminSeatPanel from './AdminSeatPanel.jsx';",
      "import AdminSeatPanel from './AdminSeatPanel.jsx';\nimport AdminAcceptDialog from './AdminAcceptDialog.jsx';", 'AdminAcceptDialog from')
patch(A, "  const [selectedSeat, setSelectedSeat] = useState(null);",
      "  const [selectedSeat, setSelectedSeat] = useState(null);\n  const [acceptRecord, setAcceptRecord] = useState(null);", 'setAcceptRecord] = useState')
patch(A, "if (!supabase || !record?.id) return;",
      "if (!supabase || !record?.id) return;\n    if (action === 'confirm') { setAcceptRecord(record); return; }", "setAcceptRecord(record); return;")
patch(A, "{printRecord && <section className=\"admin-print-sheet\">",
      "{acceptRecord && <AdminAcceptDialog record={acceptRecord} onClose={() => setAcceptRecord(null)} onDone={async () => { setAcceptRecord(null); await loadData(); }} />}\n    {printRecord && <section className=\"admin-print-sheet\">", '<AdminAcceptDialog record')
patch(A, "  const liveBySeat = useMemo(",
r'''  const [paidTill, setPaidTill] = useState({});
  useEffect(() => {
    if (!session || !supabase) return;
    supabase.from('library_payments').select('registration_id,period_end').eq('status', 'verified').then(({ data }) => {
      const m = {};
      (data || []).forEach(p => { if (p.period_end && (!m[p.registration_id] || p.period_end > m[p.registration_id])) m[p.registration_id] = p.period_end; });
      setPaidTill(m);
    });
  }, [session, registrations]);
  const today = new Date().toISOString().slice(0, 10);
  const feeLabel = (r) => r.status !== 'active' ? '' : paidTill[r.id] ? (paidTill[r.id] < today ? `⚠ फीस ${paidTill[r.id]} को खत्म · Renew करें` : `फीस ${paidTill[r.id]} तक जमा`) : '⚠ फीस दर्ज नहीं';
  const liveBySeat = useMemo(''', 'const feeLabel')
patch(A, "<span>सीट #{r.seat_no} · {r.status==='active'?'सक्रिय':r.status==='cancelled'?'रद्द':'लंबित'}</span>",
      "<span>सीट #{r.seat_no} · {r.status==='active'?'सक्रिय':r.status==='cancelled'?'रद्द':'लंबित'}</span>{feeLabel(r) && <span className={feeLabel(r).startsWith('⚠') ? 'fee-due' : ''}>{feeLabel(r)}</span>}", '{feeLabel(r) && <span')
patch(A, "<article><span>रजिस्ट्रेशन रिकॉर्ड</span><strong>{registrations.length}</strong></article>",
      "<article><span>रजिस्ट्रेशन रिकॉर्ड</span><strong>{registrations.length}</strong></article><article><span>फीस खत्म / बाकी</span><strong>{registrations.filter(r => r.status === 'active' && (!paidTill[r.id] || paidTill[r.id] < today)).length}</strong></article>", 'फीस खत्म / बाकी')
patch(A, ">✓ Confirm</button>", ">✓ Accept (पेमेंट मिला)</button>", '>✓ Accept (पेमेंट मिला)')

print('\nDONE. 1) 0006 SQL Supabase SQL Editor mein run karo  2) npm run build  3) git push')
