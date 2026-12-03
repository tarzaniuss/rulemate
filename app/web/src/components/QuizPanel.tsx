import type React from 'react';
import { Alert, Badge, Box, Button, Group, Loader, Paper, Progress, RingProgress, Stack, Text, Title } from '@mantine/core';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import type { components } from '../api/schema';
import { rulesHref } from '../utils/rulesLink';
import { useSourceClick } from '../state/citationPanel';
import { QuoteText } from './QuoteText';
import { useLang, useT } from '../i18n';
import { saveLocal } from '../state/userSync';

type GameDocument = components['schemas']['GameDocument'];
type QuizContent = components['schemas']['QuizContent'];
type QuizQuestion = components['schemas']['QuizQuestion'];

const storeKey = (gameId: number) => `rules.quiz.${gameId}`;

interface Props {
  gameId: number;
  docs: GameDocument[];
  selected: string[];
}

export type QuizLevel = 'basic' | 'standard' | 'expert';
export const QUIZ_LEVELS: QuizLevel[] = ['basic', 'standard', 'expert'];
/** Questions per attempt, drawn from the level's bank (missed ones first). */
export const RUN_SIZE = 8;

interface LevelState {
  best?: number;
  total?: number;
  wrong: string[]; // keys of questions answered wrong and not answered right since
  last: string[]; // keys of the previous attempt (asked again only when the bank runs out)
}
interface Stored {
  v: 2;
  level?: QuizLevel;
  levels: Partial<Record<QuizLevel, LevelState>>;
}

const qKey = (q: QuizQuestion) => q.question.trim().toLowerCase().slice(0, 200);

function readStore(gameId: number): Stored {
  try {
    const raw = localStorage.getItem(storeKey(gameId));
    const v = raw ? (JSON.parse(raw) as Partial<Stored>) : null;
    if (v && v.v === 2 && v.levels && typeof v.levels === 'object') return { v: 2, level: v.level, levels: v.levels };
  } catch {
    /* storage unavailable or old format */
  }
  return { v: 2, levels: {} };
}

function writeStore(gameId: number, st: Stored) {
  saveLocal(storeKey(gameId), st); // + the account, when signed in
}

function levelState(gameId: number, level: QuizLevel): LevelState {
  const l = readStore(gameId).levels[level];
  return {
    best: l?.best,
    total: l?.total,
    wrong: Array.isArray(l?.wrong) ? l!.wrong : [],
    last: Array.isArray(l?.last) ? l!.last : [],
  };
}

function saveAttempt(gameId: number, level: QuizLevel, run: QuizQuestion[], picked: (number | null)[]) {
  const st = readStore(gameId);
  const prev = levelState(gameId, level);
  const score = run.filter((q, i) => picked[i] === q.correct_index).length;
  const wrong = new Set(prev.wrong);
  run.forEach((q, i) => (picked[i] === q.correct_index ? wrong.delete(qKey(q)) : wrong.add(qKey(q))));
  const best = prev.total === run.length && prev.best != null ? Math.max(prev.best, score) : score;
  st.levels[level] = { best, total: run.length, wrong: [...wrong], last: run.map(qKey) };
  writeStore(gameId, st);
}

function readLevel(gameId: number): QuizLevel {
  const l = readStore(gameId).level;
  return l && QUIZ_LEVELS.includes(l) ? l : 'basic';
}

function writeLevel(gameId: number, level: QuizLevel) {
  writeStore(gameId, { ...readStore(gameId), level });
}

/** One attempt: missed questions first, then ones not asked last time, then the rest; random inside each group. */
function drawRun(bank: QuizQuestion[], st: LevelState, seed: number): QuizQuestion[] {
  const wrong = new Set(st.wrong);
  const last = new Set(st.last);
  const rank = (q: QuizQuestion) => (wrong.has(qKey(q)) ? 0 : last.has(qKey(q)) ? 2 : 1);
  return permutation(bank.length, seed)
    .map((i) => bank[i]!)
    .sort((a, b) => rank(a) - rank(b))
    .slice(0, RUN_SIZE);
}

