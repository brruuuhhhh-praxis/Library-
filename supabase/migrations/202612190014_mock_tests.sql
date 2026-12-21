-- Run in Supabase Dashboard > SQL Editor (safe to re-run). Run the boxes one after another.

-- ===== BOX 1: tables =====
create table if not exists public.mock_sets (
  id uuid primary key default gen_random_uuid(),
  title text not null check (char_length(title) between 3 and 200),
  exam text, subject text,
  duration_min integer check (duration_min is null or duration_min between 1 and 600),
  negative numeric(4,2) not null default 0 check (negative between 0 and 1),
  status text not null default 'published' check (status in ('draft', 'published')),
  created_at timestamptz not null default now()
);
create table if not exists public.mock_questions (
  id uuid primary key default gen_random_uuid(),
  set_id uuid not null references public.mock_sets(id) on delete cascade,
  position integer not null,
  question text not null check (char_length(question) between 5 and 4000),
  options jsonb not null check (jsonb_typeof(options) = 'array' and jsonb_array_length(options) between 2 and 5),
  correct smallint not null check (correct between 0 and 4),
  explanation text check (explanation is null or char_length(explanation) <= 6000),
  topic text
);
create index if not exists mock_questions_set_idx on public.mock_questions (set_id, position);
create table if not exists public.mock_attempts (
  id uuid primary key default gen_random_uuid(),
  set_id uuid not null references public.mock_sets(id) on delete cascade,
  registration_id uuid not null references public.library_registrations(id) on delete cascade,
  answers jsonb not null default '{}'::jsonb,
  score numeric(7,2) not null, total integer not null, correct integer not null, wrong integer not null, skipped integer not null,
  seconds integer, mode text not null default 'test',
  created_at timestamptz not null default now()
);
create index if not exists mock_attempts_reg_idx on public.mock_attempts (registration_id, created_at desc);

alter table public.mock_sets enable row level security;
alter table public.mock_questions enable row level security;
alter table public.mock_attempts enable row level security;
revoke all on public.mock_sets, public.mock_questions, public.mock_attempts from public, anon, authenticated;
grant select, insert, update, delete on public.mock_sets, public.mock_questions to authenticated;
grant select on public.mock_attempts to authenticated;
drop policy if exists "Admins manage mock sets" on public.mock_sets;
create policy "Admins manage mock sets" on public.mock_sets for all to authenticated
  using (public.is_library_admin()) with check (public.is_library_admin());
drop policy if exists "Admins manage mock questions" on public.mock_questions;
create policy "Admins manage mock questions" on public.mock_questions for all to authenticated
  using (public.is_library_admin()) with check (public.is_library_admin());
drop policy if exists "Admins read mock attempts" on public.mock_attempts;
create policy "Admins read mock attempts" on public.mock_attempts for select to authenticated
  using (public.is_library_admin());
notify pgrst, 'reload schema';

-- ===== BOX 2: member check + list/get/check =====
create or replace function public.library_active_member(p_mobile text, p_reg_no text)
returns uuid language sql stable security definer set search_path = public as $$
  select r.id from public.library_registrations r
  where right(regexp_replace(r.mobile, '\D', '', 'g'), 10) = right(regexp_replace(p_mobile, '\D', '', 'g'), 10)
    and upper(substr(replace(r.id::text, '-', ''), 1, 8)) = upper(right(trim(p_reg_no), 8))
    and r.status = 'active'
  limit 1;
$$;
revoke all on function public.library_active_member(text, text) from public, anon, authenticated;

create or replace function public.mock_list_sets(p_mobile text, p_reg_no text)
returns table(id uuid, title text, exam text, subject text, duration_min integer, negative numeric,
              q_count bigint, created_at timestamptz, my_best numeric, my_attempts bigint)
language plpgsql stable security definer set search_path = public as $$
declare rid uuid;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  return query
  select s.id, s.title, s.exam, s.subject, s.duration_min, s.negative,
         (select count(*) from public.mock_questions q where q.set_id = s.id),
         s.created_at,
         (select max(a.score) from public.mock_attempts a where a.set_id = s.id and a.registration_id = rid),
         (select count(*) from public.mock_attempts a where a.set_id = s.id and a.registration_id = rid)
  from public.mock_sets s
  where s.status = 'published'
    and exists (select 1 from public.mock_questions q2 where q2.set_id = s.id)
  order by s.created_at desc limit 100;
end; $$;

create or replace function public.mock_get_set(p_mobile text, p_reg_no text, p_set uuid)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare rid uuid; s public.mock_sets%rowtype;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into s from public.mock_sets where id = p_set and status = 'published';
  if not found then raise exception 'सेट नहीं मिला'; end if;
  return jsonb_build_object('id', s.id, 'title', s.title, 'exam', s.exam, 'subject', s.subject,
    'duration_min', s.duration_min, 'negative', s.negative,
    'questions', coalesce((select jsonb_agg(jsonb_build_object('id', q.id, 'position', q.position,
        'question', q.question, 'options', q.options, 'topic', q.topic) order by q.position)
      from public.mock_questions q where q.set_id = s.id), '[]'::jsonb));
end; $$;

