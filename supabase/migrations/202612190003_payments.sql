-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
create table if not exists public.library_payments (
  id uuid primary key default gen_random_uuid(),
  registration_id uuid not null references public.library_registrations(id) on delete cascade,
  amount integer not null check (amount > 0 and amount <= 100000),
  method text not null default 'upi' check (method in ('upi','cash','other')),
  utr text check (utr is null or utr ~ '^[A-Za-z0-9]{6,30}$'),
  status text not null default 'submitted' check (status in ('submitted','verified','rejected')),
  months integer not null default 1 check (months between 1 and 12),
  period_start date,
  period_end date,
  note text,
  verified_by uuid references auth.users(id),
  verified_at timestamptz,
  created_at timestamptz not null default now()
);
create unique index if not exists library_payments_utr_uniq
  on public.library_payments (upper(utr)) where utr is not null and status <> 'rejected';
create index if not exists library_payments_reg_idx on public.library_payments (registration_id, created_at desc);

alter table public.library_payments enable row level security;
revoke all on public.library_payments from public, anon, authenticated;
grant select on public.library_payments to authenticated;
drop policy if exists "Library admins read payments" on public.library_payments;
create policy "Library admins read payments" on public.library_payments
  for select to authenticated using (public.is_library_admin());

-- internal helpers (not callable from the website)
create or replace function public.library_find_member(p_mobile text, p_reg_no text)
returns uuid language sql stable security definer set search_path = public as $$
  select r.id from public.library_registrations r
  where right(regexp_replace(r.mobile, '\D', '', 'g'), 10) = right(regexp_replace(p_mobile, '\D', '', 'g'), 10)
    and upper(substr(replace(r.id::text, '-', ''), 1, 8)) = upper(right(trim(p_reg_no), 8))
    and r.status in ('pending', 'active')
  limit 1;
$$;
create or replace function public.library_next_period_start(p_reg uuid)
returns date language sql stable security definer set search_path = public as $$
  select coalesce(
    (select max(period_end) + 1 from public.library_payments where registration_id = p_reg and status = 'verified'),
    (select joining_date from public.library_registrations where id = p_reg));
$$;
revoke all on function public.library_find_member(text, text) from public, anon, authenticated;
revoke all on function public.library_next_period_start(uuid) from public, anon, authenticated;

-- member: submit the UTR after paying (fee amount is fixed here: 450)
create or replace function public.member_submit_payment(p_mobile text, p_reg_no text, p_utr text)
returns void language plpgsql security definer set search_path = public as $$
declare rid uuid; u text;
begin
  rid := public.library_find_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'मोबाइल नंबर या Registration Number गलत है।'; end if;
  u := upper(trim(coalesce(p_utr, '')));
  if u !~ '^[A-Z0-9]{6,30}$' then raise exception 'UTR / Transaction ID सही नहीं है।'; end if;
  if (select count(*) from public.library_payments
       where registration_id = rid and created_at > now() - interval '1 day') >= 5 then
    raise exception 'आज की सीमा पूरी हो गई। कल फिर प्रयास करें।';
  end if;
  insert into public.library_payments (registration_id, amount, method, utr, status)
  values (rid, 450, 'upi', u, 'submitted');
exception when unique_violation then
  raise exception 'यह UTR पहले ही जमा हो चुका है।';
end; $$;

-- member: see own payment history (no personal data of others)
create or replace function public.member_payments(p_mobile text, p_reg_no text)
returns table(amount integer, status text, period_end date, created_at timestamptz)
language sql stable security definer set search_path = public as $$
  select p.amount, p.status, p.period_end, p.created_at
  from public.library_payments p
  where p.registration_id = public.library_find_member(p_mobile, p_reg_no)
  order by p.created_at desc limit 12;
$$;
grant execute on function public.member_submit_payment(text, text, text) to anon, authenticated;
grant execute on function public.member_payments(text, text) to anon, authenticated;

-- admin: verify (or reject) a submitted payment. First verified payment also activates a pending registration.
create or replace function public.admin_verify_payment(
  p_payment_id uuid, p_approve boolean, p_months integer default 1, p_amount integer default null)
returns void language plpgsql security definer set search_path = public as $$
declare pay public.library_payments%rowtype; start_d date; m integer := coalesce(p_months, 1);
begin
  if auth.uid() is null or not public.is_library_admin() then raise exception 'Library admin access required'; end if;
  select * into pay from public.library_payments where id = p_payment_id for update;
  if not found then raise exception 'Payment not found'; end if;
  if pay.status <> 'submitted' then raise exception 'Only submitted payments can be verified'; end if;
  if not p_approve then
    update public.library_payments set status = 'rejected', verified_by = auth.uid(), verified_at = now() where id = pay.id;
    return;
  end if;
  start_d := public.library_next_period_start(pay.registration_id);
  update public.library_payments set status = 'verified', amount = coalesce(p_amount, amount), months = m,
    period_start = start_d, period_end = (start_d + make_interval(months => m))::date - 1,
    verified_by = auth.uid(), verified_at = now() where id = pay.id;
  update public.library_registrations set status = 'active' where id = pay.registration_id and status = 'pending';
end; $$;

-- admin: record a payment received directly (cash / UPI seen in own app)
create or replace function public.admin_record_payment(
  p_registration_id uuid, p_amount integer, p_method text, p_utr text, p_months integer, p_note text)
returns uuid language plpgsql security definer set search_path = public as $$
declare start_d date; m integer := coalesce(p_months, 1); new_id uuid; st text;
begin
  if auth.uid() is null or not public.is_library_admin() then raise exception 'Library admin access required'; end if;
  select status into st from public.library_registrations where id = p_registration_id for update;
  if not found then raise exception 'Registration not found'; end if;
  if st not in ('pending', 'active') then raise exception 'Cancelled membership par payment darj nahi ho sakta'; end if;
  start_d := public.library_next_period_start(p_registration_id);
  insert into public.library_payments (registration_id, amount, method, utr, status, months, period_start, period_end, note, verified_by, verified_at)
  values (p_registration_id, p_amount, coalesce(nullif(p_method, ''), 'cash'), nullif(upper(trim(coalesce(p_utr, ''))), ''), 'verified', m,
          start_d, (start_d + make_interval(months => m))::date - 1, nullif(trim(coalesce(p_note, '')), ''), auth.uid(), now())
  returning id into new_id;
  update public.library_registrations set status = 'active' where id = p_registration_id and status = 'pending';
  return new_id;
exception when unique_violation then
  raise exception 'यह UTR पहले ही दर्ज है।';
end; $$;
revoke all on function public.admin_verify_payment(uuid, boolean, integer, integer) from public, anon;
revoke all on function public.admin_record_payment(uuid, integer, text, text, integer, text) from public, anon;
grant execute on function public.admin_verify_payment(uuid, boolean, integer, integer) to authenticated;
grant execute on function public.admin_record_payment(uuid, integer, text, text, integer, text) to authenticated;
