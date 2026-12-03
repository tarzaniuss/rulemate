import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ActionIcon, Alert, Anchor, Badge, Box, Button, Checkbox, CopyButton, Group, Modal, Paper, Stack, Text, Textarea, Tooltip, UnstyledButton } from '@mantine/core';
import { MicButton, SpeakButton } from './VoiceButtons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { highlightQuery } from './CitationPanel';
import type { components } from '../api/schema';
import { rulesHref } from '../utils/rulesLink';
import { useLang, useT } from '../i18n';
import { AnswerText } from './AnswerText';
import { QuoteMark } from './QuoteMark';
import type { ChatHistory, Turn } from '../state/useChatHistory';
import { useCitationPanel } from '../state/citationPanel';

type GameDocument = components['schemas']['GameDocument'];
type WebAnswer = components['schemas']['WebAnswerResponse'];
type WebSourceX = components['schemas']['WebSource'];
type WebAnswerX = WebAnswer;

const CONSENT_KEY = 'rules.webfb.consent';
function hasConsent(): boolean {
  try {
    return localStorage.getItem(CONSENT_KEY) === '1';
  } catch {
    return false;
  }
}
function saveConsent() {
  try {
    localStorage.setItem(CONSENT_KEY, '1');
  } catch {
    /* storage unavailable */
  }
}

function CopyAnswer({ text }: { text: string }) {
  const t = useT().ask;
  return (
    <CopyButton value={text} timeout={1800}>
      {({ copied, copy }) => (
        <Tooltip label={copied ? t.copied : t.copyAnswer} withArrow openDelay={300}>
          <ActionIcon size="lg" variant="subtle" color={copied ? 'ink' : 'gray'} onClick={copy} aria-label={t.copyAnswer} data-testid="copy-answer">
            {copied ? (
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M5 12l5 5L20 7" /></svg>
            ) : (
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
                <rect x="9" y="9" width="11" height="11" rx="2" />
                <path d="M5 15V6a2 2 0 0 1 2-2h8" />
              </svg>
            )}
          </ActionIcon>
        </Tooltip>
      )}
    </CopyButton>
  );
}

function SourceItem({ s }: { s: WebSourceX }) {
  const w = useT().ask.web;
  const [open, setOpen] = useState(false);
  const type = (s.source_type && s.source_type in w.types ? s.source_type : 'other') as keyof typeof w.types;
  const found = s.quote_found ?? s.verified;
  return (
    <li data-testid="web-source">
      <Group gap={6} wrap="wrap">
        <Anchor
          href={s.url}
          target="_blank"
          rel="noopener noreferrer"
          size="sm"
          style={{ overflowWrap: 'anywhere', minWidth: 0 }}
          aria-label={`${s.title || s.domain}, ${w.opensNew}`}
        >
          {s.title || s.domain}
        </Anchor>
        <Badge size="xs" color="gray" variant="light" style={{ flexShrink: 0 }} data-testid="web-source-type">
          {w.types[type]}
        </Badge>
      </Group>
      <Text size="xs" c="dimmed" style={{ overflowWrap: 'anywhere' }}>
        {s.domain}
      </Text>
      {s.quote && (
        <>
          <Button
            size="compact-xs"
            variant="subtle"
            px={0}
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            data-testid="web-quote-toggle"
          >
            {open ? w.hideQuote : w.showQuote}
          </Button>
          {open && (
            <Box data-testid="web-quote" style={{ borderLeft: '3px solid var(--mantine-color-gray-5)', paddingLeft: 10 }}>
              <Text size="sm" fs="italic" style={{ overflowWrap: 'anywhere' }}>
                {s.quote}
              </Text>
              <Text size="xs" c="dimmed" data-testid="web-quote-status">
                {found ? w.quoteFound : w.quoteNotFound}
              </Text>
            </Box>
          )}
        </>
      )}
    </li>
  );
}

