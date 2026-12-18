-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
-- Also adds the "extra" column the new registration form needs.
alter table public.library_registrations
  add column if not exists extra jsonb not null default '{}'::jsonb;

-- Admin may enter old members with partial details.
alter table public.library_registrations
  alter column date_of_birth drop not null,
  alter column father_name drop not null,
  alter column emergency_contact drop not null;

create or replace function public.admin_add_seat_member(
  p_seat_no integer, p_full_name text, p_father_name text, p_date_of_birth date,
  p_mobile text, p_alternate_mobile text, p_address text, p_emergency_contact text,
  p_id_type text, p_joining_date date, p_note text)
returns uuid language plpgsql security definer set search_path = public as $$
declare s_status text; new_id uuid;
begin
  if auth.uid() is null or not public.is_library_admin() then
    raise exception 'Library admin access required';
  end if;
  select status into s_status from public.library_seats where seat_no = p_seat_no for update;
  if not found then raise exception 'Seat not found'; end if;
  if exists (select 1 from public.library_registrations
              where seat_no = p_seat_no and status in ('pending','active')) then
    raise exception 'इस सीट पर पहले से सदस्य है। पहले उसे Edit या Cancel करें।';
  end if;
  update public.library_seats set status = 'available', updated_at = now() where seat_no = p_seat_no;
  insert into public.library_registrations
    (full_name, father_name, date_of_birth, mobile, alternate_mobile, address,
     emergency_contact, id_type, joining_date, seat_no, status, extra)
  values (trim(p_full_name), nullif(trim(coalesce(p_father_name,'')),''), p_date_of_birth,
     trim(p_mobile), nullif(trim(coalesce(p_alternate_mobile,'')),''), trim(p_address),
     nullif(trim(coalesce(p_emergency_contact,'')),''),
     coalesce(nullif(p_id_type,''),'Aadhaar Card'), coalesce(p_joining_date, current_date),
     p_seat_no, 'active',
     case when nullif(trim(coalesce(p_note,'')),'') is null then '{}'::jsonb
          else jsonb_build_object('admin_note', trim(p_note)) end)
  returning id into new_id;
  insert into public.library_admin_audit_log (action, registration_id, seat_no, old_status, new_status)
  values ('seat_status_changed', new_id, p_seat_no, s_status, 'booked');
  return new_id;
end; $$;

create or replace function public.admin_update_library_registration(
  p_registration_id uuid, p_full_name text, p_father_name text, p_date_of_birth date,
  p_mobile text, p_alternate_mobile text, p_address text, p_emergency_contact text,
  p_id_type text, p_joining_date date, p_note text)
returns void language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null or not public.is_library_admin() then
    raise exception 'Library admin access required';
  end if;
  update public.library_registrations set
    full_name = trim(p_full_name),
    father_name = nullif(trim(coalesce(p_father_name,'')),''),
    date_of_birth = p_date_of_birth,
    mobile = trim(p_mobile),
    alternate_mobile = nullif(trim(coalesce(p_alternate_mobile,'')),''),
    address = trim(p_address),
    emergency_contact = nullif(trim(coalesce(p_emergency_contact,'')),''),
    id_type = coalesce(nullif(p_id_type,''), id_type),
    joining_date = coalesce(p_joining_date, joining_date),
    extra = case when nullif(trim(coalesce(p_note,'')),'') is null then coalesce(extra,'{}'::jsonb) - 'admin_note'
                 else coalesce(extra,'{}'::jsonb) || jsonb_build_object('admin_note', trim(p_note)) end
  where id = p_registration_id and status in ('pending','active');
  if not found then raise exception 'Active/pending registration not found'; end if;
end; $$;

revoke all on function public.admin_add_seat_member(integer,text,text,date,text,text,text,text,text,date,text) from public, anon;
revoke all on function public.admin_update_library_registration(uuid,text,text,date,text,text,text,text,text,date,text) from public, anon;
grant execute on function public.admin_add_seat_member(integer,text,text,date,text,text,text,text,text,date,text) to authenticated;
grant execute on function public.admin_update_library_registration(uuid,text,text,date,text,text,text,text,text,date,text) to authenticated;
