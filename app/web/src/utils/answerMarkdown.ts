/**
 * Lightweight markdown for assistant answers. Every offset refers to the RAW text
 * (including the "**" characters), because citation spans are computed on the raw text.
 * Supported: paragraphs, line breaks, **bold**, numbered lists, bullet lists, "#" lines as bold paragraphs.
 */

export interface Line {
  start: number;
  end: number; // exclusive, newline not included
}

export type Block =
  | { type: 'p'; lines: Line[]; bold?: boolean }
  | { type: 'ol' | 'ul'; startNo?: number; items: Line[] };

export interface SpanRange {
  start: number;
  end: number;
}

export interface Run {
  a: number;
  b: number;
  bold: boolean;
  hidden: boolean;
  /** index into the spans array passed to lineRuns, or null */
  span: number | null;
}

const ORDERED = /^(\s*)(\d{1,3})[.)]\s+/;
const BULLET = /^(\s*)[-•]\s+/;
const HEADING = /^(\s*)#{1,6}\s+/;

/** True when the text contains anything this renderer treats specially. */
export function hasMarkdown(text: string): boolean {
  if (text.includes('**')) return true;
  return text.split('\n').some((l) => ORDERED.test(l) || BULLET.test(l) || HEADING.test(l));
}

export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  let pos = 0;
  for (const raw of text.split('\n')) {
    const lineStart = pos;
    pos += raw.length + 1;
    const line: Line = { start: lineStart, end: lineStart + raw.length };
    const last = blocks[blocks.length - 1];
    if (raw.trim() === '') {
      blocks.push({ type: 'p', lines: [] }); // separator marker, removed below
      continue;
    }
    let m = HEADING.exec(raw);
    if (m) {
      blocks.push({ type: 'p', lines: [{ start: lineStart + m[0].length, end: line.end }], bold: true });
      blocks.push({ type: 'p', lines: [] });
      continue;
    }
    m = ORDERED.exec(raw);
    if (m) {
      const item = { start: lineStart + m[0].length, end: line.end };
      if (last && last.type === 'ol') last.items.push(item);
      else blocks.push({ type: 'ol', startNo: Number(m[2]), items: [item] });
      continue;
    }
    m = BULLET.exec(raw);
    if (m) {
      const item = { start: lineStart + m[0].length, end: line.end };
      if (last && last.type === 'ul') last.items.push(item);
      else blocks.push({ type: 'ul', items: [item] });
      continue;
    }
    if (last && last.type === 'p' && last.lines.length > 0 && !last.bold) last.lines.push(line);
    else blocks.push({ type: 'p', lines: [line] });
  }
  return blocks.filter((b) => b.type !== 'p' || b.lines.length > 0);
}

/** Bold content ranges and hidden marker ranges inside one line. An unpaired "**" stays literal. */
export function boldRanges(text: string, line: Line): { bold: [number, number][]; markers: [number, number][] } {
  const pos: number[] = [];
  let i = text.indexOf('**', line.start);
  while (i !== -1 && i + 2 <= line.end) {
    pos.push(i);
    i = text.indexOf('**', i + 2);
  }
  const bold: [number, number][] = [];
  const markers: [number, number][] = [];
  for (let k = 0; k + 1 < pos.length; k += 2) {
    markers.push([pos[k], pos[k] + 2], [pos[k + 1], pos[k + 1] + 2]);
    bold.push([pos[k] + 2, pos[k + 1]]);
  }
  return { bold, markers };
}

/** Split a line into runs with uniform bold/hidden/span attributes. Spans must be sorted and non-overlapping. */
export function lineRuns(text: string, line: Line, spans: SpanRange[], forceBold = false, extraCuts: number[] = []): Run[] {
  if (line.end <= line.start) return [];
  const { bold, markers } = boldRanges(text, line);
  const cuts = new Set<number>([line.start, line.end]);
  const add = (p: number) => {
    if (p > line.start && p < line.end) cuts.add(p);
  };
  bold.forEach(([a, b]) => (add(a), add(b)));
  markers.forEach(([a, b]) => (add(a), add(b)));
  spans.forEach((s) => (add(s.start), add(s.end)));
  extraCuts.forEach(add); // e.g. term-note marks: a run must end where a mark goes
  const pts = [...cuts].sort((x, y) => x - y);
  const runs: Run[] = [];
  for (let k = 0; k + 1 < pts.length; k++) {
    const a = pts[k];
    const b = pts[k + 1];
    const si = spans.findIndex((s) => s.start <= a && b <= s.end);
    runs.push({
      a,
      b,
      bold: forceBold || bold.some(([x, y]) => x <= a && b <= y),
      hidden: markers.some(([x, y]) => x <= a && b <= y),
      span: si === -1 ? null : si,
    });
  }
  return runs;
}
