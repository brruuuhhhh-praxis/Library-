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
