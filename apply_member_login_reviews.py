#!/usr/bin/env python3
"""Shree Ji Library patch: Member login + Reviews/Feedback + WhatsApp channel + extra registration fields.
Run from project root:  python apply_member_login_reviews.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
if not (ROOT / 'src' / 'App.jsx').exists():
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
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:60]!r}')
    shutil.copy(p, str(p) + '.before-member-login')
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

# ---------- 1. SQL ----------
w('supabase/migrations/202612190001_member_login_reviews.sql', r'''
-- Run this once in Supabase Dashboard > SQL Editor.
-- 1) Future-proof registration: any new form field is stored in "extra" (no more DB changes).
alter table public.library_registrations
  add column if not exists extra jsonb not null default '{}'::jsonb;

-- 2) Member login: mobile + Registration Number (last 8 characters). Returns only safe fields.
create or replace function public.member_login(p_mobile text, p_reg_no text)
returns table(id uuid, full_name text, seat_no int, status text, joining_date date)
language sql security definer set search_path = public as $$
  select r.id, r.full_name, r.seat_no::int, r.status::text, r.joining_date
  from public.library_registrations r
  where right(regexp_replace(r.mobile, '\D', '', 'g'), 10) = right(regexp_replace(p_mobile, '\D', '', 'g'), 10)
    and upper(substr(replace(r.id::text, '-', ''), 1, 8)) = upper(right(trim(p_reg_no), 8))
  limit 1;
$$;
grant execute on function public.member_login(text, text) to anon, authenticated;

-- 3) Reviews (public after approval) and private feedback.
create table if not exists public.library_reviews (
  id uuid primary key default gen_random_uuid(),
  registration_id uuid references public.library_registrations(id) on delete set null,
  display_name text not null check (char_length(display_name) between 2 and 60),
  kind text not null default 'review' check (kind in ('review', 'feedback')),
  rating int check (rating between 1 and 5),
  comment text not null check (char_length(comment) between 3 and 600),
  is_approved boolean not null default false,
  created_at timestamptz not null default now()
);
alter table public.library_reviews enable row level security;
drop policy if exists "anyone can submit review" on public.library_reviews;
create policy "anyone can submit review" on public.library_reviews
  for insert to anon, authenticated with check (is_approved = false);
drop policy if exists "approved reviews are public" on public.library_reviews;
create policy "approved reviews are public" on public.library_reviews
  for select to anon, authenticated using (is_approved = true and kind = 'review');
-- Approve / delete reviews: Supabase Dashboard > Table Editor > library_reviews > tick is_approved.
''')

# ---------- 2. Config ----------
cfg = ROOT / 'src' / 'libraryConfig.js'
ct = cfg.read_text(encoding='utf-8')
if 'WHATSAPP_CHANNEL_URL' not in ct:
    cfg.write_text(ct.rstrip('\n') + r'''

// WhatsApp channel (floating button on every page)
export const WHATSAPP_CHANNEL_URL = 'https://whatsapp.com/channel/0029VbEFugm3mFY9avZTje0k';

// Registration form ke naye fields yahin jodo - koi aur file / database change nahi.
// type: text | tel | date | select | textarea.  Data library_registrations.extra mein jata hai.
export const REGISTRATION_EXTRA_FIELDS = [
  { name: 'target_exam', label: 'तैयारी / कोर्स', type: 'select', required: false, options: ['UPSC', 'RAS / RPSC', 'SSC', 'Banking', 'Railway', 'Police / Army', 'School / College', 'अन्य'] },
  // { name: 'whatsapp', label: 'WhatsApp नंबर', type: 'tel', required: false },
];
''', encoding='utf-8')
    print('patched src/libraryConfig.js')

# ---------- 3. Components ----------
w('src/WhatsAppFollow.jsx', r'''
import React from 'react';
import { MessageCircle } from 'lucide-react';
import { WHATSAPP_CHANNEL_URL } from './libraryConfig.js';
import './member.css';

export default function WhatsAppFollow() {
  return <a className="wa-follow" href={WHATSAPP_CHANNEL_URL} target="_blank" rel="noopener noreferrer" aria-label="Follow the Shree Ji Library channel on WhatsApp">
    <MessageCircle size={20} aria-hidden="true" /><span>Follow the Shree Ji Library channel on WhatsApp</span>
  </a>;
}
''')

w('src/MemberLogin.jsx', r'''
import React, { useState } from 'react';
import { ArrowLeft, LogOut } from 'lucide-react';
import { isSupabaseConfigured, supabase } from './lib/supabase.js';
import './Booking.css';
import './member.css';

const KEY = 'ss-member';
export function getMember() { try { return JSON.parse(localStorage.getItem(KEY) || 'null'); } catch { return null; } }
function validTill(iso) {
  if (!iso) return '';
  const [y, m, d] = iso.split('-').map(Number);
  const t = new Date(y, m, Math.min(d, new Date(y, m + 1, 0).getDate()));
  t.setDate(t.getDate() - 1);
  return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')}`;
}
const STATUS = { pending: 'रजिस्ट्रेशन प्राप्त · भुगतान / सत्यापन बाकी' };

export default function MemberLogin({ onHome }) {
  const [member, setMember] = useState(getMember);
  const [mobile, setMobile] = useState('');
  const [regNo, setRegNo] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function login(e) {
    e.preventDefault(); setError('');
    if (!isSupabaseConfigured || !supabase) { setError('लॉगिन अभी चालू नहीं है।'); return; }
    setBusy(true);
    try {
      const { data, error: err } = await supabase.rpc('member_login', { p_mobile: mobile, p_reg_no: regNo });
      if (err) throw err;
      const row = Array.isArray(data) ? data[0] : data;
      if (!row) { setError('मोबाइल नंबर या Registration Number गलत है। फॉर्म / ID Card पर लिखा नंबर देखें।'); return; }
      const m = { ...row, reg_no: regNo.trim().toUpperCase() };
      localStorage.setItem(KEY, JSON.stringify(m)); setMember(m);
    } catch { setError('लॉगिन नहीं हो पाया। इंटरनेट जाँचकर फिर प्रयास करें।'); }
    finally { setBusy(false); }
  }
  function logout() { localStorage.removeItem(KEY); setMember(null); }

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
        <div><span>इस महीने की वैधता</span><b>{validTill(member.joining_date) || '—'} तक</b></div>
      </div>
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
''')

w('src/Reviews.jsx', r'''
import React, { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Star } from 'lucide-react';
import { isSupabaseConfigured, supabase } from './lib/supabase.js';
import { getMember } from './MemberLogin.jsx';
import './Booking.css';
import './member.css';

function Stars({ value, onChange }) {
  return <span className="rv-stars" role={onChange ? 'radiogroup' : 'img'} aria-label={`${value} / 5`}>
    {[1, 2, 3, 4, 5].map(n => onChange
      ? <button type="button" key={n} onClick={() => onChange(n)} aria-label={`${n} star`} aria-pressed={value === n}><Star size={26} className={n <= value ? 'on' : ''} /></button>
      : <Star key={n} size={16} className={n <= value ? 'on' : ''} />)}
  </span>;
}

export default function Reviews({ onHome }) {
  const member = getMember();
  const [list, setList] = useState([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({ display_name: member?.full_name || '', kind: 'review', rating: 5, comment: '' });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const avg = useMemo(() => list.length ? (list.reduce((s, r) => s + (r.rating || 0), 0) / list.length).toFixed(1) : null, [list]);

  useEffect(() => {
    (async () => {
      if (!isSupabaseConfigured || !supabase) { setLoading(false); return; }
      const { data } = await supabase.from('library_reviews').select('id,display_name,rating,comment,created_at').order('created_at', { ascending: false }).limit(50);
      setList(Array.isArray(data) ? data : []); setLoading(false);
    })();
  }, []);

  async function submit(e) {
    e.preventDefault(); setError(''); setMsg('');
    if (!isSupabaseConfigured || !supabase) { setError('अभी चालू नहीं है।'); return; }
    setBusy(true);
    const { error: err } = await supabase.from('library_reviews').insert({
      registration_id: member?.id || null, display_name: form.display_name.trim(), kind: form.kind,
      rating: form.kind === 'review' ? form.rating : null, comment: form.comment.trim(),
    });
    setBusy(false);
    if (err) { setError('जमा नहीं हो पाया। नाम (2+ अक्षर) और संदेश (3 से 600 अक्षर) जाँचें।'); return; }
    setForm(p => ({ ...p, comment: '' }));
    setMsg(form.kind === 'review' ? 'धन्यवाद! आपका रिव्यू एडमिन की जाँच के बाद वेबसाइट पर दिखेगा।' : 'धन्यवाद! आपका फीडबैक लाइब्रेरी तक पहुँच गया है।');
  }

  return <main className="booking-page">
    <header className="booking-topbar"><button type="button" className="booking-back" onClick={onHome}><ArrowLeft size={17} /> होमपेज</button></header>
    <section className="booking-hero"><h1>रिव्यू और फीडबैक</h1><p>{avg ? <>औसत रेटिंग <b>{avg}/5</b> · {list.length} रिव्यू</> : 'सदस्यों की राय यहाँ दिखेगी।'}</p></section>
    <form className="booking-form" onSubmit={submit}>
      <div className="booking-fields">
        <label>आपका नाम *<input value={form.display_name} onChange={e => setForm(p => ({ ...p, display_name: e.target.value }))} required minLength="2" maxLength="60" /></label>
        <label>प्रकार<select value={form.kind} onChange={e => setForm(p => ({ ...p, kind: e.target.value }))}><option value="review">रिव्यू (सबको दिखेगा)</option><option value="feedback">निजी फीडबैक / सुझाव (सिर्फ लाइब्रेरी को)</option></select></label>
        {form.kind === 'review' && <label className="booking-field-wide">रेटिंग<Stars value={form.rating} onChange={n => setForm(p => ({ ...p, rating: n }))} /></label>}
        <label className="booking-field-wide">आपका संदेश *<textarea rows="4" value={form.comment} onChange={e => setForm(p => ({ ...p, comment: e.target.value }))} required minLength="3" maxLength="600" placeholder="लाइब्रेरी का अनुभव, सुझाव या शिकायत लिखें" /></label>
      </div>
      {error && <div className="booking-error" role="alert">{error}</div>}
      {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
      <div className="booking-actions"><button className="booking-submit" type="submit" disabled={busy}>{busy ? 'भेजा जा रहा है…' : 'भेजें'}</button></div>
    </form>
    <section className="rv-list" aria-label="सदस्यों के रिव्यू">
      {loading ? <p>लोड हो रहा है…</p> : list.length === 0 ? <p>अभी कोई रिव्यू नहीं है। पहला रिव्यू आप लिखें।</p> :
        list.map(r => <article key={r.id} className="rv-item"><header><strong>{r.display_name}</strong><Stars value={r.rating || 0} /></header><p>{r.comment}</p></article>)}
    </section>
  </main>;
}
''')

w('src/member.css', r'''
.wa-follow{position:fixed;left:14px;bottom:14px;z-index:60;display:inline-flex;align-items:center;gap:8px;padding:10px 14px;border-radius:999px;background:#128c4a;color:#fff;font:600 13px/1.2 system-ui,sans-serif;text-decoration:none;box-shadow:0 6px 18px rgba(0,0,0,.28);max-width:calc(100vw - 28px)}
.wa-follow:hover,.wa-follow:focus-visible{background:#0f7a40;outline:2px solid #fff;outline-offset:2px}
@media (max-width:640px){.wa-follow span{display:none}.wa-follow{padding:12px}}
@media print{.wa-follow{display:none}}
.member-card h2{margin:0 0 12px}
.member-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:16px}
.member-grid span{display:block;font-size:12px;opacity:.7}
.member-grid b{display:block;margin-top:2px}
a.booking-submit{display:inline-block;text-align:center;text-decoration:none}
.rv-stars{display:inline-flex;gap:4px}
.rv-stars button{background:none;border:0;padding:2px;cursor:pointer;color:inherit}
.rv-stars svg{color:#9a9a9a}
.rv-stars svg.on{color:#f5a623;fill:#f5a623}
.rv-list{max-width:820px;margin:24px auto;padding:0 16px;display:grid;gap:12px}
.rv-item{border:1px solid rgba(128,128,128,.35);border-radius:12px;padding:14px;background:rgba(255,255,255,.06)}
.rv-item header{display:flex;justify-content:space-between;align-items:center;gap:10px}
.rv-item p{margin:8px 0 0;white-space:pre-wrap;overflow-wrap:anywhere}
''')

# ---------- 4. Patch App.jsx ----------
A = 'src/App.jsx'
patch(A, "const CurrentAffairsAdmin = lazy(() => import('./CurrentAffairsAdmin.jsx'));",
"""const CurrentAffairsAdmin = lazy(() => import('./CurrentAffairsAdmin.jsx'));
const MemberLogin = lazy(() => import('./MemberLogin.jsx'));
const Reviews = lazy(() => import('./Reviews.jsx'));
import WhatsAppFollow from './WhatsAppFollow.jsx';""", 'MemberLogin')
patch(A, "  if (route.startsWith('/about')) return '/about';",
"""  if (route.startsWith('/login')) return '/login';
  if (route.startsWith('/reviews')) return '/reviews';
  if (route.startsWith('/about')) return '/about';""", "startsWith('/login')")
patch(A, 'export default function App() {', 'function AppRoutes() {', 'function AppRoutes')
patch(A, "  if (route === '/about') return",
"""  if (route === '/login') return <><SiteHeader page="login" /><Suspense fallback={<RouteLoading />}><MemberLogin onHome={home} /></Suspense></>;
  if (route === '/reviews') return <><SiteHeader page="reviews" /><Suspense fallback={<RouteLoading />}><Reviews onHome={home} /></Suspense></>;
  if (route === '/about') return""", "route === '/login'")
ap = ROOT / A
at = ap.read_text(encoding='utf-8')
if 'export default function App' not in at:
    ap.write_text(at.rstrip('\n') + "\n\nexport default function App() {\n  return <><AppRoutes /><WhatsAppFollow /></>;\n}\n", encoding='utf-8')
    print('appended App wrapper')

# ---------- 5. Patch SiteHeader.jsx ----------
patch('src/SiteHeader.jsx',
"""<a className={page === 'contact' ? 'active' : ''} href="#/contact" onClick={closeMenu}>Contact Us</a>""",
"""<a className={page === 'reviews' ? 'active' : ''} href="#/reviews" onClick={closeMenu}>Reviews</a>
          <a className={page === 'contact' ? 'active' : ''} href="#/contact" onClick={closeMenu}>Contact Us</a>
          <a className={page === 'login' ? 'active' : ''} href="#/login" onClick={closeMenu}>Member Login</a>""", 'href="#/reviews"')

# ---------- 6. Patch Registration.jsx (config-driven extra fields) ----------
R = 'src/Registration.jsx'
patch(R, "import { LIBRARY_NAME, LIBRARY_NAME_EN, LIBRARY_TAGLINE } from './libraryConfig.js';",
"import { LIBRARY_NAME, LIBRARY_NAME_EN, LIBRARY_TAGLINE, REGISTRATION_EXTRA_FIELDS } from './libraryConfig.js';", 'REGISTRATION_EXTRA_FIELDS')
patch(R, "  const [form, setForm] = useState(blankForm);",
"  const [form, setForm] = useState(blankForm);\n  const [extra, setExtra] = useState({});", 'setExtra] = useState')
patch(R, "seat_no: Number(form.seat_no), status: 'pending' };",
"seat_no: Number(form.seat_no), status: 'pending', ...(REGISTRATION_EXTRA_FIELDS.length ? { extra } : {}) };", '...(REGISTRATION_EXTRA_FIELDS.length')
old_join = '<label>लाइब्रेरी जॉइन करने की तारीख *<input name="joining_date" type="date" value={form.joining_date} onChange={update} required/></label>'
new_extra = old_join + r'''
        {REGISTRATION_EXTRA_FIELDS.map(f => {
          const set = (e) => setExtra(p => ({ ...p, [f.name]: e.target.value }));
          const common = { value: extra[f.name] || '', onChange: set, required: Boolean(f.required), maxLength: f.maxLength || 200, placeholder: f.placeholder };
          return <label key={f.name} className={f.type === 'textarea' ? 'booking-field-wide' : ''}>{f.label}{f.required ? ' *' : ''}
            {f.type === 'select' ? <select value={common.value} onChange={set} required={common.required}><option value="">चुनें</option>{(f.options || []).map(o => <option key={o}>{o}</option>)}</select>
              : f.type === 'textarea' ? <textarea rows="3" {...common} /> : <input type={f.type || 'text'} {...common} />}</label>;
        })}'''
patch(R, old_join, new_extra, 'REGISTRATION_EXTRA_FIELDS.map')
patch(R, 'सीट भुगतान के बाद आवंटित होगी।</small>',
'सीट भुगतान के बाद आवंटित होगी। · सदस्य लॉगिन: मोबाइल नंबर + यही Registration Number।</small>', 'सदस्य लॉगिन: मोबाइल')

print('\nDONE. Ab: 1) SQL file Supabase SQL Editor mein run karo  2) npm run build')
