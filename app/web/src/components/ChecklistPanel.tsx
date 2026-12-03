import { Alert, Box, Button, Checkbox, Group, Loader, Progress, Stack, Text, Title } from '@mantine/core';
import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { SourceMarker } from './SourceMarker';
import { TermText } from './TermText';
import { useLang, useT } from '../i18n';

type GameDocument = components['schemas']['GameDocument'];
type ChecklistContent = components['schemas']['ChecklistContent'];


interface Props {
  gameId: number;
  docs: GameDocument[];
  selected: string[];
}

function hashOf(s: string): string {
  let h = 5381;
  for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0;
  return (h >>> 0).toString(36);
}

function loadChecked(key: string): number[] {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return [];
    const data = JSON.parse(raw) as { v?: number; done?: unknown };
    if (data.v !== 1 || !Array.isArray(data.done)) return [];
    return data.done.filter((x): x is number => typeof x === 'number');
  } catch {
    return [];
  }
}

function saveChecked(key: string, done: number[]) {
  try {
    localStorage.setItem(key, JSON.stringify({ v: 1, done }));
  } catch {
    /* storage unavailable */
  }
}

export function ChecklistPanel({ gameId, docs, selected }: Props) {
  const { lang: LANG } = useLang();
  const t = useT().checklist;
  const qc = useQueryClient();
  const docsParam = [...selected].sort().join(',');
  const storeKey = `rules.checklist.${gameId}.${hashOf(docsParam)}`;
  const qkey = ['checklist', gameId, docsParam, LANG];

  const [done, setDone] = useState<{ key: string; ids: number[] }>(() => ({ key: storeKey, ids: loadChecked(storeKey) }));
  let checked = done.ids;
  if (done.key !== storeKey) {
    checked = loadChecked(storeKey);
    setDone({ key: storeKey, ids: checked });
  }
  const setChecked = (ids: number[]) => {
    saveChecked(storeKey, ids);
    setDone({ key: storeKey, ids });
  };

  const q = useQuery({
    queryKey: qkey,
    queryFn: async () => {
      const res = await api.GET('/api/games/{game_id}/content/{kind}', {
        params: {
          path: { game_id: gameId, kind: 'checklist' },
          query: { docs: docsParam, settings: '{}', lang: LANG },
        },
      });
      if (!res.data) throw new Error('checklist failed');
      return res.data;
    },
  });
  const pendingJob = q.data?.status === 'pending' ? (q.data.job_id ?? null) : null;
  const job = useQuery({
    queryKey: ['job', pendingJob],
    enabled: !!pendingJob,
    queryFn: async () => {
      const res = await api.GET('/api/jobs/{job_id}', { params: { path: { job_id: pendingJob! } } });
      if (!res.data) throw new Error('job failed');
      return res.data;
    },
    refetchInterval: (s) => (s.state.data?.status === 'done' || s.state.data?.status === 'failed' ? false : 1500),
  });
  const jobStatus = job.data?.status;
  useEffect(() => {
    if (jobStatus === 'done') void qc.invalidateQueries({ queryKey: qkey });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobStatus, pendingJob]);

  const failed = q.isError || jobStatus === 'failed' || job.isError;
  const content = q.data?.status === 'ready' ? (q.data.content as ChecklistContent | null) : null;
  const title = (id: string) => docs.find((d) => d.id === id)?.title ?? id;
  const usedDocs = new Set((content?.items ?? []).flatMap((it) => (it.document_id ? [it.document_id] : [])));
  const showDoc = (id: string) => usedDocs.size > 1 && docs.find((d) => d.id === id)?.role !== 'base';

  const allDone = !!content && content.items.length > 0 && content.items.every((_, i) => checked.includes(i));
  const toggle = (i: number) => setChecked(checked.includes(i) ? checked.filter((x) => x !== i) : [...checked, i]);

  return (
    <Stack gap="sm" data-testid="checklist-panel" mt="md">
      <Title order={3}>{t.title}</Title>
      <Group justify="space-between" align="flex-start" gap="xs" data-testid="checklist-disclaimer">
        <Text size="xs" c="dimmed" style={{ flex: '1 1 220px' }}>
          {t.disclaimer}
        </Text>
        <Button
          size="compact-xs"
          variant="subtle"
          component={Link}
          to={`/games/${gameId}?tab=rules`}
          data-testid="checklist-open-rules"
        >
          {t.openRules}
        </Button>
      </Group>

      {failed ? (
        <Alert color="red" title={t.failedTitle} data-testid="checklist-failed">
          <Button
            size="compact-sm"
            variant="light"
            color="red"
            data-testid="checklist-retry"
            onClick={() => {
              qc.removeQueries({ queryKey: ['job', pendingJob] });
              void q.refetch();
            }}
          >
            {t.retry}
          </Button>
        </Alert>
      ) : !content ? (
        <Group gap="xs" data-testid="checklist-loading">
          <Loader size="xs" />
          <Text size="sm" c="dimmed">
            {t.preparing}
          </Text>
        </Group>
      ) : (
        <>
          <Group justify="space-between" wrap="nowrap">
            <Text size="sm" c="dimmed" data-testid="checklist-counter">
              {t.progress(checked.filter((i) => i < content.items.length).length, content.items.length)}
            </Text>
            <Button size="compact-sm" variant="subtle" color="gray" data-testid="checklist-reset" onClick={() => setChecked([])}>
              {t.reset}
            </Button>
          </Group>
          <Progress
            value={content.items.length ? (100 * checked.filter((i) => i < content.items.length).length) / content.items.length : 0}
            size="md"
            radius="xl"
            color={allDone ? 'teal' : undefined}
            data-testid="checklist-bar"
            aria-hidden
          />
          {allDone && (
            <Alert color="teal" variant="light" radius="md" py={8} data-testid="checklist-all-done">
              <Text fw={600}>🎲 {t.allDone}</Text>
            </Alert>
          )}
          <Stack gap={0} data-testid="checklist-items">
            {content.items.map((it, i) => (
              <Box
                key={i}
                data-testid="checklist-item"
                py={6}
                style={{ borderBottom: '1px solid var(--mantine-color-gray-2)' }}
              >
                <Checkbox
                  size="md"
                  checked={checked.includes(i)}
                  onChange={() => toggle(i)}
                  styles={{
                    root: { minHeight: 32 },
                    body: { alignItems: 'flex-start' },
                    label: { paddingInlineStart: 12, overflowWrap: 'anywhere', cursor: 'pointer' },
                  }}
                  label={
                    <>
                      <Text
                        component="span"
                        style={{
                          textDecoration: checked.includes(i) ? 'line-through' : undefined,
                          opacity: checked.includes(i) ? 0.6 : 1,
                        }}
                      >
                        <TermText text={it.text} notes={it.term_notes} gameId={gameId} />
                      </Text>
                      {it.document_id && it.page != null && (
                        <SourceMarker
                          gameId={gameId}
                          doc={it.document_id}
                          page={it.page}
                          quote={it.quote}
                          translation={it.translation_checked === true ? it.quote_translation : null}
                          docTitle={title(it.document_id)}
                          showDoc={showDoc(it.document_id)}
                          testId="checklist-source"
                        />
                      )}
                    </>
                  }
                />
              </Box>
            ))}
          </Stack>
        </>
      )}
    </Stack>
  );
}
