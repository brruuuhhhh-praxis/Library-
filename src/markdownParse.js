// Small, safe markdown subset (what ChatGPT / Gemini produce): headings, bold, italic, lists, quotes, tables, links, images.
const INLINE_RE = /(!\[([^\]]*)\]\((https:\/\/[^\s)]+)\))|(\[([^\]]+)\]\((https?:\/\/[^\s)]+|mailto:[^\s)]+)\))|(\*\*([^*]+)\*\*)|(\*([^*\s][^*]*)\*)|(`([^`]+)`)/;

export function parseInline(text) {
  const out = [];
  let rest = String(text || '');
  while (rest) {
    const m = INLINE_RE.exec(rest);
    if (!m) { out.push({ t: 'text', s: rest }); break; }
    if (m.index > 0) out.push({ t: 'text', s: rest.slice(0, m.index) });
    if (m[1]) out.push({ t: 'img', alt: m[2], src: m[3] });
    else if (m[4]) out.push({ t: 'link', s: m[5], href: m[6] });
    else if (m[7]) out.push({ t: 'b', s: m[8] });
    else if (m[9]) out.push({ t: 'i', s: m[10] });
    else if (m[11]) out.push({ t: 'code', s: m[12] });
    rest = rest.slice(m.index + m[0].length);
  }
  return out;
}

const UL = /^\s*[-*•]\s+/;
const OL = /^\s*\d+[.)]\s+/;
const QUOTE = /^\s*>\s?/;
const TABLE = /^\s*\|.*\|\s*$/;
const HEAD = /^(#{1,4})\s+(.*)$/;
const HR = /^(-{3,}|\*{3,})\s*$/;
const isBlockStart = (l) => HEAD.test(l) || HR.test(l) || QUOTE.test(l) || UL.test(l) || OL.test(l) || TABLE.test(l);

export function parseBlocks(text) {
  const lines = String(text || '').replace(/\r\n?/g, '\n').split('\n');
  const blocks = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    let m;
    if ((m = HEAD.exec(line))) { blocks.push({ t: 'h', n: m[1].length, s: m[2].trim() }); i++; continue; }
    if (HR.test(line)) { blocks.push({ t: 'hr' }); i++; continue; }
    if (QUOTE.test(line)) {
      const buf = [];
      while (i < lines.length && QUOTE.test(lines[i])) { buf.push(lines[i].replace(QUOTE, '')); i++; }
      blocks.push({ t: 'quote', s: buf.join(' ') }); continue;
    }
    if (UL.test(line)) {
      const items = [];
      while (i < lines.length && UL.test(lines[i])) { items.push(lines[i].replace(UL, '')); i++; }
      blocks.push({ t: 'ul', items }); continue;
    }
    if (OL.test(line)) {
      const items = [];
      while (i < lines.length && OL.test(lines[i])) { items.push(lines[i].replace(OL, '')); i++; }
      blocks.push({ t: 'ol', items }); continue;
    }
    if (TABLE.test(line)) {
      const rows = [];
      while (i < lines.length && TABLE.test(lines[i])) {
        const cells = lines[i].trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
        if (!cells.every((c) => /^:?-{2,}:?$/.test(c))) rows.push(cells);
        i++;
      }
      if (rows.length) blocks.push({ t: 'table', head: rows[0], rows: rows.slice(1) });
      continue;
    }
    const buf = [line];
    i++;
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i])) { buf.push(lines[i]); i++; }
    blocks.push({ t: 'p', s: buf.join(' ') });
  }
  return blocks;
}
