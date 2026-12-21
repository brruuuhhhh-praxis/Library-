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
