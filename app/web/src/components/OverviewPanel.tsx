import { Alert, Box, Button, Group, Loader, Paper, Progress, Stack, Text, Title } from '@mantine/core';
import { useEffect } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { SourceMarker } from './SourceMarker';
import { TermText } from './TermText';
import { ChecklistPanel } from './ChecklistPanel';
import { useLang, useT } from '../i18n';

type GameDocument = components['schemas']['GameDocument'];
type GameProfile = components['schemas']['GameProfile'];
type OverviewContent = components['schemas']['OverviewContent'];


interface Props {
  gameId: number;
  docs: GameDocument[];
  selected: string[];
  profile: GameProfile | null;
}

function range(r?: { min?: number | null; max?: number | null } | null): string | null {
  if (!r || r.min == null) return null;
  return r.max != null && r.max !== r.min ? `${r.min}–${r.max}` : `${r.min}`;
}

function Brief({ profile }: { profile: GameProfile | null }) {
  const t = useT().overview;
  const items: [string, string][] = [];
  const pl = range(profile?.players);
  if (pl) items.push([t.players, pl]);
  const du = range(profile?.duration_min);
  if (du) items.push([t.duration, `${du} ${t.minutes}`]);
  if (profile?.age_min != null) items.push([t.age, `${profile.age_min}+`]);
  if (items.length === 0) return null;
  return (
    <Box
      data-testid="overview-brief"
      p="sm"
      style={{ border: '1px solid var(--mantine-color-gray-3)', borderRadius: 'var(--mantine-radius-md)' }}
    >
      <Text fw={600} size="sm" mb={4}>
        {t.brief}
      </Text>
      <Group gap="lg">
        {items.map(([k, v]) => (
          <Box key={k}>
            <Text size="xs" c="dimmed">
              {k}
            </Text>
            <Text size="sm">{v}</Text>
          </Box>
        ))}
      </Group>
    </Box>
  );
}

export function OverviewPanel({ gameId, docs, selected, profile }: Props) {
  const { lang: LANG } = useLang();
  const t = useT().overview;
  const qc = useQueryClient();
  const docsParam = [...selected].sort().join(',');
  const key = ['overview', gameId, docsParam, LANG];

  const overview = useQuery({
    queryKey: key,
    queryFn: async () => {
      const res = await api.GET('/api/games/{game_id}/content/{kind}', {
        params: { path: { game_id: gameId, kind: 'overview' }, query: { docs: docsParam, lang: LANG } },
      });
      if (!res.data) throw new Error('overview failed');
      return res.data;
    },
  });
  const pendingJob = overview.data?.status === 'pending' ? (overview.data.job_id ?? null) : null;

  const job = useQuery({
    queryKey: ['job', pendingJob],
    enabled: !!pendingJob,
    queryFn: async () => {
      const res = await api.GET('/api/jobs/{job_id}', { params: { path: { job_id: pendingJob! } } });
      if (!res.data) throw new Error('job failed');
      return res.data;
    },
    refetchInterval: (q) =>
      q.state.data?.status === 'done' || q.state.data?.status === 'failed' ? false : 1500,
  });
  const jobStatus = job.data?.status;
  useEffect(() => {
    if (jobStatus === 'done') void qc.invalidateQueries({ queryKey: key });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobStatus, pendingJob]);

  const failed = overview.isError || jobStatus === 'failed' || job.isError;
  const retry = () => {
    qc.removeQueries({ queryKey: ['job', pendingJob] });
    void overview.refetch();
  };

  if (failed) {
    return (
      <Alert color="red" title={t.failedTitle} data-testid="overview-failed">
        <Button size="compact-sm" variant="light" color="red" onClick={retry} data-testid="overview-retry">
          {t.retry}
        </Button>
      </Alert>
    );
  }

  const content = overview.data?.status === 'ready' ? (overview.data.content as OverviewContent | null) : null;
  if (!content) {
    const pct = job.data?.progress ?? 0;
    return (
      <Box data-testid="overview-loading">
        <Group gap="xs" mb={6}>
          <Loader size="xs" />
          <Text size="sm" c="dimmed">
            {t.preparing}
          </Text>
        </Group>
        <Progress value={pct > 0 ? pct : 100} animated={pct <= 0} aria-label={t.preparing} />
      </Box>
    );
  }

  const title = (id: string) => docs.find((d) => d.id === id)?.title ?? id;
  const usedDocs = new Set(content.paragraphs.flatMap((p) => p.sources.map((s) => s.document_id)));
  const showDoc = (id: string) => usedDocs.size > 1 && docs.find((d) => d.id === id)?.role !== 'base';
  return (
    <Stack gap="md" data-testid="overview-panel">
      <Title order={3}>{t.title}</Title>
      <Brief profile={profile} />
      {content.paragraphs.map((p, i) => {
        const body = (
          <Text style={{ overflowWrap: 'anywhere' }}>
            <TermText text={p.text} notes={p.term_notes} gameId={gameId} />
            {p.sources.map((s, j) => (
              <SourceMarker
                key={j}
                gameId={gameId}
                doc={s.document_id}
                page={s.page}
                quote={p.quote}
                translation={p.translation_checked === true ? p.quote_translation : null}
                docTitle={title(s.document_id)}
                showDoc={showDoc(s.document_id)}
                testId="overview-source"
              />
            ))}
          </Text>
        );
        return (
          <Paper key={i} withBorder radius="md" px="md" py="sm" data-testid="overview-paragraph">
            {p.heading && (
              <Text fw={600} mb={4}>
                {p.heading}
              </Text>
            )}
            {body}
          </Paper>
        );
      })}
      <ChecklistPanel gameId={gameId} docs={docs} selected={selected} />
    </Stack>
  );
}
