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
