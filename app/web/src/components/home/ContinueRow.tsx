import { Box, Card, Group, Stack, Text, Title } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import { useLang, useT } from '../../i18n';
import { getClientId } from '../../state/clientId';
import { CoverTile } from './CoverTile';

function relTime(iso: string, lang: string): string {
  const hasTz = /(Z|[+-]\d\d:?\d\d)$/.test(iso);
  const ts = Date.parse(hasTz ? iso : `${iso}Z`);
  if (Number.isNaN(ts)) return '';
  const sec = Math.round((ts - Date.now()) / 1000);
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' });
  const abs = Math.abs(sec);
  if (abs < 60) return rtf.format(0, 'minute');
  if (abs < 3600) return rtf.format(Math.round(sec / 60), 'minute');
  if (abs < 86400) return rtf.format(Math.round(sec / 3600), 'hour');
  return rtf.format(Math.round(sec / 86400), 'day');
}

export function ContinueRow() {
  const t = useT().home;
  const { lang } = useLang();
  const navigate = useNavigate();
  const q = useQuery({
    queryKey: ['recent-conversations'],
    retry: false,
    queryFn: async () => {
      const res = await api.GET('/api/conversations', {
        params: { query: { limit: 4 }, header: { 'X-Client-Id': getClientId() } },
      });
      if (!Array.isArray(res.data)) throw new Error('recent failed');
      return res.data;
    },
  });
  const games = useQuery({
    queryKey: ['games'],
    retry: false,
    queryFn: async () => {
      const res = await api.GET('/api/games');
      if (!Array.isArray(res.data)) throw new Error('list failed');
      return res.data;
    },
  });
  if (!q.data || q.data.length === 0) return null;
  const covers = new Map((games.data ?? []).map((g) => [g.game_id, g.cover_thumb_url ?? g.cover_url] as const));
  return (
    <Stack gap="sm" data-testid="continue-row">
      <Title order={3}>{t.continueTitle}</Title>
      <Box
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 240px), 1fr))',
          gap: 12,
        }}
      >
        {q.data.map((c) => (
          <Card
            key={c.id}
            withBorder
            padding="xs"
            style={{ cursor: 'pointer' }}
            data-testid="continue-card"
            onClick={() => navigate(`/games/${c.game_id}?conversation=${c.id}`)}
          >
            <Group wrap="nowrap" gap="sm" align="center">
              <Box w={44} style={{ flex: 'none' }}>
                <CoverTile title={c.game_title} coverUrl={covers.get(c.game_id)} showTitle={false} />
              </Box>
              <Stack gap={2} style={{ minWidth: 0 }}>
                <Text fw={600} lineClamp={1}>
                  {c.game_title}
                </Text>
                {(c.last_question ?? c.title) && (
                  <Text size="sm" c="dimmed" lineClamp={2}>
                    {c.last_question ?? c.title}
                  </Text>
                )}
                <Text size="xs" c="dimmed">
                  {relTime(c.updated_at, lang)}
                </Text>
              </Stack>
            </Group>
          </Card>
        ))}
      </Box>
    </Stack>
  );
}
