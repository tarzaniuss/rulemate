import { Fragment, useState, type ReactNode } from 'react';
import { Stack, Text, Tooltip } from '@mantine/core';
import type { components } from '../api/schema';
import { hasMarkdown, lineRuns, parseBlocks, type Line, type Run } from '../utils/answerMarkdown';
import { TermNoteMark, type TermNote } from './TermNoteMark';
import { QuoteMark } from './QuoteMark';

type Span = components['schemas']['CitationSpan'];

interface Props {
  text: string;
  spans: Span[];
  nCitations: number;
  active: number | null;
  sticky: number | null;
  /** more quotes whose sentences are marked too (all quotes of a chosen page) */
  group?: number[];
  onActive: (i: number | null) => void;
  onJump: (i: number) => void;
  label: (n: number) => string;
  /** page line inside the hover card */
  tipPage?: (page: number) => string;
  /** what the quote mark shows on hover: the quote in the answer language (translation when there is one) and its page */
  tip?: (i: number) => { text: string; page: number } | null;
  /** translated game terms with a note; the (i) mark goes right after `end` */
  notes?: TermNote[];
  gameId?: number;
}

/**
 * Answer text: lightweight markdown (paragraphs, **bold**, lists) plus a ❝ quote mark after every
 * supported sentence. Span offsets refer to the raw text, so we walk the raw text and never re-write it.
 * React escapes all text; there is no raw HTML anywhere.
 */
