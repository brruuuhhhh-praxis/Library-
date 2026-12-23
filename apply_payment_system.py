#!/usr/bin/env python3
"""Shree Ji Library patch: UPI fee payment (Rs 450) + UTR submit + admin verify/record payments.
Run from project root AFTER apply_member_login_reviews.py and apply_admin_seat_manager.py:
    python apply_payment_system.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/Admin.jsx', 'src/AdminSeatPanel.jsx', 'src/MemberLogin.jsx', 'src/Registration.jsx'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Pehle pichhle dono patch chalao (member_login_reviews, admin_seat_manager).')

def w(path, text, backup=False):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    if backup and p.exists():
        shutil.copy(p, str(p) + '.before-payment')
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def patch(path, old, new, marker):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    shutil.copy(p, str(p) + '.before-payment')
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

# ---------- SQL ----------
w('supabase/migrations/202612190003_payments.sql', r'''
-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
create table if not exists public.library_payments (
  id uuid primary key default gen_random_uuid(),
  registration_id uuid not null references public.library_registrations(id) on delete cascade,
  amount integer not null check (amount > 0 and amount <= 100000),
  method text not null default 'upi' check (method in ('upi','cash','other')),
  utr text check (utr is null or utr ~ '^[A-Za-z0-9]{6,30}$'),
  status text not null default 'submitted' check (status in ('submitted','verified','rejected')),
  months integer not null default 1 check (months between 1 and 12),
  period_start date,
  period_end date,
  note text,
  verified_by uuid references auth.users(id),
  verified_at timestamptz,
  created_at timestamptz not null default now()
);
create unique index if not exists library_payments_utr_uniq
  on public.library_payments (upper(utr)) where utr is not null and status <> 'rejected';
create index if not exists library_payments_reg_idx on public.library_payments (registration_id, created_at desc);

alter table public.library_payments enable row level security;
revoke all on public.library_payments from public, anon, authenticated;
grant select on public.library_payments to authenticated;
drop policy if exists "Library admins read payments" on public.library_payments;
create policy "Library admins read payments" on public.library_payments
  for select to authenticated using (public.is_library_admin());

-- internal helpers (not callable from the website)
create or replace function public.library_find_member(p_mobile text, p_reg_no text)
returns uuid language sql stable security definer set search_path = public as $$
  select r.id from public.library_registrations r
  where right(regexp_replace(r.mobile, '\D', '', 'g'), 10) = right(regexp_replace(p_mobile, '\D', '', 'g'), 10)
    and upper(substr(replace(r.id::text, '-', ''), 1, 8)) = upper(right(trim(p_reg_no), 8))
    and r.status in ('pending', 'active')
  limit 1;
$$;
create or replace function public.library_next_period_start(p_reg uuid)
returns date language sql stable security definer set search_path = public as $$
  select coalesce(
    (select max(period_end) + 1 from public.library_payments where registration_id = p_reg and status = 'verified'),
    (select joining_date from public.library_registrations where id = p_reg));
$$;
revoke all on function public.library_find_member(text, text) from public, anon, authenticated;
revoke all on function public.library_next_period_start(uuid) from public, anon, authenticated;

-- member: submit the UTR after paying (fee amount is fixed here: 450)
create or replace function public.member_submit_payment(p_mobile text, p_reg_no text, p_utr text)
returns void language plpgsql security definer set search_path = public as $$
declare rid uuid; u text;
begin
  rid := public.library_find_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'मोबाइल नंबर या Registration Number गलत है।'; end if;
  u := upper(trim(coalesce(p_utr, '')));
  if u !~ '^[A-Z0-9]{6,30}$' then raise exception 'UTR / Transaction ID सही नहीं है।'; end if;
  if (select count(*) from public.library_payments
       where registration_id = rid and created_at > now() - interval '1 day') >= 5 then
    raise exception 'आज की सीमा पूरी हो गई। कल फिर प्रयास करें।';
  end if;
  insert into public.library_payments (registration_id, amount, method, utr, status)
  values (rid, 450, 'upi', u, 'submitted');
exception when unique_violation then
  raise exception 'यह UTR पहले ही जमा हो चुका है।';
end; $$;

-- member: see own payment history (no personal data of others)
create or replace function public.member_payments(p_mobile text, p_reg_no text)
returns table(amount integer, status text, period_end date, created_at timestamptz)
language sql stable security definer set search_path = public as $$
  select p.amount, p.status, p.period_end, p.created_at
  from public.library_payments p
  where p.registration_id = public.library_find_member(p_mobile, p_reg_no)
  order by p.created_at desc limit 12;
$$;
grant execute on function public.member_submit_payment(text, text, text) to anon, authenticated;
grant execute on function public.member_payments(text, text) to anon, authenticated;

-- admin: verify (or reject) a submitted payment. First verified payment also activates a pending registration.
create or replace function public.admin_verify_payment(
  p_payment_id uuid, p_approve boolean, p_months integer default 1, p_amount integer default null)
returns void language plpgsql security definer set search_path = public as $$
declare pay public.library_payments%rowtype; start_d date; m integer := coalesce(p_months, 1);
begin
  if auth.uid() is null or not public.is_library_admin() then raise exception 'Library admin access required'; end if;
  select * into pay from public.library_payments where id = p_payment_id for update;
  if not found then raise exception 'Payment not found'; end if;
  if pay.status <> 'submitted' then raise exception 'Only submitted payments can be verified'; end if;
  if not p_approve then
    update public.library_payments set status = 'rejected', verified_by = auth.uid(), verified_at = now() where id = pay.id;
    return;
  end if;
  start_d := public.library_next_period_start(pay.registration_id);
  update public.library_payments set status = 'verified', amount = coalesce(p_amount, amount), months = m,
    period_start = start_d, period_end = (start_d + make_interval(months => m))::date - 1,
    verified_by = auth.uid(), verified_at = now() where id = pay.id;
  update public.library_registrations set status = 'active' where id = pay.registration_id and status = 'pending';
end; $$;

-- admin: record a payment received directly (cash / UPI seen in own app)
create or replace function public.admin_record_payment(
  p_registration_id uuid, p_amount integer, p_method text, p_utr text, p_months integer, p_note text)
returns uuid language plpgsql security definer set search_path = public as $$
declare start_d date; m integer := coalesce(p_months, 1); new_id uuid; st text;
begin
  if auth.uid() is null or not public.is_library_admin() then raise exception 'Library admin access required'; end if;
  select status into st from public.library_registrations where id = p_registration_id for update;
  if not found then raise exception 'Registration not found'; end if;
  if st not in ('pending', 'active') then raise exception 'Cancelled membership par payment darj nahi ho sakta'; end if;
  start_d := public.library_next_period_start(p_registration_id);
  insert into public.library_payments (registration_id, amount, method, utr, status, months, period_start, period_end, note, verified_by, verified_at)
  values (p_registration_id, p_amount, coalesce(nullif(p_method, ''), 'cash'), nullif(upper(trim(coalesce(p_utr, ''))), ''), 'verified', m,
          start_d, (start_d + make_interval(months => m))::date - 1, nullif(trim(coalesce(p_note, '')), ''), auth.uid(), now())
  returning id into new_id;
  update public.library_registrations set status = 'active' where id = p_registration_id and status = 'pending';
  return new_id;
exception when unique_violation then
  raise exception 'यह UTR पहले ही दर्ज है।';
end; $$;
revoke all on function public.admin_verify_payment(uuid, boolean, integer, integer) from public, anon;
revoke all on function public.admin_record_payment(uuid, integer, text, text, integer, text) from public, anon;
grant execute on function public.admin_verify_payment(uuid, boolean, integer, integer) to authenticated;
grant execute on function public.admin_record_payment(uuid, integer, text, text, integer, text) to authenticated;
''')

# ---------- Config ----------
cfg = ROOT / 'src' / 'libraryConfig.js'
ct = cfg.read_text(encoding='utf-8')
if 'LIBRARY_FEE' not in ct:
    cfg.write_text(ct.rstrip('\n') + r'''

// Fee / UPI (fee badalni ho to SQL ke member_submit_payment mein bhi 450 badalna)
export const LIBRARY_FEE = 450;
export const UPI_ID = 'shokysoni@ybl';
export const UPI_PAYEE = 'Shree Ji Library';
''', encoding='utf-8')
    print('patched src/libraryConfig.js')

# ---------- PayBox ----------
w('src/PayBox.jsx', r'''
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
''')

# ---------- MemberLogin (full rewrite, now with payments) ----------
w('src/MemberLogin.jsx', r'''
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
      const m = { ...row, reg_no: regNo.trim().toUpperCase(), mobile: mobile.trim() };
      localStorage.setItem(KEY, JSON.stringify(m)); setMember(m);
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
      {member.mobile ? <PayBox mobile={member.mobile} regNo={member.reg_no} onDone={() => refresh(member)} /> : <p>भुगतान के लिए एक बार लॉगआउट करके फिर लॉगिन करें।</p>}
      {pays.length > 0 && <div className="pay-history"><h3>भुगतान इतिहास</h3>{pays.map((p, i) => <div key={i}><span>{new Date(p.created_at).toLocaleDateString('en-IN')}</span><b>₹{p.amount}</b><span>{PAY[p.status] || p.status}{p.period_end ? ` · ${p.period_end} तक` : ''}</span></div>)}</div>}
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
''', backup=True)

# ---------- Admin payments component ----------
w('src/AdminPayments.jsx', r'''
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
    const { data, error: err } = await supabase.from('library_payments')
      .select('id,amount,method,utr,status,months,period_start,period_end,note,created_at')
      .eq('registration_id', record.id).order('created_at', { ascending: false });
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
  const paidTill = rows.filter(r => r.status === 'verified' && r.period_end).map(r => r.period_end).sort().pop();

  return <div className="seat-payments">
    <h4>फीस भुगतान · अभी जमा: <b>{paidTill ? `${paidTill} तक` : 'कुछ नहीं'}</b></h4>
    {rows.length === 0 ? <p className="pay-hint">अभी कोई पेमेंट दर्ज नहीं है।</p> : <div className="pay-history">{rows.map(r => <div key={r.id}>
      <span>{new Date(r.created_at).toLocaleDateString('en-IN')}</span><b>₹{r.amount} · {r.method.toUpperCase()}</b>
      <span>{ST[r.status]}{r.utr ? ` · UTR ${r.utr}` : ''}{r.period_end ? ` · ${r.period_end} तक` : ''}</span>
      {r.status === 'submitted' && <span className="seat-actions"><button type="button" className="booking-print" disabled={busy} onClick={() => verify(r, true)}>✓ स्वीकार (1 महीना)</button><button type="button" className="booking-print" disabled={busy} onClick={() => verify(r, false)}>✕ अस्वीकार</button></span>}
    </div>)}</div>}
    <form onSubmit={add} className="pay-form">
      <div className="booking-fields">
        <label>राशि (₹)<input name="amount" type="number" min="1" value={f.amount} onChange={set} required /></label>
        <label>तरीका<select name="method" value={f.method} onChange={set}><option value="cash">Cash</option><option value="upi">UPI</option><option value="other">Other</option></select></label>
        <label>कितने महीने<select name="months" value={f.months} onChange={set}>{[1, 2, 3, 4, 5, 6, 12].map(m => <option key={m}>{m}</option>)}</select></label>
        <label>UTR (UPI हो तो)<input name="utr" value={f.utr} onChange={set} maxLength="30" /></label>
        <label className="booking-field-wide">नोट<input name="note" value={f.note} onChange={set} maxLength="200" /></label>
      </div>
      <button className="booking-print" type="submit" disabled={busy}>पेमेंट दर्ज करें</button>
    </form>
    {error && <div className="booking-error" role="alert">{error}</div>}
  </div>;
}
''')

# ---------- CSS ----------
css = ROOT / 'src' / 'admin-seat.css'
ctext = css.read_text(encoding='utf-8') if css.exists() else ''
if '.pay-box' not in ctext:
    css.write_text(ctext.rstrip('\n') + r'''

.pay-box{margin:16px 0;padding:14px;border:2px dashed #b3202e;border-radius:14px}
.pay-box h3{margin:0 0 10px}
.pay-actions,.seat-payments .seat-actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
a.booking-submit{display:inline-block;text-align:center;text-decoration:none}
.pay-hint{font-size:13px;opacity:.8;overflow-wrap:anywhere}
.pay-form{display:grid;gap:10px;margin-top:10px}
.pay-history{display:grid;gap:8px;margin:10px 0}
.pay-history>div{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;padding:8px 10px;border-radius:10px;background:rgba(128,128,128,.12);font-size:14px}
.seat-payments{margin-top:18px;padding-top:12px;border-top:1px solid rgba(128,128,128,.35)}
''', encoding='utf-8')
    print('patched src/admin-seat.css')

# ---------- Wire into Registration / AdminSeatPanel / Admin ----------
patch('src/Registration.jsx', "import LibraryBrand from './LibraryBrand.jsx';",
      "import LibraryBrand from './LibraryBrand.jsx';\nimport PayBox from './PayBox.jsx';", "import PayBox")
patch('src/Registration.jsx', '<div className="booking-terms">',
      '{receipt && <PayBox mobile={form.mobile} regNo={receipt.registration_no} />}\n      <div className="booking-terms">', '<PayBox mobile')

S = 'src/AdminSeatPanel.jsx'
patch(S, "import './admin-seat.css';", "import AdminPayments from './AdminPayments.jsx';\nimport './admin-seat.css';", 'AdminPayments from')
patch(S, "onChanged, onToggleSeat, onAction })", "onChanged, onToggleSeat, onAction, onRefresh })", 'onAction, onRefresh')
patch(S, "    </form>\n  </div>;", "    </form>\n    {record && <AdminPayments record={record} onRefresh={onRefresh || (() => {})} />}\n  </div>;", '<AdminPayments record')
patch('src/Admin.jsx', "onToggleSeat={changeSeat} onAction={registrationAction} />;",
      "onToggleSeat={changeSeat} onAction={registrationAction} onRefresh={loadData} />;", 'onRefresh={loadData}')

print('\nDONE. 1) payments SQL Supabase SQL Editor mein run karo  2) npm run build  3) git push')
