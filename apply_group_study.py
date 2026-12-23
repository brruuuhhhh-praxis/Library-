#!/usr/bin/env python3
"""Shree Ji Library: GROUP STUDY.
- #/study            : lobby  (Open Study Hall, create a private room, join with a code)
- #/study/<CODE>     : full-screen room: shared timer ring (everyone sees the same countdown), study buddies with goals,
                       cheers, today's top-10 + streak, focus sounds, to-do, fullscreen + keep-screen-on, zen mode
- Members-only is enforced on the SERVER (every call verifies mobile + Registration No. of an ACTIVE member).
Run from project root:  python apply_group_study.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/App.jsx', 'src/MemberLogin.jsx'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Project folder (~/shri-shyam-library) ke andar chalao.')

def w(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def patch_any(path, cands, extra, marker, where='after', optional=False):
    p = ROOT / path
    if not p.exists():
        print('skip (missing file):', path); return
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    for old in cands:
        if t.count(old) == 1:
            b = Path(str(p) + '.before-study')
            if not b.exists():
                shutil.copy(p, b)
            p.write_text(t.replace(old, extra + old if where == 'before' else old + extra), encoding='utf-8')
            print('patched', path); return
    if optional:
        print('skip (anchor not found):', path); return
    sys.exit(f'ERROR {path}: anchor nahi mila -> {cands[0][:60]!r}')

# ================= SQL =================
w('supabase/migrations/202612190015_group_study.sql', r'''
-- Run in Supabase Dashboard > SQL Editor (safe to re-run). Run the 3 boxes one after another.

-- ===== BOX A: tables + open hall =====
create table if not exists public.study_rooms (
  id uuid primary key default gen_random_uuid(),
  code text not null unique check (code ~ '^[A-Z0-9]{4,8}$'),
  name text not null check (char_length(name) between 2 and 60),
  kind text not null default 'private' check (kind in ('hall', 'private')),
  host_registration uuid references public.library_registrations(id) on delete set null,
  focus_min integer not null default 25 check (focus_min between 5 and 180),
  break_min integer not null default 5 check (break_min between 1 and 60),
  running boolean not null default false,
  started_at timestamptz,
  created_at timestamptz not null default now()
);
create table if not exists public.study_members (
  room_id uuid not null references public.study_rooms(id) on delete cascade,
  registration_id uuid not null references public.library_registrations(id) on delete cascade,
  display_name text not null,
  goal text check (goal is null or char_length(goal) <= 80),
  status text not null default 'away' check (status in ('studying', 'break', 'away')),
  last_seen timestamptz not null default now(),
  joined_at timestamptz not null default now(),
  primary key (room_id, registration_id)
);
create table if not exists public.study_focus_daily (
  registration_id uuid not null references public.library_registrations(id) on delete cascade,
  day date not null,
  seconds integer not null default 0,
  primary key (registration_id, day)
);
create table if not exists public.study_cheers (
  id bigint generated always as identity primary key,
  room_id uuid not null references public.study_rooms(id) on delete cascade,
  registration_id uuid not null references public.library_registrations(id) on delete cascade,
  from_name text not null,
  emoji text not null,
  created_at timestamptz not null default now()
);
create index if not exists study_cheers_room_idx on public.study_cheers (room_id, created_at desc);

alter table public.study_rooms enable row level security;
alter table public.study_members enable row level security;
alter table public.study_focus_daily enable row level security;
alter table public.study_cheers enable row level security;
revoke all on public.study_rooms, public.study_members, public.study_focus_daily, public.study_cheers from public, anon, authenticated;

-- the always-on hall: a rolling 50/10 cycle that never needs a host
insert into public.study_rooms (code, name, kind, focus_min, break_min, running, started_at)
values ('HALL', 'ओपन स्टडी हॉल', 'hall', 50, 10, true, timestamptz '2026-01-01 00:00:00+05:30')
on conflict (code) do nothing;
notify pgrst, 'reload schema';

-- ===== BOX B: helpers + create / join / leave / control / cheer =====
create or replace function public.library_active_member(p_mobile text, p_reg_no text)
returns uuid language sql stable security definer set search_path = public as $$
  select r.id from public.library_registrations r
  where right(regexp_replace(r.mobile, '\D', '', 'g'), 10) = right(regexp_replace(p_mobile, '\D', '', 'g'), 10)
    and upper(substr(replace(r.id::text, '-', ''), 1, 8)) = upper(right(trim(p_reg_no), 8))
    and r.status = 'active'
  limit 1;
$$;
revoke all on function public.library_active_member(text, text) from public, anon, authenticated;

create or replace function public.gs_display_name(p_reg uuid)
returns text language sql stable security definer set search_path = public as $$
  select case when array_length(t.parts, 1) > 1
              then t.parts[1] || ' ' || upper(left(t.parts[array_length(t.parts, 1)], 1)) || '.'
              else t.parts[1] end
  from (select regexp_split_to_array(trim(full_name), '\s+') as parts
        from public.library_registrations where id = p_reg) t;
$$;
revoke all on function public.gs_display_name(uuid) from public, anon, authenticated;

create or replace function public.gs_create_room(p_mobile text, p_reg_no text, p_name text, p_focus integer, p_break integer)
returns text language plpgsql security definer set search_path = public as $$
declare rid uuid; v_code text; v_room uuid;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  if char_length(trim(coalesce(p_name, ''))) < 2 then raise exception 'रूम का नाम लिखें'; end if;
  if (select count(*) from public.study_rooms x where x.host_registration = rid and x.created_at > now() - interval '1 day') >= 5 then
    raise exception 'आज के लिए रूम की सीमा पूरी हो गई';
  end if;
  loop
    v_code := (select string_agg(substr('ABCDEFGHJKLMNPQRSTUVWXYZ23456789', 1 + floor(random() * 32)::int, 1), '') from generate_series(1, 6));
    exit when not exists (select 1 from public.study_rooms r2 where r2.code = v_code);
  end loop;
  insert into public.study_rooms (code, name, kind, host_registration, focus_min, break_min)
  values (v_code, left(trim(p_name), 60), 'private', rid,
          greatest(5, least(180, coalesce(p_focus, 25))), greatest(1, least(60, coalesce(p_break, 5))))
  returning id into v_room;
  insert into public.study_members (room_id, registration_id, display_name) values (v_room, rid, public.gs_display_name(rid));
  return v_code;
end; $$;

create or replace function public.gs_join(p_mobile text, p_reg_no text, p_code text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare rid uuid; r public.study_rooms%rowtype;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into r from public.study_rooms where code = upper(trim(p_code));
  if not found then raise exception 'ऐसा कोई रूम नहीं मिला'; end if;
  insert into public.study_members (room_id, registration_id, display_name)
  values (r.id, rid, public.gs_display_name(rid)) on conflict do nothing;
  return jsonb_build_object('code', r.code, 'name', r.name);
end; $$;

create or replace function public.gs_leave(p_mobile text, p_reg_no text, p_code text)
returns void language plpgsql security definer set search_path = public as $$
declare rid uuid; r public.study_rooms%rowtype;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into r from public.study_rooms where code = upper(trim(p_code));
  if not found then return; end if;
  if r.kind = 'private' and r.host_registration is distinct from rid then
    delete from public.study_members where room_id = r.id and registration_id = rid;
  else
    update public.study_members set status = 'away', last_seen = now() - interval '2 minutes'
     where room_id = r.id and registration_id = rid;
  end if;
end; $$;

create or replace function public.gs_control(p_mobile text, p_reg_no text, p_code text, p_action text, p_focus integer, p_break integer)
returns void language plpgsql security definer set search_path = public as $$
declare rid uuid; r public.study_rooms%rowtype;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into r from public.study_rooms where code = upper(trim(p_code));
  if not found then raise exception 'रूम नहीं मिला'; end if;
  if r.kind <> 'private' or r.host_registration is distinct from rid then
    raise exception 'केवल रूम का होस्ट यह कर सकता है';
  end if;
  if p_action = 'start' then
    update public.study_rooms set running = true, started_at = now() where id = r.id;
  elsif p_action = 'stop' then
    update public.study_rooms set running = false where id = r.id;
  elsif p_action = 'preset' then
    update public.study_rooms set
      focus_min = greatest(5, least(180, coalesce(p_focus, focus_min))),
      break_min = greatest(1, least(60, coalesce(p_break, break_min))),
      started_at = case when running then now() else started_at end
    where id = r.id;
  else
    raise exception 'अमान्य कार्रवाई';
  end if;
end; $$;

create or replace function public.gs_cheer(p_mobile text, p_reg_no text, p_code text, p_emoji text)
returns void language plpgsql security definer set search_path = public as $$
declare rid uuid; r public.study_rooms%rowtype;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  if p_emoji not in ('🔥', '👏', '💪', '⭐', '☕') then return; end if;
  select * into r from public.study_rooms where code = upper(trim(p_code));
  if not found then return; end if;
  if not exists (select 1 from public.study_members m where m.room_id = r.id and m.registration_id = rid) then return; end if;
  if exists (select 1 from public.study_cheers c where c.room_id = r.id and c.registration_id = rid and c.created_at > now() - interval '3 seconds') then return; end if;
  insert into public.study_cheers (room_id, registration_id, from_name, emoji)
  values (r.id, rid, public.gs_display_name(rid), p_emoji);
end; $$;

-- ===== BOX C: the live state (heartbeat + focus accounting + everything the screen needs) =====
create or replace function public.gs_state(p_mobile text, p_reg_no text, p_code text, p_status text, p_goal text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare
  rid uuid; r public.study_rooms%rowtype; m public.study_members%rowtype;
  now_ts timestamptz := clock_timestamp();
  el numeric; cyc integer; pos numeric; in_focus boolean := false; gap integer := 0;
  st text; v_today date := (now() at time zone 'Asia/Kolkata')::date;
  today_sec integer; streak integer := 0; cur date; v_members jsonb; v_cheers jsonb; v_board jsonb; nm text;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into r from public.study_rooms where code = upper(trim(p_code));
  if not found then raise exception 'रूम नहीं मिला'; end if;
  nm := public.gs_display_name(rid);
  if r.kind = 'hall' then
    insert into public.study_members (room_id, registration_id, display_name) values (r.id, rid, nm) on conflict do nothing;
  end if;
  select * into m from public.study_members where room_id = r.id and registration_id = rid;
  if not found then raise exception 'पहले इस रूम से जुड़ें'; end if;

  if r.kind = 'private' and r.running and r.started_at is not null and now_ts - r.started_at > interval '12 hours' then
    update public.study_rooms set running = false where id = r.id;
    r.running := false;
  end if;
  if r.running and r.started_at is not null then
    el := extract(epoch from (now_ts - r.started_at));
    cyc := (r.focus_min + r.break_min) * 60;
    pos := mod(el, cyc);
    in_focus := pos < r.focus_min * 60;
  end if;

  st := case when p_status in ('studying', 'break', 'away') then p_status else m.status end;
  if st = 'studying' and in_focus and m.last_seen > now_ts - interval '45 seconds' then
    gap := least(extract(epoch from (now_ts - m.last_seen))::int, 15);
    if gap > 0 then
      insert into public.study_focus_daily (registration_id, day, seconds) values (rid, v_today, gap)
      on conflict (registration_id, day) do update set seconds = public.study_focus_daily.seconds + excluded.seconds;
    end if;
  end if;
  update public.study_members set status = st, last_seen = now_ts, display_name = nm,
         goal = case when p_goal is null then goal else nullif(left(trim(p_goal), 80), '') end
   where room_id = r.id and registration_id = rid;

  select f.seconds into today_sec from public.study_focus_daily f where f.registration_id = rid and f.day = v_today;
  today_sec := coalesce(today_sec, 0);
  cur := case when today_sec >= 1200 then v_today else v_today - 1 end;
  while streak < 365 and exists (select 1 from public.study_focus_daily f2 where f2.registration_id = rid and f2.day = cur and f2.seconds >= 1200) loop
    streak := streak + 1; cur := cur - 1;
  end loop;

  select coalesce(jsonb_agg(jsonb_build_object('name', x.display_name, 'goal', x.goal, 'status', x.status,
           'me', x.registration_id = rid) order by x.last_seen desc), '[]'::jsonb)
    into v_members
  from (select * from public.study_members where room_id = r.id and last_seen > now_ts - interval '45 seconds'
        order by last_seen desc limit 40) x;

  select coalesce(jsonb_agg(jsonb_build_object('id', c.id, 'from', c.from_name, 'emoji', c.emoji) order by c.id), '[]'::jsonb)
    into v_cheers from public.study_cheers c where c.room_id = r.id and c.created_at > now_ts - interval '25 seconds';

  select coalesce(jsonb_agg(jsonb_build_object('name', y.nm, 'sec', y.seconds, 'me', y.registration_id = rid) order by y.seconds desc), '[]'::jsonb)
    into v_board
  from (select f3.registration_id, f3.seconds, public.gs_display_name(f3.registration_id) as nm
        from public.study_focus_daily f3 where f3.day = v_today and f3.seconds >= 60
        order by f3.seconds desc limit 10) y;

  if random() < 0.02 then
    delete from public.study_cheers where created_at < now_ts - interval '1 hour';
  end if;

  return jsonb_build_object(
    'server_now_ms', floor(extract(epoch from now_ts) * 1000),
    'room', jsonb_build_object('code', r.code, 'name', r.name, 'kind', r.kind, 'focus_min', r.focus_min,
      'break_min', r.break_min, 'running', r.running,
      'started_ms', case when r.started_at is null then null else floor(extract(epoch from r.started_at) * 1000) end,
      'is_host', coalesce(r.host_registration = rid, false)),
    'me', jsonb_build_object('name', nm, 'goal', (select mm.goal from public.study_members mm where mm.room_id = r.id and mm.registration_id = rid),
      'today_sec', today_sec, 'streak', streak),
    'members', v_members, 'cheers', v_cheers, 'board', v_board);
end; $$;

revoke all on function public.gs_create_room(text, text, text, integer, integer) from public;
revoke all on function public.gs_join(text, text, text) from public;
revoke all on function public.gs_leave(text, text, text) from public;
revoke all on function public.gs_control(text, text, text, text, integer, integer) from public;
revoke all on function public.gs_cheer(text, text, text, text) from public;
revoke all on function public.gs_state(text, text, text, text, text) from public;
grant execute on function public.gs_create_room(text, text, text, integer, integer) to anon, authenticated;
grant execute on function public.gs_join(text, text, text) to anon, authenticated;
grant execute on function public.gs_leave(text, text, text) to anon, authenticated;
grant execute on function public.gs_control(text, text, text, text, integer, integer) to anon, authenticated;
grant execute on function public.gs_cheer(text, text, text, text) to anon, authenticated;
grant execute on function public.gs_state(text, text, text, text, text) to anon, authenticated;
notify pgrst, 'reload schema';
''')

# ================= pure JS helpers =================
w('src/studyTimer.js', r'''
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
''')

w('src/studySound.js', r'''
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
''')

# ================= styles =================
w('src/study.css', r'''
body.gs-immersive .wa-follow{display:none}
.gs-lobby,.gs-room{--a:#ff5c68;--a2:#f6d77a;color:#f6eded;font-family:inherit;
  background:radial-gradient(1100px 650px at 15% -10%,rgba(255,92,104,.26),transparent 60%),radial-gradient(900px 600px at 100% 100%,rgba(246,215,122,.14),transparent 60%),#07040a}
.gs-room.is-break{--a:#3ecf8e;--a2:#7ee7e0;background:radial-gradient(1100px 650px at 15% -10%,rgba(62,207,142,.24),transparent 60%),radial-gradient(900px 600px at 100% 100%,rgba(126,231,224,.14),transparent 60%),#04080a}
.gs-stars{position:absolute;inset:0;pointer-events:none;opacity:.55;animation:gsdrift 160s linear infinite;
  background-image:radial-gradient(1.6px 1.6px at 8% 14%,#fff,transparent),radial-gradient(1.2px 1.2px at 22% 62%,#fff9,transparent),radial-gradient(1.6px 1.6px at 37% 28%,#fff,transparent),radial-gradient(1px 1px at 51% 81%,#fff9,transparent),radial-gradient(1.6px 1.6px at 66% 18%,#fff,transparent),radial-gradient(1.2px 1.2px at 79% 54%,#fff9,transparent),radial-gradient(1.6px 1.6px at 91% 33%,#fff,transparent),radial-gradient(1px 1px at 14% 90%,#fff9,transparent),radial-gradient(1.4px 1.4px at 58% 46%,#ffd9a0,transparent),radial-gradient(1.4px 1.4px at 86% 88%,#ffd9a0,transparent);
  background-size:520px 520px}
@keyframes gsdrift{to{background-position:520px 520px}}

/* ---------- lobby ---------- */
.gs-lobby{position:relative;min-height:100dvh;padding:18px 16px 60px;overflow:hidden}
.gs-lobby>*{position:relative}
.gs-lobby h1{font-size:clamp(1.9rem,6vw,3.2rem);margin:14px 0 6px;line-height:1.15}
.gs-lobby h1 em{font-style:normal;background:linear-gradient(90deg,var(--a),var(--a2));-webkit-background-clip:text;background-clip:text;color:transparent}
.gs-sub{opacity:.78;margin:0 0 18px;max-width:640px;line-height:1.7}
.gs-cards{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));max-width:1100px}
.gs-card{background:rgba(255,255,255,.055);border:1px solid rgba(255,255,255,.14);border-radius:22px;padding:18px;backdrop-filter:blur(8px)}
.gs-card h2{margin:0 0 6px;font-size:1.2rem}
.gs-card p{margin:0 0 12px;opacity:.78;line-height:1.6;font-size:.95rem}
.gs-hall{background:linear-gradient(145deg,rgba(255,92,104,.22),rgba(246,215,122,.1))}
.gs-in{width:100%;min-height:46px;padding:0 14px;border-radius:12px;border:1px solid rgba(255,255,255,.25);background:rgba(0,0,0,.35);color:#fff;font:inherit;font-size:16px;margin:0 0 10px}
.gs-btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:46px;padding:0 20px;border-radius:13px;border:0;cursor:pointer;font:700 15px inherit;color:#fff;background:linear-gradient(135deg,var(--a),#b3202e);text-decoration:none}
.gs-btn.alt{background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.24)}
.gs-btn.gold{background:linear-gradient(135deg,#f6d77a,#c9972b);color:#2a1a02}
.gs-btn.sm{min-height:36px;padding:0 12px;font-size:13px}
.gs-btn:disabled{opacity:.5;cursor:not-allowed}
.gs-err{padding:12px 14px;border-radius:12px;background:rgba(255,107,107,.15);border:1px solid rgba(255,107,107,.55);margin:10px 0}
.gs-chips{display:flex;flex-wrap:wrap;gap:8px}
.gs-chip{padding:7px 13px;border-radius:999px;border:1px solid rgba(255,255,255,.22);background:rgba(255,255,255,.06);color:inherit;cursor:pointer;font:inherit;font-size:.9rem;text-decoration:none}
.gs-chip.on{background:var(--a);border-color:var(--a)}

/* ---------- room ---------- */
.gs-room{position:relative;min-height:100dvh;display:grid;grid-template-columns:minmax(0,1fr) 380px;grid-template-rows:auto 1fr;overflow:hidden;transition:background .8s}
.gs-room.zen{grid-template-columns:minmax(0,1fr)}
.gs-room.zen .gs-side{display:none}
.gs-bar{position:relative;grid-column:1/-1;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 16px;border-bottom:1px solid rgba(255,255,255,.1);background:rgba(7,4,10,.55);backdrop-filter:blur(10px);z-index:5}
.gs-bar h1{margin:0;font-size:1.05rem}
.gs-bar .gs-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.gs-stage{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:14px 14px 26px;text-align:center;z-index:2;min-height:0}
.gs-phase{font-size:clamp(1rem,2.4vw,1.35rem);letter-spacing:.06em;color:var(--a2);text-transform:uppercase}
.gs-ring{position:relative;width:min(80vw,58vh,540px);aspect-ratio:1;display:grid;place-items:center}
.gs-ring svg{position:absolute;inset:0;width:100%;height:100%;transform:rotate(-90deg);filter:drop-shadow(0 0 22px var(--a))}
.gs-ring .trk{fill:none;stroke:rgba(255,255,255,.09);stroke-width:14}
.gs-ring .bar{fill:none;stroke:url(#gsgrad);stroke-width:14;stroke-linecap:round;transition:stroke-dashoffset .4s linear}
.gs-ring .gs-in-ring{position:relative;display:grid;gap:4px;place-items:center;animation:gsbreath 6s ease-in-out infinite}
.gs-time{font:800 clamp(2.8rem,13vw,6.4rem)/1 ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.02em;text-shadow:0 0 30px var(--a)}
.gs-round{opacity:.8}
@keyframes gsbreath{50%{transform:scale(1.025)}}
.gs-quote{max-width:560px;opacity:.82;font-size:clamp(.95rem,2vw,1.1rem);line-height:1.7;min-height:3.4em}
.gs-actions{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;align-items:center}
.gs-goal{width:min(460px,92vw)}
.gs-cheers{display:flex;gap:8px}
.gs-cheers button{width:46px;height:46px;border-radius:50%;border:1px solid rgba(255,255,255,.22);background:rgba(255,255,255,.07);font-size:1.4rem;cursor:pointer}
.gs-cheers button:active{transform:scale(.9)}
.gs-float{position:absolute;bottom:18%;font-size:2.2rem;pointer-events:none;animation:gsfloat 4s ease-out forwards;z-index:6;text-align:center}
.gs-float small{display:block;font-size:.7rem;opacity:.85}
@keyframes gsfloat{from{transform:translateY(0);opacity:1}to{transform:translateY(-55vh);opacity:0}}
.gs-side{position:relative;z-index:3;overflow:auto;padding:14px;border-left:1px solid rgba(255,255,255,.1);background:rgba(7,4,10,.5);backdrop-filter:blur(10px);display:grid;gap:12px;align-content:start;max-height:calc(100dvh - 58px)}
.gs-panel{border:1px solid rgba(255,255,255,.13);border-radius:16px;background:rgba(255,255,255,.045);padding:12px}
.gs-panel>summary{cursor:pointer;font-weight:700;list-style:none}
.gs-panel[open]>summary{margin-bottom:8px}
.gs-mem{display:flex;gap:10px;align-items:center;padding:7px 0;border-bottom:1px solid rgba(255,255,255,.07)}
.gs-av{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;font-weight:800;background:linear-gradient(135deg,var(--a),var(--a2));color:#1a0b0b;flex:0 0 38px;position:relative}
.gs-av i{position:absolute;right:-1px;bottom:-1px;width:11px;height:11px;border-radius:50%;border:2px solid #0b0709;background:#3ecf8e}
.gs-av i.break{background:#f6d77a}.gs-av i.away{background:#8a8a8a}
.gs-mem small{opacity:.72;display:block}
.gs-stat{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}
.gs-stat div{padding:10px;border-radius:12px;background:rgba(255,255,255,.06);text-align:center}
.gs-stat strong{display:block;font-size:1.25rem;color:var(--a2)}
.gs-bar-p{height:9px;border-radius:99px;background:rgba(255,255,255,.1);overflow:hidden;margin:8px 0}
.gs-bar-p i{display:block;height:100%;background:linear-gradient(90deg,var(--a),var(--a2))}
.gs-rank{display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.07)}
.gs-rank.me{color:var(--a2);font-weight:700}
.gs-todo{display:flex;gap:8px;align-items:center;padding:5px 0}
.gs-todo.done span{text-decoration:line-through;opacity:.55}
.gs-todo button{margin-left:auto;background:none;border:0;color:inherit;opacity:.6;cursor:pointer}
@media(max-width:900px){
  .gs-room{grid-template-columns:minmax(0,1fr);grid-template-rows:auto auto auto;overflow:visible}
  .gs-side{border-left:0;border-top:1px solid rgba(255,255,255,.1);max-height:none}
  .gs-ring{width:min(86vw,52vh)}
}
@media(prefers-reduced-motion:reduce){.gs-stars,.gs-ring .gs-in-ring,.gs-float{animation:none}}
''')

# ================= the page =================
w('src/GroupStudy.jsx', r'''
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { supabase } from './lib/supabase.js';
import { computePhase, hm, mmss } from './studyTimer.js';
import { beep, startNoise } from './studySound.js';
import './study.css';

const PRESETS = [[25, 5, 'पोमोडोरो 25 / 5'], [50, 10, 'डीप वर्क 50 / 10'], [90, 15, 'मैराथन 90 / 15']];
const EMOJIS = ['🔥', '👏', '💪', '⭐', '☕'];
const QUOTES = [
  'आज की मेहनत ही कल का हस्ताक्षर है।',
  'एक-एक पन्ना, एक-एक दिन, एक दिन मंज़िल।',
  'फोन दूर, लक्ष्य पास।',
  'अनुशासन वही करता है जो मन कल पर टालता है।',
  'अभी थकान है, कल गर्व होगा।',
  'सब साथ पढ़ रहे हैं, आप भी डटे रहिए।',
  'छोटी जीत रोज़: एक और राउंड पूरा।',
  'सफलता रोज़ के 1% सुधार का नाम है।',
];
const DAILY_GOAL_SEC = 2 * 3600;

function getMe() {
  try {
    const m = JSON.parse(localStorage.getItem('ss-member') || 'null');
    return m && m.status === 'active' && m.mobile && m.reg_no ? { mobile: m.mobile, reg_no: m.reg_no } : null;
  } catch { return null; }
}
const codeFromHash = () => { const m = /^#\/study\/([A-Za-z0-9]{4,8})/.exec(window.location.hash); return m ? m[1].toUpperCase() : ''; };
const readJson = (k, d) => { try { return JSON.parse(localStorage.getItem(k) || '') || d; } catch { return d; } };
const remember = (code, name) => {
  const list = readJson('ss-study-rooms', []).filter((r) => r.code !== code);
  list.unshift({ code, name });
  try { localStorage.setItem('ss-study-rooms', JSON.stringify(list.slice(0, 6))); } catch { /* ignore */ }
};

export default function GroupStudy() {
  const [code, setCode] = useState(codeFromHash());
  useEffect(() => {
    const f = () => setCode(codeFromHash());
    window.addEventListener('hashchange', f);
    document.body.classList.add('gs-immersive');
    return () => { window.removeEventListener('hashchange', f); document.body.classList.remove('gs-immersive'); };
  }, []);
  const me = getMe();
  if (!me) {
    const go = () => { try { sessionStorage.setItem('ss-after-login', window.location.hash || '#/study'); } catch { /* ignore */ } window.location.hash = '/login'; };
    return <div className="gs-lobby"><div className="gs-stars" aria-hidden="true" />
      <h1>ग्रुप <em>स्टडी</em></h1>
      <p className="gs-sub">ये सुविधा केवल लाइब्रेरी के सदस्यों के लिए है। सदस्य लॉगिन करें (मोबाइल नंबर + Registration Number)।</p>
      <button type="button" className="gs-btn" onClick={go}>सदस्य लॉगिन करें</button>
    </div>;
  }
  const call = (fn, args) => supabase.rpc(fn, { p_mobile: me.mobile, p_reg_no: me.reg_no, ...args });
  return code ? <Room key={code} code={code} call={call} /> : <Lobby call={call} />;
}

function Lobby({ call }) {
  const [name, setName] = useState('');
  const [preset, setPreset] = useState(0);
  const [join, setJoin] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const recent = readJson('ss-study-rooms', []);

  async function create(e) {
    e.preventDefault(); setErr(''); setBusy(true);
    const [f, b] = PRESETS[preset];
    const { data, error } = await call('gs_create_room', { p_name: name, p_focus: f, p_break: b });
    setBusy(false);
    if (error) { setErr(error.message); return; }
    remember(data, name.trim());
    window.location.hash = `/study/${data}`;
  }
  async function joinCode(e) {
    e.preventDefault(); setErr(''); setBusy(true);
    const { data, error } = await call('gs_join', { p_code: join });
    setBusy(false);
    if (error) { setErr(error.message); return; }
    remember(data.code, data.name);
    window.location.hash = `/study/${data.code}`;
  }
  return <div className="gs-lobby">
    <div className="gs-stars" aria-hidden="true" />
    <a className="gs-chip" href="#/login">← वापस</a>
    <h1>ग्रुप <em>स्टडी</em></h1>
    <p className="gs-sub">सब एक ही टाइमर पर, एक साथ पढ़ें। साथियों को देखें, हौसला बढ़ाएँ, आज का टॉप-10 और अपनी स्ट्रीक देखें। केवल लाइब्रेरी के सदस्यों के लिए।</p>
    {err && <div className="gs-err">{err}</div>}
    <div className="gs-cards">
      <section className="gs-card gs-hall">
        <h2>🏛 ओपन स्टडी हॉल</h2>
        <p>हमेशा चालू: 50 मिनट फोकस, 10 मिनट ब्रेक का लगातार चक्र। जब चाहें जुड़ें, किसी होस्ट की ज़रूरत नहीं।</p>
        <a className="gs-btn gold" href="#/study/HALL">अभी जुड़ें</a>
      </section>
      <form className="gs-card" onSubmit={create}>
        <h2>➕ अपना रूम बनाएँ</h2>
        <p>दोस्तों के साथ प्राइवेट रूम। टाइमर आप चलाएँगे।</p>
        <input className="gs-in" value={name} onChange={(e) => setName(e.target.value)} maxLength="60" placeholder="रूम का नाम (जैसे: RAS मंडली)" required />
        <div className="gs-chips" style={{ marginBottom: 12 }}>{PRESETS.map((p, i) => <button type="button" key={p[2]} className={`gs-chip${preset === i ? ' on' : ''}`} onClick={() => setPreset(i)}>{p[2]}</button>)}</div>
        <button className="gs-btn" type="submit" disabled={busy}>रूम बनाएँ</button>
      </form>
      <form className="gs-card" onSubmit={joinCode}>
        <h2>🔑 कोड से जुड़ें</h2>
        <p>दोस्त ने जो 6 अक्षर का कोड भेजा है, वो डालें।</p>
        <input className="gs-in" value={join} onChange={(e) => setJoin(e.target.value.toUpperCase())} maxLength="8" placeholder="जैसे: K7M2QX" required />
        <button className="gs-btn" type="submit" disabled={busy}>जुड़ें</button>
        {recent.length > 0 && <><p style={{ margin: '14px 0 6px' }}>हाल के रूम:</p><div className="gs-chips">{recent.map((r) => <a key={r.code} className="gs-chip" href={`#/study/${r.code}`}>{r.name} · {r.code}</a>)}</div></>}
      </form>
    </div>
  </div>;
}

function Room({ code, call }) {
  const [st, setSt] = useState(null);
  const [now, setNow] = useState(Date.now());
  const [away, setAway] = useState(false);
  const [goal, setGoal] = useState('');
  const [err, setErr] = useState('');
  const [needJoin, setNeedJoin] = useState(false);
  const [zen, setZen] = useState(false);
  const [fs, setFs] = useState(false);
  const [wake, setWake] = useState(false);
  const [sound, setSound] = useState('off');
  const [vol, setVol] = useState(0.35);
  const [beepOn, setBeepOn] = useState(true);
  const [floats, setFloats] = useState([]);
  const [todos, setTodos] = useState(() => readJson('ss-study-todo', []));
  const [todoText, setTodoText] = useState('');
  const offsetRef = useRef(0);
  const awayRef = useRef(false);
  const phaseRef = useRef('idle');
  const lastPhase = useRef('idle');
  const seen = useRef(null);
  const goalLoaded = useRef(false);
  const soundRef = useRef(null);
  const wakeRef = useRef(null);

  const addFloats = (list) => {
    setFloats((f) => [...f, ...list.map((c) => ({ key: String(c.id), emoji: c.emoji, from: c.from, left: 8 + Math.random() * 78 }))]);
    setTimeout(() => setFloats((f) => f.filter((x) => !list.some((c) => String(c.id) === x.key))), 4200);
  };

  const poll = useCallback(async (goalArg) => {
    const status = awayRef.current ? 'away' : (phaseRef.current === 'break' ? 'break' : 'studying');
    const { data, error } = await call('gs_state', { p_code: code, p_status: status, p_goal: goalArg === undefined ? null : goalArg });
    if (error) { if (/जुड़ें/.test(error.message)) setNeedJoin(true); else setErr(error.message); return; }
    setErr(''); setNeedJoin(false); setSt(data);
    offsetRef.current = data.server_now_ms - Date.now();
    if (!goalLoaded.current) { goalLoaded.current = true; setGoal(data.me.goal || ''); }
    const ids = (data.cheers || []).map((c) => c.id);
    if (seen.current === null) seen.current = ids.length ? Math.max(...ids) : 0;
    else {
      const fresh = (data.cheers || []).filter((c) => c.id > seen.current);
      if (fresh.length) { seen.current = Math.max(...fresh.map((c) => c.id)); addFloats(fresh); }
    }
  }, [code]); // eslint-disable-line

  useEffect(() => {
    poll();
    const a = setInterval(() => poll(), 8000);
    const b = setInterval(() => setNow(Date.now() + offsetRef.current), 250);
    return () => { clearInterval(a); clearInterval(b); };
  }, [poll]);

  const room = st ? st.room : null;
  const ph = room ? computePhase(room, now) : { phase: 'idle', remain: 0, total: 1, round: 0, frac: 0 };
  phaseRef.current = ph.phase;

  useEffect(() => {
    if (lastPhase.current !== ph.phase) {
      const was = lastPhase.current;
      lastPhase.current = ph.phase;
      if ((was === 'focus' || was === 'break') && (ph.phase === 'focus' || ph.phase === 'break') && beepOn) beep();
    }
  }, [ph.phase]); // eslint-disable-line

  useEffect(() => {
    const old = document.title;
    return () => { document.title = old; };
  }, []);
  useEffect(() => {
    if (room && ph.phase !== 'idle') document.title = `${mmss(ph.remain)} · ${ph.phase === 'focus' ? 'फोकस' : 'ब्रेक'} | श्री जी लाइब्रेरी`;
  }, [Math.ceil(ph.remain), ph.phase]); // eslint-disable-line

  useEffect(() => {
    if (sound === 'off') return undefined;
    const c = startNoise(sound, vol);
    soundRef.current = c;
    return () => { if (c) c.stop(); soundRef.current = null; };
  }, [sound]); // eslint-disable-line
  useEffect(() => { if (soundRef.current) soundRef.current.setVolume(vol); }, [vol]);

  useEffect(() => {
    const f = () => setFs(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', f);
    return () => document.removeEventListener('fullscreenchange', f);
  }, []);
  useEffect(() => () => { if (wakeRef.current) { try { wakeRef.current.release(); } catch { /* ignore */ } } }, []);

  const toggleFs = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => setErr('इस ब्राउज़र में फुल-स्क्रीन नहीं चली।'));
  };
  async function toggleWake() {
    if (wake) { try { await wakeRef.current.release(); } catch { /* ignore */ } wakeRef.current = null; setWake(false); return; }
    try {
      if (!navigator.wakeLock) throw new Error('x');
      wakeRef.current = await navigator.wakeLock.request('screen');
      wakeRef.current.addEventListener('release', () => setWake(false));
      setWake(true);
    } catch { setErr('इस डिवाइस पर "स्क्रीन चालू रखें" उपलब्ध नहीं है।'); }
  }
  async function control(action, f, b) {
    const { error } = await call('gs_control', { p_code: code, p_action: action, p_focus: f ?? null, p_break: b ?? null });
    if (error) setErr(error.message); else poll();
  }
  async function cheer(e) { await call('gs_cheer', { p_code: code, p_emoji: e }); poll(); }
  function toggleAway() { awayRef.current = !awayRef.current; setAway(awayRef.current); poll(); }
  async function joinNow() { const { error } = await call('gs_join', { p_code: code }); if (error) setErr(error.message); else poll(); }
  async function leave() { await call('gs_leave', { p_code: code }); window.location.hash = '/study'; }
  const saveTodos = (list) => { setTodos(list); try { localStorage.setItem('ss-study-todo', JSON.stringify(list)); } catch { /* ignore */ } };
  const share = room ? `https://wa.me/?text=${encodeURIComponent(`चलो साथ पढ़ें! श्री जी लाइब्रेरी ग्रुप स्टडी: ${room.name}\nकोड: ${room.code}\n${window.location.origin}${window.location.pathname}#/study/${room.code}`)}` : '#';

  if (needJoin) {
    return <div className="gs-lobby"><div className="gs-stars" aria-hidden="true" /><h1>रूम <em>{code}</em></h1>
      <p className="gs-sub">इस रूम से जुड़ने के लिए नीचे दबाएँ।</p>
      <button className="gs-btn" onClick={joinNow}>जुड़ें</button> <a className="gs-btn alt" href="#/study">वापस</a>
      {err && <div className="gs-err">{err}</div>}</div>;
  }
  if (!st) {
    return <div className="gs-lobby"><div className="gs-stars" aria-hidden="true" />{err ? <><div className="gs-err">{err}</div><a className="gs-btn alt" href="#/study">वापस</a></> : <p>रूम खुल रहा है…</p>}</div>;
  }

  const isHall = room.kind === 'hall';
  const R = 170;
  const C = 2 * Math.PI * R;
  const theme = ph.phase === 'break' ? 'is-break' : '';
  const label = ph.phase === 'focus' ? 'फोकस समय' : ph.phase === 'break' ? 'ब्रेक: थोड़ा आराम' : (isHall ? 'हॉल शुरू हो रहा है…' : (room.is_host ? 'शुरू करने के लिए नीचे दबाएँ' : 'होस्ट के शुरू करने का इंतज़ार'));
  const quote = QUOTES[(ph.round + room.code.length) % QUOTES.length];
  const goalPct = Math.min(100, Math.round((st.me.today_sec / DAILY_GOAL_SEC) * 100));

  return <div className={`gs-room ${theme}${zen ? ' zen' : ''}`}>
    <div className="gs-stars" aria-hidden="true" />
    {floats.map((f) => <div key={f.key} className="gs-float" style={{ left: `${f.left}%` }}>{f.emoji}<small>{f.from}</small></div>)}
    <header className="gs-bar">
      <div><h1>{room.name}</h1><small style={{ opacity: .7 }}>कोड {room.code} · {st.members.length} साथी ऑनलाइन</small></div>
      <div className="gs-row">
        {!isHall && <a className="gs-btn alt sm" href={share} target="_blank" rel="noopener noreferrer">WhatsApp पर बुलाएँ</a>}
        <button className="gs-btn alt sm" onClick={() => setZen(!zen)}>{zen ? 'पैनल दिखाएँ' : 'ज़ेन मोड'}</button>
        <button className="gs-btn alt sm" onClick={toggleFs}>{fs ? 'फुल-स्क्रीन बंद' : '⛶ फुल-स्क्रीन'}</button>
        <button className="gs-btn alt sm" onClick={leave}>बाहर निकलें</button>
      </div>
    </header>

    <section className="gs-stage">
      <div className="gs-phase">{label}</div>
      <div className="gs-ring">
        <svg viewBox="0 0 400 400" aria-hidden="true">
          <defs><linearGradient id="gsgrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stopColor="var(--a)" /><stop offset="100%" stopColor="var(--a2)" /></linearGradient></defs>
          <circle className="trk" cx="200" cy="200" r={R} />
          <circle className="bar" cx="200" cy="200" r={R} strokeDasharray={C} strokeDashoffset={C * (1 - (ph.phase === 'idle' ? 0 : ph.frac))} />
        </svg>
        <div className="gs-in-ring"><div className="gs-time">{mmss(ph.phase === 'idle' ? room.focus_min * 60 : ph.remain)}</div>{ph.round > 0 && <div className="gs-round">राउंड {ph.round}</div>}</div>
      </div>
      <p className="gs-quote">{ph.phase === 'break' ? 'पानी पिएँ, आँखें बंद करें, थोड़ा टहलें।' : quote}</p>

      <div className="gs-actions">
        {!isHall && room.is_host && (room.running
          ? <button className="gs-btn alt" onClick={() => control('stop')}>⏹ रोकें</button>
          : <button className="gs-btn gold" onClick={() => control('start')}>▶ टाइमर शुरू करें</button>)}
        <button className={`gs-btn ${away ? 'gold' : 'alt'}`} onClick={toggleAway}>{away ? '▶ मैं वापस आ गया' : '⏸ मैं कुछ देर दूर हूँ'}</button>
      </div>
      {!isHall && room.is_host && <div className="gs-chips">{PRESETS.map((p) => <button key={p[2]} className={`gs-chip${room.focus_min === p[0] ? ' on' : ''}`} onClick={() => control('preset', p[0], p[1])}>{p[2]}</button>)}</div>}

      <input className="gs-in gs-goal" value={goal} maxLength="80" placeholder="🎯 अभी मेरा लक्ष्य (जैसे: संविधान के 20 पेज)"
        onChange={(e) => setGoal(e.target.value)} onBlur={() => poll(goal.trim())} onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }} />
      <div className="gs-cheers" aria-label="साथियों का हौसला बढ़ाएँ">{EMOJIS.map((e) => <button key={e} onClick={() => cheer(e)} aria-label={`भेजें ${e}`}>{e}</button>)}</div>
      {err && <div className="gs-err">{err}</div>}
    </section>

    <aside className="gs-side">
      <details className="gs-panel" open>
        <summary>👥 साथी ({st.members.length})</summary>
        {st.members.map((m, i) => <div className="gs-mem" key={i}>
          <span className="gs-av">{(m.name || '?').slice(0, 1)}<i className={m.status} /></span>
          <span><b>{m.name}{m.me ? ' (आप)' : ''}</b><small>{m.goal || (m.status === 'studying' ? 'पढ़ रहे हैं' : m.status === 'break' ? 'ब्रेक पर' : 'थोड़ी देर दूर')}</small></span>
        </div>)}
      </details>
      <details className="gs-panel" open>
        <summary>🔥 मेरी स्थिति</summary>
        <div className="gs-stat"><div><strong>{hm(st.me.today_sec)}</strong>आज का फोकस</div><div><strong>{st.me.streak} दिन</strong>स्ट्रीक (रोज़ 20+ मिनट)</div></div>
        <div className="gs-bar-p"><i style={{ width: `${goalPct}%` }} /></div>
        <small>आज का लक्ष्य 2 घंटे: {goalPct}% पूरा</small>
      </details>
      <details className="gs-panel">
        <summary>🏆 आज के टॉप 10</summary>
        {st.board.length === 0 && <small>अभी किसी का फोकस दर्ज नहीं हुआ। पहले बनिए!</small>}
        {st.board.map((b, i) => <div className={`gs-rank${b.me ? ' me' : ''}`} key={i}><span>{i + 1}. {b.name}</span><span>{hm(b.sec)}</span></div>)}
      </details>
      <details className="gs-panel">
        <summary>🎧 फोकस साउंड</summary>
        <div className="gs-chips">{[['off', 'बंद'], ['brown', 'गहरा शोर'], ['rain', 'बारिश जैसा'], ['white', 'सफ़ेद शोर']].map(([k, l]) => <button key={k} className={`gs-chip${sound === k ? ' on' : ''}`} onClick={() => setSound(k)}>{l}</button>)}</div>
        <p><input type="range" min="0.05" max="1" step="0.05" value={vol} onChange={(e) => setVol(Number(e.target.value))} style={{ width: '100%' }} aria-label="आवाज़" /></p>
        <label style={{ display: 'flex', gap: 8 }}><input type="checkbox" checked={beepOn} onChange={(e) => setBeepOn(e.target.checked)} /> फोकस/ब्रेक बदलने पर बीप</label>
        <label style={{ display: 'flex', gap: 8, marginTop: 6 }}><input type="checkbox" checked={wake} onChange={toggleWake} /> स्क्रीन चालू रखें</label>
      </details>
      <details className="gs-panel">
        <summary>✅ आज की टू-डू ({todos.filter((t) => !t.d).length})</summary>
        {todos.map((t, i) => <div className={`gs-todo${t.d ? ' done' : ''}`} key={i}>
          <input type="checkbox" checked={t.d} onChange={() => saveTodos(todos.map((x, j) => (j === i ? { ...x, d: !x.d } : x)))} /><span>{t.t}</span>
          <button onClick={() => saveTodos(todos.filter((_, j) => j !== i))} aria-label="हटाएँ">✕</button>
        </div>)}
        <form onSubmit={(e) => { e.preventDefault(); if (todoText.trim()) { saveTodos([...todos, { t: todoText.trim().slice(0, 80), d: false }]); setTodoText(''); } }} style={{ display: 'flex', gap: 8, marginTop: 8 }}>
          <input className="gs-in" style={{ margin: 0 }} value={todoText} onChange={(e) => setTodoText(e.target.value)} placeholder="नया काम जोड़ें" />
          <button className="gs-btn sm" type="submit">+</button>
        </form>
      </details>
    </aside>
  </div>;
}
''')

# ================= wiring =================
A = 'src/App.jsx'
patch_any(A, ["const Mock = lazy(() => import('./Mock.jsx'));", "const CaArticles = lazy(() => import('./CaArticles.jsx'));", "const Reviews = lazy(() => import('./Reviews.jsx'));"],
          "\nconst GroupStudy = lazy(() => import('./GroupStudy.jsx'));", 'GroupStudy = lazy')
patch_any(A, ["  if (route.startsWith('/mock')) return '/mock';", "  if (route.startsWith('/reviews')) return '/reviews';"],
          "\n  if (route.startsWith('/study')) return '/study';", "startsWith('/study')")
patch_any(A, ["  if (route === '/mock-admin') return", "  if (route === '/ca-bulk') return", "  if (route === '/about') return"],
          "  if (route === '/study') return <Suspense fallback={<RouteLoading />}><GroupStudy /></Suspense>;\n", "route === '/study'", where='before')
patch_any(A, ["!first.startsWith('/mock')", "!first.startsWith('/ca-articles')", "!first.startsWith('/ca-admin')"],
          " && !first.startsWith('/study')", "first.startsWith('/study')")
patch_any('src/MemberLogin.jsx', ['<a className="booking-submit" href="#/mock">🎯 मॉक टेस्ट / प्रैक्टिस सेट</a>', '<a className="booking-submit" href="#/reviews">रिव्यू / फीडबैक लिखें</a>'],
          '<a className="booking-submit" href="#/study">👥 ग्रुप स्टडी</a>\n        ', 'href="#/study"', where='before')
patch_any('src/siteNav.js', ["  { label: 'मॉक टेस्ट', href: '#/mock', page: 'mock', gated: true },", "  { label: 'मुद्दे', href: '#/issues', page: 'issues', gated: true },"],
          "\n  { label: 'ग्रुप स्टडी', href: '#/study', page: 'study', gated: true },", "page: 'study'", optional=True)

print('\nDONE. 1) SQL (3 box) Supabase mein run karo  2) npm run build  3) git push')
print('Sadasya: login card -> "ग्रुप स्टडी" ya #/study')
