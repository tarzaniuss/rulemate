import type { MouseEvent } from 'react';
import { Link } from 'react-router-dom';
import { useT } from '../i18n';
import { useCitationPanel, type PanelCitation } from '../state/citationPanel';
import { rulesHref } from '../utils/rulesLink';

/** "Name: subtitle" -> "Name"; long names are cut. */
export function shortTitle(title: string): string {
  const head = title.split(/[:(–—]/)[0]!.trim() || title;
  return head.length > 22 ? `${head.slice(0, 21).trimEnd()}…` : head;
}

/** Compact inline marker "с. 2" (or "Назва, с. 2") that opens the rules panel at a citation. */
export function SourceMarker({
  gameId,
  doc,
  page,
  quote,
  translation,
  docTitle,
  showDoc,
  testId,
}: {
  gameId: number;
  doc: string;
  page: number;
  quote?: string | null;
  /** the checked translation of the quote (shown first in the panel), or null */
  translation?: string | null;
  docTitle: string;
  /** prefix the page with the (short) document title */
  showDoc: boolean;
  testId: string;
}) {
  const t = useT().ask;
  const { state, open, close } = useCitationPanel();
  const cur = state?.items[state.active];
  const active = !!quote && !!cur && cur.doc === doc && cur.page === page && cur.quote === quote;
  const label = `${showDoc ? `${shortTitle(docTitle)}, ` : ''}${t.pageShort} ${page}`;
  const onClick = (e: MouseEvent) => {
    e.stopPropagation(); // inside a checkbox label: do not toggle the item
    if (!quote || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    if (active) close();
    else open([{ doc, page, quote, translation: translation ?? null } as PanelCitation], 0, null);
  };
  return (
    <Link
      to={rulesHref(gameId, doc, page, quote)}
      onClick={onClick}
      data-testid={testId}
      data-active={active || undefined}
      aria-label={`${docTitle}, ${t.pageShort} ${page}`}
      aria-pressed={quote ? active : undefined}
      className="src-marker"
    >
      {label}
    </Link>
  );
}
