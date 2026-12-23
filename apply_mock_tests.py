#!/usr/bin/env python3
"""Shree Ji Library: MOCK TEST / PRACTICE SET system.
- Admin  (#/mock-admin): builds a powerful ChatGPT prompt -> paste ChatGPT's 25-100 questions -> parser makes a test
                         (question, options, correct option, explanation) -> preview/edit -> publish
- Member (#/mock): list of sets, Test mode (timer, result at the end) or Practice mode (instant answer + explanation),
                   result page with full explanations, attempt history.  Shown in the member's login card.
- Members-only is enforced on the SERVER: questions/answers are only served by RPCs that verify mobile + Registration No.
Run from project root:  python apply_mock_tests.py   then   npm run build
"""
from pathlib import Path
import shutil, sys

ROOT = Path('.')
for need in ('src/App.jsx', 'src/Markdown.jsx', 'src/MemberLogin.jsx', 'src/Admin.jsx'):
    if not (ROOT / need).exists():
        sys.exit(f'{need} nahi mili. Pehle pichhle patch (member_login_reviews, issues_pages) chalao.')

def w(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.lstrip('\n'), encoding='utf-8')
    print('wrote', path)

def _bak(p):
    b = Path(str(p) + '.before-mock')
    if not b.exists():
        shutil.copy(p, b)

def patch_any(path, cands, extra, marker, where='after', optional=False):
    p = ROOT / path
    if not p.exists():
        print('skip (missing file):', path); return
    t = p.read_text(encoding='utf-8')
    if marker in t:
        print('skip (already patched):', path, marker); return
    for old in cands:
        if t.count(old) == 1:
            _bak(p)
            new = extra + old if where == 'before' else old + extra
            p.write_text(t.replace(old, new), encoding='utf-8')
            print('patched', path); return
    if optional:
        print('skip (anchor not found):', path, cands[0][:50]); return
    sys.exit(f'ERROR {path}: anchor nahi mila -> {cands[0][:60]!r}')

