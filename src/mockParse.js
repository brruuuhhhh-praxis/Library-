export const EXAMS = ['UPSC', 'RPSC / RAS', 'RSSB', 'SSC', 'RRB', 'सभी परीक्षाएँ'];
const LET = 'ABCDE';

// ---------- the powerful ChatGPT prompt ----------
export function buildPrompt({ exam, topic, count, easy, medium, hard }) {
  const n = Number(count) || 25;
  return `तुम भारत की प्रतियोगी परीक्षाओं (UPSC, RPSC/RAS, RSSB, SSC, RRB) के 15 वर्ष के अनुभवी प्रश्न-निर्माता और विषय-विशेषज्ञ हो। तुम्हें ${exam} स्तर के ${n} उच्च-गुणवत्ता वाले बहुविकल्पीय प्रश्न (MCQ) बनाने हैं।

विषय / टॉपिक: ${topic || '[यहाँ विषय लिखें]'}
भाषा: शुद्ध हिंदी (देवनागरी); महत्वपूर्ण तकनीकी शब्दों के साथ कोष्ठक में अंग्रेज़ी शब्द।

गुणवत्ता के नियम:
1. स्तर और शैली: पिछले वर्षों के असली प्रश्नों जैसी, परीक्षा के स्तर की।
2. कठिनाई का वितरण: आसान ${easy}%, मध्यम ${medium}%, कठिन ${hard}%।
3. प्रश्न-प्रकार का मिश्रण (सब एक जैसे नहीं): सीधा तथ्य-आधारित; कथन-आधारित ("कथन 1, 2, 3 में से कौन-से सही हैं" UPSC शैली); "निम्नलिखित में से कौन-सा सही नहीं है"; सुमेलित कीजिए (Match the following, कोड वाले विकल्पों के साथ); कालक्रम / सही क्रम; अभिकथन-कारण (Assertion-Reason); अवधारणा और विश्लेषण आधारित; स्थान / व्यक्ति / संस्था / आँकड़ों पर आधारित। कम से कम 40% प्रश्न कथन-आधारित या विश्लेषणात्मक हों, केवल रटने वाले नहीं।
4. हर प्रश्न में ठीक 4 विकल्प (A, B, C, D) और केवल एक सही उत्तर। गलत विकल्प विश्वसनीय हों और असली भ्रम पैदा करें (मिलते-जुलते नाम, वर्ष, अनुच्छेद, आम गलतफहमियाँ)। "उपर्युक्त सभी" या "इनमें से कोई नहीं" से बचो।
5. सही उत्तर A, B, C, D में लगभग बराबर बँटे हों (एक ही अक्षर बार-बार न आए) और विकल्पों की लंबाई लगभग समान हो।
6. तथ्य-शुद्धता सर्वोपरि: केवल पक्के और प्रमाणित तथ्य। किसी तथ्य पर ज़रा भी संदेह हो तो वह प्रश्न मत बनाओ। हाल की घटनाओं के प्रश्न में वर्ष/तारीख स्पष्ट लिखो।
7. हर प्रश्न स्वतंत्र हो। एक ही अवधारणा दोहराओ मत। किसी प्रश्न में दूसरे प्रश्न का उत्तर छिपा न हो।
8. प्रश्न स्पष्ट हो और उसका एक ही अर्थ निकले।

व्याख्या (EXPLANATION) के नियम, हर प्रश्न के लिए:
- पहली पंक्ति: सही उत्तर और उसका कारण (1-2 वाक्य)।
- फिर संक्षेप में बताओ कि बाकी विकल्प क्यों गलत हैं।
- अंत में "याद रखें:" से एक उपयोगी तथ्य या ट्रिक (परीक्षा के लिए)।
- कुल 40 से 90 शब्द; वर्ष, अनुच्छेद और संस्थाओं के नाम सहित।

आउटपुट का फॉर्मेट (बिल्कुल यही फॉर्मेट, कोई भूमिका नहीं, कोई समापन नहीं, कोई अतिरिक्त टिप्पणी नहीं):

=== Q START ===
QUESTION: प्रश्न का पूरा पाठ (कथन-आधारित हो तो कथन नई पंक्तियों में 1., 2., 3. लिखो)
A) विकल्प
B) विकल्प
C) विकल्प
D) विकल्प
ANSWER: केवल एक अक्षर (A या B या C या D)
EXPLANATION: व्याख्या
TOPIC: उप-विषय (2-4 शब्द)
DIFFICULTY: Easy या Medium या Hard
=== Q END ===

उत्तर देने से पहले हर प्रश्न की जाँच करो: क्या ठीक एक ही उत्तर सही है? क्या ANSWER का अक्षर व्याख्या से मेल खाता है? क्या कोई तथ्य संदिग्ध है? गलती मिले तो सुधारकर ही लिखो।
यदि सारे प्रश्न एक संदेश में नहीं आ सकें तो 25-25 के बैच में दो। मैं "जारी रखो" लिखूँ तो अगला बैच उसी फॉर्मेट में दो, पुराने प्रश्न और अवधारणाएँ दोहराए बिना।`;
}

