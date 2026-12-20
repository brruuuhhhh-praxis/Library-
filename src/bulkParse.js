// Splits pasted text into articles. Works for ChatGPT output (labels may be **bold**).
export const CATEGORIES = ['भारतीय राजव्यवस्था', 'अर्थव्यवस्था', 'अंतरराष्ट्रीय संबंध', 'पर्यावरण', 'विज्ञान एवं प्रौद्योगिकी', 'सामाजिक न्याय', 'आंतरिक सुरक्षा', 'भूगोल', 'राजस्थान', 'पुरस्कार एवं खेल', 'अन्य'];

const RULES = [
  [/राजस्थान|rajasthan/i, 'राजस्थान'],
  [/राजव्यवस्था|polity|governance|संविधान|न्यायपालिका/i, 'भारतीय राजव्यवस्था'],
  [/अर्थ|economy|economic|बैंकिंग|बजट/i, 'अर्थव्यवस्था'],
  [/अंतर.?राष्ट्रीय|international|विदेश|कूटनीति/i, 'अंतरराष्ट्रीय संबंध'],
  [/पर्यावरण|environment|ecology|जलवायु/i, 'पर्यावरण'],
  [/विज्ञान|प्रौद्योगिकी|तकनीक|science|tech|अंतरिक्ष/i, 'विज्ञान एवं प्रौद्योगिकी'],
  [/सामाजिक|social|कल्याण/i, 'सामाजिक न्याय'],
  [/सुरक्षा|security|defence|रक्षा|आतंक/i, 'आंतरिक सुरक्षा'],
  [/भूगोल|geography/i, 'भूगोल'],
  [/पुरस्कार|खेल|sport|award/i, 'पुरस्कार एवं खेल'],
];

export function normalizeCategory(raw) {
  const s = String(raw || '').trim();
  const exact = CATEGORIES.find((c) => c === s);
  if (exact) return { category: exact, known: true };
  for (const [re, cat] of RULES) if (re.test(s)) return { category: cat, known: true };
  return { category: 'अन्य', known: false };
}

const LABEL = (names) => new RegExp('^\\s*[*#_>\\s]*(?:' + names + ')[*_\\s]*[:：][*_\\s]*(.*?)[*_\\s]*$', 'i');
const TITLE_RE = LABEL('TITLE|शीर्षक');
const CAT_RE = LABEL('CATEGORY|श्रेणी|विषय');
const DATE_RE = LABEL('DATE|तारीख|दिनांक');
const CONTENT_RE = new RegExp('^\\s*[*#_>\\s]*(?:CONTENT|कंटेंट|सामग्री|विवरण)[*_\\s]*[:：][*_\\s]*(.*)$', 'i');

function blocksOf(text) {
  const t = String(text || '').replace(/\r\n?/g, '\n');
  const out = [];
  const re = /={2,}\s*ARTICLE\s*START\s*={2,}([\s\S]*?)={2,}\s*ARTICLE\s*END\s*={2,}/gi;
  let m;
  while ((m = re.exec(t))) out.push(m[1]);
  if (out.length) return out;
  // older format: lines like "ARTICLE 1"
  const parts = t.split(/^\s*[*#_\s]*ARTICLE\s*\d+[*_\s]*:?\s*$/gim).map((x) => x.trim()).filter(Boolean);
  return parts;
}

export function parseBulk(text) {
  const articles = [];
  const warnings = [];
  blocksOf(text).forEach((block, idx) => {
    const lines = block.split('\n');
    let title = '', cat = '', date = '';
    const content = [];
    let inContent = false;
    for (const line of lines) {
      if (inContent) { content.push(line); continue; }
      let m;
      if (!title && (m = TITLE_RE.exec(line))) { title = m[1].trim(); continue; }
      if (!cat && (m = CAT_RE.exec(line))) { cat = m[1].trim(); continue; }
      if (!date && (m = DATE_RE.exec(line))) { const d = /(\d{4}-\d{2}-\d{2})/.exec(m[1]); if (d) date = d[1]; continue; }
      if ((m = CONTENT_RE.exec(line))) { inContent = true; if (m[1].trim()) content.push(m[1]); continue; }
      if (title && cat && line.trim()) { inContent = true; content.push(line); } // no CONTENT: label
      // other lines before CONTENT (notes, blank) are ignored
    }
    const body = content.join('\n').trim();
    const { category, known } = normalizeCategory(cat);
    const problems = [];
    if (title.length < 3) problems.push('शीर्षक नहीं मिला');
    if (title.length > 200) problems.push('शीर्षक बहुत लंबा है');
    if (body.length < 10) problems.push('कंटेंट बहुत छोटा या खाली है');
    if (!known) warnings.push(`आर्टिकल ${idx + 1}: श्रेणी "${cat || 'खाली'}" पहचानी नहीं गई, "अन्य" रखी गई है।`);
    articles.push({ title, category, content: body, date, problems });
  });
  return { articles, warnings };
}
