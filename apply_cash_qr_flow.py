#!/usr/bin/env python3
"""Shree Ji Library patch: Cash / Online(QR) at registration, admin Accept (+payment record),
monthly renewal by admin, fee-due view, member login only after admin approval.
Run from project root AFTER apply_payment_system.py:
    python apply_cash_qr_flow.py   then   npm run build
"""
from pathlib import Path
import re, shutil, sys

ROOT = Path('.')
for need in ('src/Admin.jsx', 'src/AdminSeatPanel.jsx', 'src/AdminPayments.jsx', 'src/MemberLogin.jsx', 'src/Registration.jsx', 'src/PayBox.jsx'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Pehle pichhle patch (member_login_reviews, admin_seat_manager, payment_system) chalao.')

def w(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def _save(p, t):
    shutil.copy(p, str(p) + '.before-cashqr')
    p.write_text(t, encoding='utf-8')

def patch(path, old, new, marker):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    _save(p, t.replace(old, new)); print('patched', path)

def patch_re(path, pattern, new, marker):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    t2, n = re.subn(pattern, lambda m: new, t, count=1)
    if n != 1:
        sys.exit(f'ERROR {path}: pattern not found -> {pattern[:70]!r}')
    _save(p, t2); print('patched', path)

# ---------- SQL ----------
w('supabase/migrations/202612190005_cash_qr_flow.sql', r'''
-- Run once in Supabase Dashboard > SQL Editor (safe to re-run). Needs migrations 0003 (payments) first.
-- Admin "Accept": activates the registration AND records the first month's payment in one step.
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
  if u is not null and u !~ '^[A-Z0-9]{6,30}$' then u := null; end if;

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
-- To remove access later:
-- delete from public.library_admins where user_id = (select id from auth.users where email = 'family-member@example.com');
''')

# ---------- CSS ----------
css = ROOT / 'src' / 'admin-seat.css'
ct = css.read_text(encoding='utf-8') if css.exists() else ''
if '.pay-qr' not in ct:
    css.write_text(ct.rstrip('\n') + "\n.pay-qr{display:block;width:100%;max-width:260px;margin:10px auto;border-radius:12px}\n.fee-due{color:#b3202e;font-weight:600}\n", encoding='utf-8')
    print('patched src/admin-seat.css')

# ---------- Registration.jsx ----------
R = 'src/Registration.jsx'
patch(R, "import { LIBRARY_NAME, LIBRARY_NAME_EN, LIBRARY_TAGLINE, REGISTRATION_EXTRA_FIELDS } from './libraryConfig.js';",
      "import { LIBRARY_NAME, LIBRARY_NAME_EN, LIBRARY_TAGLINE, REGISTRATION_EXTRA_FIELDS, LIBRARY_FEE, UPI_ID } from './libraryConfig.js';\nimport './admin-seat.css';", 'LIBRARY_FEE, UPI_ID')
patch(R, "  const [extra, setExtra] = useState({});", "  const [extra, setExtra] = useState({});\n  const [pay, setPay] = useState({ mode: 'cash', txn: '' });", 'setPay] = useState')
patch(R, "...(REGISTRATION_EXTRA_FIELDS.length ? { extra } : {}) };",
      "extra: { ...extra, payment_mode: pay.mode, ...(pay.mode === 'online' ? { txn_id: pay.txn.trim().toUpperCase() } : {}) } };", 'payment_mode: pay.mode')
patch(R, "{receipt && <PayBox mobile={form.mobile} regNo={receipt.registration_no} />}",
r'''<div className="pay-box">
        <h3>फीस भुगतान · ₹{LIBRARY_FEE} / महीना</h3>
        <label>भुगतान का तरीका *<select value={pay.mode} onChange={e => setPay(p => ({ ...p, mode: e.target.value }))}><option value="cash">Cash (लाइब्रेरी में देंगे)</option><option value="online">Online (QR / UPI से)</option></select></label>
        {pay.mode === 'online' && <>
          <img className="pay-qr" src={`${import.meta.env.BASE_URL}upi-qr.png`} alt="UPI QR कोड" onError={e => { e.currentTarget.style.display = 'none'; }} />
          <p className="pay-hint">QR स्कैन करके ₹{LIBRARY_FEE} भेजें। UPI ID: <b>{UPI_ID}</b></p>
          <label>Transaction ID / UTR * (पेमेंट के बाद UPI ऐप में दिखता है)<input value={pay.txn} onChange={e => setPay(p => ({ ...p, txn: e.target.value }))} required pattern="[A-Za-z0-9]{6,30}" maxLength="30" placeholder="जैसे 412345678901" /></label>
        </>}
        <p className="pay-hint">एडमिन पेमेंट जाँचकर आपकी सदस्यता मंजूर करेगा। मंजूरी के बाद ही सदस्य लॉगिन चलेगा।</p>
      </div>''', 'className="pay-box">\n        <h3>फीस भुगतान · ₹{LIBRARY_FEE}')

# ---------- MemberLogin.jsx: login only after approval ----------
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
      "<p className=\"pay-hint\">फीस का नवीनीकरण (Renew) लाइब्रेरी एडमिन करेंगे। फीस की तारीख खत्म होने से पहले लाइब्रेरी में Cash या QR से भुगतान करें।</p>", 'नवीनीकरण (Renew) लाइब्रेरी एडमिन')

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
      '<div className="seat-actions"><button type="button" className="booking-submit" disabled={busy} onClick={quickRenew}>Renew 1 महीना · ₹{LIBRARY_FEE} Cash</button></div>\n    <p className="pay-hint">Online (QR) renewal हो तो नीचे तरीका UPI चुनकर Transaction ID लिखें।</p>\n    <form onSubmit={add} className="pay-form">', 'onClick={quickRenew}')