# ================= SQL =================
w('supabase/migrations/202612190014_mock_tests.sql', r'''
-- Run in Supabase Dashboard > SQL Editor (safe to re-run). Run the boxes one after another.

-- ===== BOX 1: tables =====
create table if not exists public.mock_sets (
  id uuid primary key default gen_random_uuid(),
  title text not null check (char_length(title) between 3 and 200),
  exam text, subject text,
  duration_min integer check (duration_min is null or duration_min between 1 and 600),
  negative numeric(4,2) not null default 0 check (negative between 0 and 1),
  status text not null default 'published' check (status in ('draft', 'published')),
  created_at timestamptz not null default now()
);
create table if not exists public.mock_questions (
  id uuid primary key default gen_random_uuid(),
  set_id uuid not null references public.mock_sets(id) on delete cascade,
  position integer not null,
  question text not null check (char_length(question) between 5 and 4000),
  options jsonb not null check (jsonb_typeof(options) = 'array' and jsonb_array_length(options) between 2 and 5),
  correct smallint not null check (correct between 0 and 4),
  explanation text check (explanation is null or char_length(explanation) <= 6000),
  topic text
);
create index if not exists mock_questions_set_idx on public.mock_questions (set_id, position);
create table if not exists public.mock_attempts (
  id uuid primary key default gen_random_uuid(),
  set_id uuid not null references public.mock_sets(id) on delete cascade,
  registration_id uuid not null references public.library_registrations(id) on delete cascade,
  answers jsonb not null default '{}'::jsonb,
  score numeric(7,2) not null, total integer not null, correct integer not null, wrong integer not null, skipped integer not null,
  seconds integer, mode text not null default 'test',
  created_at timestamptz not null default now()
);
create index if not exists mock_attempts_reg_idx on public.mock_attempts (registration_id, created_at desc);

alter table public.mock_sets enable row level security;
alter table public.mock_questions enable row level security;
alter table public.mock_attempts enable row level security;
revoke all on public.mock_sets, public.mock_questions, public.mock_attempts from public, anon, authenticated;
grant select, insert, update, delete on public.mock_sets, public.mock_questions to authenticated;
grant select on public.mock_attempts to authenticated;
drop policy if exists "Admins manage mock sets" on public.mock_sets;
create policy "Admins manage mock sets" on public.mock_sets for all to authenticated
  using (public.is_library_admin()) with check (public.is_library_admin());
drop policy if exists "Admins manage mock questions" on public.mock_questions;
create policy "Admins manage mock questions" on public.mock_questions for all to authenticated
  using (public.is_library_admin()) with check (public.is_library_admin());
drop policy if exists "Admins read mock attempts" on public.mock_attempts;
create policy "Admins read mock attempts" on public.mock_attempts for select to authenticated
  using (public.is_library_admin());
notify pgrst, 'reload schema';

-- ===== BOX 2: member check + list/get/check =====
create or replace function public.library_active_member(p_mobile text, p_reg_no text)
returns uuid language sql stable security definer set search_path = public as $$
  select r.id from public.library_registrations r
  where right(regexp_replace(r.mobile, '\D', '', 'g'), 10) = right(regexp_replace(p_mobile, '\D', '', 'g'), 10)
    and upper(substr(replace(r.id::text, '-', ''), 1, 8)) = upper(right(trim(p_reg_no), 8))
    and r.status = 'active'
  limit 1;
$$;
revoke all on function public.library_active_member(text, text) from public, anon, authenticated;

create or replace function public.mock_list_sets(p_mobile text, p_reg_no text)
returns table(id uuid, title text, exam text, subject text, duration_min integer, negative numeric,
              q_count bigint, created_at timestamptz, my_best numeric, my_attempts bigint)
language plpgsql stable security definer set search_path = public as $$
declare rid uuid;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  return query
  select s.id, s.title, s.exam, s.subject, s.duration_min, s.negative,
         (select count(*) from public.mock_questions q where q.set_id = s.id),
         s.created_at,
         (select max(a.score) from public.mock_attempts a where a.set_id = s.id and a.registration_id = rid),
         (select count(*) from public.mock_attempts a where a.set_id = s.id and a.registration_id = rid)
  from public.mock_sets s
  where s.status = 'published'
    and exists (select 1 from public.mock_questions q2 where q2.set_id = s.id)
  order by s.created_at desc limit 100;
end; $$;

create or replace function public.mock_get_set(p_mobile text, p_reg_no text, p_set uuid)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare rid uuid; s public.mock_sets%rowtype;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into s from public.mock_sets where id = p_set and status = 'published';
  if not found then raise exception 'सेट नहीं मिला'; end if;
  return jsonb_build_object('id', s.id, 'title', s.title, 'exam', s.exam, 'subject', s.subject,
    'duration_min', s.duration_min, 'negative', s.negative,
    'questions', coalesce((select jsonb_agg(jsonb_build_object('id', q.id, 'position', q.position,
        'question', q.question, 'options', q.options, 'topic', q.topic) order by q.position)
      from public.mock_questions q where q.set_id = s.id), '[]'::jsonb));
end; $$;

create or replace function public.mock_check_answer(p_mobile text, p_reg_no text, p_question uuid, p_option integer)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare rid uuid; qr public.mock_questions%rowtype;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select q.* into qr from public.mock_questions q join public.mock_sets s on s.id = q.set_id
   where q.id = p_question and s.status = 'published';
  if not found then raise exception 'प्रश्न नहीं मिला'; end if;
  return jsonb_build_object('correct', qr.correct, 'is_correct', p_option = qr.correct, 'explanation', qr.explanation);
end; $$;

-- ===== BOX 3: submit + history =====
create or replace function public.mock_build_review(p_set uuid, p_answers jsonb)
returns jsonb language sql stable security definer set search_path = public as $$
  select coalesce(jsonb_agg(jsonb_build_object(
    'id', q.id, 'position', q.position, 'question', q.question, 'options', q.options,
    'picked', case when (p_answers ->> q.id::text) ~ '^[0-4]$' then (p_answers ->> q.id::text)::int else null end,
    'correct', q.correct, 'explanation', q.explanation, 'topic', q.topic) order by q.position), '[]'::jsonb)
  from public.mock_questions q where q.set_id = p_set;
$$;
revoke all on function public.mock_build_review(uuid, jsonb) from public, anon, authenticated;

create or replace function public.mock_submit(p_mobile text, p_reg_no text, p_set uuid, p_answers jsonb, p_seconds integer, p_mode text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare rid uuid; s public.mock_sets%rowtype; tot integer; c integer; w integer; k integer; sc numeric; aid uuid; ans jsonb;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into s from public.mock_sets where id = p_set and status = 'published';
  if not found then raise exception 'सेट नहीं मिला'; end if;
  ans := coalesce(p_answers, '{}'::jsonb);
  select count(*) into tot from public.mock_questions where set_id = p_set;
  select
    count(*) filter (where case when (ans ->> q.id::text) ~ '^[0-4]$' then (ans ->> q.id::text)::int = q.correct else false end),
    count(*) filter (where case when (ans ->> q.id::text) ~ '^[0-4]$' then (ans ->> q.id::text)::int <> q.correct else false end)
    into c, w
  from public.mock_questions q where q.set_id = p_set;
  k := tot - c - w;
  sc := c - w * s.negative;
  insert into public.mock_attempts (set_id, registration_id, answers, score, total, correct, wrong, skipped, seconds, mode)
  values (p_set, rid, ans, sc, tot, c, w, k, p_seconds, case when p_mode = 'practice' then 'practice' else 'test' end)
  returning id into aid;
  return jsonb_build_object('attempt_id', aid, 'set_title', s.title, 'score', sc, 'total', tot, 'correct', c,
    'wrong', w, 'skipped', k, 'negative', s.negative, 'seconds', p_seconds,
    'review', public.mock_build_review(p_set, ans));
end; $$;

create or replace function public.mock_my_attempts(p_mobile text, p_reg_no text)
returns table(id uuid, set_id uuid, set_title text, score numeric, total integer, correct integer, wrong integer,
              skipped integer, seconds integer, mode text, created_at timestamptz)
language plpgsql stable security definer set search_path = public as $$
declare rid uuid;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  return query
  select a.id, a.set_id, s.title, a.score, a.total, a.correct, a.wrong, a.skipped, a.seconds, a.mode, a.created_at
  from public.mock_attempts a join public.mock_sets s on s.id = a.set_id
  where a.registration_id = rid order by a.created_at desc limit 30;
end; $$;

create or replace function public.mock_get_attempt(p_mobile text, p_reg_no text, p_attempt uuid)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare rid uuid; a public.mock_attempts%rowtype; st text;
begin
  rid := public.library_active_member(p_mobile, p_reg_no);
  if rid is null then raise exception 'सदस्य लॉगिन ज़रूरी है'; end if;
  select * into a from public.mock_attempts where id = p_attempt and registration_id = rid;
  if not found then raise exception 'प्रयास नहीं मिला'; end if;
  select title into st from public.mock_sets where id = a.set_id;
  return jsonb_build_object('attempt_id', a.id, 'set_title', st, 'score', a.score, 'total', a.total, 'correct', a.correct,
    'wrong', a.wrong, 'skipped', a.skipped, 'seconds', a.seconds, 'review', public.mock_build_review(a.set_id, a.answers));
end; $$;

revoke all on function public.mock_list_sets(text, text) from public;
revoke all on function public.mock_get_set(text, text, uuid) from public;
revoke all on function public.mock_check_answer(text, text, uuid, integer) from public;
revoke all on function public.mock_submit(text, text, uuid, jsonb, integer, text) from public;
revoke all on function public.mock_my_attempts(text, text) from public;
revoke all on function public.mock_get_attempt(text, text, uuid) from public;
grant execute on function public.mock_list_sets(text, text) to anon, authenticated;
grant execute on function public.mock_get_set(text, text, uuid) to anon, authenticated;
grant execute on function public.mock_check_answer(text, text, uuid, integer) to anon, authenticated;
grant execute on function public.mock_submit(text, text, uuid, jsonb, integer, text) to anon, authenticated;
grant execute on function public.mock_my_attempts(text, text) to anon, authenticated;
grant execute on function public.mock_get_attempt(text, text, uuid) to anon, authenticated;
notify pgrst, 'reload schema';
''')

