import { useEffect } from 'react';

const HINDI = 'अआइईउऊएऐओऔकखगघचछजझटठडढणतथदधनपफबभमयरलवशषसह';
const GLYPHS = [...HINDI, ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ', ...'abcdefghijklmnopqrstuvwxyz', ...'0123456789'];
const COLORS = ['255,92,104', '245,196,81', '255,255,255', '255,150,110'];
const HERO_SELECTORS = ['.ss-hero', '.hero', 'section[class*="hero"]', '[class*="hero"]', 'main > section'];

// Floating, slowly spinning letters (क ख ग.. A B C.. a b c.. 0 1 2..) behind the home hero section.
export default function HeroLetters() {
  useEffect(() => {
    let raf = 0; let finder = 0; let canvas = null; let hero = null; let ro = null; let io = null;
    let ctx = null; let w = 0; let h = 0; let dpr = 1; let last = 0; let visible = true; let letters = []; let font = 'sans-serif';
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const pick = (a) => a[Math.floor(Math.random() * a.length)];
    const make = (spread) => ({
      ch: pick(GLYPHS), x: Math.random() * w, y: spread ? Math.random() * h : h + 40, size: 16 + Math.random() * 34,
      vx: (Math.random() - 0.5) * 0.25, vy: -(0.12 + Math.random() * 0.4), rot: Math.random() * Math.PI * 2,
      vr: (Math.random() - 0.5) * 0.025, a: 0.10 + Math.random() * 0.2, c: pick(COLORS),
    });

    function resize() {
      if (!hero || !canvas) return;
      w = hero.clientWidth; h = hero.clientHeight; dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.round(w * dpr)); canvas.height = Math.max(1, Math.round(h * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const want = Math.max(24, Math.min(70, Math.round((w * h) / 14000)));
      while (letters.length < want) letters.push(make(true));
      letters.length = want;
      if (reduce) draw(0, true);
    }
    function draw(t, still) {
      ctx.clearRect(0, 0, w, h);
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      for (const l of letters) {
        if (!still) {
          l.x += l.vx; l.y += l.vy; l.rot += l.vr;
          if (l.y < -50) Object.assign(l, make(false), { x: Math.random() * w });
          if (l.x < -50) l.x = w + 40; else if (l.x > w + 50) l.x = -40;
        }
        ctx.save(); ctx.translate(l.x, l.y); ctx.rotate(l.rot);
        ctx.fillStyle = `rgba(${l.c},${l.a})`; ctx.font = `${l.size}px ${font}`; ctx.fillText(l.ch, 0, 0); ctx.restore();
      }
    }
    function loop(t) {
      raf = requestAnimationFrame(loop);
      if (!visible || document.hidden || t - last < 33) return; // ~30 fps, paused when off-screen
      last = t; draw(t, false);
    }
    function attach(found) {
      hero = found;
      if (getComputedStyle(hero).position === 'static') hero.style.position = 'relative';
      canvas = document.createElement('canvas');
      canvas.setAttribute('aria-hidden', 'true');
      canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:1;';
      hero.appendChild(canvas);
      ctx = canvas.getContext('2d');
      font = `${getComputedStyle(hero).fontFamily || 'sans-serif'}, "Noto Sans Devanagari", sans-serif`;
      resize();
      ro = new ResizeObserver(resize); ro.observe(hero);
      io = new IntersectionObserver((e) => { visible = e[0].isIntersecting; }, { threshold: 0.01 }); io.observe(hero);
      if (!reduce) raf = requestAnimationFrame(loop);
    }

    let tries = 0;
    finder = window.setInterval(() => {
      tries += 1;
      for (const sel of HERO_SELECTORS) {
        const el = document.querySelector(sel);
        if (el && el.clientWidth > 150 && el.clientHeight > 150) { window.clearInterval(finder); attach(el); return; }
      }
      if (tries > 30) { window.clearInterval(finder); console.warn('HeroLetters: hero section nahi mili'); }
    }, 300);

    return () => {
      window.clearInterval(finder); cancelAnimationFrame(raf);
      if (ro) ro.disconnect(); if (io) io.disconnect();
      if (canvas && canvas.parentNode) canvas.parentNode.removeChild(canvas);
    };
  }, []);
  return null;
}