function WebView({ web, onRephrase }: { web: WebAnswerX; onRephrase: () => void }) {
  const w = useT().ask.web;
  if (web.reason === 'off_topic' || web.reason === 'not_found') {
    return (
      <Alert color="gray" data-testid="web-reason" role="status">
        <Group gap="sm">
          <Text size="sm">{web.reason === 'off_topic' ? w.offTopic : w.notFound}</Text>
          {web.reason === 'not_found' && (
            <Button size="compact-sm" variant="light" color="gray" onClick={onRephrase} data-testid="web-rephrase">
              {w.rephrase}
            </Button>
          )}
        </Group>
      </Alert>
    );
  }
  const sources = web.sources as WebSourceX[];
  return (
    <Stack
      gap="xs"
      p="sm"
      data-testid="web-answer"
      role="region"
      aria-label={w.badge}
      style={{ border: '1px solid var(--mantine-color-orange-4)', borderRadius: 8 }}
    >
      <Badge
        color="orange"
        variant="filled"
        size="lg"
        style={{ alignSelf: 'flex-start', maxWidth: '100%' }}
        styles={{ label: { overflow: 'hidden', textOverflow: 'ellipsis' } }}
        data-testid="web-badge"
      >
        {w.badge}
      </Badge>
      <Text size="xs" c="dimmed" data-testid="web-notice">
        {w.notice}
      </Text>
      <Text style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{web.answer}</Text>
      {web.weak && (
        <Alert color="yellow" p="xs" data-testid="web-weak">
          {w.weak}
        </Alert>
      )}
      {sources.length > 0 && (
        <Stack gap={4} data-testid="web-sources">
          <Text size="sm" fw={600}>
            {w.sources}
          </Text>
          <Stack component="ul" gap={8} m={0} pl="md">
            {sources.map((s, i) => (
              <SourceItem key={i} s={s} />
            ))}
          </Stack>
        </Stack>
      )}
    </Stack>
  );
}

const DOTS_CSS = `@keyframes ask-dot{0%,80%,100%{opacity:.25;transform:scale(.8)}40%{opacity:1;transform:scale(1)}}.ask-dot{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--mantine-primary-color-filled);animation:ask-dot 1.2s infinite ease-in-out}.ask-dot:nth-child(2){animation-delay:.2s}.ask-dot:nth-child(3){animation-delay:.4s}@media (prefers-reduced-motion: reduce){.ask-dot{animation:none;opacity:.7}}`;

/** Status text that advances with elapsed time while the backend works. */
function ThinkingRow({ steps, testId, label }: { steps: { at: number; text: string }[]; testId: string; label?: string }) {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const t0 = Date.now();
    const id = window.setInterval(() => setElapsed((Date.now() - t0) / 1000), 250);
    return () => window.clearInterval(id);
  }, []);
  const text = [...steps].reverse().find((x) => elapsed >= x.at)?.text ?? steps[0].text;
  return (
    <Group gap="sm" wrap="nowrap" data-testid={testId} role="status" aria-live="polite" aria-label={label}>
      <style>{DOTS_CSS}</style>
      <Group gap={4} wrap="nowrap" aria-hidden style={{ flexShrink: 0 }}>
        <span className="ask-dot" />
        <span className="ask-dot" />
        <span className="ask-dot" />
      </Group>
      <Text size="sm" c="dimmed" data-testid="thinking-text">
        {text}
      </Text>
    </Group>
  );
}

function AnswerCard({ children, testId, owner }: { children: ReactNode; testId?: string; owner?: string }) {
  return (
    <Paper
      withBorder
      radius="md"
      p="md"
      shadow="none"
      data-testid={testId}
      data-answer={owner}
      style={{ width: '100%', background: 'var(--rm-surface)', minWidth: 0 }}
    >
      <Stack gap="xs">{children}</Stack>
    </Paper>
  );
}

/** Page chip label: the page where the quote was actually found (the highlight may correct a neighbouring page). */
function PageChipLabel({ c, n }: { c: Citation; n: number }) {
  const t = useT().ask;
  const d = useQuery({ ...highlightQuery(c.document_id, c.page, c.quote, c.chunk_id), enabled: !!c.quote }).data;
  return <>{t.pageChip(d?.page_corrected ? d.page : c.page, n)}</>;
}