# ================= parser + prompt =================
w('src/mockParse.js', r'''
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
''')

# ================= styles =================
w('src/mock.css', r'''
.mk{max-width:960px;margin:0 auto;padding:18px 14px 90px;color:#f3eaea}
.mk h1{font-size:clamp(1.6rem,5vw,2.3rem);margin:6px 0 4px}
.mk h2{margin:0 0 8px}
.mk .sub{opacity:.75;margin:0 0 16px}
.mk-card{background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.13);border-radius:18px;padding:16px;margin:12px 0}
.mk-grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}
.mk-set h3{margin:0 0 6px;font-size:1.08rem}
.mk-meta{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:.85rem;opacity:.8;margin:6px 0 12px}
.mk-pill{display:inline-block;padding:3px 10px;border-radius:999px;background:rgba(255,92,104,.16);border:1px solid rgba(255,92,104,.4);font-size:.8rem}
.mk-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:46px;padding:0 20px;border-radius:12px;border:0;cursor:pointer;font:700 15px inherit;color:#fff;background:linear-gradient(135deg,#ff5c68,#b3202e);text-decoration:none}
.mk-btn.alt{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.22)}
.mk-btn.gold{background:linear-gradient(135deg,#f6d77a,#c9972b);color:#2a1a02}
.mk-btn:disabled{opacity:.5;cursor:not-allowed}
.mk-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.mk-top{position:sticky;top:0;z-index:20;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px;margin:0 -14px 10px;background:rgba(10,6,8,.92);backdrop-filter:blur(10px);border-bottom:1px solid rgba(255,255,255,.12)}
.mk-timer{font:800 1.25rem ui-monospace,monospace;padding:4px 12px;border-radius:10px;background:rgba(255,255,255,.08)}
.mk-timer.low{color:#ff6b6b;animation:mkpulse 1s infinite}
@keyframes mkpulse{50%{opacity:.55}}
.mk-qno{opacity:.8;font-size:.9rem}
.mk-q{font-size:1.06rem;line-height:1.75}
.mk-opts{display:grid;gap:10px;margin:14px 0}
.mk-opt{display:flex;gap:12px;align-items:flex-start;text-align:left;width:100%;padding:13px 14px;border-radius:14px;border:1px solid rgba(255,255,255,.2);background:rgba(255,255,255,.04);color:inherit;font:inherit;cursor:pointer;line-height:1.6}
.mk-opt b{flex:0 0 28px;height:28px;border-radius:50%;display:grid;place-items:center;background:rgba(255,255,255,.12);font-size:.85rem}
.mk-opt.sel{border-color:#f6d77a;background:rgba(246,215,122,.12)}
.mk-opt.sel b{background:#f6d77a;color:#2a1a02}
.mk-opt.ok{border-color:#3ecf8e;background:rgba(62,207,142,.14)}
.mk-opt.ok b{background:#3ecf8e;color:#04210f}
.mk-opt.bad{border-color:#ff6b6b;background:rgba(255,107,107,.14)}
.mk-opt.bad b{background:#ff6b6b;color:#2b0505}
.mk-opt:disabled{cursor:default}
.mk-exp{margin-top:12px;padding:12px 14px;border-left:4px solid #f6d77a;background:rgba(246,215,122,.08);border-radius:0 12px 12px 0;line-height:1.75}
.mk-exp h4{margin:0 0 6px;color:#f6d77a}
.mk-pal{display:grid;grid-template-columns:repeat(auto-fill,minmax(44px,1fr));gap:8px;margin:10px 0}
.mk-pal button{height:44px;border-radius:10px;border:1px solid rgba(255,255,255,.2);background:rgba(255,255,255,.05);color:inherit;font:700 .95rem inherit;cursor:pointer}
.mk-pal button.ans{background:rgba(246,215,122,.22);border-color:#f6d77a}
.mk-pal button.mark{background:rgba(160,120,255,.3);border-color:#a078ff}
.mk-pal button.cur{outline:2px solid #ff5c68}
.mk-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:10px;margin:14px 0}
.mk-stat{padding:12px;border-radius:14px;background:rgba(255,255,255,.06);text-align:center}
.mk-stat strong{display:block;font-size:1.5rem}
.mk-score{font-size:3rem;font-weight:800;color:#f6d77a;line-height:1}
.mk-bar{height:10px;border-radius:999px;background:rgba(255,255,255,.1);overflow:hidden;margin:10px 0}
.mk-bar i{display:block;height:100%;background:linear-gradient(90deg,#3ecf8e,#f6d77a)}
.mk-gate{text-align:center;padding:30px 10px}
.mk-err{padding:12px 14px;border-radius:12px;background:rgba(255,107,107,.14);border:1px solid rgba(255,107,107,.5);margin:12px 0}
.mk-tabs{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
.mk-tabs button{padding:8px 14px;border-radius:999px;border:1px solid rgba(255,255,255,.22);background:rgba(255,255,255,.05);color:inherit;cursor:pointer}
.mk-tabs button.on{background:#ff5c68;border-color:#ff5c68}
.mk .art-body p{margin:.4em 0}
''')

