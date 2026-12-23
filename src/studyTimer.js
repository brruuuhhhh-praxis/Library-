// Shared timer maths. Every device computes the same phase from the server's start time.
export function computePhase(room, nowMs) {
  const f = room.focus_min * 60;
  const b = room.break_min * 60;
  const cyc = f + b;
  if (!room.running || !room.started_ms) return { phase: 'idle', remain: f, total: f, round: 0, frac: 0 };
  const el = Math.max(0, (nowMs - room.started_ms) / 1000);
  const pos = el % cyc;
  const focus = pos < f;
  const total = focus ? f : b;
  const remain = focus ? f - pos : cyc - pos;
  return { phase: focus ? 'focus' : 'break', remain, total, round: Math.floor(el / cyc) + 1, frac: 1 - remain / total };
}
export const mmss = (s) => {
  const t = Math.max(0, Math.ceil(s));
  return `${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`;
};
export const hm = (sec) => {
  const m = Math.floor((sec || 0) / 60);
  return m >= 60 ? `${Math.floor(m / 60)} घं ${m % 60} मि` : `${m} मि`;
};
