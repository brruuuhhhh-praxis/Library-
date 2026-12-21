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
