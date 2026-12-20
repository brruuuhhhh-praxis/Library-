-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
create table if not exists public.current_affairs_inbox (
  id uuid primary key default gen_random_uuid(),
  raw_text text not null check (char_length(raw_text) between 20 and 8000),
  source_name text not null check (char_length(source_name) between 2 and 100),
  source_url text not null check (source_url ~* '^https?://[^[:space:]]+$'),
  category text not null check (category in ('national', 'international', 'rajasthan')),
  event_date date not null,
  auto_publish boolean not null default true,
  status text not null default 'new' check (status in ('new', 'done', 'error')),
  error text,
  created_at timestamptz not null default now(),
  processed_at timestamptz
);
create index if not exists current_affairs_inbox_status_idx on public.current_affairs_inbox (status, created_at);

alter table public.current_affairs_inbox enable row level security;
revoke all on public.current_affairs_inbox from public, anon, authenticated;
grant select, insert, update, delete on public.current_affairs_inbox to authenticated;
drop policy if exists "Admins manage inbox" on public.current_affairs_inbox;
create policy "Admins manage inbox" on public.current_affairs_inbox
  for all to authenticated using (public.is_library_admin()) with check (public.is_library_admin());

notify pgrst, 'reload schema';
