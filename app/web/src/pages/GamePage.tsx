import { UnderstandingBadge } from '../components/UnderstandingBadge';
import {
  Alert,
  Box,
  Button,
  ActionIcon,
  Container,
  Drawer,
  Group,
  Loader,
  Paper,
  Popover,
  Progress,
  Stack,
  Tabs,
  Text,
  Title,
  UnstyledButton,
  Checkbox,
} from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useParams, useSearchParams } from 'react-router-dom';
import { AskPanel } from '../components/AskPanel';
import { QuizPanel } from '../components/QuizPanel';
import { OverviewPanel } from '../components/OverviewPanel';
import { PreparingPanel, stepLabel, usePrepJob } from '../components/PreparingPanel';
import { RulesPanel } from '../components/RulesPanel';
import { GameSidebar } from '../components/GameSidebar';
import { HEADER_H } from '../components/AppShell';
import { BggCredit } from '../components/BggCredit';
import { CoverImg } from '../components/CoverImg';
import { CitationPanel, loadPanelWidth } from '../components/CitationPanel';
import { CitationPanelContext, type CitationPanelApi, type PanelState } from '../state/citationPanel';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { useT } from '../i18n';
import type { Messages } from '../i18n/uk';
import { loadActiveConversation, turnsFromConversation, useChatHistory } from '../state/useChatHistory';
import { useSelectedDocs } from '../state/useSelectedDocs';

type GameCard = components['schemas']['GameCard'];
type GameDocument = components['schemas']['GameDocument'];

const TABS = ['ask', 'start', 'quiz', 'rules'] as const;
type TabKey = (typeof TABS)[number];
/** Start tab: tells about the dispute judge of the assistant (disputes are recognised automatically). */
function DisputeInvite({ onOpen }: { onOpen: () => void }) {
  const t = useT().ask;
  return (
    <Paper withBorder radius="md" p="sm" mb="md" data-testid="dispute-invite">
      <Group justify="space-between" gap="sm" wrap="wrap">
        <Box style={{ flex: '1 1 260px' }}>
          <Text fw={600} size="sm">
            ⚖ {t.disputeInviteTitle}
          </Text>
          <Text size="sm" c="dimmed">
            {t.disputeInviteText}
          </Text>
        </Box>
        <Button size="compact-md" variant="light" color="grape" onClick={onOpen} data-testid="dispute-invite-open">
          {t.disputeInviteOpen}
        </Button>
      </Group>
    </Paper>
  );
}

/** Tabs with a working panel; the rest are shown disabled (SPEC 10). */
const IMPLEMENTED: ReadonlySet<TabKey> = new Set(['start', 'ask', 'quiz', 'rules']);

/** "2–4 гравці · 45 хв · 8+" from BGG fields; empty when none of them is known. */
function bggFacts(card: GameCard, h: Messages['home']): string {
  const parts: string[] = [];
  if (card.min_players != null) parts.push(h.players(card.min_players, card.max_players ?? card.min_players));
  if (card.playing_time != null) parts.push(h.playTime(card.playing_time));
  if (card.min_age != null) parts.push(`${card.min_age}+`);
  return parts.join(' · ');
}

/** A small icon for one fact of the game line: age ("10+"), time (has a number of minutes) or players. */
function FactIcon({ part }: { part: string }) {
  const kind = /^\d+\+$/.test(part.trim()) ? 'age' : /(хв|min)/i.test(part) ? 'time' : 'players';
  const common = { width: 15, height: 15, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  if (kind === 'time')
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </svg>
    );
  if (kind === 'age')
    return (
      <svg {...common}>
        <path d="M4 20c0-4 3.5-6 8-6s8 2 8 6" />
        <circle cx="12" cy="8" r="4" />
      </svg>
    );
  return (
    <svg {...common}>
      <circle cx="9" cy="8" r="3.5" />
      <path d="M2.5 20c0-3.5 3-5.5 6.5-5.5s6.5 2 6.5 5.5" />
      <path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.8c2.2.6 3.5 2.4 3.5 5.2" />
    </svg>
  );
}

