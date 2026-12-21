import React, { useEffect, useState } from 'react';
import { supabase } from './lib/supabase.js';
import { CONTENT_MEMBERS_ONLY } from './libraryConfig.js';
import './ca-feed.css';

function memberActive() {
  try { const m = JSON.parse(localStorage.getItem('ss-member') || 'null'); return Boolean(m && m.status === 'active'); } catch { return false; }
}

export default function MemberGate({ children }) {
  const [ok, setOk] = useState(() => !CONTENT_MEMBERS_ONLY || memberActive());
  const [checking, setChecking] = useState(!ok);

  useEffect(() => {
    if (ok) return undefined;
    let alive = true;
    (supabase ? supabase.auth.getSession() : Promise.resolve({ data: {} })).then(({ data }) => {
      if (!alive) return;
      if (data && data.session) setOk(true); // admins can always see (for testing)
      setChecking(false);
    });
    return () => { alive = false; };
  }, [ok]);

  if (ok) return children;
  if (checking) return <main className="ca2"><p className="ca2-note">जाँच हो रही है…</p></main>;
  const goLogin = () => { try { sessionStorage.setItem('ss-after-login', window.location.hash || '#/'); } catch { /* ignore */ } window.location.hash = '/login'; };
  return <main className="ca2">
    <section className="ca2-head">
      <h1>सदस्यों के लिए</h1>
      <p>समसामयिकी और मुद्दे अभी केवल लाइब्रेरी के सदस्यों के लिए खुले हैं। देखने के लिए सदस्य लॉगिन करें (मोबाइल नंबर + Registration Number)।</p>
    </section>
    <div className="ca2-list"><article className="ca2-card">
      <p><button type="button" className="ca2-tag" style={{ cursor: 'pointer', fontSize: '1rem', padding: '10px 18px' }} onClick={goLogin}>सदस्य लॉगिन करें</button></p>
      <p>सदस्य नहीं हैं? <a href="#/register">रजिस्ट्रेशन करें</a></p>
    </article></div>
  </main>;
}
