// Focus sounds and the phase-change beep, generated in the browser (no audio files needed).
let ctx = null;
function ac() {
  if (!ctx) { const A = window.AudioContext || window.webkitAudioContext; if (!A) return null; ctx = new A(); }
  if (ctx.state === 'suspended') ctx.resume();
  return ctx;
}
export function beep() {
  const c = ac();
  if (!c) return;
  [0, 0.28].forEach((d) => {
    const o = c.createOscillator(); const g = c.createGain();
    o.type = 'sine'; o.frequency.value = 880;
    g.gain.setValueAtTime(0.0001, c.currentTime + d);
    g.gain.exponentialRampToValueAtTime(0.25, c.currentTime + d + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + d + 0.22);
    o.connect(g); g.connect(c.destination);
    o.start(c.currentTime + d); o.stop(c.currentTime + d + 0.25);
  });
}
export function startNoise(type, volume) {
  const c = ac();
  if (!c) return null;
  const len = c.sampleRate * 2;
  const buf = c.createBuffer(1, len, c.sampleRate);
  const d = buf.getChannelData(0);
  let last = 0;
  for (let i = 0; i < len; i++) {
    const white = Math.random() * 2 - 1;
    if (type === 'brown') { last = (last + 0.02 * white) / 1.02; d[i] = last * 3.5; } else d[i] = white * 0.5;
  }
  const src = c.createBufferSource(); src.buffer = buf; src.loop = true;
  const gain = c.createGain(); gain.gain.value = volume;
  let node = src;
  if (type === 'rain') {
    const hp = c.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = 900;
    const lp = c.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 7000;
    node.connect(hp); hp.connect(lp); node = lp;
  }
  node.connect(gain); gain.connect(c.destination); src.start();
  return { stop() { try { src.stop(); } catch (e) { /* ignore */ } gain.disconnect(); }, setVolume(v) { gain.gain.value = v; } };
}