patch(P, ">पेमेंट दर्ज करें</button>", ">Renew / पेमेंट दर्ज करें</button>", 'Renew / पेमेंट दर्ज करें')

# ---------- AdminSeatPanel.jsx / Admin.jsx ----------
patch('src/AdminSeatPanel.jsx', "✓ Confirm</button>", "✓ Accept (पेमेंट मिला)</button>", 'Accept (पेमेंट मिला)')

A = 'src/Admin.jsx'
patch(A, "import { LIBRARY_TAGLINE } from './libraryConfig.js';", "import { LIBRARY_TAGLINE, LIBRARY_FEE } from './libraryConfig.js';", 'LIBRARY_FEE }')
patch(A, "confirm: 'admin_confirm_library_registration',", "confirm: 'admin_approve_registration',", 'admin_approve_registration')
patch(A, "confirm: 'इस आवेदन को Confirm करके सदस्य सक्रिय करना है?',",
      "confirm: 'पेमेंट (Cash / Online) मिल गया है? Accept करने पर सदस्य सक्रिय होगा और 1 महीने की फीस दर्ज होगी।',", 'पेमेंट (Cash / Online) मिल गया है?')
patch_re(A, r"supabase\.rpc\(rpcNames\[action\],\s*\{\s*p_registration_id:\s*record\.id\s*\}\)",
         "supabase.rpc(rpcNames[action], action === 'confirm' ? { p_registration_id: record.id, p_amount: LIBRARY_FEE, p_method: record.extra?.payment_mode === 'online' ? 'upi' : 'cash', p_utr: record.extra?.txn_id || null } : { p_registration_id: record.id })",
         "action === 'confirm' ? { p_registration_id")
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
r'''<span>सीट #{r.seat_no} · {r.status==='active'?'सक्रिय':r.status==='cancelled'?'रद्द':'लंबित'}</span><span>पेमेंट: {r.extra?.payment_mode === 'online' ? `Online · Txn ${r.extra?.txn_id || '—'}` : r.extra?.payment_mode === 'cash' ? 'Cash' : '—'}</span>{feeLabel(r) && <span className={feeLabel(r).startsWith('⚠') ? 'fee-due' : ''}>{feeLabel(r)}</span>}''', 'पेमेंट: {r.extra?.payment_mode')
patch(A, "<article><span>रजिस्ट्रेशन रिकॉर्ड</span><strong>{registrations.length}</strong></article>",
      "<article><span>रजिस्ट्रेशन रिकॉर्ड</span><strong>{registrations.length}</strong></article><article><span>फीस खत्म / बाकी</span><strong>{registrations.filter(r => r.status === 'active' && (!paidTill[r.id] || paidTill[r.id] < today)).length}</strong></article>", 'फीस खत्म / बाकी')
patch(A, ">✓ Confirm</button>", ">✓ Accept (पेमेंट मिला)</button>", '>✓ Accept (पेमेंट मिला)')

print('\nDONE.')
print('1) UPI QR ki image ko public/upi-qr.png naam se rakho (PhonePe QR screenshot/image).')
print('2) 0005 SQL Supabase SQL Editor mein run karo, phir: npm run build && git push')
