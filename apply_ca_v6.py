#!/usr/bin/env python3
"""Shree Ji Library: Current Affairs v6 = Gemini as a proper EDITOR.
Screenshots showed: routine meetings / single court cases picked, tautological bullets ("न्यायालय: उच्चतम न्यायालय"),
no exam angle. Fixes:
- Stage 1 (screen): Gemini sees ALL headlines (no regex pre-cut) with a strict rubric + good/bad examples
- Stage 2 (write): only the picked items go to the stronger model (gemini-3.5-flash, backup: flash-lite)
  with full source text, strict bullet rules and an "exam_hook" (static link / likely question)
- Code drops bullets that only repeat the headline and notes with too little substance
Run from project root AFTER apply_ca_v5.py:  python apply_ca_v6.py
"""
from pathlib import Path
import re, shutil, sys

ROOT = Path('.')
P = ROOT / 'automation' / 'publish_ca_v2.py'
J = ROOT / 'src' / 'CurrentAffairs.jsx'
Y = ROOT / '.github' / 'workflows' / 'current-affairs-v2.yml'
for f in (P, J, Y):
    if not f.exists():
        sys.exit('Pehle apply_ca_v3/v4/v5 chalao.')

t = P.read_text(encoding='utf-8')
if 'SCREEN_PROMPT' in t:
    print('skip pipeline (already v6)')
