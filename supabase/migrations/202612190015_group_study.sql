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