function profileLine(card: GameCard, t: Messages['game']): string {
  const p = card.profile;
  const range = (r?: { min?: number | null; max?: number | null } | null) =>
    r && r.min != null ? (r.max != null && r.max !== r.min ? `${r.min}–${r.max}` : `${r.min}`) : null;
  const parts: string[] = [];
  const pl = range(p?.players ?? card.players);
  if (pl) parts.push(`${pl} ${t.players}`);
  const du = range(p?.duration_min);
  if (du) parts.push(`${du} ${t.minutes}`);
  if (p?.age_min != null) parts.push(`${p.age_min}+`);
  return parts.join(' · ');
}

/** One rulebook in the expansions list: a full-width row with a check box look, the full title and its kind. */
function DocChip({
  doc,
  on,
  locked,
  label,
  onClick,
  tag,
  hint,
}: {
  doc: GameDocument;
  on: boolean;
  locked?: boolean;
  label?: string;
  onClick?: () => void;
  tag?: string;
  hint?: string;
}) {
  return (
    <UnstyledButton
      onClick={locked ? undefined : onClick}
      data-disabled={locked || undefined}
      data-scan={hint ? 'true' : undefined}
      disabled={!!hint}
      data-testid={`doc-${doc.id}`}
      aria-pressed={on}
      title={hint ? `${doc.title}. ${hint}` : doc.title}
      style={{
        display: 'flex',
        alignItems: 'flex-start',
        gap: 10,
        width: '100%',
        padding: '7px 8px',
        borderRadius: 8,
        cursor: locked || hint ? 'default' : 'pointer',
        opacity: hint ? 0.6 : 1,
      }}
      className="rm-doc-row"
    >
      <Checkbox checked={on} readOnly tabIndex={-1} size="sm" mt={2} disabled={locked || !!hint} aria-hidden styles={{ input: { cursor: 'inherit' } }} />
      <Box style={{ flex: 1, minWidth: 0 }}>
        <Text size="sm" fw={500} style={{ overflowWrap: 'anywhere' }}>
          {label ?? doc.title}
        </Text>
        {(tag || hint) && (
          <Text size="xs" c="dimmed">
            {[tag, hint].filter(Boolean).join(' · ')}
          </Text>
        )}
      </Box>
    </UnstyledButton>
  );
}

function Preparation({ card }: { card: GameCard }) {
  const t = useT().game;
  const { job, failed } = usePrepJob(card);
  if (failed) {
    return (
      <Alert color="red" title={t.failedTitle} data-testid="prep-failed">
        {t.failedText}
        {job?.error ? ` (${job.error})` : ''}
      </Alert>
    );
  }
  if (card.ask_ready) return null;
  const pct = job?.progress ?? 0;
  const indeterminate = pct <= 0 && job?.status !== 'done';
  return (
    <Box data-testid="prep-progress">
      <Text size="sm" c="dimmed" mb={4}>
        {t.preparing}: {stepLabel(job?.step, t)}
        {indeterminate ? '' : ` · ${pct}%`}
      </Text>
      <Progress value={indeterminate ? 100 : pct} animated={indeterminate} aria-label={t.preparing} />
    </Box>
  );
}

const SIDEBAR_KEY = 'rules.sidebarCollapsed.v1';
const SIDEBAR_W = 272;

function loadCollapsed(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_KEY) === '1';
  } catch {
    return false;
  }
}

async function fetchTurns(convId: number) {
  const res = await api.GET('/api/conversations/{conversation_id}', {
    params: { path: { conversation_id: convId } },
  });
  if (!res.data) throw new Error('open failed');
  return turnsFromConversation(res.data);
}

/** A new game remounts the whole view (fresh chat, fresh sidebar state). */
export function GamePage() {
  const { id } = useParams();
  return <GameView key={id} />;
}