export function AnswerText({ text, spans, nCitations, active, sticky, group: pageGroup = [], onActive, onJump, label, tip, tipPage = (p) => `p. ${p}`, notes = [], gameId }: Props) {
  const noteAt = new Map<number, TermNote>();
  if (gameId !== undefined)
    notes.forEach((n) => {
      if (n.start >= 0 && n.end <= text.length && n.start < n.end && !noteAt.has(n.end)) noteAt.set(n.end, n);
    });
  // the term of the (i) under the pointer (or open) is highlighted in the text
  const [hotNote, setHotNote] = useState<number | null>(null);
  const hotRange = hotNote != null ? noteAt.get(hotNote) : undefined;
  const mark = (end: number): ReactNode => {
    const n = noteAt.get(end);
    return n && gameId !== undefined ? (
      <TermNoteMark key={`t${end}`} note={n} gameId={gameId} hot={hotNote === end} onHot={(on) => setHotNote((h) => (on ? end : h === end ? null : h))} />
    ) : null;
  };
  /** wrap a piece of text [a, b) in the term highlight when it lies inside the hot term */
  const termHl = (a: number, b: number, node: ReactNode, key: string): ReactNode =>
    hotRange && a >= hotRange.start && b <= hotRange.end ? (
      <mark key={key} data-testid="term-hl" className="rm-term-hl">
        {node}
      </mark>
    ) : (
      <Fragment key={key}>{node}</Fragment>
    );
  type OkSpan = Span & { citation_indexes: number[] };
  const ok = spans
    .map((s) => ({ ...s, citation_indexes: s.citation_indexes.filter((i) => i >= 0 && i < nCitations) }))
    .filter((s) => s.citation_indexes.length > 0 && s.start >= 0 && s.end <= text.length && s.start < s.end)
    .sort((a, b) => a.start - b.start)
    .reduce<OkSpan[]>((acc, s) => {
      const prev = acc[acc.length - 1];
      if (!prev || s.start >= prev.end) acc.push(s); // overlapping span: skip
      return acc;
    }, []);

  /** one ❝ mark per supported sentence: hover shows its quotes, click opens the side panel at the first one */
  const chip = (idx: number[]) => {
    const i = idx[0];
    const tips = tip ? idx.map(tip).filter((x): x is NonNullable<typeof x> => !!x) : [];
    const btn = (
      <button
        key={i}
        type="button"
        data-testid="cite-chip"
        data-index={i}
        aria-label={label(i + 1)}
        onMouseEnter={() => onActive(i)}
        onMouseLeave={() => onActive(null)}
        onFocus={() => onActive(i)}
        onBlur={() => onActive(null)}
        onClick={() => onJump(i)}
        style={{
          scrollMarginTop: 72,
          scrollMarginBottom: 24,
          display: 'inline',
          border: 0,
          background: 'none',
          font: 'inherit',
          fontSize: '1em',
          lineHeight: 1,
          color: 'light-dark(var(--mantine-color-orange-8), var(--mantine-color-orange-4))',
          cursor: 'pointer',
          padding: '6px 6px',
          margin: '0 -3px 0 -2px',
          position: 'relative',
          top: '-0.05em',
        }}
      >
        <QuoteMark size="0.95em" />
      </button>
    );
    if (!tips.length) return btn;
    return (
      <Tooltip
        key={i}
        multiline
        w={340}
        withArrow
        openDelay={150}
        events={{ hover: true, focus: true, touch: false }}
        label={
          <span data-testid="cite-tip" style={{ display: 'block' }}>
            {tips.map((x, k) => (
              <span key={k} style={{ display: 'block', marginTop: k ? 8 : 0 }}>
                <span style={{ display: 'block' }}>«{x.text}»</span>
                <span style={{ display: 'block', opacity: 0.7, fontSize: '0.85em', marginTop: 2 }}>{tipPage(x.page)}</span>
              </span>
            ))}
          </span>
        }
      >
        {btn}
      </Tooltip>
    );
  };

  const piece = (r: Run, last = false): ReactNode => {
    const s = text.slice(r.a, r.b);
    const k = `${r.a}${last ? 'l' : ''}`;
    return (
      <Fragment key={k}>
        {termHl(r.a, r.b, r.bold ? <strong>{s}</strong> : s, 'x')}
        {mark(r.b)}
      </Fragment>
    );
  };

  const renderLine = (line: Line, forceBold = false): ReactNode[] => {
    const runs = lineRuns(text, line, ok, forceBold, [...noteAt.keys(), ...[...noteAt.values()].map((n) => n.start)]);
    const out: ReactNode[] = [];
    let k = 0;
    while (k < runs.length) {
      const r = runs[k];
      if (r.span === null) {
        if (!r.hidden) out.push(piece(r));
        k++;
        continue;
      }
      const group: Run[] = [];
      while (k < runs.length && runs[k].span === r.span) group.push(runs[k++]);
      const s = ok[r.span];
      const hot = [active, sticky, ...pageGroup].some((a) => a !== null && s.citation_indexes.includes(a));
      const visible = group.filter((g) => !g.hidden);
      const hasEnd = s.end <= line.end + 1;
      const kids: ReactNode[] = [];
      visible.forEach((g, gi) => {
        const isLast = gi === visible.length - 1;
        if (!(isLast && hasEnd)) {
          kids.push(piece(g));
          return;
        }
        const seg = text.slice(g.a, g.b);
        const m = /^([\s\S]*?)(\S+)$/.exec(seg);
        const head = m ? m[1] : seg;
        const lastWord = m ? m[2] : '';
        if (head) kids.push(termHl(g.a, g.a + head.length, g.bold ? <strong>{head}</strong> : head, `h${g.a}`));
        kids.push(
          <span key={`n${g.a}`} style={{ whiteSpace: 'nowrap' }}>
            {termHl(g.b - lastWord.length, g.b, g.bold && lastWord ? <strong>{lastWord}</strong> : lastWord, 'w')}
            {mark(g.b)}
            {chip(s.citation_indexes)}
          </span>,
        );
      });
      if (hasEnd && visible.length === 0) kids.push(<span key="n" style={{ whiteSpace: 'nowrap' }}>{chip(s.citation_indexes)}</span>);
      out.push(
        <span
          key={`s${r.span}-${r.a}`}
          data-testid="answer-span"
          data-hot={hot ? 'true' : undefined}
          style={{
            borderRadius: 3,
            transition: 'background-color 200ms',
            background: hot ? 'var(--rm-hl)' : undefined,
          }}
        >
          {kids}
        </span>,
      );
    }
    return out;
  };

  if (!hasMarkdown(text)) {
    // exactly the plain rendering: the whole text is one pre-wrapped line
    return <Text style={{ whiteSpace: 'pre-wrap' }}>{renderLine({ start: 0, end: text.length })}</Text>;
  }

  const blocks = parseBlocks(text);
  const lineList = (lines: Line[], forceBold: boolean) =>
    lines.map((l, i) => (
      <Fragment key={l.start}>
        {i > 0 && <br />}
        {renderLine(l, forceBold)}
      </Fragment>
    ));
  return (
    <Stack gap="xs" data-testid="answer-md">
      {blocks.map((b, bi) => {
        if (b.type === 'p') return <Text key={bi}>{lineList(b.lines, !!b.bold)}</Text>;
        const Tag = b.type;
        return (
          <Text key={bi} component={Tag} {...(b.type === 'ol' && b.startNo !== undefined ? { start: b.startNo } : {})} style={{ margin: 0, paddingLeft: '1.4em' }}>
            {b.items.map((it) => (
              <li key={it.start}>{renderLine(it)}</li>
            ))}
          </Text>
        );
      })}
    </Stack>
  );
}
