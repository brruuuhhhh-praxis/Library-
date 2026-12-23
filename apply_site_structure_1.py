#!/usr/bin/env python3
"""Shree Ji Library: site structure, step 1.
- src/siteNav.js : ONE place for menu items (header + footer both read it)
- SiteHeader     : 5 clear menu items (होम · समसामयिकी · मुद्दे · मेंबरशिप · संपर्क) + one button (सदस्य लॉगिन / मेरा खाता)
                   lock mark on members-only pages while the content is members-only
- SiteFooter     : same footer on current-affairs / issues / login / reviews pages (links, WhatsApp, admin)
Run from project root:  python apply_site_structure_1.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/App.jsx', 'src/SiteHeader.jsx', 'src/libraryConfig.js'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Project folder (~/shri-shyam-library) ke andar chalao.')
cfg = (ROOT / 'src/libraryConfig.js').read_text(encoding='utf-8')
for name in ('WHATSAPP_CHANNEL_URL', 'CONTENT_MEMBERS_ONLY', 'LIBRARY_TAGLINE'):
    if name not in cfg:
        sys.exit(f'libraryConfig.js mein {name} nahi mila. Pehle pichhle patch (member_login_reviews, ca_fix_gate_letters) chalao.')

def w(path, text, backup=False):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    bak = Path(str(p) + '.before-structure')
    if backup and p.exists() and not bak.exists():
        shutil.copy(p, bak)
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def patch(path, old, new, marker):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    bak = Path(str(p) + '.before-structure')
    if not bak.exists():
        shutil.copy(p, bak)
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

w('src/siteNav.js', r'''
// Menu ek hi jagah: yahan badalne se header aur footer dono badal jaate hain.
// gated: true => jab tak "सिर्फ सदस्यों के लिए" mode chalu hai, 🔒 dikhta hai.
export const NAV_MAIN = [
  { label: 'होम', href: '#/', page: 'home' },
  { label: 'समसामयिकी', href: '#/current-affairs', page: 'current-affairs', gated: true },
  { label: 'मुद्दे', href: '#/issues', page: 'issues', gated: true },
  { label: 'मेंबरशिप', href: '#/register', page: 'membership' },
  { label: 'संपर्क', href: '#/contact', page: 'contact' },
];

// Footer ke "और" wale links
export const NAV_MORE = [
  { label: 'हमारे बारे में', href: '#/about' },
  { label: 'रिव्यू और फीडबैक', href: '#/reviews' },
  { label: 'सदस्य लॉगिन', href: '#/login' },
  { label: 'एडमिन', href: '#/admin' },
];
''')

w('src/SiteHeader.jsx', r'''
import React, { useEffect, useState } from 'react';
import { ArrowRight, Menu, Sparkles, X } from 'lucide-react';
import { NAV_MAIN } from './siteNav.js';
import { CONTENT_MEMBERS_ONLY } from './libraryConfig.js';
import './Home.css';

function memberActive() {
  try { const m = JSON.parse(localStorage.getItem('ss-member') || 'null'); return Boolean(m && m.status === 'active'); } catch { return false; }
}

export default function SiteHeader({ page = 'home' }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [, refresh] = useState(0);
  useEffect(() => {
    const f = () => refresh((n) => n + 1);
    window.addEventListener('hashchange', f);
    window.addEventListener('storage', f);
    return () => { window.removeEventListener('hashchange', f); window.removeEventListener('storage', f); };
  }, []);
  const closeMenu = () => setMenuOpen(false);
  const member = memberActive();

  return (
    <header className="ss-navbar">
      <a className="ss-brand" href={import.meta.env.BASE_URL} aria-label="श्री जी लाइब्रेरी होम" onClick={closeMenu}>
        <span className="ss-brand-lockup" aria-label="श्री जी लाइब्रेरी">
          <span className="ss-brand-emblem"><span className="ss-brand-shri">श्री</span><Sparkles className="ss-brand-ai" size={13} aria-hidden="true" /></span>
          <span className="ss-brand-words"><strong><span>श्री जी</span> लाइब्रेरी</strong><small>A PLACE FOR FOCUSED MINDS · DEVOTION × AI</small></span>
        </span>
      </a>
      <button className="ss-menu-toggle" onClick={() => setMenuOpen(!menuOpen)} aria-label={menuOpen ? 'Close menu' : 'Open menu'}>
        {menuOpen ? <X size={23} /> : <Menu size={23} />}
      </button>
      <nav className={`ss-nav-links ${menuOpen ? 'is-open' : ''}`}>
        {NAV_MAIN.map((n) => (
          <a key={n.page} className={page === n.page ? 'active' : ''} href={n.href} onClick={closeMenu}>
            {n.label}{n.gated && CONTENT_MEMBERS_ONLY && !member ? ' 🔒' : ''}
          </a>
        ))}
        <a className="ss-nav-cta" href="#/login" onClick={closeMenu}>{member ? 'मेरा खाता' : 'सदस्य लॉगिन'} <ArrowRight size={16} /></a>
      </nav>
    </header>
  );
}
''', backup=True)

w('src/SiteFooter.jsx', r'''
import React, { useEffect, useState } from 'react';
import { MessageCircle } from 'lucide-react';
import { LIBRARY_NAME, LIBRARY_TAGLINE, WHATSAPP_CHANNEL_URL } from './libraryConfig.js';
import { NAV_MAIN, NAV_MORE } from './siteNav.js';
import './site-footer.css';

// Ye pages ka apna footer nahi hai, isliye yahan dikhta hai (Home/Registration/Admin ke apne footer hain).
const SHOW_ON = ['#/current-affairs', '#/issues', '#/ca-articles', '#/login', '#/reviews'];

export default function SiteFooter() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const f = () => setHash(window.location.hash);
    window.addEventListener('hashchange', f);
    return () => window.removeEventListener('hashchange', f);
  }, []);
  if (!SHOW_ON.some((p) => hash.startsWith(p))) return null;
  return (
    <footer className="ss-foot">
      <div className="ss-foot-brand"><strong>{LIBRARY_NAME}</strong><span>{LIBRARY_TAGLINE}</span></div>
      <nav className="ss-foot-links" aria-label="मुख्य लिंक">{NAV_MAIN.map((n) => <a key={n.page} href={n.href}>{n.label}</a>)}</nav>
      <nav className="ss-foot-links ss-foot-more" aria-label="अन्य लिंक">{NAV_MORE.map((n) => <a key={n.href} href={n.href}>{n.label}</a>)}</nav>
      <a className="ss-foot-wa" href={WHATSAPP_CHANNEL_URL} target="_blank" rel="noopener noreferrer"><MessageCircle size={16} /> WhatsApp चैनल</a>
      <small>© {new Date().getFullYear()} {LIBRARY_NAME}</small>
    </footer>
  );
}
''')

w('src/site-footer.css', r'''
.ss-foot{max-width:1100px;margin:36px auto 0;padding:26px 16px 96px;display:grid;gap:14px;color:#cfc6c6;border-top:1px solid rgba(255,255,255,.14);font-size:.95rem}
.ss-foot-brand{display:grid;gap:2px}
.ss-foot-brand strong{font-size:1.15rem;color:#fff}
.ss-foot-brand span{opacity:.7}
.ss-foot-links{display:flex;flex-wrap:wrap;gap:8px 18px}
.ss-foot-links a{color:#ffd9dc;text-decoration:none}
.ss-foot-links a:hover,.ss-foot-links a:focus-visible{text-decoration:underline}
.ss-foot-more a{opacity:.75;font-size:.9rem}
.ss-foot-wa{display:inline-flex;align-items:center;gap:6px;width:fit-content;padding:8px 14px;border-radius:999px;border:1px solid rgba(255,255,255,.3);color:#fff;text-decoration:none}
.ss-foot small{opacity:.6}
@media print{.ss-foot{display:none}}
''')

A = 'src/App.jsx'
patch(A, "import SiteHeader from './SiteHeader.jsx';", "import SiteHeader from './SiteHeader.jsx';\nimport SiteFooter from './SiteFooter.jsx';", 'import SiteFooter')
patch(A, "return <><AppRoutes /><WhatsAppFollow /></>;", "return <><AppRoutes /><SiteFooter /><WhatsAppFollow /></>;", '<SiteFooter />')

print('\nDONE. npm run build  &&  git add src && git commit -m "Site structure step 1: nav config, header, footer" && git push')
