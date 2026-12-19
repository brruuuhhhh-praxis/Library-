-- Run once in Supabase Dashboard > SQL Editor (safe to re-run). Needs migration 0003 (payments) first.
-- Admin "Accept": activates the registration AND records the first month's payment (cash / phone UPI).
create or replace function public.admin_approve_registration(
  p_registration_id uuid, p_amount integer, p_method text, p_utr text)
returns void language plpgsql security definer set search_path = public as $$
declare r public.library_registrations%rowtype; start_d date; u text;
begin
  if auth.uid() is null or not public.is_library_admin() then
    raise exception 'Library admin access required';
  end if;
  select * into r from public.library_registrations where id = p_registration_id for update;
  if not found then raise exception 'Registration not found'; end if;
  if r.status <> 'pending' then raise exception 'Only pending registrations can be accepted'; end if;

  u := nullif(upper(trim(coalesce(p_utr, ''))), '');
  if u is not null and u !~ '^[A-Z0-9]{6,30}$' then
    raise exception 'Transaction ID / UTR सही नहीं है।';
  end if;

  start_d := public.library_next_period_start(p_registration_id);
  insert into public.library_payments
    (registration_id, amount, method, utr, status, months, period_start, period_end, note, verified_by, verified_at)
  values (p_registration_id, coalesce(p_amount, 450),
          case when p_method in ('upi','cash','other') then p_method else 'cash' end, u, 'verified', 1,
          start_d, (start_d + make_interval(months => 1))::date - 1, 'registration accepted', auth.uid(), now());

  update public.library_registrations set status = 'active' where id = p_registration_id and status = 'pending';
  insert into public.library_admin_audit_log (action, registration_id, seat_no, old_status, new_status)
  values ('registration_confirmed', r.id, r.seat_no, r.status, 'active');
exception when unique_violation then
  raise exception 'यह Transaction ID पहले ही दर्ज है। जाँचें।';
end; $$;
revoke all on function public.admin_approve_registration(uuid, integer, text, text) from public, anon;
grant execute on function public.admin_approve_registration(uuid, integer, text, text) to authenticated;

-- ===== FAMILY ADMINS (optional, run by you only) =====
-- 1) Supabase > Authentication > Users > Add user (email + password, tick "Auto confirm").
-- 2) Then run (replace the email):
-- insert into public.library_admins (user_id)
--   select id from auth.users where email = 'family-member@example.com' on conflict do nothing;
-- Remove access later:
-- delete from public.library_admins where user_id = (select id from auth.users where email = 'family-member@example.com');
