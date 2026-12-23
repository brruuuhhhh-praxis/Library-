#!/usr/bin/env python3
"""Shree Ji Library patch: admin can add/edit who sits on each seat (name, address, etc.).
Run from project root:  python apply_admin_seat_manager.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
if not (ROOT / 'src' / 'Admin.jsx').exists():
    sys.exit('Project folder (~/shri-shyam-library) ke andar chalao.')

def w(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def patch(path, old, new, marker):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    shutil.copy(p, str(p) + '.before-seat-manager')
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

# ---------- SQL ----------
w('supabase/migrations/202612190002_admin_seat_manager.sql', r'''
-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
-- Also adds the "extra" column the new registration form needs.
alter table public.library_registrations
  add column if not exists extra jsonb not null default '{}'::jsonb;

-- Admin may enter old members with partial details.
alter table public.library_registrations
  alter column date_of_birth drop not null,
  alter column father_name drop not null,
  alter column emergency_contact drop not null;

create or replace function public.admin_add_seat_member(
  p_seat_no integer, p_full_name text, p_father_name text, p_date_of_birth date,
  p_mobile text, p_alternate_mobile text, p_address text, p_emergency_contact text,
  p_id_type text, p_joining_date date, p_note text)
returns uuid language plpgsql security definer set search_path = public as $$
declare s_status text; new_id uuid;
begin
  if auth.uid() is null or not public.is_library_admin() then
    raise exception 'Library admin access required';
  end if;
  select status into s_status from public.library_seats where seat_no = p_seat_no for update;
  if not found then raise exception 'Seat not found'; end if;
  if exists (select 1 from public.library_registrations
              where seat_no = p_seat_no and status in ('pending','active')) then
    raise exception 'इस सीट पर पहले से सदस्य है। पहले उसे Edit या Cancel करें।';
  end if;
  update public.library_seats set status = 'available', updated_at = now() where seat_no = p_seat_no;
  insert into public.library_registrations
    (full_name, father_name, date_of_birth, mobile, alternate_mobile, address,
     emergency_contact, id_type, joining_date, seat_no, status, extra)
  values (trim(p_full_name), nullif(trim(coalesce(p_father_name,'')),''), p_date_of_birth,
     trim(p_mobile), nullif(trim(coalesce(p_alternate_mobile,'')),''), trim(p_address),
     nullif(trim(coalesce(p_emergency_contact,'')),''),
     coalesce(nullif(p_id_type,''),'Aadhaar Card'), coalesce(p_joining_date, current_date),
     p_seat_no, 'active',
     case when nullif(trim(coalesce(p_note,'')),'') is null then '{}'::jsonb
          else jsonb_build_object('admin_note', trim(p_note)) end)
  returning id into new_id;
  insert into public.library_admin_audit_log (action, registration_id, seat_no, old_status, new_status)
  values ('seat_status_changed', new_id, p_seat_no, s_status, 'booked');
  return new_id;
end; $$;

create or replace function public.admin_update_library_registration(
  p_registration_id uuid, p_full_name text, p_father_name text, p_date_of_birth date,
  p_mobile text, p_alternate_mobile text, p_address text, p_emergency_contact text,
  p_id_type text, p_joining_date date, p_note text)
returns void language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null or not public.is_library_admin() then
    raise exception 'Library admin access required';
  end if;
  update public.library_registrations set
    full_name = trim(p_full_name),
    father_name = nullif(trim(coalesce(p_father_name,'')),''),
    date_of_birth = p_date_of_birth,
    mobile = trim(p_mobile),
    alternate_mobile = nullif(trim(coalesce(p_alternate_mobile,'')),''),
    address = trim(p_address),
    emergency_contact = nullif(trim(coalesce(p_emergency_contact,'')),''),
    id_type = coalesce(nullif(p_id_type,''), id_type),
    joining_date = coalesce(p_joining_date, joining_date),
    extra = case when nullif(trim(coalesce(p_note,'')),'') is null then coalesce(extra,'{}'::jsonb) - 'admin_note'
                 else coalesce(extra,'{}'::jsonb) || jsonb_build_object('admin_note', trim(p_note)) end
  where id = p_registration_id and status in ('pending','active');
  if not found then raise exception 'Active/pending registration not found'; end if;
end; $$;

revoke all on function public.admin_add_seat_member(integer,text,text,date,text,text,text,text,text,date,text) from public, anon;
revoke all on function public.admin_update_library_registration(uuid,text,text,date,text,text,text,text,text,date,text) from public, anon;
grant execute on function public.admin_add_seat_member(integer,text,text,date,text,text,text,text,text,date,text) to authenticated;
grant execute on function public.admin_update_library_registration(uuid,text,text,date,text,text,text,text,text,date,text) to authenticated;
''')

# ---------- CSS ----------
w('src/admin-seat.css', r'''
.seat-panel{border:2px solid #b3202e}
.seat-panel-head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.seat-panel-head button.close{background:none;border:0;cursor:pointer;color:inherit}
.seat-panel .seat-meta{display:flex;flex-wrap:wrap;gap:8px 16px;margin:8px 0 12px;font-size:14px}
.seat-panel .seat-note{padding:10px 12px;border-radius:10px;background:rgba(179,32,46,.08);margin-bottom:12px;font-size:14px}
.seat-panel .seat-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
''')

# ---------- Panel component ----------
w('src/AdminSeatPanel.jsx', r'''
import React, { useState } from 'react';
import { X } from 'lucide-react';
import { supabase } from './lib/supabase.js';
import { getISTDate } from './lib/dateUtils.js';
import './admin-seat.css';

const ID_TYPES = ['Aadhaar Card', 'Voter ID', 'PAN Card', 'Driving Licence', 'Other Government ID'];
const nz = (v) => (String(v ?? '').trim() || null);

export default function AdminSeatPanel({ seat, record, busy, onClose, onChanged, onToggleSeat, onAction }) {
  const [f, setF] = useState(() => ({
    full_name: record?.full_name || '', father_name: record?.father_name || '', date_of_birth: record?.date_of_birth || '',
    mobile: record?.mobile || '', alternate_mobile: record?.alternate_mobile || '', emergency_contact: record?.emergency_contact || '',
    address: record?.address || '', id_type: record?.id_type || ID_TYPES[0], joining_date: record?.joining_date || getISTDate(),
    note: record?.extra?.admin_note || '',
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const set = (e) => setF(p => ({ ...p, [e.target.name]: e.target.value }));
  const regNo = record ? `SS-${String(record.created_at || '').slice(0, 4)}-${String(record.id).replaceAll('-', '').slice(0, 8).toUpperCase()}` : '';

  async function save(e) {
    e.preventDefault(); setError('');
    if (f.full_name.trim().length < 2) return setError('नाम कम से कम 2 अक्षर का लिखें।');
    if (!/^[0-9+() -]{10,16}$/.test(f.mobile.trim())) return setError('मोबाइल नंबर 10 से 16 अंकों का हो।');
    if (f.address.trim().length < 8) return setError('पता कम से कम 8 अक्षर का लिखें।');
    setSaving(true);
    const args = {
      p_full_name: f.full_name, p_father_name: nz(f.father_name), p_date_of_birth: f.date_of_birth || null,
      p_mobile: f.mobile, p_alternate_mobile: nz(f.alternate_mobile), p_address: f.address,
      p_emergency_contact: nz(f.emergency_contact), p_id_type: f.id_type, p_joining_date: f.joining_date || null, p_note: nz(f.note),
    };
    const { error: err } = record
      ? await supabase.rpc('admin_update_library_registration', { p_registration_id: record.id, ...args })
      : await supabase.rpc('admin_add_seat_member', { p_seat_no: seat.seat_no, ...args });
    setSaving(false);
    if (err) return setError(err.message || 'सेव नहीं हुआ।');
    onChanged();
  }

  return <div className="admin-panel seat-panel">
    <div className="seat-panel-head">
      <div><h3>सीट #{String(seat.seat_no).padStart(2, '0')} · {record ? 'सदस्य का विवरण सुधारें' : 'इस सीट पर सदस्य जोड़ें'}</h3>
        {record && <div className="seat-meta"><span>Registration No.: <b>{regNo}</b></span><span>स्थिति: <b>{record.status === 'active' ? 'सक्रिय' : 'लंबित'}</b></span></div>}</div>
      <button type="button" className="close" onClick={onClose} aria-label="बंद करें"><X size={20} /></button>
    </div>
    {!record && seat.status === 'booked' && <div className="seat-note">यह सीट अभी ब्लॉक है। सदस्य जोड़ते ही इस पर उसका नाम दर्ज हो जाएगा।</div>}
    <form onSubmit={save}>
      <div className="booking-fields">
        <label>पूरा नाम *<input name="full_name" value={f.full_name} onChange={set} required maxLength="100" /></label>
        <label>पिता / अभिभावक का नाम<input name="father_name" value={f.father_name} onChange={set} maxLength="100" /></label>
        <label>मोबाइल नंबर *<input name="mobile" type="tel" value={f.mobile} onChange={set} required maxLength="16" /></label>
        <label>वैकल्पिक मोबाइल<input name="alternate_mobile" type="tel" value={f.alternate_mobile} onChange={set} maxLength="16" /></label>
        <label>आपातकालीन नंबर<input name="emergency_contact" type="tel" value={f.emergency_contact} onChange={set} maxLength="16" /></label>
        <label>जन्मतिथि<input name="date_of_birth" type="date" value={f.date_of_birth} onChange={set} max={getISTDate()} /></label>
        <label className="booking-field-wide">पता *<textarea name="address" rows="3" value={f.address} onChange={set} required maxLength="500" /></label>
        <label>पहचान-पत्र का प्रकार<select name="id_type" value={f.id_type} onChange={set}>{ID_TYPES.map(t => <option key={t}>{t}</option>)}</select></label>
        <label>जॉइनिंग तारीख<input name="joining_date" type="date" value={f.joining_date} onChange={set} /></label>
        <label className="booking-field-wide">एडमिन नोट (सिर्फ आपको दिखेगा)<textarea name="note" rows="2" value={f.note} onChange={set} maxLength="300" placeholder="जैसे: फीस जमा, ID की कॉपी ली, शिफ्ट आदि" /></label>
      </div>
      {error && <div className="booking-error" role="alert">{error}</div>}
      <div className="seat-actions">
        <button className="booking-submit" type="submit" disabled={saving || busy}>{saving ? 'सेव हो रहा है…' : record ? 'बदलाव सेव करें' : 'सदस्य जोड़ें'}</button>
        {record?.status === 'pending' && <><button type="button" className="booking-print" disabled={busy} onClick={() => onAction(record, 'confirm')}>✓ Confirm</button><button type="button" className="booking-print" disabled={busy} onClick={() => onAction(record, 'reject')}>✕ Reject</button></>}
        {record?.status === 'active' && <button type="button" className="booking-print" disabled={busy} onClick={() => onAction(record, 'cancel')}>Membership रद्द करें (सीट खाली)</button>}
        {!record && <button type="button" className="booking-print" disabled={busy} onClick={() => onToggleSeat(seat)}>{seat.status === 'available' ? 'सीट ब्लॉक करें' : 'सीट खाली करें'}</button>}
      </div>
    </form>
  </div>;
}
''')

# ---------- Admin.jsx patches ----------
A = 'src/Admin.jsx'
patch(A, "import LibraryBrand from './LibraryBrand.jsx';",
"import LibraryBrand from './LibraryBrand.jsx';\nimport AdminSeatPanel from './AdminSeatPanel.jsx';", 'AdminSeatPanel')
patch(A, "  const [loading, setLoading] = useState(false);",
"  const [loading, setLoading] = useState(false);\n  const [selectedSeat, setSelectedSeat] = useState(null);", 'selectedSeat')
patch(A, "joining_date,seat_no,status,created_at'", "joining_date,seat_no,status,created_at,extra'", 'created_at,extra')
patch(A, "  const filtered = useMemo(() => {",
"""  const liveBySeat = useMemo(() => Object.fromEntries(registrations.filter(r => r.status === 'pending' || r.status === 'active').map(r => [r.seat_no, r])), [registrations]);

  const filtered = useMemo(() => {""", 'liveBySeat')
patch(A, "onClick={()=>changeSeat(seat)}", "onClick={()=>setSelectedSeat(seat.seat_no)}", 'setSelectedSeat(seat.seat_no)')
patch(A, "<small>{seat.status==='available'?'खाली · बुक करें':'बुक्ड · खाली करें'}</small>",
"<small>{liveBySeat[seat.seat_no] ? liveBySeat[seat.seat_no].full_name : seat.status==='available' ? 'खाली · सदस्य जोड़ें' : 'ब्लॉक · खोलें'}</small>", 'liveBySeat[seat.seat_no] ?')
patch(A, '<div className="admin-panel"><div className="admin-panel-head"><div><h3>रजिस्ट्रेशन रिकॉर्ड</h3>',
"""{selectedSeat != null && (() => {
        const seat = seats.find(s => s.seat_no === selectedSeat);
        if (!seat) return null;
        const record = liveBySeat[seat.seat_no];
        return <AdminSeatPanel key={`${seat.seat_no}:${record?.id || 'new'}`} seat={seat} record={record} busy={loading} onClose={() => setSelectedSeat(null)} onChanged={async () => { await loadData(); setSelectedSeat(null); }} onToggleSeat={changeSeat} onAction={registrationAction} />;
      })()}
      <div className="admin-panel"><div className="admin-panel-head"><div><h3>रजिस्ट्रेशन रिकॉर्ड</h3>""", '<AdminSeatPanel key=')

# ---------- Registration.jsx: show real error reason (temporary, for debugging) ----------
patch('src/Registration.jsx',
"'रजिस्ट्रेशन जमा नहीं हो पाया। कृपया जानकारी जाँचकर फिर प्रयास करें।'",
"`रजिस्ट्रेशन जमा नहीं हो पाया। कृपया जानकारी जाँचकर फिर प्रयास करें। (${insertError.message})`", 'insertError.message})`')

print('\nDONE. 1) SQL file Supabase SQL Editor mein run karo  2) npm run build  3) git push')
