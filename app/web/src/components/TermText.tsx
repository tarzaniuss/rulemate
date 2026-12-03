import { Fragment, useState, type ReactNode } from 'react';
import { TermNoteMark, type TermNote } from './TermNoteMark';

/**
 * Plain text (an overview paragraph, a checklist item) with the (i) term notes of the chat: the mark goes right after
 * the term (`end`), the term under the pointer / with the open card is highlighted. Offsets refer to `text`.
 */
export function TermText({ text, notes = [], gameId }: { text: string; notes?: TermNote[]; gameId: number }) {
  const [hot, setHot] = useState<number | null>(null);
  const ok = notes
    .filter((n) => n.start >= 0 && n.end <= text.length && n.start < n.end)
    .sort((a, b) => a.start - b.start)
    .filter((n, i, arr) => i === 0 || n.start >= arr[i - 1].end);
  if (!ok.length) return <>{text}</>;
  const out: ReactNode[] = [];
  let at = 0;
  ok.forEach((n, i) => {
    out.push(<Fragment key={`p${i}`}>{text.slice(at, n.start)}</Fragment>);
    const term = text.slice(n.start, n.end);
    out.push(
      hot === i ? (
        <mark key={`t${i}`} data-testid="term-hl" className="rm-term-hl">
          {term}
        </mark>
      ) : (
        <Fragment key={`t${i}`}>{term}</Fragment>
      ),
    );
    out.push(<TermNoteMark key={`m${i}`} note={n} gameId={gameId} hot={hot === i} onHot={(on) => setHot((h) => (on ? i : h === i ? null : h))} />);
    at = n.end;
  });
  out.push(<Fragment key="end">{text.slice(at)}</Fragment>);
  return <>{out}</>;
}
