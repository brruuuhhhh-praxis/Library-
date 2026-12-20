import React, { useEffect, useMemo, useState } from 'react';
import { ArrowUpRight, CalendarDays } from 'lucide-react';
import { supabase, isSupabaseConfigured } from './lib/supabase.js';
import './ca-feed.css';
import CaArticles from './CaArticles.jsx';

const CATS = [['all', 'सभी'], ['national', 'राष्ट्रीय'], ['international', 'अंतरराष्ट्रीय'], ['rajasthan', 'राजस्थान']];
const LABEL = { national: 'राष्ट्रीय', international: 'अंतरराष्ट्रीय', rajasthan: 'राजस्थान' };
const EXAMS = ['UPSC', 'RPSC', 'RSSB', 'SSC', 'RRB'];
const DEFAULT_EXAMS = { national: ['UPSC', 'RPSC'], international: ['UPSC'], rajasthan: ['RPSC', 'RSSB'] };
const MAX_PER_DAY = 20;
const examsOf = (r) => (r.exams && r.exams.length ? r.exams : DEFAULT_EXAMS[r.category] || []);
const fmt = (d) => new Date(d + 'T00:00:00').toLocaleDateString('hi-IN', { day: 'numeric', month: 'long', year: 'numeric' });
const short = (d) => new Date(d + 'T00:00:00').toLocaleDateString('hi-IN', { day: 'numeric', month: 'short' });
const BASE_COLS = 'id,edition_date,category,headline,one_liner,source_name,source_url,priority';

export default function CurrentAffairs() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState('');
  const [date, setDate] = useState('');
  const [cat, setCat] = useState('all');
  const [exam, setExam] = useState('all');

  useEffect(() => {
    window.scrollTo(0, 0);
    if (!isSupabaseConfigured) { setRows([]); return undefined; }
    let alive = true;
    const run = (cols) => supabase.from('current_affairs').select(cols).eq('status', 'published')
      .order('edition_date', { ascending: false }).order('priority', { ascending: true }).limit(500);
    run(BASE_COLS + ',exams,topic,key_points,exam_hook')
      .then((res) => (res.error ? run(BASE_COLS + ',exams,topic,key_points') : res))
      .then((res) => (res.error ? run(BASE_COLS + ',exams') : res))
      .then((res) => (res.error ? run(BASE_COLS) : res))
      .then(({ data, error: err }) => {
        if (!alive) return;
        if (err) { setError('समसामयिकी अभी लोड नहीं हो पाई। थोड़ी देर बाद फिर कोशिश करें।'); setRows([]); return; }
        setRows(data || []);
        setDate(data?.[0]?.edition_date || '');
      });
    return () => { alive = false; };
  }, []);

  const dates = useMemo(() => [...new Set((rows || []).map((r) => r.edition_date))].slice(0, 14), [rows]);
  const day = (rows || []).filter((r) => r.edition_date === date).slice(0, MAX_PER_DAY);
  const inExam = (r) => exam === 'all' || examsOf(r).includes(exam);
  const list = day.filter((r) => (cat === 'all' || r.category === cat) && inExam(r));
  const catCount = (c) => day.filter((r) => (c === 'all' || r.category === c) && inExam(r)).length;
  const examCount = (e) => day.filter((r) => (cat === 'all' || r.category === cat) && (e === 'all' || examsOf(r).includes(e))).length;

  return (
    <main className="ca2">
      <section className="ca2-head">
        <h1>रोज़ की समसामयिकी</h1>
        <p>सिर्फ वही, जो परीक्षा के लिए ज़रूरी है। UPSC, RPSC, RSSB, SSC और RRB के लिए रोज़ के चुने हुए नोट्स, कुछ ही मिनट में पढ़ने लायक।</p>
      </section>

      <CaArticles />
      {rows === null && <p className="ca2-note">समसामयिकी लोड हो रही है…</p>}
      {error && <p className="ca2-note ca2-err">{error}</p>}
      {rows && !rows.length && !error && (
        <div className="ca2-empty"><CalendarDays size={30} /><h2>आज की समसामयिकी जल्द आएगी</h2><p>रोज़ सुबह नए अपडेट यहाँ जुड़ते हैं। थोड़ी देर बाद फिर देखें।</p></div>
      )}

      {rows && rows.length > 0 && (<>
        <div className="ca2-dates" role="tablist" aria-label="तारीख चुनें">
          {dates.map((d) => <button key={d} role="tab" aria-selected={d === date} className={d === date ? 'on' : ''} onClick={() => { setDate(d); setCat('all'); setExam('all'); }}>{short(d)}</button>)}
        </div>
        <h2 className="ca2-day">{fmt(date)} · {day.length} ज़रूरी नोट्स</h2>
        <div className="ca2-tabs" aria-label="परीक्षा चुनें">
          {['all', ...EXAMS].map((e) => <button key={e} className={e === exam ? 'on' : ''} onClick={() => setExam(e)}>{e === 'all' ? 'सभी परीक्षा' : e} <i>{examCount(e)}</i></button>)}
        </div>
        <div className="ca2-tabs" aria-label="श्रेणी चुनें">
          {CATS.map(([k, l]) => <button key={k} className={k === cat ? 'on' : ''} onClick={() => setCat(k)}>{l} <i>{catCount(k)}</i></button>)}
        </div>
        <div className="ca2-list">
          {list.map((r) => {
            const points = r.key_points && r.key_points.length > 0;
            return (
              <article className="ca2-card" key={r.id}>
                <p style={{ margin: 0 }}><span className="ca2-tag" style={{ marginRight: 6 }}>{LABEL[r.category]}</span>{r.topic && <span className="ca2-tag">{r.topic}</span>}</p>
                <h3>{r.headline}</h3>
                {points ? (
                  <>
                    <ul style={{ margin: '8px 0', paddingLeft: 18 }}>{r.key_points.map((k, i) => <li key={i}>{k}</li>)}</ul>
                    {r.exam_hook && <p style={{ margin: '6px 0', fontSize: '0.92em' }}>📌 <b>परीक्षा में:</b> {r.exam_hook}</p>}
                    <details><summary>थोड़ा विस्तार</summary><p>{r.one_liner}</p></details>
                  </>
                ) : <p>{r.one_liner}</p>}
                <p>{examsOf(r).map((e) => <span className="ca2-tag" key={e} style={{ marginRight: 6 }}>{e}</span>)}</p>
                <a href={r.source_url} target="_blank" rel="noopener noreferrer">{r.source_name} <ArrowUpRight size={15} /></a>
              </article>
            );
          })}
          {!list.length && <p className="ca2-note">इस चयन में इस दिन कोई ज़रूरी अपडेट नहीं है।</p>}
        </div>
      </>)}
    </main>
  );
}