interface Props {
  gameId: number;
  docs: GameDocument[];
  selected: string[];
  toggle: (id: string) => void;
  chat: ChatHistory;
}

type Citation = components['schemas']['Citation'];

type TimingSrc = Pick<components['schemas']['AskResponse'], 'tokens' | 'fallback_used'> & {
  timings?: components['schemas']['AskResponse']['timings'];
  latency_s?: number;
};

function TimingLine({ res }: { res: TimingSrc }) {
  const t = useT().ask;
  const { lang } = useLang();
  const loc = lang === 'uk' ? 'uk-UA' : 'en-US';
  const sec = (v: number) => `${new Intl.NumberFormat(loc, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(v)} ${lang === 'uk' ? 'с' : 's'}`;
  const tm = res.timings;
  const total = tm?.total_s ?? res.latency_s ?? 0;
  const nf = new Intl.NumberFormat(loc);
  const parts = [
    tm?.retrieval_s != null ? `${t.timeSearch} ${sec(tm.retrieval_s)}` : null,
    tm?.generation_s != null ? `${t.timeModel} ${sec(tm.generation_s)}` : null,
    tm?.rewrite_s != null ? `${t.timeRewrite} ${sec(tm.rewrite_s)}` : null,
    `${t.timeTokens} ${nf.format(res.tokens.prompt)} → ${nf.format(res.tokens.completion)}`,
  ].filter(Boolean);
  return (
    <Tooltip label={parts.join(' · ')} events={{ hover: true, focus: true, touch: true }} multiline maw={300} withArrow>
      <Text size="xs" c="dimmed" tabIndex={0} data-testid="timing" style={{ cursor: 'help', alignSelf: 'flex-start' }}>
        ⏱ {sec(total)}
      </Text>
    </Tooltip>
  );
}

const VERDICT_COLOR = { right: 'green', partly: 'yellow', wrong: 'red', unclear: 'gray' } as const;

/** Dispute mode: one row per position the asker described, with the verdict of the rules. */
function DisputeVerdictView({ positions }: { positions: components['schemas']['DisputePosition'][] }) {
  const t = useT().ask;
  if (!positions.length) return null;
  return (
    <Stack gap={6} data-testid="dispute-verdict" aria-label={t.disputeVerdict}>
      {positions.map((p, i) => (
        <Group key={i} gap="xs" wrap="nowrap" align="flex-start" data-testid="dispute-position">
          <Badge color={VERDICT_COLOR[p.verdict]} variant="light" style={{ flexShrink: 0 }} data-verdict={p.verdict}>
            {t.verdicts[p.verdict]}
          </Badge>
          <Text size="sm">
            <b>{p.who}</b>: {p.claim}
          </Text>
        </Group>
      ))}
    </Stack>
  );
}