/** Deterministic permutation of 0..n-1 for a given seed (stable within a question). */
function permutation(n: number, seed: number): number[] {
  let a = (seed + 0x6d2b79f5) >>> 0;
  const rnd = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let x = a;
    x = Math.imul(x ^ (x >>> 15), x | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
  const p = Array.from({ length: n }, (_, i) => i);
  for (let i = n - 1; i > 0; i--) {
    const j = Math.floor(rnd() * (i + 1));
    [p[i], p[j]] = [p[j]!, p[i]!];
  }
  return p;
}

function Source({ gameId, q, docs }: { gameId: number; q: QuizQuestion; docs: GameDocument[] }) {
  const t = useT().quiz;
  const tq = useT().quote;
  const onSource = useSourceClick();
  const title = docs.find((d) => d.id === q.document_id)?.title ?? q.document_id;
  return (
    <Box data-testid="quiz-quote">
      <Box pl="sm" style={{ borderLeft: '3px solid var(--mantine-color-green-6)' }}>
        <QuoteText
          quote={q.quote}
          translation={q.quote_translation}
          checked={q.translation_checked}
          source={`${title}, ${t.pageShort} ${q.page}`}
          rulesLink={
            <Text
              size="xs"
              component={Link}
              data-testid="quiz-source"
              to={rulesHref(gameId, q.document_id, q.page, q.quote)}
              onClick={(e: React.MouseEvent) => onSource(e, { doc: q.document_id, page: q.page, quote: q.quote, translation: q.translation_checked === true ? q.quote_translation : null })}
              c="green.8"
              style={{ textDecoration: 'underline' }}
            >
              {tq.inRules}
            </Text>
          }
        />
      </Box>
    </Box>
  );
}

/** colour of each level on the slider: a difficulty scale from light green (beginner) through orange to red (expert) */
const LEVEL_COLOR: Record<QuizLevel, string> = { basic: 'green', standard: 'orange', expert: 'red' };

/** Level as a slider: press the round thumb and drag it along a thick track; it follows the pointer smoothly and
 *  settles on the nearest level when released. A tap on the track does not jump; the level names below are buttons;
 *  arrow keys move the thumb. Track and thumb take the colour of the level. */
export function LevelPicker({ level, onChange }: { level: QuizLevel; onChange: (l: QuizLevel) => void }) {
  const t = useT().quiz;
  const last = QUIZ_LEVELS.length - 1;
  const idx = QUIZ_LEVELS.indexOf(level);
  const [drag, setDrag] = useState<number | null>(null); // 0..1 while dragging
  const trackRef = useRef<HTMLDivElement>(null);
  const frac = drag ?? idx / last;
  const near = Math.round(frac * last);
  const cur = QUIZ_LEVELS[near]!;
  const color = `var(--mantine-color-${LEVEL_COLOR[cur]}-6)`;
  const at = (x: number) => {
    const r = trackRef.current!.getBoundingClientRect();
    return Math.max(0, Math.min(1, (x - r.left) / r.width));
  };
  const commit = (i: number) => {
    setDrag(null);
    if (QUIZ_LEVELS[i] !== level) onChange(QUIZ_LEVELS[i]!);
  };
  return (
    <Stack gap={6} data-testid="quiz-level" data-level={level}>
      <div className="rm-lvl" style={{ ['--lvl' as string]: color } as React.CSSProperties}>
        <div className="rm-lvl-track" ref={trackRef}>
          <div className="rm-lvl-fill" style={{ clipPath: `inset(0 ${100 - frac * 100}% 0 0 round 7px)`, transition: drag == null ? 'clip-path 180ms' : 'none' }} />
          {QUIZ_LEVELS.map((l, i) => (
            <span key={l} className="rm-lvl-dot" data-on={i <= near || undefined} style={{ left: `${(i / last) * 100}%` }} />
          ))}
          <div
            role="slider"
            tabIndex={0}
            aria-label={t.level}
            aria-valuemin={0}
            aria-valuemax={last}
            aria-valuenow={near}
            aria-valuetext={t.levels[cur].name}
            className="rm-lvl-thumb"
            data-dragging={drag != null || undefined}
            data-testid="quiz-level-thumb"
            style={{ left: `${frac * 100}%`, transition: drag == null ? 'left 180ms' : 'none' }}
            onPointerDown={(e) => {
              e.preventDefault();
              e.currentTarget.setPointerCapture(e.pointerId);
              setDrag(frac);
            }}
            onPointerMove={(e) => drag != null && setDrag(at(e.clientX))}
            onPointerUp={(e) => drag != null && commit(Math.round(at(e.clientX) * last))}
            onPointerCancel={() => setDrag(null)}
            onKeyDown={(e) => {
              const d = e.key === 'ArrowRight' || e.key === 'ArrowUp' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowDown' ? -1 : 0;
              if (!d) return;
              e.preventDefault();
              commit(Math.max(0, Math.min(last, idx + d)));
            }}
          />
        </div>
        <div className="rm-lvl-labels">
          {QUIZ_LEVELS.map((l, i) => (
            <button key={l} type="button" data-on={i === near || undefined} onClick={() => commit(i)}>
              {t.levels[l].name}
            </button>
          ))}
        </div>
      </div>
      <Text size="sm" c="dimmed" data-testid="quiz-level-hint">
        {t.levels[cur].hint}
      </Text>
    </Stack>
  );
}

interface QuizProps {
  gameId: number;
  docs: GameDocument[];
  bank: QuizQuestion[];
  level: QuizLevel;
  onLevel: (l: QuizLevel) => void;
}

function Quiz({ gameId, docs, bank, level, onLevel }: QuizProps) {
  const t = useT().quiz;
  const [attempt, setAttempt] = useState(0);
  const [salt] = useState(() => Math.floor(Math.random() * 1e6));
  const [stored, setStored] = useState(() => levelState(gameId, level));
  const [questions, setQuestions] = useState(() => drawRun(bank, levelState(gameId, level), salt));
  const total = questions.length;
  const [started, setStarted] = useState(false);
  const [idx, setIdx] = useState(0);
  const [picked, setPicked] = useState<(number | null)[]>(() => Array(total).fill(null));
  const best = stored.best != null && stored.total != null ? { best: stored.best, total: stored.total } : null;
  const nextLevel = QUIZ_LEVELS[QUIZ_LEVELS.indexOf(level) + 1];

  // order[q][k] = original option index shown at position k
  const order = useMemo(
    () => questions.map((q, i) => permutation(q.options.length, salt + attempt * 1009 + i * 31)),
    [questions, attempt, salt],
  );

  const done = started && idx >= total;
  const score = picked.filter((p, i) => p != null && p === questions[i]!.correct_index).length;
  const next = () => {
    if (idx + 1 >= total) {
      saveAttempt(gameId, level, questions, picked);
      setStored(levelState(gameId, level));
    }
    setIdx((i) => i + 1);
  };

  const restart = () => {
    const st = levelState(gameId, level);
    const run = drawRun(bank, st, salt + (attempt + 1) * 7919);
    setStored(st);
    setQuestions(run);
    setAttempt((a) => a + 1);
    setPicked(Array(run.length).fill(null));
    setIdx(0);
  };

  if (!started) {
    return (
      <Stack gap="sm" data-testid="quiz-start">
        <LevelPicker level={level} onChange={onLevel} />
        <Paper withBorder radius="lg" p="lg" style={{ background: 'var(--rm-surface)' }}>
          <Group justify="space-between" align="center" wrap="wrap" gap="md">
            <Stack gap={6} style={{ flex: '1 1 260px', minWidth: 0 }}>
              <Title order={3}>
                {t.startText}, {t.questionsCount(total)}
              </Title>
              {stored.wrong.length > 0 && (
                <Text size="sm" c="dimmed" data-testid="quiz-missed">
                  {t.retryWrong(Math.min(stored.wrong.length, total))}
                </Text>
              )}
              {best && (
                <Badge variant="light" color="teal" size="lg" tt="none" style={{ alignSelf: 'flex-start' }} data-testid="quiz-best">
                  {t.best}: {best.best} {t.of} {best.total}
                </Badge>
              )}
            </Stack>
            <Button size="md" onClick={() => setStarted(true)} data-testid="quiz-begin">
              {t.start} →
            </Button>
          </Group>
        </Paper>
      </Stack>
    );
  }

  if (done) {
    const wrong = questions.map((q, i) => ({ q, i })).filter(({ q, i }) => picked[i] !== q.correct_index);
    return (
      <Stack gap="md" data-testid="quiz-summary">
        <LevelPicker level={level} onChange={onLevel} />
        <Paper withBorder radius="lg" p="lg" style={{ background: 'var(--rm-surface)' }}>
          <Group gap="lg" wrap="nowrap" align="center">
            <RingProgress
              size={108}
              thickness={10}
              roundCaps
              sections={[{ value: total ? (100 * score) / total : 0, color: score === total ? 'teal' : score >= total / 2 ? 'ink' : 'orange' }]}
              label={
                <Text ta="center" fw={700} size="lg" data-testid="quiz-score">
                  {score} {t.of} {total}
                </Text>
              }
              data-testid="quiz-ring"
            />
            <Stack gap={4} style={{ minWidth: 0 }}>
              <Title order={3}>{t.result}</Title>
              <Text size="sm" c="dimmed">
                {wrong.length === 0 ? t.perfect : t.score}
              </Text>
              {best && (
                <Text size="sm" c="dimmed">
                  {t.best}: {best.best} {t.of} {best.total}
                </Text>
              )}
            </Stack>
          </Group>
        </Paper>
        {wrong.length > 0 && (
          <Stack gap="md">
            <Text fw={600}>{t.mistakes}</Text>
            {wrong.map(({ q, i }) => (
              <Box
                key={i}
                p="sm"
                data-testid="quiz-mistake"
                style={{ border: '1px solid var(--mantine-color-gray-3)', borderRadius: 'var(--mantine-radius-md)' }}
              >
                <Text fw={600} mb={4} style={{ overflowWrap: 'anywhere' }}>
                  {q.question}
                </Text>
                {picked[i] != null && (
                  <Text size="sm" c="red.8" style={{ overflowWrap: 'anywhere' }}>
                    {t.yourAnswer}: {q.options[picked[i]!]}
                  </Text>
                )}
                <Text size="sm" c="green.8" mb={6} style={{ overflowWrap: 'anywhere' }}>
                  {t.correctAnswer}: {q.options[q.correct_index]}
                </Text>
                <Source gameId={gameId} q={q} docs={docs} />
              </Box>
            ))}
          </Stack>
        )}
        <Group>
          <Button variant="light" onClick={restart} data-testid="quiz-again">
            {bank.length > total ? t.newSet : t.again}
          </Button>
          {nextLevel && score >= Math.ceil(total * 0.75) && (
            <Button onClick={() => onLevel(nextLevel)} data-testid="quiz-next-level">
              {t.nextLevel(t.levels[nextLevel].name)}
            </Button>
          )}
        </Group>
        {wrong.length > 0 && bank.length > total && (
          <Text size="sm" c="dimmed">
            {t.retryWrong(wrong.length)}
          </Text>
        )}
      </Stack>
    );
  }

  const q = questions[idx]!;
  const chosen = picked[idx] ?? null;
  const answered = chosen != null;
  return (
    <Stack gap="md" data-testid="quiz-question">
      <Box>
        <Group justify="space-between" gap="xs" mb={4} wrap="nowrap">
          <Text size="sm" c="dimmed" data-testid="quiz-progress">
            {t.levels[level].name} · {t.progress} {idx + 1} {t.of} {total}
            {(idx > 0 || answered) && (
              <Text span c="teal.8" fw={600} data-testid="quiz-running-score">
                {' '}· ✓ {picked.slice(0, answered ? idx + 1 : idx).filter((p, i) => p === questions[i]!.correct_index).length}
              </Text>
            )}
          </Text>
          <Button
            size="compact-sm"
            variant="subtle"
            color="gray"
            data-testid="quiz-change-level"
            onClick={() => {
              restart();
              setStarted(false);
            }}
          >
            {t.changeLevel}
          </Button>
        </Group>
        <Progress value={(idx / total) * 100} aria-label={t.title} />
      </Box>
      <Title order={4} style={{ overflowWrap: 'anywhere' }}>
        {q.question}
      </Title>
      <Stack gap="xs">
        {order[idx]!.map((orig, pos) => {
          const isRight = orig === q.correct_index;
          const isChosen = orig === chosen;
          const color = answered ? (isRight ? 'green' : isChosen ? 'red' : 'gray') : 'gray';
          return (
            <Button
              key={orig}
              variant={answered && (isRight || isChosen) ? 'light' : 'default'}
              color={color}
              data-testid="quiz-option"
              data-letter={'ABCDEFGH'[pos]}
              style={{ '--rm-letter': `'${'ABCDEFGH'[pos]}'` } as React.CSSProperties}
              className="rm-quiz-option"
              data-state={answered ? (isRight ? 'correct' : isChosen ? 'wrong' : 'idle') : 'idle'}
              onClick={() => {
                if (answered) return;
                setPicked((p) => p.map((v, i) => (i === idx ? orig : v)));
              }}
              styles={{
                root: {
                  height: 'auto',
                  minHeight: 44,
                  padding: '8px 12px',
                  opacity: answered && !isRight && !isChosen ? 0.55 : 1,
                  cursor: answered ? 'default' : 'pointer',
                },
                label: { whiteSpace: 'normal', textAlign: 'left', overflowWrap: 'anywhere' },
                inner: { justifyContent: 'flex-start' },
              }}
            >
              {q.options[orig]}
            </Button>
          );
        })}
      </Stack>
      {answered && (
        <Stack gap="xs" data-testid="quiz-feedback">
          <Text fw={600} c={chosen === q.correct_index ? 'green.8' : 'red.8'} data-testid="quiz-verdict">
            {chosen === q.correct_index ? t.correct : t.wrong}
          </Text>
          {chosen !== q.correct_index && (
            <Text size="sm" style={{ overflowWrap: 'anywhere' }}>
              {t.correctAnswer}: {q.options[q.correct_index]}
            </Text>
          )}
          {q.explanation && (
            <Text size="sm" style={{ overflowWrap: 'anywhere' }}>
              {q.explanation}
            </Text>
          )}
          <Source gameId={gameId} q={q} docs={docs} />
          <Box>
            <Button onClick={next} data-testid="quiz-next">
              {idx + 1 >= total ? t.finish : t.next}
            </Button>
          </Box>
        </Stack>
      )}
    </Stack>
  );
}

export function QuizPanel({ gameId, docs, selected }: Props) {
  const { lang: LANG } = useLang();
  const t = useT().quiz;
  const qc = useQueryClient();
  const docsParam = [...selected].sort().join(',');
  const [level, setLevelState] = useState<QuizLevel>(() => readLevel(gameId));
  const setLevel = (l: QuizLevel) => {
    writeLevel(gameId, l);
    setLevelState(l);
  };
  const key = ['quiz', gameId, docsParam, LANG, level];

  const quiz = useQuery({
    queryKey: key,
    queryFn: async () => {
      const res = await api.GET('/api/games/{game_id}/content/{kind}', {
        params: { path: { game_id: gameId, kind: 'quiz' }, query: { docs: docsParam, lang: LANG, settings: JSON.stringify({ level }) } },
      });
      if (!res.data) throw new Error('quiz failed');
      return res.data;
    },
  });
  const pendingJob = quiz.data?.status === 'pending' ? (quiz.data.job_id ?? null) : null;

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

  const failed = quiz.isError || jobStatus === 'failed' || job.isError;
  if (failed) {
    return (
      <Alert color="red" title={t.failedTitle} data-testid="quiz-failed">
        <Button
          size="compact-sm"
          variant="light"
          color="red"
          data-testid="quiz-retry"
          onClick={() => {
            qc.removeQueries({ queryKey: ['job', pendingJob] });
            void quiz.refetch();
          }}
        >
          {t.retry}
        </Button>
      </Alert>
    );
  }

  const content = quiz.data?.status === 'ready' ? (quiz.data.content as QuizContent | null) : null;
  if (!content) {
    const pct = job.data?.progress ?? 0;
    return (
      <Stack gap="sm">
        <LevelPicker level={level} onChange={setLevel} />
        <Box data-testid="quiz-loading">
          <Group gap="xs" mb={6}>
            <Loader size="xs" />
            <Text size="sm" c="dimmed">
              {level === 'basic' ? t.preparing : t.preparingLevel}
            </Text>
          </Group>
          <Progress value={pct > 0 ? pct : 100} animated={pct <= 0} aria-label={t.preparing} />
        </Box>
      </Stack>
    );
  }
  if (content.questions.length === 0) {
    return (
      <Text c="dimmed" data-testid="quiz-empty">
        {t.empty}
      </Text>
    );
  }
  return (
    <Quiz
      key={`${level}:${docsParam}:${content.questions.length}`}
      gameId={gameId}
      docs={docs}
      bank={content.questions}
      level={level}
      onLevel={setLevel}
    />
  );
}