# ================= member pages =================
w('src/Mock.jsx', r'''
import React, { useEffect, useRef, useState } from 'react';
import { supabase } from './lib/supabase.js';
import Markdown from './Markdown.jsx';
import './mock.css';

const LET = ['A', 'B', 'C', 'D', 'E'];
function getMe() {
  try {
    const m = JSON.parse(localStorage.getItem('ss-member') || 'null');
    return m && m.status === 'active' && m.mobile && m.reg_no ? { mobile: m.mobile, reg_no: m.reg_no, name: m.full_name } : null;
  } catch { return null; }
}
const mmss = (s) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
const parseHash = () => {
  const h = window.location.hash.replace(/^#\/mock\/?/, '');
  if (h.startsWith('r/')) return { view: 'review', id: h.slice(2).split('?')[0] };
  if (/^[0-9a-f-]{36}/i.test(h)) return { view: 'run', id: h.slice(0, 36) };
  return { view: 'list' };
};

export default function Mock() {
  const [route, setRoute] = useState(parseHash());
  useEffect(() => {
    const f = () => { setRoute(parseHash()); window.scrollTo(0, 0); };
    window.addEventListener('hashchange', f);
    return () => window.removeEventListener('hashchange', f);
  }, []);
  const me = getMe();
  if (!me) {
    const go = () => { try { sessionStorage.setItem('ss-after-login', window.location.hash || '#/mock'); } catch { /* ignore */ } window.location.hash = '/login'; };
    return <main className="mk"><section className="mk-card mk-gate">
      <h1>मॉक टेस्ट और प्रैक्टिस सेट</h1>
      <p className="sub">ये सुविधा केवल लाइब्रेरी के सदस्यों के लिए है। सदस्य लॉगिन करें (मोबाइल नंबर + Registration Number)।</p>
      <button type="button" className="mk-btn" onClick={go}>सदस्य लॉगिन करें</button>
    </section></main>;
  }
  const call = (fn, args) => supabase.rpc(fn, { p_mobile: me.mobile, p_reg_no: me.reg_no, ...args });
  if (route.view === 'run') return <Run key={route.id} setId={route.id} call={call} />;
  if (route.view === 'review') return <Review key={route.id} id={route.id} call={call} />;
  return <List call={call} />;
}

function List({ call }) {
  const [sets, setSets] = useState(null);
  const [att, setAtt] = useState([]);
  const [err, setErr] = useState('');
  useEffect(() => {
    call('mock_list_sets', {}).then(({ data, error }) => { if (error) { setErr(error.message); setSets([]); } else setSets(data || []); });
    call('mock_my_attempts', {}).then(({ data }) => setAtt(data || []));
  }, []); // eslint-disable-line
  return <main className="mk">
    <h1>मॉक टेस्ट और प्रैक्टिस सेट</h1>
    <p className="sub">सेट चुनें, टेस्ट दें और अंत में हर प्रश्न की व्याख्या देखें।</p>
    {err && <div className="mk-err">{err}</div>}
    {sets === null && <p>लोड हो रहा है…</p>}
    {sets && !sets.length && !err && <div className="mk-card">अभी कोई सेट नहीं है। जल्द ही जुड़ेंगे।</div>}
    <div className="mk-grid">
      {(sets || []).map((s) => <article className="mk-card mk-set" key={s.id}>
        {s.exam && <span className="mk-pill">{s.exam}</span>}
        <h3>{s.title}</h3>
        <div className="mk-meta"><span>{s.q_count} प्रश्न</span>{s.duration_min && <span>⏱ {s.duration_min} मिनट</span>}{Number(s.negative) > 0 && <span>− {s.negative} नेगेटिव</span>}{s.subject && <span>{s.subject}</span>}</div>
        {s.my_attempts > 0 && <div className="mk-meta"><span>आपके प्रयास: {s.my_attempts}</span><span>सर्वश्रेष्ठ: {Number(s.my_best)}</span></div>}
        <a className="mk-btn" href={`#/mock/${s.id}`}>{s.my_attempts > 0 ? 'दोबारा दें' : 'शुरू करें'}</a>
      </article>)}
    </div>
    {att.length > 0 && <section className="mk-card"><h2>आपके पिछले प्रयास</h2>
      {att.slice(0, 12).map((a) => <div className="mk-row" key={a.id} style={{ justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid rgba(255,255,255,.1)' }}>
        <span><b>{a.set_title}</b><br /><small>{new Date(a.created_at).toLocaleString('hi-IN')} · {a.mode === 'practice' ? 'प्रैक्टिस' : 'टेस्ट'}</small></span>
        <span><b>{Number(a.score)}/{a.total}</b> <a className="mk-btn alt" style={{ minHeight: 36, padding: '0 12px' }} href={`#/mock/r/${a.id}`}>समाधान</a></span>
      </div>)}
    </section>}
  </main>;
}

function ReviewList({ review }) {
  const [f, setF] = useState('all');
  const list = review.filter((r) => f === 'all' || (f === 'wrong' && r.picked !== null && r.picked !== r.correct) || (f === 'skip' && r.picked === null));
  return <>
    <div className="mk-tabs">
      {[['all', 'सभी'], ['wrong', 'गलत'], ['skip', 'छूटे']].map(([k, l]) => <button key={k} className={f === k ? 'on' : ''} onClick={() => setF(k)}>{l}</button>)}
    </div>
    {list.map((r) => <article className="mk-card" key={r.id}>
      <div className="mk-qno">प्रश्न {r.position}{r.topic ? ` · ${r.topic}` : ''}</div>
      <div className="mk-q art-body"><Markdown text={r.question} /></div>
      <div className="mk-opts">
        {r.options.map((o, i) => {
          const cls = i === r.correct ? 'ok' : (i === r.picked ? 'bad' : '');
          return <div key={i} className={`mk-opt ${cls}`}><b>{LET[i]}</b><span>{o}{i === r.correct ? '  ✓ सही' : ''}{i === r.picked && i !== r.correct ? '  ✗ आपका उत्तर' : ''}</span></div>;
        })}
      </div>
      {r.picked === null && <p className="sub">आपने यह प्रश्न छोड़ा था।</p>}
      {r.explanation && <div className="mk-exp art-body"><h4>व्याख्या</h4><Markdown text={r.explanation} /></div>}
    </article>)}
    {!list.length && <p className="sub">इस श्रेणी में कोई प्रश्न नहीं है।</p>}
  </>;
}

function ResultView({ res, onBack }) {
  const acc = res.total ? Math.round((res.correct / res.total) * 100) : 0;
  return <main className="mk">
    <h1>{res.set_title}</h1>
    <section className="mk-card">
      <div className="mk-score">{Number(res.score)} <small style={{ fontSize: '1.1rem', opacity: .7 }}>/ {res.total}</small></div>
      <div className="mk-bar"><i style={{ width: `${acc}%` }} /></div>
      <div className="mk-stats">
        <div className="mk-stat"><strong style={{ color: '#3ecf8e' }}>{res.correct}</strong>सही</div>
        <div className="mk-stat"><strong style={{ color: '#ff6b6b' }}>{res.wrong}</strong>गलत</div>
        <div className="mk-stat"><strong>{res.skipped}</strong>छूटे</div>
        <div className="mk-stat"><strong>{acc}%</strong>सटीकता</div>
        {res.seconds != null && <div className="mk-stat"><strong>{mmss(res.seconds)}</strong>समय</div>}
      </div>
      {Number(res.negative) > 0 && <p className="sub">हर गलत उत्तर पर {res.negative} अंक कटे हैं।</p>}
      <div className="mk-row"><a className="mk-btn alt" href="#/mock" onClick={onBack}>सभी सेट</a></div>
    </section>
    <h2>समाधान और व्याख्या</h2>
    <ReviewList review={res.review} />
  </main>;
}

function Review({ id, call }) {
  const [res, setRes] = useState(null);
  const [err, setErr] = useState('');
  useEffect(() => { call('mock_get_attempt', { p_attempt: id }).then(({ data, error }) => (error ? setErr(error.message) : setRes(data))); }, []); // eslint-disable-line
  if (err) return <main className="mk"><div className="mk-err">{err}</div><a className="mk-btn alt" href="#/mock">वापस</a></main>;
  if (!res) return <main className="mk"><p>लोड हो रहा है…</p></main>;
  return <ResultView res={res} />;
}

function Run({ setId, call }) {
  const KEY = `ss-mock-run:${setId}`;
  const [set, setSet] = useState(null);
  const [err, setErr] = useState('');
  const [phase, setPhase] = useState('loading');
  const [mode, setMode] = useState('test');
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState({});
  const [marked, setMarked] = useState({});
  const [fb, setFb] = useState({});
  const [startedAt, setStartedAt] = useState(0);
  const [now, setNow] = useState(Date.now());
  const [result, setResult] = useState(null);
  const [pal, setPal] = useState(false);
  const busy = useRef(false);

  useEffect(() => {
    call('mock_get_set', { p_set: setId }).then(({ data, error }) => {
      if (error) { setErr(error.message); return; }
      setSet(data);
      try {
        const saved = JSON.parse(localStorage.getItem(KEY) || 'null');
        if (saved && saved.startedAt) { setMode(saved.mode); setIdx(saved.idx || 0); setAnswers(saved.answers || {}); setMarked(saved.marked || {}); setStartedAt(saved.startedAt); setPhase('run'); return; }
      } catch { /* ignore */ }
      setPhase('intro');
    });
  }, []); // eslint-disable-line

  useEffect(() => {
    if (phase !== 'run') return undefined;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [phase]);
  useEffect(() => {
    if (phase === 'run') { try { localStorage.setItem(KEY, JSON.stringify({ mode, idx, answers, marked, startedAt })); } catch { /* ignore */ } }
  }, [phase, mode, idx, answers, marked, startedAt]); // eslint-disable-line

  const qs = set ? set.questions : [];
  const durSec = set && set.duration_min ? set.duration_min * 60 : 0;
  const elapsed = startedAt ? Math.floor((now - startedAt) / 1000) : 0;
  const remaining = mode === 'test' && durSec ? Math.max(0, durSec - elapsed) : null;

  useEffect(() => { if (phase === 'run' && remaining === 0) submit(true); }, [remaining, phase]); // eslint-disable-line

  function start(m) { setMode(m); setStartedAt(Date.now()); setNow(Date.now()); setIdx(0); setAnswers({}); setMarked({}); setFb({}); setPhase('run'); }

  async function choose(q, oi) {
    if (mode === 'practice') {
      if (fb[q.id]) return;
      setAnswers((a) => ({ ...a, [q.id]: oi }));
      const { data, error } = await call('mock_check_answer', { p_question: q.id, p_option: oi });
      if (!error && data) setFb((f) => ({ ...f, [q.id]: data }));
    } else {
      setAnswers((a) => ({ ...a, [q.id]: oi }));
    }
  }
  function clearAns(q) { setAnswers((a) => { const n = { ...a }; delete n[q.id]; return n; }); }

  async function submit(auto) {
    if (busy.current) return;
    const left = qs.length - Object.keys(answers).length;
    if (!auto && !window.confirm(left > 0 ? `${left} प्रश्न छूटे हैं। फिर भी जमा करें?` : 'टेस्ट जमा करें?')) return;
    busy.current = true;
    const { data, error } = await call('mock_submit', { p_set: setId, p_answers: answers, p_seconds: elapsed, p_mode: mode });
    if (error) { setErr(error.message); busy.current = false; return; }
    try { localStorage.removeItem(KEY); } catch { /* ignore */ }
    setResult(data); setPhase('result');
  }
  function quit() { if (window.confirm('यह प्रयास छोड़ दें? प्रगति मिट जाएगी।')) { try { localStorage.removeItem(KEY); } catch { /* ignore */ } window.location.hash = '/mock'; } }

  if (err) return <main className="mk"><div className="mk-err">{err}</div><a className="mk-btn alt" href="#/mock">वापस</a></main>;
  if (phase === 'loading' || !set) return <main className="mk"><p>लोड हो रहा है…</p></main>;
  if (phase === 'result' && result) return <ResultView res={result} />;

  if (phase === 'intro') {
    return <main className="mk">
      <a href="#/mock" className="sub">← सभी सेट</a>
      <h1>{set.title}</h1>
      <section className="mk-card">
        <div className="mk-meta"><span>{qs.length} प्रश्न</span>{set.duration_min && <span>⏱ {set.duration_min} मिनट</span>}{Number(set.negative) > 0 && <span>हर गलत उत्तर पर − {set.negative}</span>}</div>
        <p>अपना तरीका चुनें:</p>
        <div className="mk-grid">
          <div className="mk-card"><h3>🎯 टेस्ट मोड</h3><p className="sub">टाइमर के साथ असली परीक्षा जैसा। नतीजा और व्याख्या अंत में।</p><button className="mk-btn" onClick={() => start('test')}>टेस्ट शुरू करें</button></div>
          <div className="mk-card"><h3>📘 प्रैक्टिस मोड</h3><p className="sub">हर प्रश्न का उत्तर देते ही सही उत्तर और व्याख्या तुरंत दिखेगी। कोई टाइमर नहीं।</p><button className="mk-btn gold" onClick={() => start('practice')}>प्रैक्टिस शुरू करें</button></div>
        </div>
      </section>
    </main>;
  }

  const q = qs[idx];
  const picked = answers[q.id];
  const f = fb[q.id];
  const low = remaining !== null && remaining <= 60;
  return <main className="mk">
    <div className="mk-top">
      <button className="mk-btn alt" style={{ minHeight: 38, padding: '0 12px' }} onClick={() => setPal(!pal)}>{pal ? 'प्रश्न' : 'सूची'} ({Object.keys(answers).length}/{qs.length})</button>
      {remaining !== null ? <span className={`mk-timer${low ? ' low' : ''}`}>{mmss(remaining)}</span> : <span className="mk-timer">{mmss(elapsed)}</span>}
      <button className="mk-btn" style={{ minHeight: 38, padding: '0 14px' }} onClick={() => submit(false)}>जमा करें</button>
    </div>

    {pal ? <section className="mk-card"><h2>प्रश्न सूची</h2>
      <div className="mk-pal">{qs.map((x, i) => <button key={x.id} className={`${answers[x.id] !== undefined ? 'ans' : ''} ${marked[x.id] ? 'mark' : ''} ${i === idx ? 'cur' : ''}`} onClick={() => { setIdx(i); setPal(false); }}>{i + 1}</button>)}</div>
      <p className="sub">पीला = उत्तर दिया · बैंगनी = रिव्यू के लिए चिह्नित</p>
    </section> : <section className="mk-card">
      <div className="mk-qno">प्रश्न {idx + 1} / {qs.length}{q.topic ? ` · ${q.topic}` : ''}</div>
      <div className="mk-q art-body"><Markdown text={q.question} /></div>
      <div className="mk-opts">
        {q.options.map((o, i) => {
          let cls = picked === i ? 'sel' : '';
          if (mode === 'practice' && f) cls = i === f.correct ? 'ok' : (picked === i ? 'bad' : '');
          return <button key={i} type="button" className={`mk-opt ${cls}`} disabled={mode === 'practice' && Boolean(f)} onClick={() => choose(q, i)}><b>{LET[i]}</b><span>{o}</span></button>;
        })}
      </div>
      {mode === 'practice' && f && <div className="mk-exp art-body"><h4>{f.is_correct ? '✓ सही उत्तर' : `✗ सही उत्तर: ${LET[f.correct]}`}</h4>{f.explanation ? <Markdown text={f.explanation} /> : null}</div>}
      <div className="mk-row" style={{ marginTop: 12 }}>
        <button className="mk-btn alt" disabled={idx === 0} onClick={() => setIdx(idx - 1)}>← पिछला</button>
        <button className="mk-btn" disabled={idx === qs.length - 1} onClick={() => setIdx(idx + 1)}>अगला →</button>
        {mode === 'test' && <>
          <button className="mk-btn alt" onClick={() => setMarked((m) => ({ ...m, [q.id]: !m[q.id] }))}>{marked[q.id] ? '★ रिव्यू हटाएँ' : '☆ रिव्यू के लिए'}</button>
          {picked !== undefined && <button className="mk-btn alt" onClick={() => clearAns(q)}>उत्तर हटाएँ</button>}
        </>}
      </div>
    </section>}
    <p style={{ textAlign: 'center' }}><button className="mk-btn alt" style={{ minHeight: 36 }} onClick={quit}>प्रयास छोड़ें</button></p>
  </main>;
}
''')

