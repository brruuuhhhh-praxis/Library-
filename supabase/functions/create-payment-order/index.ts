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
