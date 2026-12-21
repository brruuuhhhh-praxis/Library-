// Splits pasted text into articles. Works for ChatGPT output (labels may be **bold**).
export const CATEGORIES = ['भारतीय राजव्यवस्था', 'अर्थव्यवस्था', 'अंतरराष्ट्रीय संबंध', 'पर्यावरण', 'विज्ञान एवं प्रौद्योगिकी', 'सामाजिक न्याय', 'आंतरिक सुरक्षा', 'भूगोल', 'कृषि एवं ग्रामीण विकास', 'शिक्षा एवं स्वास्थ्य', 'प्रशासन एवं पंचायती राज', 'राजस्थान', 'पुरस्कार एवं खेल', 'अन्य'];

const RULES = [
  [/राजस्थान|rajasthan/i, 'राजस्थान'],
  [/राजव्यवस्था|polity|governance|संविधान|न्यायपालिका|सर्वोच्च न्यायालय|सुप्रीम कोर्ट/i, 'भारतीय राजव्यवस्था'],
  [/अर्थव्यवस्था|economy|economic|बैंकिंग|बजट|रिज़र्व बैंक|रिजर्व बैंक|rbi|gdp/i, 'अर्थव्यवस्था'],
  [/अंतर.?राष्ट्रीय|international|विदेश|कूटनीति|brics|ब्रिक्स|संयुक्त राष्ट्र/i, 'अंतरराष्ट्रीय संबंध'],
  [/पर्यावरण|environment|ecology|जलवायु|वन्यजीव/i, 'पर्यावरण'],
  [/विज्ञान|प्रौद्योगिकी|तकनीक|science|tech|अंतरिक्ष|इसरो/i, 'विज्ञान एवं प्रौद्योगिकी'],
  [/कृषि|खेती|किसान|agricultur|farm|बागवानी|पशुपालन|ग्रामीण|फसल|उद्यान/i, 'कृषि एवं ग्रामीण विकास'],
  [/शिक्षा|education|स्कूल|बोर्ड|परीक्षा|स्वास्थ्य|health|चिकित्सा|अस्पताल/i, 'शिक्षा एवं स्वास्थ्य'],
  [/पंचायत|प्रशासन|चुनाव|निर्वाचन|नगर निगम|नगर पालिका|जिला प्रमुख/i, 'प्रशासन एवं पंचायती राज'],
  [/सामाजिक|social|कल्याण/i, 'सामाजिक न्याय'],
  [/सुरक्षा|security|defence|रक्षा|आतंक|सेना/i, 'आंतरिक सुरक्षा'],
  [/भूगोल|geography/i, 'भूगोल'],
  [/पुरस्कार|खेल|sport|award|सम्मान/i, 'पुरस्कार एवं खेल'],
];
const PLACES = /जयपुर|जोधपुर|उदयपुर|बीकानेर|कोटा|अजमेर|बूंदी|भरतपुर|अलवर|सीकर|झुंझुनूं|नागौर|पाली|जैसलमेर|बाड़मेर|श्रीगंगानगर|हनुमानगढ़|चूरू|दौसा|करौली|टोंक|बारां|झालावाड़|सवाई माधोपुर|राजसमंद|चित्तौड़गढ़|भीलवाड़ा|प्रतापगढ़|डूंगरपुर|बांसवाड़ा|सिरोही|जालोर|धौलपुर/;

function firstRule(s) {
  for (const [re, cat] of RULES) if (re.test(s)) return cat;
  return '';
}

export function normalizeCategory(raw) {
  const s = String(raw || '').trim();
  if (CATEGORIES.includes(s)) return { category: s, known: true };
  const hit = firstRule(s);
  return hit ? { category: hit, known: true } : { category: 'अन्य', known: false };
}

// Best guess from title + start of the text (used when the category is missing/unknown)
export function inferCategory(text) {
  const s = String(text || '');
  const head = s.slice(0, 200);
  return firstRule(head) || (PLACES.test(s) ? 'राजस्थान' : '') || firstRule(s) || 'अन्य';
}

const LABEL = (names) => new RegExp('^\\s*[*#_>\\s]*(?:' + names + ')[*_\\s]*[:：][*_\\s]*(.*?)[*_\\s]*$', 'i');
const TITLE_RE = LABEL('TITLE|शीर्षक');
const CAT_RE = LABEL('CATEGORY|श्रेणी|विषय');
const DATE_RE = LABEL('DATE|तारीख|दिनांक');
const CONTENT_RE = new RegExp('^\\s*[*#_>\\s]*(?:CONTENT|कंटेंट|सामग्री|विवरण)[*_\\s]*[:：][*_\\s]*(.*)$', 'i');
const META_LINE = /^[^:：]{1,40}[:：]\s*\S/; // "स्थान: जयपुर", "प्रकाशन: 19 दिसंबर 2026"

function blocksOf(text) {
  const t = String(text || '').replace(/\r\n?/g, '\n');
  const out = [];
  const re = /={2,}\s*ARTICLE\s*START\s*={2,}([\s\S]*?)={2,}\s*ARTICLE\s*END\s*={2,}/gi;
  let m;
  while ((m = re.exec(t))) out.push(m[1]);
  if (out.length) return out;
  return t.split(/^\s*[*#_\s]*ARTICLE\s*\d+[*_\s]*:?\s*$/gim).map((x) => x.trim()).filter(Boolean);
}

export function parseBulk(text) {
  const articles = [];
  const warnings = [];
  blocksOf(text).forEach((block, idx) => {
    const lines = block.split('\n');
    const hasContentLabel = lines.some((l) => CONTENT_RE.test(l));
    let title = '', cat = '', date = '';
    const meta = [];
    const content = [];
    let inContent = false;
    for (const line of lines) {
      if (inContent) { content.push(line); continue; }
      let m;
      if (!title && (m = TITLE_RE.exec(line))) { title = m[1].trim(); continue; }
      if (!cat && (m = CAT_RE.exec(line))) { cat = m[1].trim(); continue; }
      if (!date && (m = DATE_RE.exec(line))) { const d = /(\d{4}-\d{2}-\d{2})/.exec(m[1]); if (d) date = d[1]; continue; }
      if ((m = CONTENT_RE.exec(line))) { inContent = true; if (m[1].trim()) content.push(m[1]); continue; }
      if (!line.trim()) continue;
      if (hasContentLabel) {
        // lines before "CONTENT:" (तारीख / स्थान / संदर्भ ...) are kept as a small info line, never as content
        if (title && META_LINE.test(line.trim())) meta.push(line.trim().replace(/^[*_>\s-]+|[*_\s]+$/g, ''));
        continue;
      }
      if (title) { inContent = true; content.push(line); } // no CONTENT: label at all
    }
    const body = content.join('\n').trim();
    let { category, known } = normalizeCategory(cat);
    if (!known) {
      const guess = inferCategory(`${title} ${body.slice(0, 300)}`);
      warnings.push(`आर्टिकल ${idx + 1}: श्रेणी "${cat || 'खाली'}" पहचानी नहीं गई; ${guess === 'अन्य' ? '"अन्य" रखी गई है' : `अनुमान से "${guess}" रखी गई है`}।`);
      category = guess;
    }
    const problems = [];
    if (title.length < 3) problems.push('शीर्षक नहीं मिला');
    if (title.length > 200) problems.push('शीर्षक बहुत लंबा है');
    if (body.length < 10) problems.push('कंटेंट बहुत छोटा या खाली है');
    articles.push({ title, category, content: body, meta: meta.join(' · '), date, problems });
  });
  return { articles, warnings };
}
