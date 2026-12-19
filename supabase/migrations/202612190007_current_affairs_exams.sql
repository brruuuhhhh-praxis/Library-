-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
alter table public.current_affairs
  add column if not exists exams text[] not null default '{}'::text[];
