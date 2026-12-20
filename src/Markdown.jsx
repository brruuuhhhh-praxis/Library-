import React from 'react';
import { parseBlocks, parseInline } from './markdownParse.js';

function Inline({ text }) {
  return parseInline(text).map((n, i) => {
    if (n.t === 'img') return <img key={i} src={n.src} alt={n.alt} loading="lazy" className="art-img" />;
    if (n.t === 'link') return <a key={i} href={n.href} target="_blank" rel="noopener noreferrer">{n.s}</a>;
    if (n.t === 'b') return <strong key={i}>{n.s}</strong>;
    if (n.t === 'i') return <em key={i}>{n.s}</em>;
    if (n.t === 'code') return <code key={i}>{n.s}</code>;
    return <React.Fragment key={i}>{n.s}</React.Fragment>;
  });
}

export default function Markdown({ text }) {
  return <>{parseBlocks(text).map((b, i) => {
    if (b.t === 'h') { const Tag = `h${Math.min(b.n + 1, 5)}`; return <Tag key={i}><Inline text={b.s} /></Tag>; }
    if (b.t === 'hr') return <hr key={i} />;
    if (b.t === 'quote') return <blockquote key={i}><Inline text={b.s} /></blockquote>;
    if (b.t === 'ul') return <ul key={i}>{b.items.map((s, j) => <li key={j}><Inline text={s} /></li>)}</ul>;
    if (b.t === 'ol') return <ol key={i}>{b.items.map((s, j) => <li key={j}><Inline text={s} /></li>)}</ol>;
    if (b.t === 'table') return <div className="art-table" key={i}><table><thead><tr>{b.head.map((c, j) => <th key={j}><Inline text={c} /></th>)}</tr></thead><tbody>{b.rows.map((r, j) => <tr key={j}>{r.map((c, k) => <td key={k}><Inline text={c} /></td>)}</tr>)}</tbody></table></div>;
    return <p key={i}><Inline text={b.s} /></p>;
  })}</>;
}
