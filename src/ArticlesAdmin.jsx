import React, { useEffect, useRef, useState } from 'react';
import { ArrowLeft, Copy, Image as ImageIcon } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import Markdown from './Markdown.jsx';
import './Booking.css';
import './articles.css';

const BUCKET = 'article-images';
const blank = { id: null, title: '', summary: '', body: '', cover_url: '', status: 'draft', published_at: null };

const promptFor = (topic) => `आप UPSC, RPSC, RSSB, SSC और RRB के विद्यार्थियों के लिए करंट अफेयर्स विशेषज्ञ हैं।
विषय: ${topic || '[यहाँ मुद्दा लिखें]'}

इस विषय पर सरल हिंदी में Markdown प्रारूप में लेख लिखें:
# शीर्षक
## पृष्ठभूमि (मुद्दा कैसे शुरू हुआ)
## क्या है / मुख्य बिंदु (bullet में, संख्या/तारीख/अनुच्छेद सहित)
## पक्ष और विपक्ष (दोनों तरफ के तर्क, तटस्थ)
## परीक्षा में कोण (Prelims और Mains के लिए)
## याद रखने वाले वन-लाइनर (5)
## संभावित प्रश्न (5 MCQ, उत्तर सहित)

नियम: केवल प्रमाणित तथ्य लिखें, राजनीतिक झुकाव न रखें। ताज़ा तथ्यों के साथ तारीख और स्रोत का नाम लिखें। जिस बात की पुष्टि न हो उसे "[अपुष्ट]" लिखें। महत्वपूर्ण शब्दों के साथ कोष्ठक में अंग्रेज़ी शब्द दें।`;

async function shrink(file) {
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, 1400 / bmp.width);
    const c = document.createElement('canvas');
    c.width = Math.round(bmp.width * scale); c.height = Math.round(bmp.height * scale);
    c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
    return await new Promise((res) => c.toBlob((b) => res(b), 'image/jpeg', 0.82));
  } catch { return file.size < 4_000_000 ? file : null; }
}