else:
    if 'FALLBACK_MODELS' not in t:
        sys.exit('Pehle apply_ca_v5.py chalao.')
    shutil.copy(P, str(P) + '.before-ca-v6')

    def once(text, old, new, label):
        if text.count(old) != 1:
            sys.exit(f'ERROR pipeline: "{label}" not found exactly once')
        return text.replace(old, new)

    # models + wider pool (Gemini does the judging now)
    t = once(t, 'POOL = {"national": 45, "rajasthan": 40, "international": 20}',
             'POOL = {"national": 80, "rajasthan": 50, "international": 40}', 'POOL')
    t = once(t, 'if s < 2 or len(kept) >= size:', 'if s < 0 or len(kept) >= size:', 'pool threshold')
    t = once(t, 'def call_gemini(prompt: str, key: str) -> dict:', 'def call_gemini(prompt: str, key: str, models: list[str] | None = None) -> dict:', 'call_gemini sig')
    t = once(t, 'for model in [MODEL] + [m for m in FALLBACK_MODELS if m != MODEL]:',
             'for model in (models or ([MODEL] + [m for m in FALLBACK_MODELS if m != MODEL])):', 'model loop')
    t = once(t, 'FALLBACK_MODELS = [m.strip()',
             'EDITOR_MODELS = [m.strip() for m in (os.getenv("GEMINI_EDITOR_MODELS") or "gemini-3.5-flash,gemini-3.5-flash-lite").split(",") if m.strip()]\n'
             'FALLBACK_MODELS = [m.strip()', 'models env')

    # exam_hook column
    t = once(t, 'def make_row(item, headline, summary, exams, priority, edition, now, topic="अन्य", key_points=None) -> dict:',
             'def make_row(item, headline, summary, exams, priority, edition, now, topic="अन्य", key_points=None, exam_hook="") -> dict:', 'make_row sig')
    t = once(t, '"topic": topic, "key_points": key_points or [],', '"topic": topic, "key_points": key_points or [], "exam_hook": exam_hook or None,', 'make_row dict')

    NEW_AI = r'''SCREEN_PROMPT = """तुम "श्री जी लाइब्रेरी" के RPSC, RSSB, UPSC, SSC और RRB के विद्यार्थियों के मुख्य संपादक हो। नीचे आज की कई खबरों की सूची है (id, श्रेणी, स्रोत, शीर्षक, संक्षिप्त झलक)। तुम्हारा काम है उनमें से केवल वे खबरें छाँटना जिनसे परीक्षा में प्रश्न बनने की अच्छी संभावना है।

हर खबर को importance दो (1 से 5): 5 = लगभग पक्का प्रश्न, 4 = अच्छी संभावना, 3 या कम = सामान्य खबर। केवल importance 4 या 5 वाली खबरें लौटाओ।

अच्छी खबर (लो): सरकार/मंत्रिमंडल के नए निर्णय और योजनाएँ (नाम, लागत, लाभार्थी, लक्ष्य), नए कानून/संशोधन, ऐसे न्यायालयी फैसले जिनसे नया कानूनी सिद्धांत या व्याख्या बनी हो, RBI/अर्थव्यवस्था के निर्णय और आँकड़े, रिपोर्ट/सूचकांक (किसने जारी किया, भारत/राजस्थान की रैंक), भारत से जुड़े समझौते और सम्मेलन (कहाँ, किसके बीच, क्या तय हुआ), UN/WHO/IMF के निर्णय, विज्ञान-अंतरिक्ष-रक्षा की उपलब्धियाँ, महत्वपूर्ण पदों पर नियुक्तियाँ, पुरस्कार, बड़े खेल आयोजन के विजेता/मेजबान, महत्वपूर्ण दिवस, बड़ी परियोजनाएँ (लागत, लक्ष्य-तिथि, जिला), राजस्थान की योजनाएँ/नीतियाँ/बजट/नियुक्तियाँ/पुरस्कार/जीआई टैग।
कमज़ोर खबर (छोड़ो): नियमित बैठक या समीक्षा जिसमें कोई निर्णय या आँकड़ा नहीं, किसी एक व्यक्ति का निजी मुकदमा/तलाक/ज़मानत, बयानबाज़ी, राजनीति, आरोप-प्रत्यारोप, दौरा/मुलाकात, अपराध/दुर्घटना/साइबर ठगी, स्थानीय घटना, यूनियन की हड़ताल/धमकी, सेलिब्रिटी, राय/विश्लेषण, रूटीन खबर।

उदाहरण:
- "171वीं राज्य स्तरीय बैंकर्स समिति की बैठक" → importance 2 (नियमित बैठक, कोई निर्णय नहीं), छोड़ो।
- "सुप्रीम कोर्ट ने सेना अधिकारी को तलाक दिया" → importance 2-3 (निजी मामला), छोड़ो; पर अगर कोर्ट ने नया सिद्धांत तय किया हो तो 4।
- "दौसा को ईसरदा बाँध से पेयजल, लागत 3,588 करोड़, लक्ष्य मार्च 2027" → importance 4-5, लो।
- "बैंक पर साइबर हमला, 92 करोड़ निकाले" → importance 2, छोड़ो।

अधिकतम संख्या: national 12, international 6, rajasthan 9। संख्या पूरी करने के लिए कमज़ोर खबर कभी मत लो; शून्य भी चलेगा। एक ही घटना की duplicate में सबसे अच्छा स्रोत लो।
केवल valid JSON लौटाओ: {"picks":[{"source_id":"S001","importance":5}]}

खबरें:
"""

WRITE_PROMPT = """तुम "श्री जी लाइब्रेरी" के RPSC, RSSB, UPSC, SSC और RRB के विद्यार्थियों के लिए करंट अफेयर्स नोट्स लिखने वाले अनुभवी संपादक हो। नीचे चुनी हुई खबरें हैं (पूरे स्रोत-पाठ के साथ)। हर खबर का एक परीक्षा-उपयोगी नोट लिखो। विद्यार्थियों को खबर नहीं, याद करने योग्य तथ्य चाहिए।

अब भी जाँचो: यदि किसी खबर में, पूरा पाठ पढ़ने के बाद, याद रखने लायक ठोस तथ्य नहीं निकलते, तो उसे लौटाओ ही मत। importance (4 या 5) फिर से तय करो।

हर नोट:
- headline: संक्षिप्त, तथ्य-केंद्रित हिंदी (अंग्रेज़ी स्रोत हो तो अनुवाद; नाम और संस्थाएँ सही)।
- summary: 15 से 35 शब्द, 1-2 वाक्य; क्या हुआ और क्यों महत्वपूर्ण।
- key_points: 2 से 4 बिंदु, "शीर्षक: तथ्य" रूप में। हर बिंदु में नया तथ्य हो: संख्या, राशि, नाम, पद, तारीख, स्थान, लक्ष्य, लाभार्थी, अवधि, रैंक, किसने जारी किया। ऐसे बिंदु मत लिखो जो headline दोहराते हों या खुद-ब-खुद स्पष्ट हों (जैसे "न्यायालय: उच्चतम न्यायालय", "देश: तुर्किये", "स्थान: जयपुर" जब headline में पहले से हो)। हर बिंदु 90 अक्षर तक।
- exam_hook: परीक्षा से जोड़ने वाली एक पंक्ति (अधिकतम 35 शब्द): या तो इस खबर से जुड़ा स्थिर (static) तथ्य, जैसे अनुच्छेद/कानून का अर्थ, संस्था का मुख्यालय या वर्ष, योजना का मंत्रालय, परियोजना की नदी/जिला; या एक संभावित प्रश्न-उत्तर। इसमें केवल वही स्थिर तथ्य लिखो जिन पर तुम्हें पूरा भरोसा है। ज़रा भी संदेह हो तो exam_hook खाली "" रखो। खबर की नई जानकारी (संख्या, तारीख, नाम) अपनी ओर से कभी मत जोड़ो; वह केवल स्रोत से आए।
- topic: इनमें से एक: राजव्यवस्था, अर्थव्यवस्था, अंतरराष्ट्रीय संबंध, विज्ञान-तकनीक, पर्यावरण, रक्षा, खेल, पुरस्कार-नियुक्ति, रिपोर्ट-सूचकांक, रेलवे-परिवहन, योजना, राजस्थान विशेष, अन्य।
- exams: UPSC, RPSC, RSSB, SSC, RRB में से जो लागू हों। राजस्थान की खबर: RPSC, RSSB। राष्ट्रीय/अंतरराष्ट्रीय नीति, अर्थव्यवस्था, राजव्यवस्था: UPSC (और RPSC)। तथ्य-आधारित खबरें (नियुक्ति, पुरस्कार, खेल, सम्मेलन, रक्षा, विज्ञान, रेलवे, रैंक): SSC और RRB भी।
- केवल स्रोत के तथ्य; URL नहीं; source_id ज्यों-का-त्यों।
- केवल valid JSON: {"items":[{"source_id":"S001","importance":5,"headline":"...","summary":"...","key_points":["लागत: ₹3,588 करोड़","लक्ष्य: मार्च 2027"],"exam_hook":"...","topic":"योजना","exams":["RPSC","RSSB"]}]}

चुनी हुई खबरें:
"""


def wtokens(text: str) -> set:
    return set(re.findall(r"[\w\u0900-\u097F]+", (text or "").lower()))


def informative_points(points: list[str], headline: str) -> list[str]:
    head = wtokens(headline)
    out = []
    for p in points:
        label, sep, value = p.partition(":")
        val, lab = (value, label) if sep and value.strip() else (p, "")
        vt = wtokens(val)
        if not vt or vt <= (head | wtokens(lab)):
            continue  # repeats the headline / adds nothing
        out.append(p)
    return out


def ai_rows(pool: list[dict], key: str, edition: dt.date, now: dt.datetime) -> list[dict]:
    for i, it in enumerate(pool, start=1):
        it["source_id"] = f"S{i:03d}"
    allowed = {it["source_id"]: it for it in pool}

    # ---- stage 1: screen all headlines ----
    lines = [{"id": it["source_id"], "cat": it["category"], "src": it["source_name"],
              "title": it["source_title"][:220], "gist": it["source_description"][:160]} for it in pool]
    screen = call_gemini(SCREEN_PROMPT + json.dumps(lines, ensure_ascii=False), key, EDITOR_MODELS)
    picks = []
    for p in (screen.get("picks", []) if isinstance(screen, dict) else []):
        if not isinstance(p, dict):
            continue
        try:
            imp = int(p.get("importance", 0))
        except (TypeError, ValueError):
            imp = 0
        if p.get("source_id") in allowed and imp >= 4:
            picks.append((-imp, p["source_id"]))
    picks.sort(key=lambda x: x[0])
    buf = {c: int(TARGETS[c] * 1.5) + 1 for c in TARGETS}  # a few extra, stage 2 may drop weak ones
    taken = {c: 0 for c in TARGETS}
    chosen, seen_ids = [], set()
    for _, sid in picks:
        it = allowed[sid]
        if sid in seen_ids or taken[it["category"]] >= buf[it["category"]]:
            continue
        seen_ids.add(sid); taken[it["category"]] += 1; chosen.append(it)
    log(f"Screen: {len(pool)} headlines -> {len(chosen)} picked (" + ", ".join(f"{c}={taken[c]}" for c in TARGETS) + ")")
    if not chosen:
        return []

    # ---- stage 2: write notes from full text ----
    src = [{"source_id": it["source_id"], "category": it["category"], "source_name": it["source_name"],
            "title": it["source_title"][:300], "description": it["source_description"][:1500]} for it in chosen]
    data = call_gemini(WRITE_PROMPT + json.dumps(src, ensure_ascii=False), key, EDITOR_MODELS)
    items = data.get("items", []) if isinstance(data, dict) else []
    ranked = []
    for story in items:
        if not isinstance(story, dict):
            continue
        try:
            imp = int(story.get("importance", 0))
        except (TypeError, ValueError):
            imp = 0
        if imp >= 4:
            ranked.append((-imp, story))
    ranked.sort(key=lambda x: x[0])
    counts = {c: 0 for c in TARGETS}
    seen, rows = set(), []
    for _, story in ranked:
        sid = story.get("source_id")
        if sid not in allowed or sid in seen or sid not in seen_ids:
            continue
        it = allowed[sid]
        cat = it["category"]
        if counts[cat] >= TARGETS[cat]:
            continue
        headline, summary = clean(story.get("headline")), clean(story.get("summary"))
        if not (8 <= len(headline) <= 180 and 8 <= len(summary.split()) <= 60):
            log(f"WARN length check failed for {sid}; ignored")
            continue
        kp_raw = story.get("key_points") if isinstance(story.get("key_points"), list) else []
        kp = informative_points([clean(x)[:90] for x in kp_raw if isinstance(x, str) and clean(x)], headline)[:4]
        hook = clean(story.get("exam_hook"))[:260]
        if len(kp) < 2 and not (kp and hook):
            log(f"WARN too little substance in {sid}; dropped")
            continue
        score, groups = score_item(it)
        tagged = {e for e in (story.get("exams") or []) if e in EXAMS}
        exams = [e for e in EXAMS if e in tagged | set(exams_for(cat, score, groups))]
        topic = story.get("topic") if story.get("topic") in TOPICS else topic_for(cat, groups)
        rows.append(make_row(it, headline, summary, exams, len(rows) + 1, edition, now, topic, kp, hook))
        seen.add(sid); counts[cat] += 1
    log(f"Editor kept: " + ", ".join(f"{c}={counts[c]}/{TARGETS[c]}" for c in TARGETS))
    return rows


'''
    t, n = re.subn(r'def ai_rows\(.*?\n\n\ndef fallback_rows\(', lambda m: NEW_AI + 'def fallback_rows(', t, count=1, flags=re.S)
    if n != 1:
        sys.exit('ERROR pipeline: ai_rows block not found')
    P.write_text(t, encoding='utf-8')
    print('patched automation/publish_ca_v2.py')

