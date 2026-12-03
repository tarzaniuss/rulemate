import { useRef, useState } from 'react';
import {
  ActionIcon,
  Box,
  Alert,
  Badge,
  Button,
  Group,
  Loader,
  Menu,
  Modal,
  Stack,
  Text,
  TextInput,
  Title,
  UnstyledButton,
} from '@mantine/core';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { useLang, useT } from '../i18n';
import { useAuth } from '../state/auth';
import { BggCredit } from './BggCredit';
import { CoverModal, RenameModal } from './GameEditModals';
import { UnderstandingBadge } from './UnderstandingBadge';
import { COVER_ASPECT, CoverTile } from './home/CoverTile';
import './home/home.css';

type Item = components['schemas']['GameListItem'];

const MAX_BYTES = 100 * 1024 * 1024;

function stem(name: string): string {
  return name.replace(/\.pdf$/i, '').replace(/_+/g, ' ').trim();
}

function UploadModal({ onClose }: { onClose: () => void }) {
  const t = useT().library;
  const { lang } = useLang();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [over, setOver] = useState(false);

  const upload = useMutation({
    mutationFn: async (v: { file: File; title: string; lang: string }) => {
      const res = await api.POST('/api/games/upload', {
        body: { file: v.file as unknown as string, title: v.title, lang: v.lang as 'uk' | 'en' },
        bodySerializer: () => {
          const fd = new FormData();
          fd.append('file', v.file);
          if (v.title) fd.append('title', v.title);
          fd.append('lang', v.lang);
          return fd;
        },
      });
      if (!res.data) {
        const detail = (res.error as { detail?: unknown } | undefined)?.detail;
        const msg = typeof detail === 'string' ? detail.toLowerCase() : '';
        if (res.response.status === 413) throw new Error(t.errTooBig);
        if (/scan|no text/.test(msg)) throw new Error(t.errScan);
        if (/only \.pdf|not a pdf/.test(msg)) throw new Error(t.errNotPdf);
        throw new Error(t.errServer);
      }
      return res.data;
    },
    onSuccess: (d) => {
      void qc.invalidateQueries({ queryKey: ['games'] });
      onClose();
      navigate(`/games/${d.game_id}`);
    },
    onError: (e: Error) => setError(e.message),
  });

  const choose = (f: File | undefined) => {
    if (!f) return;
    if (!f.name.toLowerCase().endsWith('.pdf')) {
      setFile(null);
      setError(t.errNotPdf);
      return;
    }
    if (f.size > MAX_BYTES) {
      setFile(null);
      setError(t.errTooBig);
      return;
    }
    setError(null);
    setFile(f);
    setTitle(stem(f.name));
  };

  return (
    <Modal opened onClose={onClose} title={t.modalTitle} centered>
      <Stack>
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            choose(e.dataTransfer.files[0]);
          }}
          style={{
            border: `2px dashed ${over ? 'var(--mantine-color-blue-6)' : 'var(--mantine-color-gray-5)'}`,
            borderRadius: 8,
            padding: 16,
            textAlign: 'center',
          }}
          data-testid="drop-zone"
        >
          <Stack gap="xs" align="center">
            <Text c="dimmed">{file ? file.name : t.drop}</Text>
            <Button variant="light" onClick={() => input.current?.click()}>
              {t.pick}
            </Button>
            <input
              ref={input}
              type="file"
              hidden
              data-testid="file-input"
              onChange={(e) => {
                choose(e.currentTarget.files?.[0]);
                e.currentTarget.value = '';
              }}
            />
          </Stack>
        </div>
        {file && (
          <TextInput
            label={t.nameLabel}
            value={title}
            onChange={(e) => setTitle(e.currentTarget.value)}
            data-testid="upload-title"
          />
        )}
        <Text size="sm" c="dimmed">
          {t.privacy}
        </Text>
        {error && (
          <Alert color="red" data-testid="upload-error">
            {error}
          </Alert>
        )}
        <Button
          disabled={!file}
          loading={upload.isPending}
          onClick={() => file && upload.mutate({ file, title: title.trim(), lang })}
          data-testid="upload-submit"
        >
          {t.submit}
        </Button>
      </Stack>
    </Modal>
  );
}

