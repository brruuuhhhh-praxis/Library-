-- Run once in Supabase Dashboard > SQL Editor (safe to re-run). Needs migration 0003 (payments) first.
alter table public.library_payments
  add column if not exists gateway_order_id text,
  add column if not exists gateway_payment_id text;
create unique index if not exists library_payments_gw_order_uniq
  on public.library_payments (gateway_order_id) where gateway_order_id is not null;
create unique index if not exists library_payments_gw_pay_uniq
  on public.library_payments (gateway_payment_id) where gateway_payment_id is not null;

-- 'created' = checkout opened but not paid yet (hidden from member and admin lists)
alter table public.library_payments drop constraint if exists library_payments_status_check;
alter table public.library_payments add constraint library_payments_status_check
  check (status in ('created','submitted','verified','rejected'));

create or replace function public.member_payments(p_mobile text, p_reg_no text)
returns table(amount integer, status text, period_end date, created_at timestamptz)
language sql stable security definer set search_path = public as $$
  select p.amount, p.status, p.period_end, p.created_at
  from public.library_payments p
  where p.registration_id = public.library_find_member(p_mobile, p_reg_no) and p.status <> 'created'
  order by p.created_at desc limit 12;
$$;

create or replace function public.member_submit_payment(p_mobile text, p_reg_no text, p_utr text)
returns void language plpgsql security definer set search_path = public as $$
declare rid uuid; u text;
begin
  rid := public.library_find_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'मोबाइल नंबर या Registration Number गलत है।'; end if;
  u := upper(trim(coalesce(p_utr, '')));
  if u !~ '^[A-Z0-9]{6,30}$' then raise exception 'UTR / Transaction ID सही नहीं है।'; end if;
  if (select count(*) from public.library_payments
       where registration_id = rid and status <> 'created' and created_at > now() - interval '1 day') >= 5 then
    raise exception 'आज की सीमा पूरी हो गई। कल फिर प्रयास करें।';
  end if;
  insert into public.library_payments (registration_id, amount, method, utr, status)
  values (rid, 450, 'upi', u, 'submitted');
exception when unique_violation then
  raise exception 'यह UTR पहले ही जमा हो चुका है।';
end; $$;

-- Called ONLY by the webhook Edge Function (service role). Idempotent.
create or replace function public.gateway_confirm_payment(
  p_order_id text, p_payment_id text, p_amount_paise integer, p_method text)
returns text language plpgsql security definer set search_path = public as $$
declare pay public.library_payments%rowtype; start_d date;
begin
  select * into pay from public.library_payments where gateway_order_id = p_order_id for update;
  if not found then return 'unknown_order'; end if;
  if pay.status = 'verified' then return 'already'; end if;
  if pay.status = 'rejected' then return 'rejected'; end if;
  if pay.amount * 100 <> p_amount_paise then return 'amount_mismatch'; end if;
  start_d := public.library_next_period_start(pay.registration_id);
  update public.library_payments set status = 'verified', gateway_payment_id = p_payment_id,
    method = case when p_method = 'upi' then 'upi' else 'other' end, months = 1,
    period_start = start_d, period_end = (start_d + make_interval(months => 1))::date - 1, verified_at = now()
  where id = pay.id;
  update public.library_registrations set status = 'active' where id = pay.registration_id and status = 'pending';
  return 'ok';
end; $$;
revoke all on function public.gateway_confirm_payment(text, text, integer, text) from public, anon, authenticated;
grant execute on function public.gateway_confirm_payment(text, text, integer, text) to service_role;