# ================= admin page =================
w('src/MockAdmin.jsx', r'''
import React, { useEffect, useState } from 'react';
import { ArrowLeft, Copy } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import Markdown from './Markdown.jsx';
import { EXAMS, buildPrompt, parseQuestions, questionIssues } from './mockParse.js';
import './Booking.css';
import './articles.css';

export default function MockAdmin({ onHome }) {
  const [session, setSession] = useState(undefined);
  const [pp, setPp] = useState({ exam: 'UPSC', topic: '', count: 25, easy: 30, medium: 50, hard: 20 });
  const [meta, setMeta] = useState({ title: '', exam: 'UPSC', subject: '', duration: '', negative: '0.25', status: 'published' });
  const [text, setText] = useState('');
  const [qs, setQs] = useState([]);
  const [sets, setSets] = useState([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!supabase) { setSession(null); return undefined; }
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data: l } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => l.subscription.unsubscribe();
  }, []);
  useEffect(() => { if (session) loadSets(); }, [session]);

  async function loadSets() {
    const { data, error: err } = await supabase.from('mock_sets').select('id,title,exam,status,created_at,mock_questions(count)').order('created_at', { ascending: false }).limit(60);
    if (err) setError('सेट नहीं खुले। mock tests वाली SQL चलाई है और एडमिन लॉगिन है या नहीं जाँचें।'); else setSets(data || []);
  }
  const setP = (e) => setPp((p) => ({ ...p, [e.target.name]: e.target.value }));
  const setM = (e) => setMeta((p) => ({ ...p, [e.target.name]: e.target.value }));
  const upd = (i, patch) => setQs((l) => l.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  async function copyPrompt() {
    try { await navigator.clipboard.writeText(buildPrompt(pp)); setMsg('प्रॉम्प्ट कॉपी हो गया। ChatGPT में चिपकाएँ। 100 प्रश्न चाहिए तो 25-25 के चार बैच माँगें।'); setError(''); } catch { setError('कॉपी नहीं हुआ।'); }
  }
  async function paste() { try { setText(await navigator.clipboard.readText()); } catch { setError('पेस्ट की अनुमति नहीं मिली। बॉक्स को दबाकर रखें और Paste चुनें।'); } }
  function preview() {
    setError(''); setMsg('');
    const { questions } = parseQuestions(text);
    if (!questions.length) { setQs([]); setError('कोई प्रश्न नहीं मिला। "=== Q START ===" से "=== Q END ===" वाला फॉर्मेट जाँचें।'); return; }
    setQs(questions);
    if (!meta.duration) setMeta((m) => ({ ...m, duration: String(Math.max(5, Math.round(questions.length * 0.8))) }));
  }

  const live = qs.filter((q) => !q.removed);
  const good = live.filter((q) => questionIssues(q).length === 0);

  async function publish() {
    setError(''); setMsg('');
    if (meta.title.trim().length < 3) { setError('सेट का नाम लिखें।'); return; }
    if (!good.length) { setError('प्रकाशित करने लायक कोई सही प्रश्न नहीं है।'); return; }
    setBusy(true);
    const { data: s, error: e1 } = await supabase.from('mock_sets').insert({
      title: meta.title.trim(), exam: meta.exam || null, subject: meta.subject.trim() || null,
      duration_min: meta.duration ? Number(meta.duration) : null, negative: Number(meta.negative), status: meta.status,
    }).select('id').single();
    if (e1) { setBusy(false); setError(e1.message); return; }
    for (let i = 0; i < good.length; i += 40) {
      const rows = good.slice(i, i + 40).map((q, j) => ({ set_id: s.id, position: i + j + 1, question: q.question, options: q.options, correct: q.correct, explanation: q.explanation || null, topic: q.topic || null }));
      const { error: e2 } = await supabase.from('mock_questions').insert(rows);
      if (e2) { await supabase.from('mock_sets').delete().eq('id', s.id); setBusy(false); setError(`प्रश्न सेव नहीं हुए (${e2.message}). सेट रद्द कर दिया गया।`); return; }
    }
    setBusy(false);
    setMsg(`सेट बन गया: ${good.length} प्रश्न${live.length - good.length ? ` (${live.length - good.length} प्रश्न समस्या के कारण छोड़े गए)` : ''}।`);
    setQs([]); setText(''); setMeta((m) => ({ ...m, title: '', duration: '' })); loadSets();
  }
  async function toggleSet(s) {
    const { error: err } = await supabase.from('mock_sets').update({ status: s.status === 'published' ? 'draft' : 'published' }).eq('id', s.id);
    if (err) setError(err.message); else loadSets();
  }
  async function delSet(s) {
    if (!window.confirm(`"${s.title}" हमेशा के लिए हटाना है? इसके सारे प्रयास भी मिट जाएँगे।`)) return;
    const { error: err } = await supabase.from('mock_sets').delete().eq('id', s.id);
    if (err) setError(err.message); else loadSets();
  }

  return <main className="booking-page">
    <header className="booking-topbar"><button type="button" className="booking-back" onClick={onHome}><ArrowLeft size={17} /> होमपेज</button></header>
    <section className="booking-hero"><h1>मॉक टेस्ट / प्रैक्टिस सेट (एडमिन)</h1><p>प्रॉम्प्ट बनाओ, ChatGPT से प्रश्न लिखवाओ, यहाँ चिपकाओ और टेस्ट बनाओ।</p></section>
    {!isSupabaseConfigured || session === null ? <div className="booking-form"><p>पहले <a href="#/admin">एडमिन लॉगिन</a> करें, फिर यहाँ वापस आएँ।</p></div>
      : session === undefined ? <div className="booking-empty-state">जाँच हो रही है…</div> : <>
      <div className="booking-form">
        <h3>चरण 1: ChatGPT के लिए प्रॉम्प्ट</h3>
        <div className="booking-fields">
          <label>परीक्षा<select name="exam" value={pp.exam} onChange={setP}>{EXAMS.map((x) => <option key={x}>{x}</option>)}</select></label>
          <label>प्रश्न कितने (एक बार में)<input name="count" type="number" min="5" max="50" value={pp.count} onChange={setP} /></label>
          <label className="booking-field-wide">विषय / टॉपिक<input name="topic" value={pp.topic} onChange={setP} placeholder="जैसे: भारतीय संविधान - मौलिक अधिकार" /></label>
          <label>आसान %<input name="easy" type="number" value={pp.easy} onChange={setP} /></label>
          <label>मध्यम %<input name="medium" type="number" value={pp.medium} onChange={setP} /></label>
          <label>कठिन %<input name="hard" type="number" value={pp.hard} onChange={setP} /></label>
        </div>
        <div className="booking-actions"><button className="booking-submit" type="button" onClick={copyPrompt}><Copy size={15} /> प्रॉम्प्ट कॉपी करें</button></div>
        <details><summary>प्रॉम्प्ट देखें</summary><pre style={{ whiteSpace: 'pre-wrap', fontSize: 12 }}>{buildPrompt(pp)}</pre></details>
      </div>

      <div className="booking-form art-editor">
        <h3>चरण 2: ChatGPT का जवाब चिपकाएँ</h3>
        <div className="booking-fields">
          <label className="booking-field-wide">सेट का नाम *<input name="title" value={meta.title} onChange={setM} placeholder="जैसे: मौलिक अधिकार - प्रैक्टिस सेट 1" /></label>
          <label>परीक्षा<select name="exam" value={meta.exam} onChange={setM}>{EXAMS.map((x) => <option key={x}>{x}</option>)}</select></label>
          <label>विषय<input name="subject" value={meta.subject} onChange={setM} /></label>
          <label>समय (मिनट)<input name="duration" type="number" min="1" value={meta.duration} onChange={setM} placeholder="खाली = बिना टाइमर" /></label>
          <label>नेगेटिव मार्किंग<select name="negative" value={meta.negative} onChange={setM}><option value="0">कोई नहीं</option><option value="0.25">0.25</option><option value="0.33">0.33</option><option value="0.5">0.5</option></select></label>
          <label>स्थिति<select name="status" value={meta.status} onChange={setM}><option value="published">प्रकाशित (सदस्यों को दिखे)</option><option value="draft">ड्राफ्ट</option></select></label>
        </div>
        <div className="art-toolbar"><button type="button" className="booking-print" onClick={paste}>Paste</button></div>
        <textarea value={text} onChange={(e) => setText(e.target.value)} placeholder={'=== Q START ===\nQUESTION: ...\nA) ...\nB) ...\nC) ...\nD) ...\nANSWER: B\nEXPLANATION: ...\n=== Q END ==='} />
        {error && <div className="booking-error" role="alert">{error}</div>}
        {msg && <div className="booking-success" role="status"><span>{msg}</span></div>}
        <div className="booking-actions"><button className="booking-submit" type="button" onClick={preview}>प्रीव्यू करें</button></div>
      </div>

      {live.length > 0 && <div className="booking-form">
        <h3>प्रीव्यू: {live.length} प्रश्न, {good.length} सही, {live.length - good.length} में समस्या</h3>
        <div className="art-admin-list">
          {qs.map((q, i) => (q.removed ? null : <div className="art-admin-row" key={i} style={{ display: 'block' }}>
            <b>{i + 1}.</b> {questionIssues(q).length > 0 && <span style={{ color: '#b3202e' }}>⚠ {questionIssues(q).join(', ')}</span>}
            <div className="art-body"><Markdown text={q.question} /></div>
            {q.options.map((o, oi) => <label key={oi} style={{ display: 'flex', gap: 8, alignItems: 'flex-start', margin: '4px 0' }}>
              <input type="radio" name={`c${i}`} checked={q.correct === oi} onChange={() => upd(i, { correct: oi })} /><span><b>{'ABCDE'[oi]})</b> {o}</span>
            </label>)}
            <textarea value={q.explanation} onChange={(e) => upd(i, { explanation: e.target.value })} rows={3} style={{ width: '100%', fontSize: 14 }} placeholder="व्याख्या" />
            <button type="button" className="booking-print" onClick={() => upd(i, { removed: true })}>हटाएँ</button>
          </div>))}
        </div>
        <div className="booking-actions"><button className="booking-submit" type="button" disabled={busy} onClick={publish}>{busy ? 'बन रहा है…' : `सेट बनाएँ (${good.length} प्रश्न)`}</button></div>
      </div>}

      <div className="booking-form"><h3>बनाए हुए सेट</h3>
        <div className="art-admin-list">
          {sets.map((s) => <div className="art-admin-row" key={s.id}>
            <span><b>{s.title}</b><br /><small>{s.exam || ''} · {(s.mock_questions && s.mock_questions[0] && s.mock_questions[0].count) || 0} प्रश्न · {s.status === 'published' ? 'प्रकाशित' : 'ड्राफ्ट'}</small></span>
            <span><button type="button" className="booking-print" onClick={() => toggleSet(s)}>{s.status === 'published' ? 'छुपाएँ' : 'प्रकाशित करें'}</button> <button type="button" className="booking-print" onClick={() => delSet(s)}>हटाएँ</button></span>
          </div>)}
          {!sets.length && <p>अभी कोई सेट नहीं।</p>}
        </div>
      </div>
    </>}
  </main>;
}
''')