function GameCard({
  item,
  onDelete,
  onPublish,
  onEdit,
}: {
  item: Item;
  onDelete: (i: Item) => void;
  onPublish: (i: Item, pub: boolean) => void;
  onEdit: (i: Item, what: 'rename' | 'cover') => void;
}) {
  const t = useT();
  const isAdmin = !!useAuth().me?.is_admin;
  const priv = item.is_public === false;
  const canDelete = item.is_custom && (priv || isAdmin);
  const canEdit = !!item.can_edit;
  const navigate = useNavigate();
  const meta: string[] = [];
  if (item.min_players != null && item.max_players != null)
    meta.push(t.home.players(item.min_players, item.max_players));
  if (item.playing_time != null) meta.push(t.home.playTime(item.playing_time));
  return (
    <Stack
      gap={6}
      className="rm-lift"
      data-testid="library-card"
      style={{ cursor: 'pointer', minWidth: 0 }}
      onClick={() => navigate(`/games/${item.game_id}`)}
    >
      <div style={{ position: 'relative' }}>
        <CoverTile title={item.title} coverUrl={item.cover_url} thumbUrl={item.cover_thumb_url} shelf />
        {item.status !== 'ready' && (
          <Badge
            style={{ position: 'absolute', left: 6, bottom: 6 }}
            color={item.status === 'failed' ? 'red' : 'yellow'}
            leftSection={item.status === 'failed' ? undefined : <Loader size={10} color="yellow" />}
            data-testid="card-status"
          >
            {item.status === 'failed' ? t.home.statusFailed : t.home.statusPreparing}
          </Badge>
        )}
        {item.status === 'ready' && <UnderstandingBadge value={item.understanding} variant="badge" />}
        {(canDelete || priv || isAdmin || canEdit) && (
          <Menu position="bottom-end" withinPortal>
            <Menu.Target>
              <ActionIcon
                variant="filled"
                color="dark"
                size="sm"
                style={{ position: 'absolute', right: 6, top: 6, opacity: 0.85 }}
                aria-label={t.library.menu}
                data-testid="card-menu"
                onClick={(e) => e.stopPropagation()}
              >
                ⋯
              </ActionIcon>
            </Menu.Target>
            <Menu.Dropdown onClick={(e) => e.stopPropagation()}>
              {canEdit && (
                <Menu.Item onClick={() => onEdit(item, 'rename')} data-testid="card-rename">
                  {t.library.rename}
                </Menu.Item>
              )}
              {canEdit && (
                <Menu.Item onClick={() => onEdit(item, 'cover')} data-testid="card-cover">
                  {t.library.changeCover}
                </Menu.Item>
              )}
              {isAdmin && (
                <Menu.Item onClick={() => onPublish(item, priv)} data-testid="card-publish">
                  {priv ? t.library.publish : t.library.unpublish}
                </Menu.Item>
              )}
              {priv && !item.is_custom && (
                <Menu.Item onClick={() => onDelete(item)} data-testid="card-remove">
                  {t.library.removeFromShelf}
                </Menu.Item>
              )}
              {canDelete && (
                <Menu.Item color="red" onClick={() => onDelete(item)} data-testid="card-delete">
                  {t.library.delete}
                </Menu.Item>
              )}
            </Menu.Dropdown>
          </Menu>
        )}
      </div>
      <Text fw={600} size="sm" lineClamp={2}>
        {item.title}
      </Text>
      {meta.length > 0 && (
        <Text size="xs" c="dimmed" data-testid="card-meta" truncate>
          {meta.join(' · ')}
        </Text>
      )}
    </Stack>
  );
}

