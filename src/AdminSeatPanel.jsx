import React, { useState } from 'react';
import { X } from 'lucide-react';
import { supabase } from './lib/supabase.js';
import { getISTDate } from './lib/dateUtils.js';
import AdminPayments from './AdminPayments.jsx';
import { approvalLink } from './whatsappMsg.js';
import './admin-seat.css';

const ID_TYPES = ['Aadhaar Card', 'Voter ID', 'PAN Card', 'Driving Licence', 'Other Government ID'];
const nz = (v) => (String(v ?? '').trim() || null);

export default function AdminSeatPanel({ seat, record, busy, onClose, onChanged, onToggleSeat, onAction, onRefresh }) {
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
        {record?.status === 'pending' && <><button type="button" className="booking-print" disabled={busy} onClick={() => onAction(record, 'confirm')}>✓ Accept (पेमेंट मिला)</button><button type="button" className="booking-print" disabled={busy} onClick={() => onAction(record, 'reject')}>✕ Reject</button></>}
        {record?.status === 'active' && <button type="button" className="booking-print" disabled={busy} onClick={() => onAction(record, 'cancel')}>Membership रद्द करें (सीट खाली)</button>}
        {record?.status === 'active' && <a className="booking-print" href={approvalLink(record)} target="_blank" rel="noopener noreferrer">WhatsApp संदेश भेजें</a>}
        {!record && <button type="button" className="booking-print" disabled={busy} onClick={() => onToggleSeat(seat)}>{seat.status === 'available' ? 'सीट ब्लॉक करें' : 'सीट खाली करें'}</button>}
      </div>
    </form>
    {record && <AdminPayments record={record} onRefresh={onRefresh || (() => {})} />}
  </div>;
}
