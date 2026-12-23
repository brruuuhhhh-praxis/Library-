#!/usr/bin/env python3
"""Shree Ji Library patch: Razorpay payment gateway (auto-confirm via webhook).
Run from project root AFTER apply_payment_system.py:
    python apply_payment_gateway.py   then   npm run build
Button stays OFF (PAYMENT_GATEWAY_ENABLED = false) until you finish Razorpay + Supabase setup.
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/PayBox.jsx', 'src/AdminPayments.jsx', 'src/libraryConfig.js'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Pehle apply_payment_system.py chalao.')

def w(path, text, backup=False):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    if backup and p.exists():
        shutil.copy(p, str(p) + '.before-gateway')
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def patch(path, old, new, marker):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    if t.count(old) != 1:
        sys.exit(f'ERROR {path}: expected text not found exactly once -> {old[:70]!r}')
    shutil.copy(p, str(p) + '.before-gateway')
    p.write_text(t.replace(old, new), encoding='utf-8')
    print('patched', path)

# ---------- SQL ----------
w('supabase/migrations/202612190004_payment_gateway.sql', r'''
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
''')

# ---------- Edge Functions ----------
w('supabase/functions/create-payment-order/index.ts', r'''
// Creates a Razorpay order for a member. Deploy with "Verify JWT" OFF.
// Secrets needed: RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET  (optional: LIBRARY_FEE, default 450)
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
};
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  try {
    const { mobile, reg_no } = await req.json();
    const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
    const { data: rid } = await sb.rpc("library_find_member", { p_mobile: String(mobile ?? ""), p_reg_no: String(reg_no ?? "") });
    if (!rid) return json({ error: "मोबाइल नंबर या Registration Number गलत है।" }, 400);

    const since = new Date(Date.now() - 86400000).toISOString();
    const { count } = await sb.from("library_payments").select("id", { count: "exact", head: true })
      .eq("registration_id", rid).eq("status", "created").gte("created_at", since);
    if ((count ?? 0) >= 10) return json({ error: "आज की सीमा पूरी हो गई। कल फिर प्रयास करें।" }, 429);

    const keyId = Deno.env.get("RAZORPAY_KEY_ID")!;
    const keySecret = Deno.env.get("RAZORPAY_KEY_SECRET")!;
    const fee = Number(Deno.env.get("LIBRARY_FEE") ?? 450);

    const r = await fetch("https://api.razorpay.com/v1/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Basic " + btoa(`${keyId}:${keySecret}`) },
      body: JSON.stringify({
        amount: fee * 100, currency: "INR",
        receipt: `${String(rid).slice(0, 8)}-${Date.now().toString(36)}`,
        notes: { registration_id: String(rid) },
      }),
    });
    const order = await r.json();
    if (!r.ok) { console.error("razorpay order error", JSON.stringify(order)); return json({ error: "ऑनलाइन भुगतान अभी शुरू नहीं हो सका।" }, 502); }

    const { error } = await sb.from("library_payments").insert({
      registration_id: rid, amount: fee, method: "upi", status: "created", gateway_order_id: order.id,
    });
    if (error) { console.error(error); return json({ error: "ऑर्डर सेव नहीं हुआ।" }, 500); }
    return json({ order_id: order.id, key_id: keyId, amount: order.amount });
  } catch (e) {
    console.error(e);
    return json({ error: "कुछ गड़बड़ हुई। फिर प्रयास करें।" }, 500);
  }
});
''')

w('supabase/functions/razorpay-webhook/index.ts', r'''
// Receives Razorpay webhooks, verifies the signature, then marks the payment verified.
// Deploy with "Verify JWT" OFF. Secret needed: RAZORPAY_WEBHOOK_SECRET
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const enc = new TextEncoder();
async function hmacHex(secret: string, body: string) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, enc.encode(body));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
function safeEqual(a: string, b: string) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return new Response("ok");
  const body = await req.text();
  const sig = req.headers.get("x-razorpay-signature") ?? "";
  const expected = await hmacHex(Deno.env.get("RAZORPAY_WEBHOOK_SECRET")!, body);
  if (!safeEqual(sig, expected)) return new Response("bad signature", { status: 400 });

  let evt: any;
  try { evt = JSON.parse(body); } catch { return new Response("bad json", { status: 400 }); }
  if (evt.event !== "payment.captured" && evt.event !== "order.paid") return new Response("ignored");

  const pay = evt.payload?.payment?.entity;
  if (!pay?.order_id || !pay?.id || pay.status !== "captured") return new Response("ignored");

  const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
  const { data, error } = await sb.rpc("gateway_confirm_payment", {
    p_order_id: pay.order_id, p_payment_id: pay.id, p_amount_paise: pay.amount, p_method: pay.method ?? "other",
  });
  if (error) { console.error(error); return new Response("error", { status: 500 }); } // Razorpay will retry
  console.log("confirm result:", data, pay.order_id);
  return new Response("ok");
});
''')

# ---------- Config flag ----------
cfg = ROOT / 'src' / 'libraryConfig.js'
ct = cfg.read_text(encoding='utf-8')
if 'PAYMENT_GATEWAY_ENABLED' not in ct:
    cfg.write_text(ct.rstrip('\n') + r'''

// Razorpay + Supabase setup poora hone ke baad ise true karo.
export const PAYMENT_GATEWAY_ENABLED = false;
''', encoding='utf-8')
    print('patched src/libraryConfig.js')

# ---------- PayBox (full rewrite) ----------
w('src/PayBox.jsx', r'''
import React, { useState } from 'react';
import { Copy } from 'lucide-react';
import { supabase } from './lib/supabase.js';
import { LIBRARY_FEE, LIBRARY_NAME, UPI_ID, UPI_PAYEE, PAYMENT_GATEWAY_ENABLED } from './libraryConfig.js';
import './admin-seat.css';

function loadCheckout() {
  return new Promise((resolve, reject) => {
    if (window.Razorpay) return resolve();
    const s = document.createElement('script');
    s.src = 'https://checkout.razorpay.com/v1/checkout.js';
    s.onload = () => resolve();
    s.onerror = () => reject(new Error('पेमेंट पेज लोड नहीं हुआ। इंटरनेट जाँचें।'));
    document.body.appendChild(s);
  });
}

export default function PayBox({ mobile, regNo, onDone }) {
  const [utr, setUtr] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const link = `upi://pay?pa=${UPI_ID}&pn=${encodeURIComponent(UPI_PAYEE)}&am=${LIBRARY_FEE}&cu=INR&tn=${encodeURIComponent('Library fee ' + regNo)}`;

  async function payOnline() {
    setError(''); setMsg(''); setBusy(true);
    try {
      if (!supabase) throw new Error('अभी चालू नहीं है।');
      const { data, error: err } = await supabase.functions.invoke('create-payment-order', { body: { mobile, reg_no: regNo } });
      if (err) { let m = ''; try { m = (await err.context.json()).error; } catch { /* ignore */ } throw new Error(m || 'ऑनलाइन भुगतान अभी शुरू नहीं हो सका।'); }
      if (data?.error) throw new Error(data.error);
      await loadCheckout();
      const rz = new window.Razorpay({
        key: data.key_id, amount: data.amount, currency: 'INR', order_id: data.order_id,
        name: LIBRARY_NAME, description: `Library fee ${regNo}`, prefill: { contact: mobile }, theme: { color: '#b3202e' },
        handler: () => {
          setMsg('भुगतान मिल गया! कुछ सेकंड में आपकी सदस्यता अपडेट हो जाएगी।');
          if (onDone) { setTimeout(onDone, 3000); setTimeout(onDone, 10000); }
        },
      });
      rz.on('payment.failed', () => setError('भुगतान सफल नहीं हुआ। कृपया फिर प्रयास करें।'));
      rz.open();
    } catch (e) { setError(e.message || 'भुगतान शुरू नहीं हो सका।'); }
    finally { setBusy(false); }
  }

  async function copy() { try { await navigator.clipboard.writeText(UPI_ID); setMsg('UPI ID कॉपी हो गई।'); } catch { setMsg(`UPI ID: ${UPI_ID}`); } }
  async function sendUtr(e) {
    e.preventDefault(); setError(''); setMsg('');
    if (!supabase) { setError('अभी चालू नहीं है।'); return; }
    setBusy(true);
    const { error: err } = await supabase.rpc('member_submit_payment', { p_mobile: mobile, p_reg_no: regNo, p_utr: utr });
    setBusy(false);
    if (err) { setError(err.message || 'UTR जमा नहीं हुआ।'); return; }
    setUtr(''); setMsg('धन्यवाद! UTR मिल गया। लाइब्रेरी जाँचकर आपकी सदस्यता सक्रिय करेगी।');
    if (onDone) onDone();
  }

  const manual = <>
    <div className="pay-actions">
      <a className="booking-submit" href={link}>UPI ऐप से ₹{LIBRARY_FEE} भरें</a>
      <button type="button" className="booking-print" onClick={copy}><Copy size={15} /> UPI ID कॉपी करें</button>
    </div>
    <p className="pay-hint">UPI ID: <b>{UPI_ID}</b>। बटन सिर्फ फोन में चलता है। न चले तो इस UPI ID पर ₹{LIBRARY_FEE} भेजें और टिप्पणी में Registration Number ({regNo}) लिखें।</p>
    <form onSubmit={sendUtr} className="pay-form">
      <label>पेमेंट के बाद UTR / Transaction ID (UPI ऐप में 12 अंक)<input value={utr} onChange={e => setUtr(e.target.value)} required minLength="6" maxLength="30" placeholder="जैसे 412345678901" /></label>
      <button className="booking-submit" type="submit" disabled={busy}>{busy ? 'भेजा जा रहा है…' : 'UTR जमा करें'}</button>
    </form>
  </>;

  return <div className="pay-box">
    <h3>फीस भुगतान · ₹{LIBRARY_FEE} / महीना</h3>
    {PAYMENT_GATEWAY_ENABLED ? <>
      <button type="button" className="booking-submit" onClick={payOnline} disabled={busy}>{busy ? 'खुल रहा है…' : `ऑनलाइन भुगतान करें (UPI / कार्ड) ₹${LIBRARY_FEE}`}</button>
      <p className="pay-hint">भुगतान होते ही सदस्यता अपने-आप सक्रिय हो जाती है।</p>
      <details><summary>या UPI ID / UTR से भुगतान करें</summary>{manual}</details>
    </> : manual}
    {error && <div className="booking-error" role="alert">{error}</div>}
    {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
  </div>;
}
''', backup=True)

# ---------- Admin: hide unpaid attempts ----------
patch('src/AdminPayments.jsx', ".eq('registration_id', record.id).order(",
      ".eq('registration_id', record.id).neq('status', 'created').order(", "neq('status', 'created')")

print('\nDONE. 1) 0004 SQL Supabase mein run karo  2) Razorpay + Edge Functions setup (chat wale steps)  3) npm run build && git push')