# ================= wiring =================
A = 'src/App.jsx'
patch_any(A, ["const CaArticles = lazy(() => import('./CaArticles.jsx'));", "const CaBulk = lazy(() => import('./CaBulk.jsx'));",
              "const ArticlesAdmin = lazy(() => import('./ArticlesAdmin.jsx'));", "const Reviews = lazy(() => import('./Reviews.jsx'));"],
          "\nconst Mock = lazy(() => import('./Mock.jsx'));\nconst MockAdmin = lazy(() => import('./MockAdmin.jsx'));", 'Mock = lazy')
patch_any(A, ["  if (route.startsWith('/ca-articles')) return '/ca-articles';", "  if (route.startsWith('/ca-bulk')) return '/ca-bulk';",
              "  if (route.startsWith('/articles-admin')) return '/articles-admin';", "  if (route.startsWith('/reviews')) return '/reviews';"],
          "\n  if (route.startsWith('/mock-admin')) return '/mock-admin';\n  if (route.startsWith('/mock')) return '/mock';", "startsWith('/mock-admin')")
patch_any(A, ["  if (route === '/ca-bulk') return", "  if (route === '/ca-manual') return", "  if (route === '/articles-admin') return", "  if (route === '/about') return"],
          "  if (route === '/mock-admin') return <><SiteHeader page=\"admin\" /><Suspense fallback={<RouteLoading />}><MockAdmin onHome={home} /></Suspense></>;\n"
          "  if (route === '/mock') return <><SiteHeader page=\"mock\" /><Suspense fallback={<RouteLoading />}><Mock /></Suspense></>;\n",
          "route === '/mock-admin'", where='before')
