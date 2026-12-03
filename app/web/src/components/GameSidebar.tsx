import { Fragment, useState } from 'react';
import { ActionIcon, Anchor, Box, Button, Group, Menu, Modal, ScrollArea, Stack, Text, TextInput, UnstyledButton } from '@mantine/core';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { useT } from '../i18n';
import { useAuth } from '../state/auth';
import { BggCredit } from './BggCredit';
import { CoverImg } from './CoverImg';

type GameItem = components['schemas']['GameListItem'];
type Conv = components['schemas']['ConversationSummary'];

/** Deterministic colour and initial from the title. */
function tileStyle(title: string): { bg: string; letter: string } {
  let h = 0;
  for (const ch of title) h = (h * 31 + ch.codePointAt(0)!) % 360;
  const letter = (Array.from(title.trim())[0] ?? '?').toUpperCase();
  return { bg: `hsl(${h} 50% 42%)`, letter };
}

/** 0 today, 1 yesterday, 2 within the last 7 days, 3 earlier (local calendar days) */
function dayGroup(iso: string): number {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return 3;
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  const days = Math.floor((start.getTime() - new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) / 86400000);
  return days <= 0 ? 0 : days === 1 ? 1 : days < 7 ? 2 : 3;
}

export function GameTile({ title, cover, size = 28 }: { title: string; cover?: string | null; size?: number }) {
  const { bg, letter } = tileStyle(title);
  return (
    <CoverImg
      src={cover}
      width={size}
      height={size}
      testId="game-cover"
      fallback={
        <Box
          aria-hidden
          data-testid="game-tile"
          style={{
            flex: '0 0 auto',
            width: size,
            height: size,
            borderRadius: 8,
            background: bg,
            color: '#fff',
            fontWeight: 700,
            fontSize: size * 0.5,
            display: 'grid',
            placeItems: 'center',
          }}
        >
          {letter}
        </Box>
      }
    />
  );
}

function ConversationRow({
  c,
  active,
  onOpen,
  onRenamed,
  onAskDelete,
}: {
  c: Conv;
  active: boolean;
  onOpen: () => void;
  onRenamed: (id: number, title: string) => void;
  onAskDelete: (c: Conv) => void;
}) {
  const t = useT().shell;
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState('');
  const label = c.title || c.last_question || t.untitled;
  const commit = () => {
    const v = name.trim();
    setEditing(false);
    if (v && v !== c.title) onRenamed(c.id, v);
  };
  return (
    <Group
      gap={2}
      wrap="nowrap"
      data-testid="conv-item"
      data-active={active || undefined}
      style={{
        borderRadius: 8,
        background: active ? 'light-dark(var(--mantine-color-blue-0), var(--mantine-color-dark-5))' : undefined,
      }}
    >
      {editing ? (
        <form
          style={{ flex: 1, minWidth: 0, padding: 2 }}
          onSubmit={(e) => {
            e.preventDefault();
            commit();
          }}
        >
          <TextInput
            size="xs"
            autoFocus
            value={name}
            aria-label={t.renameLabel}
            data-testid="conv-rename-input"
            onChange={(e) => setName(e.currentTarget.value)}
            onBlur={commit}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setEditing(false);
            }}
          />
        </form>
      ) : (
        <UnstyledButton
          onClick={onOpen}
          data-testid="conv-open"
          aria-current={active || undefined}
          style={{ flex: 1, minWidth: 0, padding: '6px 8px' }}
        >
          <Text size="sm" truncate fw={active ? 600 : 400}>
            {label}
          </Text>
        </UnstyledButton>
      )}
      {!editing && (
        <Menu position="bottom-end" withinPortal>
          <Menu.Target>
            <ActionIcon variant="subtle" color="gray" size="sm" aria-label={t.conversationMenu} data-testid="conv-menu">
              ⋯
            </ActionIcon>
          </Menu.Target>
          <Menu.Dropdown>
            <Menu.Item
              data-testid="conv-rename"
              onClick={() => {
                setName(c.title || c.last_question || '');
                setEditing(true);
              }}
            >
              {t.rename}
            </Menu.Item>
            <Menu.Item color="red" data-testid="conv-delete" onClick={() => onAskDelete(c)}>
              {t.delete}
            </Menu.Item>
          </Menu.Dropdown>
        </Menu>
      )}
    </Group>
  );
}