export default function ArticlesAdmin({ onHome }) {
  const [session, setSession] = useState(undefined);
  const [list, setList] = useState([]);
  const [f, setF] = useState(blank);
  const [preview, setPreview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const taRef = useRef(null);

  useEffect(() => {
    if (!supabase) { setSession(null); return undefined; }
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data: l } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => l.subscription.unsubscribe();
  }, []);
  useEffect(() => { if (session) load(); }, [session]);

  async function load() {
    const { data, error: err } = await supabase.from('library_articles').select('id,title,status,published_at,created_at').eq('kind', 'issue').order('created_at', { ascending: false });
    if (err) setError('लेख नहीं खुले। articles वाली SQL चलाई है और एडमिन लॉगिन है या नहीं जाँचें।'); else setList(data || []);
  }
  async function open(id) {
    setError(''); setMsg('');
    const { data } = await supabase.from('library_articles').select('*').eq('id', id).maybeSingle();
    if (data) { setF({ ...blank, ...data, summary: data.summary || '', cover_url: data.cover_url || '' }); setPreview(false); window.scrollTo(0, 0); }
  }
  const set = (e) => setF((p) => ({ ...p, [e.target.name]: e.target.value }));

  async function upload(file) {
    const blob = await shrink(file);
    if (!blob) throw new Error('फोटो छोटी करके फिर चुनें (4 MB से कम)।');
    const path = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}.jpg`;
    const { error: err } = await supabase.storage.from(BUCKET).upload(path, blob, { contentType: 'image/jpeg', cacheControl: '31536000' });
    if (err) throw new Error('फोटो अपलोड नहीं हुई। articles वाली SQL (storage) चलाई है या नहीं जाँचें।');
    return supabase.storage.from(BUCKET).getPublicUrl(path).data.publicUrl;
  }
  async function addBodyImage(e) {
    const file = e.target.files?.[0]; e.target.value = '';
    if (!file) return;
    setBusy(true); setError('');
    try {
      const url = await upload(file);
      const alt = window.prompt('फोटो का छोटा विवरण (वैकल्पिक)') || '';
      const ta = taRef.current; const pos = ta ? ta.selectionStart : f.body.length;
      const ins = `\n\n![${alt.replace(/[\[\]]/g, '')}](${url})\n\n`;
      setF((p) => ({ ...p, body: p.body.slice(0, pos) + ins + p.body.slice(pos) }));
    } catch (er) { setError(er.message); } finally { setBusy(false); }
  }
  async function setCover(e) {
    const file = e.target.files?.[0]; e.target.value = '';
    if (!file) return;
    setBusy(true); setError('');
    try { const url = await upload(file); setF((p) => ({ ...p, cover_url: url })); } catch (er) { setError(er.message); } finally { setBusy(false); }
  }
  async function copyPrompt() {
    const text = promptFor(f.title);
    try { await navigator.clipboard.writeText(text); setMsg('प्रॉम्प्ट कॉपी हो गया। इसे ChatGPT / Gemini में चिपकाएँ, फिर उसका जवाब नीचे लेख में चिपकाएँ।'); } catch { setError('कॉपी नहीं हुआ।'); }
  }

  async function save(status) {
    setError(''); setMsg('');
    if (f.title.trim().length < 3 || f.body.trim().length < 10) { setError('शीर्षक और लेख लिखें।'); return; }
    setBusy(true);
    const row = {
      title: f.title.trim(), summary: f.summary.trim() || null, body: f.body, cover_url: f.cover_url || null, status,
      updated_at: new Date().toISOString(),
      published_at: status === 'published' ? (f.published_at || new Date().toISOString()) : null,
    };
    const res = f.id ? await supabase.from('library_articles').update(row).eq('id', f.id).select('id').maybeSingle()
                     : await supabase.from('library_articles').insert(row).select('id').maybeSingle();
    setBusy(false);
    if (res.error) { setError(res.error.message || 'सेव नहीं हुआ।'); return; }
    setMsg(status === 'published' ? 'प्रकाशित हो गया।' : 'ड्राफ्ट सेव हो गया।');
    if (res.data?.id) setF((p) => ({ ...p, id: res.data.id, status, published_at: row.published_at }));
    load();
  }
  async function remove(id) {
    if (!window.confirm('यह लेख हमेशा के लिए हटाना है?')) return;
    const { error: err } = await supabase.from('library_articles').delete().eq('id', id);
    if (err) { setError(err.message); return; }
    if (f.id === id) setF(blank);
    load();
  }

  return <main className="booking-page">
    <header className="booking-topbar"><button type="button" className="booking-back" onClick={onHome}><ArrowLeft size={17} /> होमपेज</button></header>
    <section className="booking-hero"><h1>मुद्दे / लेख (एडमिन)</h1><p>किसी भी मुद्दे पर AI से लिखवाकर यहाँ चिपकाएँ, फोटो जोड़ें और प्रकाशित करें।</p></section>
    {!isSupabaseConfigured || session === null ? <div className="booking-form"><p>पहले <a href="#/admin">एडमिन लॉगिन</a> करें, फिर यहाँ वापस आएँ।</p></div>
      : session === undefined ? <div className="booking-empty-state">जाँच हो रही है…</div> : <>
      <div className="booking-form art-editor">
        <div className="booking-fields">
          <label className="booking-field-wide">शीर्षक *<input name="title" value={f.title} onChange={set} maxLength="200" placeholder="जैसे: परिसीमन विधेयक: क्या है और क्यों विवाद" /></label>
          <label className="booking-field-wide">छोटा सारांश (सूची में दिखेगा)<input name="summary" value={f.summary} onChange={set} maxLength="400" /></label>
        </div>
        <div className="art-toolbar">
          <button type="button" className="booking-print" onClick={copyPrompt}><Copy size={15} /> AI के लिए प्रॉम्प्ट कॉपी करें</button>
          <label className="booking-print" style={{ cursor: 'pointer' }}><ImageIcon size={15} /> कवर फोटो<input type="file" accept="image/*" hidden onChange={setCover} /></label>
          <label className="booking-print" style={{ cursor: 'pointer' }}><ImageIcon size={15} /> लेख में फोटो जोड़ें<input type="file" accept="image/*" hidden onChange={addBodyImage} /></label>
          <button type="button" className="booking-print" onClick={() => setPreview((p) => !p)}>{preview ? 'संपादन' : 'प्रीव्यू'}</button>
        </div>
        {f.cover_url && <p>कवर: <img src={f.cover_url} alt="" style={{ maxWidth: 160, borderRadius: 8, verticalAlign: 'middle' }} /> <button type="button" className="booking-print" onClick={() => setF((p) => ({ ...p, cover_url: '' }))}>हटाएँ</button></p>}
        {preview ? <div className="art-preview art-body"><Markdown text={f.body} /></div>
          : <textarea ref={taRef} name="body" value={f.body} onChange={set} placeholder="AI का लिखा लेख यहाँ चिपकाएँ (Markdown चलेगा: #, ##, -, **bold**, तालिका)। फोटो जोड़ने के लिए कर्सर रखकर ऊपर बटन दबाएँ।" />}
        {error && <div className="booking-error" role="alert">{error}</div>}
        {msg && <div className="booking-success" role="status"><span>{msg}{f.id && <> <a href={`#/issues/${f.id}`}>लेख देखें</a></>}</span></div>}
        <div className="booking-actions">
          <button className="booking-submit" type="button" disabled={busy} onClick={() => save('published')}>{busy ? 'रुकिए…' : 'प्रकाशित करें'}</button>
          <button className="booking-print" type="button" disabled={busy} onClick={() => save('draft')}>ड्राफ्ट सेव करें</button>
          <button className="booking-print" type="button" onClick={() => { setF(blank); setMsg(''); setError(''); }}>नया लेख</button>
        </div>
        <p className="booking-privacy">AI कभी-कभी गलत तथ्य लिख देता है। प्रकाशित करने से पहले तारीख, संख्या और नाम खुद जाँच लें।</p>
      </div>
      <div className="booking-form">
        <h3>सभी लेख</h3>
        <div className="art-admin-list">
          {list.map((a) => <div className="art-admin-row" key={a.id}>
            <span><b>{a.title}</b> · {a.status === 'published' ? 'प्रकाशित' : 'ड्राफ्ट'}</span>
            <span><button type="button" className="booking-print" onClick={() => open(a.id)}>खोलें</button> <button type="button" className="booking-print" onClick={() => remove(a.id)}>हटाएँ</button></span>
          </div>)}
          {!list.length && <p>अभी कोई लेख नहीं।</p>}
        </div>
      </div>
    </>}
  </main>;
}