create or replace function public.mock_check_answer(p_mobile text, p_reg_no text, p_question uuid, p_option integer)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare rid uuid; qr public.mock_questions%rowtype;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select q.* into qr from public.mock_questions q join public.mock_sets s on s.id = q.set_id
   where q.id = p_question and s.status = 'published';
  if not found then raise exception 'प्रश्न नहीं मिला'; end if;
  return jsonb_build_object('correct', qr.correct, 'is_correct', p_option = qr.correct, 'explanation', qr.explanation);
end; $$;

-- ===== BOX 3: submit + history =====
create or replace function public.mock_build_review(p_set uuid, p_answers jsonb)
returns jsonb language sql stable security definer set search_path = public as $$
  select coalesce(jsonb_agg(jsonb_build_object(
    'id', q.id, 'position', q.position, 'question', q.question, 'options', q.options,
    'picked', case when (p_answers ->> q.id::text) ~ '^[0-4]$' then (p_answers ->> q.id::text)::int else null end,
    'correct', q.correct, 'explanation', q.explanation, 'topic', q.topic) order by q.position), '[]'::jsonb)
  from public.mock_questions q where q.set_id = p_set;
$$;
revoke all on function public.mock_build_review(uuid, jsonb) from public, anon, authenticated;

create or replace function public.mock_submit(p_mobile text, p_reg_no text, p_set uuid, p_answers jsonb, p_seconds integer, p_mode text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare rid uuid; s public.mock_sets%rowtype; tot integer; c integer; w integer; k integer; sc numeric; aid uuid; ans jsonb;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into s from public.mock_sets where id = p_set and status = 'published';
  if not found then raise exception 'सेट नहीं मिला'; end if;
  ans := coalesce(p_answers, '{}'::jsonb);
  select count(*) into tot from public.mock_questions where set_id = p_set;
  select
    count(*) filter (where case when (ans ->> q.id::text) ~ '^[0-4]$' then (ans ->> q.id::text)::int = q.correct else false end),
    count(*) filter (where case when (ans ->> q.id::text) ~ '^[0-4]$' then (ans ->> q.id::text)::int <> q.correct else false end)
    into c, w
  from public.mock_questions q where q.set_id = p_set;
  k := tot - c - w;
  sc := c - w * s.negative;
  insert into public.mock_attempts (set_id, registration_id, answers, score, total, correct, wrong, skipped, seconds, mode)
  values (p_set, rid, ans, sc, tot, c, w, k, p_seconds, case when p_mode = 'practice' then 'practice' else 'test' end)
  returning id into aid;
  return jsonb_build_object('attempt_id', aid, 'set_title', s.title, 'score', sc, 'total', tot, 'correct', c,
    'wrong', w, 'skipped', k, 'negative', s.negative, 'seconds', p_seconds,
    'review', public.mock_build_review(p_set, ans));
end; $$;

create or replace function public.mock_my_attempts(p_mobile text, p_reg_no text)
returns table(id uuid, set_id uuid, set_title text, score numeric, total integer, correct integer, wrong integer,
              skipped integer, seconds integer, mode text, created_at timestamptz)
language plpgsql stable security definer set search_path = public as $$
declare rid uuid;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  return query
  select a.id, a.set_id, s.title, a.score, a.total, a.correct, a.wrong, a.skipped, a.seconds, a.mode, a.created_at
  from public.mock_attempts a join public.mock_sets s on s.id = a.set_id
  where a.registration_id = rid order by a.created_at desc limit 30;
end; $$;

create or replace function public.mock_get_attempt(p_mobile text, p_reg_no text, p_attempt uuid)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare rid uuid; a public.mock_attempts%rowtype; st text;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into a from public.mock_attempts where id = p_attempt and registration_id = rid;
  if not found then raise exception 'प्रयास नहीं मिला'; end if;
  select title into st from public.mock_sets where id = a.set_id;
  return jsonb_build_object('attempt_id', a.id, 'set_title', st, 'score', a.score, 'total', a.total, 'correct', a.correct,
    'wrong', a.wrong, 'skipped', a.skipped, 'seconds', a.seconds, 'review', public.mock_build_review(a.set_id, a.answers));
end; $$;

revoke all on function public.mock_list_sets(text, text) from public;
revoke all on function public.mock_get_set(text, text, uuid) from public;
revoke all on function public.mock_check_answer(text, text, uuid, integer) from public;
revoke all on function public.mock_submit(text, text, uuid, jsonb, integer, text) from public;
revoke all on function public.mock_my_attempts(text, text) from public;
revoke all on function public.mock_get_attempt(text, text, uuid) from public;
grant execute on function public.mock_list_sets(text, text) to anon, authenticated;
grant execute on function public.mock_get_set(text, text, uuid) to anon, authenticated;
grant execute on function public.mock_check_answer(text, text, uuid, integer) to anon, authenticated;
grant execute on function public.mock_submit(text, text, uuid, jsonb, integer, text) to anon, authenticated;
grant execute on function public.mock_my_attempts(text, text) to anon, authenticated;
grant execute on function public.mock_get_attempt(text, text, uuid) to anon, authenticated;
notify pgrst, 'reload schema';
