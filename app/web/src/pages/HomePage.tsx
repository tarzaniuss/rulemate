import { useState } from 'react';
import {
  Alert,
  Badge,
  Box,
  Container,
  Group,
  Loader,
  Stack,
  Text,
  TextInput,
  Title,
  UnstyledButton,
} from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { Library } from '../components/Library';
import { ContinueRow } from '../components/home/ContinueRow';
import { CoverTile } from '../components/home/CoverTile';
import '../components/home/home.css';
import { useLang, useT } from '../i18n';
import { useAuth } from '../state/auth';

type ApiResult = components['schemas']['CatalogApiResult'];
type Status = ApiResult['status'];

type LibInfo = components['schemas']['GameListItem'];

interface Row {
  group: 'library' | 'catalog';
  coverUrl?: string | null;
  key: string;
  title: string;
  status: Status;
  gameId: number | null;
  apiId?: string;
  estimate?: number | null;
  extra?: string;
}

function StatusLabel({ row }: { row: Row }) {
  const t = useT().home;
  if (row.status === 'ready')
    return (
      <Group gap={4} wrap="nowrap" c="dimmed">
        <Text size="xs" visibleFrom="xs">
          {t.openGame}
        </Text>
        <Text aria-hidden>›</Text>
      </Group>
    );
  if (row.status === 'preparing')
    return (
      <Badge variant="light" color="yellow">
        {t.statusPreparing}
      </Badge>
    );
  if (row.status === 'failed')
    return (
      <Badge variant="light" color="red">
        {t.statusFailed}
      </Badge>
    );
  return (
    <Badge color="gray" variant="light" style={{ textTransform: 'none' }}>
      {row.estimate != null ? t.prepareIn(row.estimate) : t.prepareNew}
    </Badge>
  );
}

export function HomePage() {
  const tt = useT();
  const t = tt.home;
  const { me, openAuth } = useAuth();
  const { lang } = useLang();
  const navigate = useNavigate();
  const [value, setValue] = useState('');
  const [debounced] = useDebouncedValue(value.trim(), 300);
  const enabled = debounced.length >= 2;

  const search = useQuery({
    queryKey: ['catalog-search', debounced],
    enabled,
    retry: false,
    queryFn: async () => {
      const res = await api.GET('/api/catalog/search', { params: { query: { q: debounced } } });
      if (!res.data) throw new Error('search failed');
      return res.data;
    },
  });

  const create = useMutation({
    mutationFn: async (apiId: string) => {
      const res = await api.POST('/api/games', { body: { api_id: apiId, lang } });
      if (!res.data) throw new Error('create failed');
      return res.data;
    },
    onSuccess: (d) => navigate(`/games/${d.game_id}`),
  });

  const games = useQuery({
    queryKey: ['games'],
    queryFn: async () => {
      const res = await api.GET('/api/games');
      if (!Array.isArray(res.data)) throw new Error('list failed');
      return res.data;
    },
  });
  const info = new Map<number, LibInfo>();
  for (const g of (games.data ?? [])) info.set(g.game_id, g);

  const rows: Row[] = [];
  if (search.data) {
    const known = new Set<number>();
    for (const g of search.data.games) {
      known.add(g.game_id);
      const li = info.get(g.game_id);
      const meta: string[] = [];
      if (li?.min_players != null && li.max_players != null)
        meta.push(t.players(li.min_players, li.max_players));
      if (li?.playing_time != null) meta.push(t.playTime(li.playing_time));
      rows.push({
        group: 'library',
        coverUrl: li?.cover_thumb_url ?? li?.cover_url,   // a small tile: the thumbnail is enough
        key: `g${g.game_id}`,
        title: g.title,
        status: g.status,
        gameId: g.game_id,
        extra: meta.length ? meta.join(' · ') : t.documents(g.documents_count),
      });
    }
    rows.sort((a, b) => Number(b.status === 'ready') - Number(a.status === 'ready'));
    for (const r of search.data.api_results) {
      if (r.game_id != null && known.has(r.game_id)) continue;
      rows.push({
        group: 'catalog',
        key: `a${r.api_id}`,
        title: r.title,
        status: r.status,
        gameId: r.game_id ?? null,
        apiId: r.api_id,
        estimate: r.prepare_estimate_min,
        extra: r.language ?? undefined,
      });
    }
  }

  const open = (row: Row) => {
    if (row.gameId != null) navigate(`/games/${row.gameId}`);
    else if (row.apiId) {
      if (me) create.mutate(row.apiId);
      else openAuth(tt.auth.needToAdd); // adding a game puts it on the user's shelf: an account is needed
    }
  };

  return (
    <Container size="lg" py="md" w="100%">
      <Stack>
        <Stack align="center" gap="xs" py="lg" ta="center">
          <Title order={1} fz={{ base: 26, sm: 36 }}>
            {t.heroTitle}
          </Title>
          <Text c="dimmed" maw={560}>
            {t.heroSubtitle}
          </Text>
          <TextInput
            size="lg"
            radius="xl"
            w="100%"
            maw={560}
            mt="sm"
            aria-label={t.searchLabel}
            placeholder={t.searchPlaceholder}
            value={value}
            onChange={(e) => setValue(e.currentTarget.value)}
            rightSection={search.isFetching ? <Loader size="xs" /> : null}
            data-testid="search-input"
          />
        </Stack>
                {enabled && search.isLoading && (
          <Group>
            <Loader size="sm" />
            <Text>{t.loading}</Text>
          </Group>
        )}
        {search.isError && <Alert color="red">{t.error}</Alert>}
        {create.isError && <Alert color="red">{t.createError}</Alert>}
        {create.isPending && <Text c="dimmed">{t.creating}</Text>}
        {enabled && search.data && rows.length === 0 && <Text>{t.notFound}</Text>}
        <Stack gap="xs" data-testid="results">
          {(['library', 'catalog'] as const).map((grp) => {
            const items = rows.filter((r) => r.group === grp);
            if (items.length === 0) return null;
            const both = rows.some((r) => r.group !== grp);
            return (
              <Stack gap="xs" key={grp}>
                {both && (
                  <Text size="xs" fw={600} c="dimmed" tt="uppercase" mt="xs">
                    {grp === 'library' ? t.groupLibrary : t.groupCatalog}
                  </Text>
                )}
                {items.map((row) => (
                  <UnstyledButton
                    key={row.key}
                    onClick={() => open(row)}
                    data-testid="result"
                    className="result-row"
                    p="xs"
                  >
                    <Group wrap="nowrap" gap="sm" align="center" justify="space-between">
                      <Group wrap="nowrap" gap="sm" style={{ minWidth: 0 }}>
                        <Box w={40} style={{ flex: 'none' }}>
                          <CoverTile title={row.title} coverUrl={row.coverUrl} showTitle={false} />
                        </Box>
                        <Stack gap={0} style={{ minWidth: 0 }}>
                          <Text fw={600} size="sm" lineClamp={2}>
                            {row.title}
                          </Text>
                          {row.extra && (
                            <Text size="xs" c="dimmed">
                              {row.extra}
                            </Text>
                          )}
                        </Stack>
                      </Group>
                      <StatusLabel row={row} />
                    </Group>
                  </UnstyledButton>
                ))}
              </Stack>
            );
          })}
        </Stack>
        {!enabled && <ContinueRow />}
        <Library />
      </Stack>
    </Container>
  );
}
