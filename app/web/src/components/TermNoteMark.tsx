import { useState } from 'react';
import { Anchor, Popover, Stack, Text, UnstyledButton } from '@mantine/core';
import type { components } from '../api/schema';
import { useT } from '../i18n';
import { rulesHref } from '../utils/rulesLink';

export type TermNote = components['schemas']['TermNote'];

/** The rules write the term like the answer does (inflection aside): no "In the rules:" label then. */
function sameTerm(a: string, b: string): boolean {
  const n = (x: string) => x.toLocaleLowerCase().replace(/[^\p{L}\p{N} ]/gu, '').trim();
  const [x, y] = [n(a), n(b)];
  const k = Math.max(3, Math.min(x.length, y.length) - 2);
  return x.split(' ').length === y.split(' ').length && x.slice(0, k) === y.slice(0, k);
}

const cap = (s: string) => (s ? s[0].toLocaleUpperCase() + s.slice(1) : s);

/**
 * The one term card of the app (chat answers, overview, checklist): the term as the text writes it (and as the rules
 * write it when different), «What it is» - the role from the game model, «In the rules, p. N» - the rules sentence
 * (translation first when the document is in another language) and a link that opens the page.
 */
export function TermNoteCard({ note, gameId }: { note: TermNote; gameId: number }) {
  const t = useT();
  const [orig, setOrig] = useState(false);
  const tr = note.sentence_translation;
  const shown = tr && !orig ? tr : note.sentence;
  const head = (s: string) => (
    <Text size="xs" fw={600} c="dimmed">
      {s}
    </Text>
  );
  return (
    <Stack gap={8}>
      <div>
        <Text fw={700} size="md" data-testid="term-note-title">
          {cap(note.translation)}
        </Text>
        {!sameTerm(note.original, note.translation) && (
          <Text size="xs" c="dimmed" data-testid="term-note-original">
            {t.ask.termNoteInRules}: <span lang={/[A-Za-z]/.test(note.original) ? 'en' : 'uk'}>{note.original}</span>
          </Text>
        )}
      </div>
      {note.role && (
        <div data-testid="term-note-what">
          {head(t.ask.termNoteWhat)}
          <Text size="sm">{note.role}</Text>
        </div>
      )}
      {note.sentence && (
        <div>
          {head(note.page != null ? t.ask.termNoteRulesPage(note.page) : t.ask.termNoteInRules)}
          <Text size="sm" style={{ fontStyle: 'italic' }} data-testid="term-note-sentence" data-lang-kind={tr && !orig ? 'translation' : 'original'}>
            «{shown}»
          </Text>
          <Text size="xs" mt={4}>
            {note.page != null && note.document_id && (
              <Anchor href={rulesHref(gameId, note.document_id, note.page, note.sentence, note.chunk_id)} size="xs" data-testid="term-note-open">
                {t.ask.termNoteOpen}
              </Anchor>
            )}
            {tr && (
              <>
                {note.page != null && note.document_id ? ' · ' : ''}
                <Anchor component="button" type="button" size="xs" onClick={() => setOrig((v) => !v)} data-testid="term-note-toggle">
                  {orig ? t.quote.showTranslation : t.quote.showOriginal}
                </Anchor>
              </>
            )}
          </Text>
        </div>
      )}
    </Stack>
  );
}

/**
 * Small (i) after a translated game term (experiments/term_notes.yaml): the answer text stays in one language, the
 * original term, a rules sentence that uses it (page link) and the game-model role open on click.
 */
export function TermNoteMark({ note, gameId, hot = false, onHot }: { note: TermNote; gameId: number; hot?: boolean; onHot?: (on: boolean) => void }) {
  const [open, setOpen] = useState(false);
  const t = useT();
  return (
    <span
      style={{ position: 'relative', display: 'inline-block', width: 11, height: '1em', verticalAlign: 'baseline' }}
      onClick={(e) => {
        // inside a <label> (a checklist item) the click must not tick the checkbox; clicks in the card (a portal) only
        // stop here, so its links still work
        if (e.currentTarget.contains(e.target as Node)) e.preventDefault();
        e.stopPropagation();
      }}
    >
    <Popover width={300} position="top" withArrow shadow="md" withinPortal onOpen={() => (setOpen(true), onHot?.(true))} onClose={() => (setOpen(false), onHot?.(false))}>
      <Popover.Target>
        <UnstyledButton
          data-testid="term-note"
          data-hot={hot || open || undefined}
          onMouseEnter={() => onHot?.(true)}
          onMouseLeave={() => !open && onHot?.(false)}
          onFocus={() => onHot?.(true)}
          onBlur={() => !open && onHot?.(false)}
          aria-label={t.ask.termNoteLabel(note.translation)}
          style={{
            // a superscript at the top-right corner of the word: it takes only a few pixels of the line (the next word
            // does not run into it) and stays on the word's line, not up in the gap between lines; the padding keeps a
            // comfortable hit area
            position: 'absolute',
            left: -1,
            bottom: '0.28em',
            display: 'inline-flex',
            lineHeight: 1,
            padding: 2,
            color: hot || open ? 'light-dark(var(--mantine-color-ink-6), var(--mantine-color-ink-3))' : 'var(--mantine-color-dimmed)',
            transition: 'color 150ms',
            cursor: 'pointer',
          }}
        >
          <svg width="10" height="10" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.5">
            <circle cx="8" cy="8" r="6.5" />
            <path d="M8 7.2v4" strokeLinecap="round" />
            <circle cx="8" cy="4.9" r="0.4" fill="currentColor" />
          </svg>
        </UnstyledButton>
      </Popover.Target>
      <Popover.Dropdown data-testid="term-note-card" onClick={(e) => e.stopPropagation()}>
        <TermNoteCard note={note} gameId={gameId} />
      </Popover.Dropdown>
    </Popover>
    </span>
  );
}