export function GameSidebar({
  gameId,
  activeId,
  onOpen,
  onNew,
  onDeleted,
  onNavigate,
}: {
  gameId: number;
  activeId: number | null;
  onOpen: (id: number) => void;
  onNew: () => void;
  onDeleted: (id: number) => void;
  /** called after a link/choice that leaves the current view (closes the phone drawer) */
  onNavigate?: () => void;
}) {
  const tt = useT();
  const t = tt.shell;
  const { me, openAuth } = useAuth();
  const qc = useQueryClient();
  const [toDelete, setToDelete] = useState<Conv | null>(null);

  const games = useQuery({
    queryKey: ['games'],
    queryFn: async () => {
      const res = await api.GET('/api/games');
      if (!Array.isArray(res.data)) throw new Error('list failed');
      return res.data as GameItem[];
    },
  });
  const convs = useQuery({
    queryKey: ['conversations', gameId],
    retry: 1,
    queryFn: async () => {
      const res = await api.GET('/api/games/{game_id}/conversations', { params: { path: { game_id: gameId } } });
      if (!Array.isArray(res.data)) throw new Error('history failed');
      return res.data;
    },
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ['conversations', gameId] });

  const rename = useMutation({
    mutationFn: async (v: { id: number; title: string }) => {
      const res = await api.PATCH('/api/conversations/{conversation_id}', {
        params: { path: { conversation_id: v.id } },
        body: { title: v.title },
      });
      if (!res.response.ok) throw new Error('rename failed');
    },
    onSettled: refresh,
  });
  const del = useMutation({
    mutationFn: async (id: number) => {
      const res = await api.DELETE('/api/conversations/{conversation_id}', {
        params: { path: { conversation_id: id } },
      });
      if (!res.response.ok) throw new Error('delete failed');
      return id;
    },
    onSuccess: (id) => onDeleted(id),
    onSettled: refresh,
  });

  const groupLabel = [t.convToday, t.convYesterday, t.convWeek, t.convOlder];
  return (
    <Stack gap="md" p="sm" h="100%" data-testid="sidebar" style={{ minHeight: 0 }}>
      <Box>
        <Button
          component={Link}
          to="/"
          variant="subtle"
          color="gray"
          size="compact-sm"
          px={6}
          data-testid="all-games"
          onClick={onNavigate}
        >
          {t.allGames}
        </Button>
        <ScrollArea.Autosize mah={220} type="auto" scrollbarSize={6}>
          <Stack gap={2} data-testid="sidebar-games">
            {(games.data ?? []).map((g) => (
              <UnstyledButton
                key={g.game_id}
                component={Link}
                to={`/games/${g.game_id}`}
                onClick={onNavigate}
                data-testid="sidebar-game"
                aria-current={g.game_id === gameId ? 'page' : undefined}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  padding: '4px 6px',
                  borderRadius: 8,
                  background:
                    g.game_id === gameId
                      ? 'light-dark(var(--mantine-color-gray-1), var(--mantine-color-dark-5))'
                      : undefined,
                }}
              >
                <GameTile title={g.title} cover={g.cover_thumb_url} />
                <Text size="sm" truncate fw={g.game_id === gameId ? 600 : 400} style={{ minWidth: 0 }}>
                  {g.title}
                </Text>
              </UnstyledButton>
            ))}
          </Stack>
        </ScrollArea.Autosize>
      </Box>

      <Stack gap={6} style={{ flex: 1, minHeight: 0 }}>
        <Text size="xs" fw={700} c="dimmed" tt="uppercase">
          {t.conversations}
        </Text>
        <Button
          variant="light"
          size="compact-md"
          onClick={() => {
            onNew();
            onNavigate?.();
          }}
          data-testid="sidebar-new-conversation"
        >
          {t.newConversation}
        </Button>
        <ScrollArea type="auto" scrollbarSize={6} style={{ flex: 1, minHeight: 0 }}>
          <Stack gap={2} data-testid="conv-list">
            {convs.isError && (
              <Text size="xs" c="dimmed" data-testid="history-error">
                {t.historyError}
              </Text>
            )}
            {!me && (
              <Text size="xs" c="dimmed" px={4} data-testid="history-guest">
                {tt.auth.historyHint}.{' '}
                <Anchor component="button" type="button" size="xs" onClick={() => openAuth(tt.auth.needForHistory)} data-testid="history-sign-in">
                  {tt.auth.signIn}
                </Anchor>
              </Text>
            )}
            {me && convs.data && convs.data.length === 0 && (
              <Text size="xs" c="dimmed">
                {t.noConversations}
              </Text>
            )}
            {(convs.data ?? []).map((c, i, all) => (
              <Fragment key={c.id}>
                {(i === 0 || dayGroup(all[i - 1].updated_at) !== dayGroup(c.updated_at)) && (
                  <Text size="xs" c="dimmed" fw={600} px={8} pt={i ? 8 : 2} pb={2} data-testid="conv-group">
                    {groupLabel[dayGroup(c.updated_at)]}
                  </Text>
                )}
              <ConversationRow
                c={c}
                active={c.id === activeId}
                onOpen={() => {
                  onOpen(c.id);
                  onNavigate?.();
                }}
                onRenamed={(id, title) => rename.mutate({ id, title })}
                onAskDelete={setToDelete}
              />
              </Fragment>
            ))}
          </Stack>
        </ScrollArea>
      </Stack>

      {(games.data ?? []).some((g) => g.cover_source === 'bgg') && (
        <Box data-testid="sidebar-bgg">
          <BggCredit testId="sidebar-bgg-credit" />
        </Box>
      )}

      <Modal opened={toDelete !== null} onClose={() => setToDelete(null)} title={t.deleteTitle} centered>
        <Stack>
          <Text size="sm">{t.deleteBody}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setToDelete(null)} data-testid="conv-delete-cancel">
              {t.cancel}
            </Button>
            <Button
              color="red"
              data-testid="conv-delete-confirm"
              onClick={() => {
                if (toDelete) del.mutate(toDelete.id);
                setToDelete(null);
              }}
            >
              {t.delete}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  );
}