export function Library() {
  const tt = useT();
  const t = tt.library;
  const qc = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [toDelete, setToDelete] = useState<Item | null>(null);
  const [editing, setEditing] = useState<{ item: Item; what: 'rename' | 'cover' } | null>(null);

  const list = useQuery({
    queryKey: ['games'],
    refetchInterval: (q) =>
      q.state.data?.some(
        (g) => g.status === 'preparing' || g.status === 'new' || g.understanding?.status === 'building',
      )
        ? 5000
        : false,
    queryFn: async () => {
      const res = await api.GET('/api/games');
      if (!Array.isArray(res.data)) throw new Error('list failed');
      return res.data;
    },
  });

  const { me, openAuth } = useAuth();
  const publish = useMutation({
    mutationFn: async (v: { id: number; pub: boolean }) => {
      const res = await api.POST('/api/games/{game_id}/publish', { params: { path: { game_id: v.id } }, body: { public: v.pub } });
      if (!res.response.ok) throw new Error('publish failed');
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['games'] }),
  });

  const del = useMutation({
    mutationFn: async (id: number) => {
      const res = await api.DELETE('/api/games/{game_id}', { params: { path: { game_id: id } } });
      if (!res.response.ok) throw new Error('delete failed');
    },
    onSuccess: () => {
      setToDelete(null);
      void qc.invalidateQueries({ queryKey: ['games'] });
    },
  });

  const addTile = (
    <UnstyledButton
      onClick={() => (me ? setAdding(true) : openAuth(tt.auth.needToAdd))}
      data-testid="add-pdf"
      className="add-tile"
      style={{ minWidth: 0, display: 'block', width: '100%', alignSelf: 'start' }}
    >
      <Stack gap={6}>
        <div
          className="add-tile-box"
          style={{
            aspectRatio: COVER_ASPECT,
            width: '100%',
            border: '2px dashed var(--mantine-color-dimmed)',
            borderRadius: 10,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            boxSizing: 'border-box',
          }}
        >
          <Stack gap={2} align="center">
            <Text fz={48} lh={1} c="dimmed">
              +
            </Text>
            <Text fz="lg" fw={700} c="dimmed">
              PDF
            </Text>
          </Stack>
        </div>
        <Text fw={600} size="sm" lineClamp={2}>
          {tt.home.addTile}
        </Text>
      </Stack>
    </UnstyledButton>
  );
  const mine = list.data?.filter((g) => g.is_public === false) ?? [];
  const common = list.data?.filter((g) => g.is_public !== false) ?? [];
  const card = (g: Item) => (
    <GameCard
      key={g.game_id}
      item={g}
      onDelete={setToDelete}
      onPublish={(i, pub) => publish.mutate({ id: i.game_id, pub })}
      onEdit={(i, what) => setEditing({ item: i, what })}
    />
  );

  return (
    <Stack gap="sm" data-testid="library">
      {list.isLoading && <Loader size="sm" />}
      {list.isError && <Alert color="red">{t.loadError}</Alert>}
      {list.data && me && (
        <Stack gap={4} data-testid="shelf-mine">
          <Title order={3}>{t.myGames}</Title>
          <Text size="sm" c="dimmed">
            {t.myGamesHint}
          </Text>
          <Box className="shelf rm-shelf" mt={6}>
            {mine.map(card)}
            {addTile}
          </Box>
        </Stack>
      )}
      {list.data && (
        <Stack gap={4} mt={me ? 'lg' : 0} data-testid="shelf-common">
          <Title order={3}>{me ? t.common : t.title}</Title>
          <Box className="shelf rm-shelf" mt={6}>
            {common.map(card)}
            {!me && addTile}
          </Box>
        </Stack>
      )}
      {list.data?.some((g) => g.cover_source === 'bgg') && (
        <Group justify="flex-end" mt="md" data-testid="bgg-footer">
          <BggCredit testId="bgg-badge" />
        </Group>
      )}
      {adding && <UploadModal onClose={() => setAdding(false)} />}
      {editing?.what === 'rename' && (
        <RenameModal gameId={editing.item.game_id} title={editing.item.title} onClose={() => setEditing(null)} />
      )}
      {editing?.what === 'cover' && <CoverModal gameId={editing.item.game_id} onClose={() => setEditing(null)} />}
      <Modal
        opened={toDelete !== null}
        onClose={() => setToDelete(null)}
        title={toDelete && !toDelete.is_custom ? t.removeTitle : t.deleteTitle}
        centered
      >
        <Stack>
          <Text>{toDelete && !toDelete.is_custom ? t.removeBody : t.deleteBody}</Text>
          {del.isError && <Alert color="red">{t.deleteError}</Alert>}
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setToDelete(null)}>
              {t.cancel}
            </Button>
            <Button
              color="red"
              loading={del.isPending}
              onClick={() => toDelete && del.mutate(toDelete.game_id)}
              data-testid="confirm-delete"
            >
              {toDelete && !toDelete.is_custom ? t.removeFromShelf : t.delete}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  );
}