function AnswerView({
  turn,
  gameId,
  docs,
  selected,
  onHave,
  onWeb,
  onRephrase,
}: {
  turn: Turn;
  gameId: number;
  docs: GameDocument[];
  selected: string[];
  onHave: (docId: string, question: string) => void;
  onWeb: (turn: Turn, consented?: boolean) => void;
  onRephrase: (turn: Turn) => void;
}) {
  const t = useT().ask;
  const panel = useCitationPanel();
  const res = turn.res!;
  const title = (id: string) => docs.find((d) => d.id === id)?.title ?? id;
  const showUnderstood =
    !!res.understood_as && res.understood_as.trim().toLowerCase() !== turn.question.trim().toLowerCase();
  const hint = res.hint;
  const [hover, setHover] = useState<number | null>(null);
  const [sticky, setSticky] = useState<number | null>(null);
  // all quotes of a page chosen with a page chip (hover or click): their sentences are marked together
  const [pageHover, setPageHover] = useState<number[]>([]);
  const [pageSticky, setPageSticky] = useState<number[]>([]);
  const owner = String(turn.key);
  // warm the highlight geometry so the side panel can reserve exact heights when it opens
  const qc = useQueryClient();
  useEffect(() => {
    for (const c of res.citations) if (c.quote) void qc.prefetchQuery(highlightQuery(c.document_id, c.page, c.quote, c.chunk_id));
  }, [qc, res.citations]);
  const openPanel = (i: number) => {
    const items = res.citations.map((c, k) => ({
      doc: c.document_id,
      page: c.page,
      quote: c.quote,
      chunk: c.chunk_id ?? null,
      kind: c.kind ?? null,
      translation: c.quote_translation && c.translation_checked === true && c.verified !== false ? c.quote_translation : null,
      num: k + 1,
    }));
    if (items[i]?.quote) panel.open(items, i, owner);
  };
  // a card chosen in the side panel becomes the active quote of this answer
  const panelActive = panel.state && panel.state.owner === owner ? panel.state.active : null;
  const [seenActive, setSeenActive] = useState<number | null>(null);
  if (panelActive !== seenActive) {
    setSeenActive(panelActive);
    if (panelActive != null) {
      setSticky(panelActive);
      setPageSticky((g) => (g.includes(panelActive) ? g : []));
      // the sentence of the chosen quote comes into view and flashes
      window.setTimeout(() => {
        const el = document.querySelector(`[data-answer="${owner}"] [data-hot="true"]`);
        el?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
        el?.animate?.([{ background: 'var(--rm-hl)' }, { background: 'var(--rm-hl-soft)' }, { background: 'var(--rm-hl)' }], { duration: 600 });
      }, 0);
    }
  }
  const jump = (i: number) => {
    setPageSticky([]);
    if (sticky === i) {
      if (panel.state?.owner === owner) setSticky(null);
      else openPanel(i); // the panel was closed: the same chip shows it again
      return;
    }
    setSticky(i);
    openPanel(i);
  };
  // the quotes grouped by page, in the order their pages first appear
  const pageGroups: { doc: string; page: number; idx: number[] }[] = [];
  res.citations.forEach((c, i) => {
    if (!c.quote) return;
    const g = pageGroups.find((x) => x.doc === c.document_id && x.page === c.page);
    if (g) g.idx.push(i);
    else pageGroups.push({ doc: c.document_id, page: c.page, idx: [i] });
  });
  const manyDocs = new Set(pageGroups.map((g) => g.doc)).size > 1;
  const clip = (x: string) => (x.length > 260 ? `${x.slice(0, 257).trimEnd()}…` : x);
  const tip = (i: number) => {
    const c = res.citations[i];
    if (!c) return null;
    const own = (c.quote_display || c.quote).replace(/\s+/g, ' ');
    const tr = c.quote_translation && c.translation_checked === true && c.verified !== false ? c.quote_translation : null;
    return { text: clip(tr || own), page: c.page };
  };
  const spans = res.citation_spans ?? [];
  const autoDocs = res.auto_documents ?? [];
  const cont = res.continues;
  return (
    <AnswerCard testId="answer" owner={owner}>
      {res.fallback_used && (
        <Alert color="yellow" p="xs" data-testid="fallback-banner">
          {t.fallback}
        </Alert>
      )}
      {res.mode === 'dispute' && (
        <Group gap={8} wrap="nowrap" data-testid="dispute-label">
          <Badge color="grape" variant="filled" size="sm" style={{ flexShrink: 0 }}>
            ⚖ {t.disputeJudge}
          </Badge>
          <Text size="xs" c="dimmed">
            {t.disputeDetected}
          </Text>
        </Group>
      )}
      {res.dispute && <DisputeVerdictView positions={res.dispute.positions ?? []} />}
      {res.refusal ? (
        <Alert color="gray" title={t.refusal} data-testid="refusal">
          {hint && (
            <Stack gap={6} data-testid="hint">
              <Text size="sm">{t.hintText(hint.title, hint.section)}</Text>
              {!selected.includes(hint.document_id) && (
                <Button
                  size="compact-sm"
                  variant="light"
                  style={{ alignSelf: 'flex-start' }}
                  onClick={() => onHave(hint.document_id, turn.question)}
                  data-testid="have-it"
                >
                  {t.haveIt}
                </Button>
              )}
            </Stack>
          )}
        </Alert>
      ) : (
        <>
          {(
            <AnswerText
              text={res.answer}
              spans={spans}
              nCitations={res.citations.length}
              active={hover}
              sticky={sticky}
              group={[...pageHover, ...pageSticky]}
              onActive={setHover}
              onJump={jump}
              label={t.citeLabel}
              tip={tip}
              tipPage={t.termNotePage}
              notes={res.term_notes ?? []}
              gameId={gameId}
            />
          )}
          {cont && (
            <Anchor href={rulesHref(gameId, cont.document_id, cont.page)} size="xs" c="dimmed" data-testid="continues">
              {cont.label}
            </Anchor>
          )}
          {autoDocs.length > 0 && (
            <Text size="xs" c="dimmed" data-testid="auto-docs">
              {t.alsoSearched}: {autoDocs.map((d) => d.title).join(', ')}
            </Text>
          )}
          {pageGroups.length > 0 && (
            <Group gap={6} wrap="wrap" data-testid="quote-pages">
              <Text size="xs" c="dimmed" fw={600}>
                {t.quotesFromRules}
              </Text>
              {pageGroups.map((g) => {
                const on = g.idx.some((i) => i === hover || i === sticky || pageSticky.includes(i));
                return (
                  <Button
                    key={`${g.doc}|${g.page}`}
                    size="compact-xs"
                    radius="xl"
                    variant={on ? 'light' : 'default'}
                    color={on ? 'orange' : undefined}
                    leftSection={<span style={{ color: 'var(--mantine-color-orange-7)', display: 'inline-flex' }}><QuoteMark size={13} /></span>}
                    onMouseEnter={() => setPageHover(g.idx)}
                    onMouseLeave={() => setPageHover([])}
                    onClick={() => {
                      const same = pageSticky.length > 0 && pageSticky[0] === g.idx[0] && panel.state?.owner === owner;
                      jump(g.idx[0]);
                      if (!same) setPageSticky(g.idx);
                    }}
                    title={`${title(g.doc)}, ${t.pageShort} ${g.page}`}
                    data-testid="quote-page-chip"
                    data-active={on || undefined}
                  >
                    {manyDocs ? `${title(g.doc)} · ` : ''}
                    <PageChipLabel c={res.citations[g.idx[0]]!} n={g.idx.length} />
                  </Button>
                );
              })}
            </Group>
          )}
          {(res.sources_external ?? []).map((src) => {
            const what = (src.fields_used ?? []).map((f) => t.externalFields[f] ?? f).join(', ');
            const chip = (
              <Badge
                variant="outline"
                color="grape"
                radius="sm"
                size="md"
                tt="none"
                data-testid="external-source"
                style={{ cursor: src.url ? 'pointer' : 'default' }}
              >
                {src.label}
                {what ? ` · ${what}` : ''}
              </Badge>
            );
            return (
              <Group key={src.kind} gap="xs" wrap="nowrap">
                {src.url ? (
                  <Anchor href={src.url} target="_blank" rel="noopener noreferrer" underline="never" title={t.externalSource}>
                    {chip}
                  </Anchor>
                ) : (
                  <Tooltip label={t.externalSource}>{chip}</Tooltip>
                )}
              </Group>
            );
          })}
          {res.citations.length === 0 && (res.sources_external ?? []).length === 0 && (
            <Alert color="yellow" p="xs" data-testid="no-citation">
              {t.noCitation}
            </Alert>
          )}
        </>
      )}
      {res.refusal && res.web_fallback_available === true && !turn.web && turn.webStatus !== 'pending' && (
        <Stack gap={4} data-testid="web-offer">
          <Button
            variant="light"
            color="orange"
            style={{ alignSelf: 'flex-start' }}
            onClick={() => onWeb(turn)}
            aria-describedby={`web-note-${turn.key}`}
            data-testid="web-search"
          >
            {t.web.button}
          </Button>
          <Text size="xs" c="dimmed" id={`web-note-${turn.key}`}>
            {t.web.buttonNote}
          </Text>
        </Stack>
      )}
      {turn.webStatus === 'pending' && (
        <ThinkingRow steps={[{ at: 0, text: t.web.searching }]} testId="web-loading" />
      )}
      {turn.webStatus === 'error' && (
        <Alert color="red" data-testid="web-error" role="alert">
          <Group gap="sm">
            <Text size="sm">
              {turn.webError === 'limit_month'
                ? t.web.errorMonth
                : turn.webError === 'limit_day'
                  ? t.web.errorDay
                  : turn.webError === 'unavailable'
                    ? t.web.errorUnavailable
                    : t.web.errorNetwork}
            </Text>
            <Button size="compact-sm" variant="light" color="red" onClick={() => onWeb(turn, true)} data-testid="web-retry">
              {t.web.retry}
            </Button>
          </Group>
        </Alert>
      )}
      {turn.web && <WebView web={turn.web as WebAnswerX} onRephrase={() => onRephrase(turn)} />}
      {showUnderstood && (
        <Text size="xs" c="dimmed" data-testid="understood-as">
          {t.understoodAs}: {res.understood_as}
        </Text>
      )}
      {turn.web ? (
        <>
          <TimingLine res={turn.web} />
        </>
      ) : (
        <>
          <TimingLine res={res} />
          <Group gap={2}>
            {res.message_id != null && <SpeakButton messageId={res.message_id} lang={res.lang} />}
            <CopyAnswer text={res.answer} />
          </Group>
        </>
      )}
    </AnswerCard>
  );
}

