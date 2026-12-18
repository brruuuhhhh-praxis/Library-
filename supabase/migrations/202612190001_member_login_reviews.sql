-- Run this once in Supabase Dashboard > SQL Editor.
-- 1) Future-proof registration: any new form field is stored in "extra" (no more DB changes).
alter table public.library_registrations
  add column if not exists extra jsonb not null default '{}'::jsonb;

-- 2) Member login: mobile + Registration Number (last 8 characters). Returns only safe fields.
create or replace function public.member_login(p_mobile text, p_reg_no text)
returns table(id uuid, full_name text, seat_no int, status text, joining_date date)
language sql security definer set search_path = public as $$
  select r.id, r.full_name, r.seat_no::int, r.status::text, r.joining_date
  from public.library_registrations r
  where right(regexp_replace(r.mobile, '\D', '', 'g'), 10) = right(regexp_replace(p_mobile, '\D', '', 'g'), 10)
    and upper(substr(replace(r.id::text, '-', ''), 1, 8)) = upper(right(trim(p_reg_no), 8))
  limit 1;
$$;
grant execute on function public.member_login(text, text) to anon, authenticated;

-- 3) Reviews (public after approval) and private feedback.
create table if not exists public.library_reviews (
  id uuid primary key default gen_random_uuid(),
  registration_id uuid references public.library_registrations(id) on delete set null,
  display_name text not null check (char_length(display_name) between 2 and 60),
  kind text not null default 'review' check (kind in ('review', 'feedback')),
  rating int check (rating between 1 and 5),
  comment text not null check (char_length(comment) between 3 and 600),
  is_approved boolean not null default false,
  created_at timestamptz not null default now()
);
alter table public.library_reviews enable row level security;
drop policy if exists "anyone can submit review" on public.library_reviews;
create policy "anyone can submit review" on public.library_reviews
  for insert to anon, authenticated with check (is_approved = false);
drop policy if exists "approved reviews are public" on public.library_reviews;
create policy "approved reviews are public" on public.library_reviews
  for select to anon, authenticated using (is_approved = true and kind = 'review');
-- Approve / delete reviews: Supabase Dashboard > Table Editor > library_reviews > tick is_approved.
