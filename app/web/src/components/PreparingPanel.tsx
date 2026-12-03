import { Alert, Box, Button, Group, Loader, Stack, Text } from '@mantine/core';
import { useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { useLang, useT } from '../i18n';
import type { Messages } from '../i18n/uk';

type GameCard = components['schemas']['GameCard'];

/** "ingest slug (1/1)" -> known step label plus optional "(1/1)" counter; unknown steps stay raw. */
export function stepLabel(step: string | null | undefined, t: Messages['game']): string {
  if (!step) return t.stepQueued;
  const key = step.trim().split(/\s+/)[0]?.toLowerCase() ?? '';
  const label = (t.steps as Record<string, string>)[key];
  if (!label) return step;
  const counter = /\((\d+\/\d+)\)/.exec(step)?.[1];
  return counter ? `${label} (${counter})` : label;
}

/** Stages of the preparation as the screen shows them; the job's step name tells which one is running. */
const STAGES = ['download', 'read', 'index', 'finish'] as const;
type Stage = (typeof STAGES)[number];
const STAGE_OF: Record<string, Stage> = {
  download: 'download',
  ocr: 'read', parse: 'read', parsing: 'read', chunk: 'read', chunking: 'read', ingest: 'read',
  index: 'index', indexing: 'index', embed: 'index', embedding: 'index',
  classifying: 'finish', figure: 'finish',
};
/** (running stage index, -1 = queued; "(2/3)" document counter; recognising a scan) */
export function prepStage(step: string | null | undefined): { at: number; counter: string | null; ocr: boolean } {
  const s = (step ?? '').trim();
  if (!s) return { at: -1, counter: null, ocr: false };
  if (/^ingest done( |$)/i.test(s)) return { at: STAGES.length - 1, counter: null, ocr: false };
  const key = s.split(/\s+/)[0]!.toLowerCase();
  const stage = STAGE_OF[key];
  const counter = /\((\d+\/\d+)\)/.exec(s)?.[1] ?? null;
  return { at: stage ? STAGES.indexOf(stage) : 1, counter: counter && counter !== '1/1' ? counter : null, ocr: key === 'ocr' };
}

const Tick = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--mantine-color-green-filled)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <circle cx="12" cy="12" r="9" />
    <path d="M8.5 12.5l2.5 2.5l4.5 -5" />
  </svg>
);
const Ring = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--mantine-color-dimmed)" strokeWidth="1.6" aria-hidden>
    <circle cx="12" cy="12" r="8.5" />
  </svg>
);

/** The game failed for good: the card says failed and there is no active (e.g. retry) job. */
export const isFailed = (card: GameCard) => card.status === 'failed' && !card.job_id;

export function usePrepJob(card: GameCard) {
  const qc = useQueryClient();
  const jobId = card.job_id;
  const { data: job } = useQuery({
    queryKey: ['job', jobId],
    enabled: !!jobId && !card.ask_ready,
    queryFn: async () => {
      const res = await api.GET('/api/jobs/{job_id}', { params: { path: { job_id: jobId! } } });
      if (!res.data) throw new Error('job failed');
      return res.data;
    },
    refetchInterval: (q) =>
      q.state.data?.status === 'done' || q.state.data?.status === 'failed' ? false : 1500,
  });
  const jobStatus = job?.status;
  useEffect(() => {
    if (jobStatus === 'done' || jobStatus === 'failed') {
      void qc.invalidateQueries({ queryKey: ['game', card.id] });
    }
  }, [jobStatus, qc, card.id]);
  return { job, failed: isFailed(card) || (jobStatus === 'failed' && !card.ask_ready) };
}

interface Props {
  card: GameCard;
  onOpenRules: () => void;
}

/** Shared "preparing the rules" state for the start / ask / quiz tabs; replaced by the real content when ready. */
export function PreparingPanel({ card, onOpenRules }: Props) {
  const t = useT().game;
  const { lang } = useLang();
  const qc = useQueryClient();
  const { job, failed } = usePrepJob(card);
  const baseId = card.documents.base[0]?.id;
  const retry = useMutation({
    mutationFn: async () => {
      const res = await api.POST('/api/games', { body: { api_id: baseId!, lang } });
      if (!res.data) throw new Error('retry failed');
      return res.data;
    },
    onSuccess: (r) => {
      qc.setQueryData<GameCard>(['game', card.id], (c) => (c ? { ...c, status: 'preparing', job_id: r.job_id } : c));
      void qc.invalidateQueries({ queryKey: ['game', card.id] });
    },
  });

  if (failed) {
    return (
      <Alert color="red" title={t.failedTitle} data-testid="prep-panel-failed">
        <Stack gap="xs" align="flex-start">
          <Text size="sm">
            {t.failedText}
            {job?.error ? `. ${t.prepReason}: ${job.error}` : ''}
          </Text>
          {retry.isError && (
            <Text size="sm" c="red" data-testid="prep-retry-error">
              {t.prepRetryError}
            </Text>
          )}
          {baseId && (
            <Button size="compact-md" onClick={() => retry.mutate()} loading={retry.isPending} data-testid="prep-retry">
              {t.prepRetry}
            </Button>
          )}
          <Button size="compact-md" variant="default" onClick={onOpenRules} data-testid="prep-open-rules">
            {t.prepOpenRules}
          </Button>
        </Stack>
      </Alert>
    );
  }
  const pct = job?.progress ?? 0;
  const { at, counter, ocr } = prepStage(job?.step);
  return (
    <Box data-testid="prep-panel">
      <Stack gap="xs">
        <Text fw={600}>{t.prepTitle}</Text>
        {at < 0 && (
          <Text size="sm" c="dimmed" data-testid="prep-queued">
            {t.stepQueued}
          </Text>
        )}
        <Stack gap={6} component="ol" m={0} p={0} style={{ listStyle: 'none' }} aria-label={t.prepTitle} data-testid="prep-steps">
          {STAGES.map((st, i) => {
            const state = i < at ? 'done' : i === at ? 'now' : 'next';
            const label = state === 'done' ? t.stageDone[st] : st === 'read' && ocr ? t.stageOcr : t.stage[st];
            return (
              <Group
                key={st}
                component="li"
                gap={8}
                wrap="nowrap"
                data-testid={state === 'now' ? 'prep-step' : 'prep-stage'}
                data-state={state}
                aria-current={state === 'now' ? 'step' : undefined}
              >
                {state === 'done' ? <Tick /> : state === 'now' ? <Loader size={16} /> : <Ring />}
                <Text size="sm" c={state === 'next' ? 'dimmed' : state === 'done' ? 'green' : undefined} fw={state === 'now' ? 600 : 400}>
                  {label}
                  {state === 'now' && counter ? ` · ${t.docCounter(counter)}` : ''}
                  {state === 'now' && pct > 0 ? ` · ${pct}%` : ''}
                </Text>
              </Group>
            );
          })}
        </Stack>
        <Text size="sm" c="dimmed">
          {t.prepHint}
        </Text>
        <Group>
          <Button variant="light" onClick={onOpenRules} data-testid="prep-open-rules">
            {t.prepOpenRules}
          </Button>
        </Group>
      </Stack>
    </Box>
  );
}