function GameView() {
  const all = useT();
  const t = all.game;
  const sh = all.shell;
  const { id } = useParams();
  const gameId = Number(id);
  const qc = useQueryClient();
  const wide = useMediaQuery('(min-width: 900px)', undefined, { getInitialValueInEffect: false });
  const [collapsed, setCollapsed] = useState(loadCollapsed);
  const [drawer, setDrawer] = useState(false);
  const [openError, setOpenError] = useState(false);
  const [panel, setPanel] = useState<PanelState | null>(null);
  const [pinned, setPinned] = useState(false);
  const [panelW, setPanelW] = useState(loadPanelWidth);
  // set when the full viewer was opened from the panel: shows "back to chat"
  const [backTo, setBackTo] = useState<PanelState | null>(null);
  const pinnedRef = useRef(false);
  useEffect(() => {
    pinnedRef.current = pinned;
  }, [pinned]);
  const panelApi = useMemo<CitationPanelApi>(
    () => ({
      state: panel,
      open: (items, active, owner = null) => setPanel({ items, active, owner }),
      close: () => setPanel(null),
      activate: (i) => setPanel((p) => (p ? { ...p, active: i } : p)),
      closeUnlessPinned: () => {
        if (!pinnedRef.current) setPanel(null);
      },
    }),
    [panel],
  );
  const closePanel = useCallback(() => setPanel(null), []);
  const toggleCollapsed = () =>
    setCollapsed((c) => {
      try {
        localStorage.setItem(SIDEBAR_KEY, c ? '0' : '1');
      } catch {
        /* storage unavailable */
      }
      return !c;
    });
  const { selected, isSelected, toggle } = useSelectedDocs(gameId);
  const chat = useChatHistory(gameId);
  const [params, setParams] = useSearchParams();
  const tabParam = params.get('tab');

  const goAsk = useCallback(() => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.set('tab', 'ask');
        return next;
      },
      { replace: true },
    );
  }, [setParams]);
  const { load: loadChat, reset: resetChat } = chat;
  const openConversation = useCallback(
    async (convId: number) => {
      setOpenError(false);
      try {
        loadChat(convId, await fetchTurns(convId));
        goAsk();
      } catch {
        setOpenError(true);
      }
    },
    [loadChat, goAsk],
  );
  // reopen the conversation that was active before a reload
  useEffect(() => {
    const saved = loadActiveConversation(gameId);
    if (saved == null) return;
    fetchTurns(saved).then(
      (turns) => loadChat(saved, turns),
      () => undefined,
    );
  }, [gameId, loadChat]);
  // the list shows new conversations and fresh titles after each answer
  const doneCount = chat.turns.filter((x) => x.status === 'done').length;
  useEffect(() => {
    void qc.invalidateQueries({ queryKey: ['conversations', gameId] });
  }, [qc, gameId, doneCount, chat.conversationId]);


  // a new "show in rules" link remounts the panel (new highlight); consuming strips it from the URL
  const linkRaw = params.get('quote') ? `${params.get('doc')}|${params.get('page')}|${params.get('quote')}|${params.get('chunk') ?? ''}` : null;
  const [link, setLink] = useState<{ raw: string | null; n: number }>({ raw: null, n: 0 });
  if (linkRaw !== link.raw && (linkRaw || link.raw)) setLink({ raw: linkRaw, n: linkRaw ? link.n + 1 : link.n });
  const linkKey = link.n;
  const consumeLink = useCallback(() => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        ['doc', 'page', 'quote', 'chunk'].forEach((k) => next.delete(k));
        return next;
      },
      { replace: true },
    );
  }, [setParams]);

  const {
    data: card,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ['game', gameId],
    enabled: Number.isFinite(gameId),
    queryFn: async () => {
      const res = await api.GET('/api/games/{game_id}', { params: { path: { game_id: gameId } } });
      if (!res.data) throw new Error('game failed');
      return res.data;
    },
    // keep the card fresh while preparing (also a retry job after a failure) or while relatives are classified
    refetchInterval: (q) => {
      const s = q.state.data;
      if (!s) return false;
      const preparing = (s.status !== 'failed' || !!s.job_id) && (s.status !== 'ready' || !s.ask_ready);
      return preparing || s.classification_pending || s.understanding?.status === 'building' ? 4000 : false;
    },
    refetchOnWindowFocus: true,
  });

  if (isLoading)
    return (
      <Container py="md">
        <Loader size="sm" aria-label={t.loading} />
      </Container>
    );
  if (isError || !card)
    return (
      <Container py="md">
        <Text c="red">{t.loadError}</Text>
      </Container>
    );

  const { base, expansion, appendix, compatible, unknown } = card.documents;
  const allDocs = [...base, ...expansion, ...appendix, ...compatible, ...unknown];
  const optional = [...expansion, ...compatible, ...unknown];
  const scans = allDocs.filter((d) => d.status === 'unsupported_scan');
  const facts = bggFacts(card, all.home);
  const line = facts || profileLine(card, t);
  const hasBgg = card.cover_source === 'bgg' || !!facts;
  const ready = card.ask_ready;
  // while the game is being prepared the PDF is the only useful tab: open it by default
  const tab: TabKey = TABS.find((k) => k === tabParam) ?? (ready ? 'ask' : 'rules');
  const openRules = () => {
    const next = new URLSearchParams(params);
    next.set('tab', 'rules');
    setParams(next, { replace: true });
  };
  const prep = <PreparingPanel card={card} onOpenRules={openRules} />;

  const sidebar = (inDrawer: boolean) => (
    <GameSidebar
      gameId={gameId}
      activeId={chat.conversationId}
      onOpen={(cid) => void openConversation(cid)}
      onNew={() => {
        resetChat();
        goAsk();
      }}
      onDeleted={(cid) => {
        if (cid === chat.conversationRef.current) resetChat();
      }}
      onNavigate={inDrawer ? () => setDrawer(false) : undefined}
    />
  );

  return (
    <Box
      data-testid="game-layout"
      style={{ display: 'flex', alignItems: 'flex-start', minHeight: `calc(100vh - ${HEADER_H}px)` }}
    >
      {wide ? (
        <Box
          component="aside"
          data-testid="sidebar-wrap"
          data-collapsed={collapsed || undefined}
          style={{
            position: 'sticky',
            top: HEADER_H,
            height: `calc(100vh - ${HEADER_H}px)`,
            flex: '0 0 auto',
            width: collapsed ? 44 : SIDEBAR_W,
            overflow: 'hidden',
            borderRight: '1px solid light-dark(var(--mantine-color-gray-3), var(--mantine-color-dark-4))',
            background: 'light-dark(var(--mantine-color-gray-0), var(--mantine-color-dark-8))',
          }}
        >
          <Box p={6} style={{ display: 'flex', justifyContent: collapsed ? 'center' : 'flex-end' }}>
            <ActionIcon
              variant="subtle"
              color="gray"
              onClick={toggleCollapsed}
              data-testid="sidebar-toggle"
              aria-expanded={!collapsed}
              aria-label={collapsed ? sh.expand : sh.collapse}
              title={collapsed ? sh.expand : sh.collapse}
            >
              {collapsed ? '»' : '«'}
            </ActionIcon>
          </Box>
          {!collapsed && (
            <Box style={{ height: `calc(100% - 44px)`, width: SIDEBAR_W }}>{sidebar(false)}</Box>
          )}
        </Box>
      ) : (
        <Drawer
          opened={drawer}
          onClose={() => setDrawer(false)}
          size={300}
          padding={0}
          title={all.appName}
          data-testid="sidebar-drawer"
          styles={{ body: { height: 'calc(100% - 60px)' } }}
        >
          {sidebar(true)}
        </Drawer>
      )}
      <CitationPanelContext.Provider value={panelApi}>
      {/* center column + the slot of the right rules panel (opens on demand) */}
      <Box style={{ display: 'flex', flex: 1, minWidth: 0 }} data-testid="center-row">
        <Container size="md" pt="md" pb={wide ? 'md' : panel ? '76vh' : 88} px="md" style={{ flex: 1, minWidth: 0 }}>
      <Stack gap="sm">
        <Group gap="sm" align="center" wrap="nowrap">
          {!wide && (
            <ActionIcon
              variant="default"
              size="lg"
              onClick={() => setDrawer(true)}
              data-testid="menu-button"
              aria-label={sh.openMenu}
            >
              ☰
            </ActionIcon>
          )}
          <CoverImg
            src={card.cover_thumb_url ?? card.cover_url}
            width={44}
            height={58}
            testId="game-header-cover"
            fallback={null}
          />
          <Box style={{ minWidth: 0 }}>
            <Group gap="sm" align="baseline" style={{ minWidth: 0 }}>
              <Title order={2} data-testid="game-title">
                {card.title}
              </Title>
              {line && (
                <Group gap={12} c="dimmed" data-testid="game-facts" style={{ fontSize: 14 }}>
                  {line.split(' · ').map((part) => (
                    <Group key={part} gap={4} wrap="nowrap" align="center">
                      <FactIcon part={part} />
                      <span>{part}</span>
                    </Group>
                  ))}
                </Group>
              )}
            </Group>
            {hasBgg && !wide && <BggCredit href={card.bgg_url} testId="header-bgg" />}
            {card.status === 'ready' && <UnderstandingBadge value={card.understanding} variant="line" />}
          </Box>
        </Group>
        {openError && (
          <Alert color="red" withCloseButton onClose={() => setOpenError(false)} data-testid="open-error">
            {sh.openError}
          </Alert>
        )}

        {tab === 'rules' && backTo && (
          <Box>
            <Button
              variant="subtle"
              size="compact-sm"
              data-testid="back-to-chat"
              onClick={() => {
                setPanel(backTo);
                setBackTo(null);
                goAsk();
              }}
            >
              {all.panel.backToChat}
            </Button>
          </Box>
        )}
        {tab === 'rules' && <Preparation card={card} />}
        {scans.length > 0 && (
          <Alert color="yellow" title={t.scanTitle} data-testid="scan-warning">
            {t.scanText}: {scans.map((d) => d.title).join(', ')}
          </Alert>
        )}

        {optional.length > 0 && (
          <Box data-testid="docs-block">
            <Popover width={360} position="bottom-start" shadow="md" keepMounted withinPortal={false}>
              <Popover.Target>
                <Button
                  variant="default"
                  size="compact-md"
                  radius="xl"
                  rightSection={<span aria-hidden>▾</span>}
                  data-testid="docs-toggle"
                  title={t.ownedHint}
                >
                  {t.expansionsButton(optional.filter((d) => isSelected(d.id)).length, optional.length)}
                </Button>
              </Popover.Target>
              <Popover.Dropdown p={6} data-testid="doc-chips" style={{ maxWidth: 'calc(100vw - 32px)' }}>
                <Text size="xs" c="dimmed" px={8} pt={4} pb={6}>
                  {t.ownedHint}
                </Text>
                {base.map((d) => (
                  <DocChip key={d.id} doc={d} on locked label={`${t.base} · ${d.title}`} />
                ))}
                {optional.map((d) => {
                  const tag = expansion.includes(d) ? t.expansionTag : compatible.includes(d) ? t.compatible : t.unknown;
                  return d.status === 'unsupported_scan' ? (
                    <DocChip key={d.id} doc={d} on={false} locked tag={t.scanChipTag} hint={t.scanChipHint} />
                  ) : (
                    <DocChip key={d.id} doc={d} on={isSelected(d.id)} onClick={() => toggle(d.id)} tag={tag} />
                  );
                })}
                {appendix.map((d) => (
                  <DocChip key={d.id} doc={d} on locked tag={`${t.appendixTag} · ${t.appendixAlways}`} />
                ))}
              </Popover.Dropdown>
            </Popover>
          </Box>
        )}

        <Tabs
          className={wide ? 'rm-box-tabs' : 'rm-bottom-tabs'}
          value={tab}
          onChange={(v) => {
            const next = new URLSearchParams(params);
            if (v) next.set('tab', v);
            setParams(next, { replace: true });
            setBackTo(null);
          }}
        >
          <Box
            data-testid="tabs-bar"
            style={
              wide
                ? undefined
                : {
                    position: 'fixed',
                    left: 0,
                    right: 0,
                    bottom: 0,
                    zIndex: 90,
                    background: 'light-dark(var(--mantine-color-white), var(--mantine-color-dark-7))',
                    borderTop: '1px solid light-dark(var(--mantine-color-gray-3), var(--mantine-color-dark-4))',
                  }
            }
          >
            <Tabs.List grow={!wide} aria-label={sh.tabsLabel} style={{ flexWrap: 'nowrap' }}>
              {TABS.map((k) => (
                <Tabs.Tab
                  key={k}
                  value={k}
                  disabled={!IMPLEMENTED.has(k)}
                  data-testid={`tab-${k}`}
                  style={{ whiteSpace: 'nowrap' }}
                >
                  {t.tabs[k]}
                </Tabs.Tab>
              ))}
            </Tabs.List>
          </Box>
          <Tabs.Panel value="start" pt="md">
            {tab === 'start' &&
              (ready ? (
                <>
                  <DisputeInvite
                    onOpen={() => {
                      const next = new URLSearchParams(params);
                      next.set('tab', 'ask');
                      setParams(next);
                    }}
                  />
                  <OverviewPanel gameId={gameId} docs={allDocs} selected={selected} profile={card.profile ?? null} />
                </>
              ) : (
                prep
              ))}
          </Tabs.Panel>
          <Tabs.Panel value="ask" pt="md">
            {tab === 'ask' &&
              (ready ? (
                <AskPanel gameId={gameId} docs={allDocs} selected={selected} toggle={toggle} chat={chat} />
              ) : (
                prep
              ))}
          </Tabs.Panel>
          <Tabs.Panel value="quiz" pt="md">
            {tab === 'quiz' && (ready ? <QuizPanel gameId={gameId} docs={allDocs} selected={selected} /> : prep)}
          </Tabs.Panel>
          <Tabs.Panel value="rules" pt="md">
            {tab === 'rules' && (
              <RulesPanel
                key={linkKey}
                onConsumed={consumeLink}
                docs={allDocs}
                initialDoc={params.get('doc')}
                initialPage={Number(params.get('page')) || null}
                initialQuote={params.get('quote')}
                initialChunk={params.get('chunk')}
              />
            )}
          </Tabs.Panel>
        </Tabs>
      </Stack>
        </Container>
        <Box data-testid="right-panel-slot" style={{ flex: '0 0 auto' }}>
          {panel && (
            <CitationPanel
              state={panel}
              docInfo={(id) => {
                const d = allDocs.find((x) => x.id === id);
                return { title: d?.title ?? id, scan: d?.status === 'unsupported_scan', ocr: !!d?.ocr };
              }}
              pinned={pinned}
              onPin={() => setPinned((p) => !p)}
              onClose={closePanel}
              onActivate={panelApi.activate}
              sheet={!wide}
              width={panelW}
              onWidth={setPanelW}
              onOpenPage={(it) => {
                setBackTo(panel);
                setPanel(null);
                const next = new URLSearchParams(params);
                next.set('tab', 'rules');
                next.set('doc', it.doc);
                next.set('page', String(it.page));
                next.set('quote', it.quote);
                if (it.chunk) next.set('chunk', it.chunk);
                else next.delete('chunk');
                setParams(next);
              }}
            />
          )}
        </Box>
      </Box>
      </CitationPanelContext.Provider>
    </Box>
  );
}