patch_any(A, ["!first.startsWith('/ca-articles')", "!first.startsWith('/ca-bulk')", "!first.startsWith('/articles-admin')", "!first.startsWith('/ca-admin')"],
          " && !first.startsWith('/mock')", "first.startsWith('/mock')")

# admin toolbar link
patch_any('src/Admin.jsx', ['<a className="booking-print" href="#/ca-bulk">बल्क अपलोड</a>', '<a className="booking-print" href="#/ca-manual">समसामयिकी जोड़ें</a>',
                            '<a className="booking-print" href="#/articles-admin">मुद्दे / लेख</a>', '<div className="admin-toolbar-actions">'],
          '<a className="booking-print" href="#/mock-admin">मॉक टेस्ट</a>', 'href="#/mock-admin"')

# member's login card: button
patch_any('src/MemberLogin.jsx', ['<a className="booking-submit" href="#/reviews">रिव्यू / फीडबैक लिखें</a>'],
          '<a className="booking-submit" href="#/mock">🎯 मॉक टेस्ट / प्रैक्टिस सेट</a>\n        ', 'href="#/mock"', where='before')

# menu item (only if the nav config from structure step 1 exists)
patch_any('src/siteNav.js', ["  { label: 'मुद्दे', href: '#/issues', page: 'issues', gated: true },"],
          "\n  { label: 'मॉक टेस्ट', href: '#/mock', page: 'mock', gated: true },", "page: 'mock'", optional=True)

print('\nDONE. 1) SQL (3 box) Supabase mein run karo  2) npm run build  3) git push')
print('Admin: #/admin login -> "मॉक टेस्ट" (ya #/mock-admin).  Sadasya: login card mein "मॉक टेस्ट" ya #/mock')