export function AskPanel({ gameId, docs, selected, toggle, chat }: Props) {
  const t = useT().ask;
  const { turns, updateTurns, conversationRef, setConversationId, nextKey } = chat;
  const panelApi = useCitationPanel();
  const [text, setText] = useState('');
  const [consentFor, setConsentFor] = useState<Turn | null>(null);
  const [remember, setRemember] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const patch = (key: number, p: Partial<Turn>) =>
    updateTurns((ts) => ts.map((x) => (x.key === key ? { ...x, ...p } : x)));

  async function run(key: number, question: string, docIds: string[]) {
    patch(key, { status: 'pending', errorKind: undefined });
    try {
      const { data, response } = await api.POST('/api/games/{game_id}/ask', {
        params: { path: { game_id: gameId } },
        body: {
          question,
          document_ids: docIds,
          settings: { extra: {} },
          conversation_id: conversationRef.current,
          dispute: false, // the server's planner recognises disputes by itself
        },
      });
      if (!data) {
        patch(key, { status: 'error', errorKind: response.status === 503 ? 'unavailable' : response.status === 429 ? 'limit' : response.status === 409 ? 'indexing' : 'network' });
        return;
      }
      setConversationId(data.conversation_id);
      conversationRef.current = data.conversation_id;
      // the server recognises a dispute by itself; the question bubble gets the same label as the answer
      patch(key, { status: 'done', res: data, web: data.web ?? undefined, dispute: data.mode === 'dispute' });
    } catch {
      patch(key, { status: 'error', errorKind: 'network' });
    }
  }

  function ask(question: string, docIds: string[] = selected) {
    const q = question.trim();
    if (!q) return;
    panelApi.closeUnlessPinned();
    const key = nextKey();
    updateTurns((ts) => [...ts, { key, question: q, status: 'pending' }]);
    void run(key, q, docIds);
  }

  function submit() {
    if (!text.trim()) return;
    ask(text, selected);
    setText('');
  }

  function onHave(docId: string, question: string) {
    if (!selected.includes(docId)) toggle(docId);
    ask(question, [...selected, docId]);
  }

  async function runWeb(turn: Turn) {
    const key = turn.key;
    patch(key, { webStatus: 'pending', webError: undefined });
    try {
      const { data, error, response } = await api.POST('/api/games/{game_id}/ask-web', {
        params: { path: { game_id: gameId } },
        body: {
          question: turn.question,
          document_ids: selected,
          conversation_id: conversationRef.current,
          message_id: turn.res?.message_id ?? null,
        },
      });
      if (!data) {
        const detail = (error as { detail?: { code?: string } } | undefined)?.detail;
        const code = typeof detail === 'object' && detail ? detail.code : undefined;
        patch(key, {
          webStatus: 'error',
          webError:
            response.status === 429
              ? code === 'web_credits_exhausted'
                ? 'limit_month'
                : 'limit_day'
              : response.status === 503 || response.status === 404 || response.status === 403
                ? 'unavailable'
                : 'network',
        });
        return;
      }
      patch(key, { webStatus: undefined, web: data });
    } catch {
      patch(key, { webStatus: 'error', webError: 'network' });
    }
  }

  function onWeb(turn: Turn, consented = false) {
    if (consented || hasConsent()) {
      void runWeb(turn);
    } else {
      setRemember(false);
      setConsentFor(turn);
    }
  }

  function rephrase(turn: Turn) {
    patch(turn.key, { web: undefined, webStatus: undefined });
    setText(turn.question);
    inputRef.current?.focus();
  }

  function reset() {
    chat.reset();
    conversationRef.current = null;
  }

  const busy = turns.some((x) => x.status === 'pending');

  // follow-up chips: asked once per answer, after it is shown (the answer never waits for them)
  const followupsAsked = useRef(new Set<number>());
  const lastTurn = turns[turns.length - 1];
  useEffect(() => {
    const res = lastTurn?.res;
    if (!lastTurn || lastTurn.status !== 'done' || !res || res.refusal || lastTurn.followups !== undefined) return;
    if (followupsAsked.current.has(res.message_id)) return;
    followupsAsked.current.add(res.message_id);
    const key = lastTurn.key;
    api
      .POST('/api/messages/{message_id}/followups', { params: { path: { message_id: res.message_id } } })
      .then(({ data }) => patch(key, { followups: data?.questions ?? [] }))
      .catch(() => patch(key, { followups: [] }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lastTurn]);

  return (
    <Stack gap="md" data-testid="ask-panel">
      <Modal
        opened={consentFor !== null}
        onClose={() => setConsentFor(null)}
        title={t.web.consentTitle}
        centered
        data-testid="web-consent"
      >
        <Stack>
          <Text size="sm">{t.web.consentBody}</Text>
          <Checkbox
            label={t.web.consentRemember}
            checked={remember}
            onChange={(e) => setRemember(e.currentTarget.checked)}
            data-testid="web-consent-remember"
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConsentFor(null)} data-testid="web-consent-cancel">
              {t.web.consentCancel}
            </Button>
            <Button
              color="orange"
              onClick={() => {
                const tn = consentFor;
                if (remember) saveConsent();
                setConsentFor(null);
                if (tn) void runWeb(tn);
              }}
              data-testid="web-consent-ok"
            >
              {t.web.consentOk}
            </Button>
          </Group>
        </Stack>
      </Modal>
      {turns.length > 0 && (
        <Group justify="flex-end" wrap="wrap" gap="xs" className="rm-phone-only">
          <Button size="compact-sm" variant="subtle" onClick={reset} data-testid="new-conversation">
            {t.newConversation}
          </Button>
        </Group>
      )}

      {turns.length === 0 && (
        <Stack gap="xs">
          <Text c="dimmed" size="sm">
            {t.empty}
          </Text>
          <Box role="group" aria-label={t.quickTitle} data-testid="quick-chips" className="rm-starters">
            {t.quick.map((q) => (
              <UnstyledButton key={q} onClick={() => ask(q)} disabled={busy} data-testid="quick-chip" className="rm-starter">
                <Text size="sm" fw={500} style={{ flex: 1 }}>
                  {q}
                </Text>
              </UnstyledButton>
            ))}
          </Box>
        </Stack>
      )}

      {turns.map((turn) => (
        <Stack key={turn.key} gap="xs" data-testid="turn">
          <Box
            ml="auto"
            px="sm"
            py={6}
            style={{
              maxWidth: '85%',
              background: 'var(--mantine-color-ink-7)',
              color: '#fff',
              borderRadius: '14px 14px 4px 14px',
              boxShadow: '0 3px 0 var(--rm-ink-edge)',
              overflowWrap: 'anywhere',
            }}
            data-testid="question"
          >
            {turn.dispute && (
              <Badge size="xs" variant="white" color="grape" mb={4} data-testid="question-dispute">
                ⚖ {t.disputeMode}
              </Badge>
            )}
            <Text size="sm">{turn.question}</Text>
          </Box>
          {turn.status === 'pending' && (
            <AnswerCard>
              <ThinkingRow
                testId="ask-loading"
                label={t.thinking}
                steps={[
                  { at: 0, text: t.step1 },
                  { at: 1.5, text: t.step2 },
                  { at: 4, text: t.step3 },
                  { at: 12, text: t.step4 },
                ]}
              />
            </AnswerCard>
          )}
          {turn.status === 'error' && (
            <Alert color="red" radius="md" data-testid="ask-error">
              <Group gap="sm">
                <Text size="sm">{turn.errorKind === 'unavailable' ? t.errorUnavailable : turn.errorKind === 'limit' ? t.errorLimit : turn.errorKind === 'indexing' ? t.errorIndexing : t.errorNetwork}</Text>
                <Button
                  size="compact-sm"
                  variant="light"
                  color="red"
                  onClick={() => void run(turn.key, turn.question, selected)}
                  data-testid="ask-retry"
                >
                  {t.retry}
                </Button>
              </Group>
            </Alert>
          )}
          {turn.status === 'done' && turn.res && (
            <AnswerView turn={turn} gameId={gameId} docs={docs} selected={selected} onHave={onHave} onWeb={onWeb} onRephrase={rephrase} />
          )}
          {turn === lastTurn && !busy && (turn.followups?.length ?? 0) > 0 && (
            <Stack gap={4} data-testid="followup-chips">
              <Text size="xs" c="dimmed">
                {t.followupsTitle}
              </Text>
              <Box role="group" aria-label={t.followupsTitle} className="rm-followups">
                {turn.followups!.map((q) => (
                  <Button
                    key={q}
                    size="compact-sm"
                    radius="xl"
                    variant="light"
                    onClick={() => ask(q)}
                    data-testid="followup-chip"
                    styles={{ root: { height: 'auto', paddingBlock: 5 }, label: { whiteSpace: 'normal', textAlign: 'left' } }}
                  >
                    {q}
                  </Button>
                ))}
              </Box>
            </Stack>
          )}
        </Stack>
      ))}

      <Group align="flex-end" gap={4} wrap="nowrap" className="rm-ask-box" data-panel={panelApi.state ? '' : undefined} data-testid="ask-box">
        <Textarea
          variant="unstyled"
          style={{ flex: 1 }}
          styles={{ input: { paddingInline: 10, fontSize: 15 } }}
          autosize
          minRows={1}
          maxRows={4}
          value={text}
          onChange={(e) => setText(e.currentTarget.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={t.placeholder}
          aria-label={t.inputLabel}
          ref={inputRef}
          data-testid="ask-input"
        />
        <MicButton
          gameId={gameId}
          disabled={busy}
          onText={(v) => {
            setText((cur) => (cur.trim() ? `${cur.trimEnd()} ${v}` : v));
            inputRef.current?.focus();
          }}
        />
        <ActionIcon
          size={36}
          radius="xl"
          variant="filled"
          onClick={submit}
          disabled={!text.trim() || busy}
          aria-label={t.send}
          title={t.send}
          data-testid="ask-send"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M12 19V5M5 12l7-7 7 7" />
          </svg>
        </ActionIcon>
      </Group>
    </Stack>
  );
}
