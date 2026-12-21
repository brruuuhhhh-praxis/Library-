// Central brand configuration
export const LIBRARY_HONORIFIC = 'श्री जी';
export const LIBRARY_BRAND_NAME = 'लाइब्रेरी';
export const LIBRARY_NAME = `${LIBRARY_HONORIFIC} ${LIBRARY_BRAND_NAME}`;
export const LIBRARY_NAME_EN = 'SHREE JI LIBRARY';
export const LIBRARY_TAGLINE = 'पढ़ाई के साथ, सफलता की ओर';

// WhatsApp channel (floating button on every page)
export const WHATSAPP_CHANNEL_URL = 'https://whatsapp.com/channel/0029VbEFugm3mFY9avZTje0k';

// Registration form ke naye fields yahin jodo - koi aur file / database change nahi.
// type: text | tel | date | select | textarea.  Data library_registrations.extra mein jata hai.
export const REGISTRATION_EXTRA_FIELDS = [
  { name: 'target_exam', label: 'तैयारी / कोर्स', type: 'select', required: false, options: ['UPSC', 'RAS / RPSC', 'SSC', 'Banking', 'Railway', 'Police / Army', 'School / College', 'अन्य'] },
  // { name: 'whatsapp', label: 'WhatsApp नंबर', type: 'tel', required: false },
];

// Fee / UPI (fee badalni ho to SQL ke member_submit_payment mein bhi 450 badalna)
export const LIBRARY_FEE = 450;
export const UPI_ID = 'shokysoni@ybl';
export const UPI_PAYEE = 'Shree Ji Library';

// Razorpay + Supabase setup poora hone ke baad ise true karo.
export const PAYMENT_GATEWAY_ENABLED = false;

// Testing phase: Current Affairs + Issues only for logged-in members (and admins).
// Jab sab theek chale: false karke push karo -> sabke liye public.
export const CONTENT_MEMBERS_ONLY = true;
