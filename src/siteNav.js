// Menu ek hi jagah: yahan badalne se header aur footer dono badal jaate hain.
// gated: true => jab tak "सिर्फ सदस्यों के लिए" mode chalu hai, 🔒 dikhta hai.
export const NAV_MAIN = [
  { label: 'होम', href: '#/', page: 'home' },
  { label: 'समसामयिकी', href: '#/current-affairs', page: 'current-affairs', gated: true },
  { label: 'मुद्दे', href: '#/issues', page: 'issues', gated: true },
  { label: 'मॉक टेस्ट', href: '#/mock', page: 'mock', gated: true },
  { label: 'ग्रुप स्टडी', href: '#/study', page: 'study', gated: true },
  { label: 'मेंबरशिप', href: '#/register', page: 'membership' },
  { label: 'संपर्क', href: '#/contact', page: 'contact' },
];

// Footer ke "और" wale links
export const NAV_MORE = [
  { label: 'हमारे बारे में', href: '#/about' },
  { label: 'रिव्यू और फीडबैक', href: '#/reviews' },
  { label: 'सदस्य लॉगिन', href: '#/login' },
  { label: 'एडमिन', href: '#/admin' },
];