# ---------- workflow env ----------
y = Y.read_text(encoding='utf-8')
if 'GEMINI_EDITOR_MODELS' in y:
    print('skip workflow (already v6)')
else:
    shutil.copy(Y, str(Y) + '.before-ca-v6')
    old = 'GEMINI_FALLBACK_MODELS: gemini-3.5-flash'
    if y.count(old) != 1:
        sys.exit('ERROR workflow: GEMINI_FALLBACK_MODELS line not found (apply_ca_v5.py chalao)')
    y = y.replace(old, old + '\n          GEMINI_EDITOR_MODELS: gemini-3.5-flash,gemini-3.5-flash-lite')
    Y.write_text(y, encoding='utf-8')
    print('patched .github/workflows/current-affairs-v2.yml')

# ---------- SQL ----------
sql = ROOT / 'supabase' / 'migrations' / '202612190009_exam_hook.sql'
sql.parent.mkdir(parents=True, exist_ok=True)
sql.write_text("alter table public.current_affairs add column if not exists exam_hook text;\n\nnotify pgrst, 'reload schema';\n", encoding='utf-8')
print('wrote', sql)

# ---------- page ----------
j = J.read_text(encoding='utf-8')
if 'exam_hook' in j:
    print('skip page (already v6)')
else:
    shutil.copy(J, str(J) + '.before-ca-v6')
    a = "run(BASE_COLS + ',exams,topic,key_points')"
    b = "<details><summary>थोड़ा विस्तार</summary><p>{r.one_liner}</p></details>"
    if j.count(a) != 1 or j.count(b) != 1:
        sys.exit('ERROR page: expected text not found (apply_ca_v4.py chalao)')
    j = j.replace(a, "run(BASE_COLS + ',exams,topic,key_points,exam_hook')\n      .then((res) => (res.error ? run(BASE_COLS + ',exams,topic,key_points') : res))")
    j = j.replace(b, "{r.exam_hook && <p style={{ margin: '6px 0', fontSize: '0.92em' }}>📌 <b>परीक्षा में:</b> {r.exam_hook}</p>}\n                    " + b)
    J.write_text(j, encoding='utf-8')
    print('patched src/CurrentAffairs.jsx')

print('\nDONE. python -m py_compile automation/publish_ca_v2.py && npm run build')
print("SQL Editor: alter table public.current_affairs add column if not exists exam_hook text; notify pgrst, 'reload schema';")
print("git add automation .github src supabase/migrations && git commit -m 'Current affairs v6: editor' && git push")
print("Aaj ka edition hatao: delete from public.current_affairs where edition_date = '2026-12-20';  phir Actions > Run workflow")