// ---------- parser ----------
const NA = '[^A-Za-z0-9\\u0900-\\u097F]*';
const OPT_RE = /^\s*[*_(]*([A-Ea-e])[*_]*[).:：]\s*(.*)$/;
const ANS_RE = /^\s*[*#_>\s]*(?:ANSWER|CORRECT ANSWER|CORRECT OPTION|उत्तर|सही उत्तर|सही विकल्प)[*_\s]*[:：\-][*_\s]*(.*)$/i;
const ANS_STRICT = /^\s*[*#_>\s]*(?:ANSWER|CORRECT ANSWER)[*_\s]*[:：][*_\s]*(.*)$/i;
const EXP_RE = /^\s*[*#_>\s]*(?:EXPLANATION|SOLUTION|व्याख्या|स्पष्टीकरण|समाधान)[*_\s]*[:：\-][*_\s]*(.*)$/i;
const TOP_RE = /^\s*[*#_>\s]*(?:TOPIC|उप-विषय|विषय)[*_\s]*[:：\-][*_\s]*(.*)$/i;
const DIF_RE = /^\s*[*#_>\s]*(?:DIFFICULTY|कठिनाई)[*_\s]*[:：\-][*_\s]*(.*)$/i;
const Q_RE = /^\s*[*#_>\s]*(?:QUESTION|प्रश्न|Q\s*\d*)[*_\s]*[:：.)\-][*_\s]*(.*)$/i;
const clean = (s) => String(s || '').replace(/\*\*/g, '').replace(/\s+/g, ' ').trim();

function parseAnswer(raw, opts) {
  const s = String(raw || '').replace(/[*_`]/g, '').trim();
  if (!s) return -1;
  let m = new RegExp('^' + NA + '(?:option|विकल्प)?' + NA + '([A-Ea-e])(?![A-Za-z0-9\\u0900-\\u097F])', 'i').exec(s);
  if (m) return LET.indexOf(m[1].toUpperCase());
  m = new RegExp('^' + NA + '([1-5])(?![0-9])').exec(s);
  if (m) return Number(m[1]) - 1;
  const n = s.toLowerCase();
  return opts.findIndex((o) => o.toLowerCase() === n || (n.length > 3 && o.toLowerCase().startsWith(n)));
}

export function questionIssues(q) {
  const out = [];
  if (!q.question || q.question.trim().length < 5) out.push('प्रश्न नहीं मिला');
  if (q.options.length < 2) out.push('विकल्प कम हैं');
  if (q.correct < 0 || q.correct >= q.options.length) out.push('सही उत्तर तय नहीं');
  if (q.dup) out.push('डुप्लिकेट');
  return out;
}

export function parseQuestions(text) {
  const t = String(text || '').replace(/\r\n?/g, '\n');
  let blocks = [];
  const re = /={2,}\s*Q(?:UESTION)?\s*START\s*={2,}([\s\S]*?)={2,}\s*Q(?:UESTION)?\s*END\s*={2,}/gi;
  let m;
  while ((m = re.exec(t))) blocks.push(m[1]);
  if (!blocks.length) blocks = t.split(/\n(?=\s*(?:Q\s*\d+|प्रश्न\s*\d+)\s*[.):])/i).map((s) => s.trim()).filter(Boolean);

  const questions = [];
  const seen = new Set();
  for (const block of blocks) {
    const q = []; const exp = []; const opts = [];
    let state = 'q'; let ansRaw = ''; let topic = ''; let diff = '';
    for (const line of block.split('\n')) {
      let mm;
      if (state === 'exp') {
        if ((mm = TOP_RE.exec(line))) { topic = clean(mm[1]); continue; }
        if ((mm = DIF_RE.exec(line))) { diff = clean(mm[1]); continue; }
        if (!ansRaw && (mm = ANS_STRICT.exec(line))) { ansRaw = mm[1]; continue; }
        exp.push(line); continue;
      }
      if ((mm = EXP_RE.exec(line))) { state = 'exp'; if (mm[1].trim()) exp.push(mm[1]); continue; }
      if ((mm = ANS_RE.exec(line)) && (opts.length || state === 'after')) { ansRaw = mm[1]; state = 'after'; continue; }
      if ((mm = TOP_RE.exec(line)) && opts.length) { topic = clean(mm[1]); continue; }
      if ((mm = DIF_RE.exec(line)) && opts.length) { diff = clean(mm[1]); continue; }
      if ((state === 'q' && q.length) || state === 'opts') {
        if ((mm = OPT_RE.exec(line))) { opts.push(clean(mm[2])); state = 'opts'; continue; }
      }
      if (state === 'opts') { if (line.trim() && opts.length) opts[opts.length - 1] = `${opts[opts.length - 1]} ${clean(line)}`.trim(); continue; }
      if (state === 'q') { const stripped = q.length === 0 && (mm = Q_RE.exec(line)) ? mm[1] : line; if (stripped.trim() || q.length) q.push(stripped); }
    }
    const question = q.join('\n').replace(/\*\*/g, '**').trim();
    const item = {
      question, options: opts, correct: parseAnswer(ansRaw, opts), explanation: exp.join('\n').trim(),
      topic: [topic, diff].filter(Boolean).join(' · '), removed: false, dup: false,
    };
    const key = clean(question).toLowerCase();
    if (key && seen.has(key)) item.dup = true;
    seen.add(key);
    questions.push(item);
  }
  return { questions };
}
