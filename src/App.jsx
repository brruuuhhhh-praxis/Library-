import React, { lazy, Suspense, useEffect, useState } from 'react';
import Home from './Home.jsx';
import SiteHeader from './SiteHeader.jsx';
import SiteFooter from './SiteFooter.jsx';
import MemberGate from './MemberGate.jsx';
import HeroLetters from './HeroLetters.jsx';
const Registration = lazy(() => import('./Registration.jsx'));
const Admin = lazy(() => import('./Admin.jsx'));
const CurrentAffairs = lazy(() => import('./CurrentAffairs.jsx'));
const CurrentAffairsAdmin = lazy(() => import('./CurrentAffairsAdmin.jsx'));
const MemberLogin = lazy(() => import('./MemberLogin.jsx'));
const Reviews = lazy(() => import('./Reviews.jsx'));
const Issues = lazy(() => import('./Issues.jsx'));
const ArticlesAdmin = lazy(() => import('./ArticlesAdmin.jsx'));
const CaManual = lazy(() => import('./CaManual.jsx'));
const CaBulk = lazy(() => import('./CaBulk.jsx'));
const CaArticles = lazy(() => import('./CaArticles.jsx'));
const Mock = lazy(() => import('./Mock.jsx'));
const GroupStudy = lazy(() => import('./GroupStudy.jsx'));
const MockAdmin = lazy(() => import('./MockAdmin.jsx'));
import WhatsAppFollow from './WhatsAppFollow.jsx';

function RouteLoading() {
  return <main role="status" aria-live="polite" style={{ minHeight: '45vh', display: 'grid', placeItems: 'center', padding: '2rem', color: '#17263A' }}>पेज लोड हो रहा है…</main>;
}

function readRoute() {
  const route = window.location.hash.replace(/^#/, '') || '/';
  if (route.startsWith('/ca-admin')) return '/ca-admin';
  if (route.startsWith('/admin')) return '/admin';
  if (route.startsWith('/register')) return '/register';
  if (route.startsWith('/current-affairs')) return '/current-affairs';
  if (route.startsWith('/login')) return '/login';
  if (route.startsWith('/reviews')) return '/reviews';
  if (route.startsWith('/articles-admin')) return '/articles-admin';
  if (route.startsWith('/ca-manual')) return '/ca-manual';
  if (route.startsWith('/ca-bulk')) return '/ca-bulk';
  if (route.startsWith('/ca-articles')) return '/ca-articles';
  if (route.startsWith('/mock-admin')) return '/mock-admin';
  if (route.startsWith('/mock')) return '/mock';
  if (route.startsWith('/study')) return '/study';
  if (route.startsWith('/issues')) return '/issues';
  if (route.startsWith('/about')) return '/about';
  if (route.startsWith('/contact')) return '/contact';
  return '/';
}

// Website pehli baar khulne par hamesha Home dikhe; baaki pages sirf buttons se khulein.
// (Isi tab mein reload karne par user usi page par rehta hai.)
try {
  if (!sessionStorage.getItem('ss-started')) {
    sessionStorage.setItem('ss-started', '1');
    const first = window.location.hash.replace(/^#/, '');
    if (first && first !== '/' && !first.startsWith('/admin') && !first.startsWith('/ca-admin') && !first.startsWith('/issues') && !first.startsWith('/articles-admin') && !first.startsWith('/ca-manual') && !first.startsWith('/ca-bulk') && !first.startsWith('/ca-articles') && !first.startsWith('/mock') && !first.startsWith('/study')) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search + '#/');
    }
  }
} catch (e) { /* storage band ho to koi dikkat nahi */ }

function AppRoutes() {
  const [route, setRoute] = useState(readRoute);
  useEffect(() => {
    const update = () => setRoute(readRoute());
    window.addEventListener('hashchange', update);
    return () => window.removeEventListener('hashchange', update);
  }, []);
  const home = () => { window.location.hash = '/'; window.scrollTo({ top: 0, behavior: 'smooth' }); };
  if (route === '/register') return <><SiteHeader page="membership" /><Suspense fallback={<RouteLoading />}><Registration onHome={home} onAdmin={() => { window.location.hash = '/admin'; }} /></Suspense></>;
  if (route === '/admin') return <><SiteHeader page="admin" /><Suspense fallback={<RouteLoading />}><Admin onHome={home} onRegister={() => { window.location.hash = '/register'; }} /></Suspense></>;
  if (route === '/current-affairs') return <><SiteHeader page="current-affairs" /><Suspense fallback={<RouteLoading />}><MemberGate><CurrentAffairs onHome={home} /></MemberGate></Suspense></>;
  if (route === '/ca-admin') return <><SiteHeader page="current-affairs" /><Suspense fallback={<RouteLoading />}><CurrentAffairsAdmin onHome={home} /></Suspense></>;
  if (route === '/login') return <><SiteHeader page="login" /><Suspense fallback={<RouteLoading />}><MemberLogin onHome={home} /></Suspense></>;
  if (route === '/reviews') return <><SiteHeader page="reviews" /><Suspense fallback={<RouteLoading />}><Reviews onHome={home} /></Suspense></>;
  if (route === '/issues') return <><SiteHeader page="issues" /><Suspense fallback={<RouteLoading />}><MemberGate><Issues /></MemberGate></Suspense></>;
  if (route === '/study') return <Suspense fallback={<RouteLoading />}><GroupStudy /></Suspense>;
  if (route === '/mock-admin') return <><SiteHeader page="admin" /><Suspense fallback={<RouteLoading />}><MockAdmin onHome={home} /></Suspense></>;
  if (route === '/mock') return <><SiteHeader page="mock" /><Suspense fallback={<RouteLoading />}><Mock /></Suspense></>;
  if (route === '/ca-bulk') return <><SiteHeader page="admin" /><Suspense fallback={<RouteLoading />}><CaBulk onHome={home} /></Suspense></>;
  if (route === '/ca-articles') return <><SiteHeader page="current-affairs" /><Suspense fallback={<RouteLoading />}><MemberGate><CaArticles standalone /></MemberGate></Suspense></>;
  if (route === '/ca-manual') return <><SiteHeader page="admin" /><Suspense fallback={<RouteLoading />}><CaManual onHome={home} /></Suspense></>;
  if (route === '/articles-admin') return <><SiteHeader page="admin" /><Suspense fallback={<RouteLoading />}><ArticlesAdmin onHome={home} /></Suspense></>;
  if (route === '/about') return <><SiteHeader page="about" /><Home page="about" /></>;
  if (route === '/contact') return <><SiteHeader page="contact" /><Home page="contact" /></>;
  return <><SiteHeader page="home" /><Home page="home" /><HeroLetters /></>;
}

export default function App() {
  return <><AppRoutes /><SiteFooter /><WhatsAppFollow /></>;
}
