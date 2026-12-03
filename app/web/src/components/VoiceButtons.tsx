import { useEffect, useRef, useState } from 'react';
import { ActionIcon, Button, Text, Tooltip } from '@mantine/core';
import { api } from '../api/client';
import { useT } from '../i18n';
import { startRecording, type Recording } from '../utils/recorder';

type VoiceStatus = { asr: boolean; tts: string[] };
let statusPromise: Promise<VoiceStatus> | null = null;

function loadStatus(): Promise<VoiceStatus> {
  if (!statusPromise) {
    statusPromise = api
      .GET('/api/voice/status')
      .then(({ data }): VoiceStatus => ({ asr: !!data?.asr, tts: data?.tts ?? [] }))
      .catch((): VoiceStatus => ({ asr: false, tts: [] }));
  }
  return statusPromise;
}

export function useVoiceStatus(): VoiceStatus {
  const [s, setS] = useState<VoiceStatus>({ asr: false, tts: [] });
  useEffect(() => {
    let alive = true;
    void loadStatus().then((v) => alive && setS(v));
    return () => {
      alive = false;
    };
  }, []);
  return s;
}

const MAX_SECONDS = 60;
const MIN_HOLD_MS = 400; // a shorter press is a tap, not speech: nothing is sent, a hint says to hold

/** Push-to-talk: recording runs while the button is held (pointer, or Space/Enter); on release the recognised text goes
 * into the input (never sent by itself). */
export function MicButton({ gameId, disabled, onText }: { gameId: number; disabled?: boolean; onText: (text: string) => void }) {
  const t = useT().ask;
  const { asr } = useVoiceStatus();
  const [state, setState] = useState<'idle' | 'rec' | 'busy'>('idle');
  const [secs, setSecs] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const rec = useRef<Recording | null>(null);
  const held = useRef(false); // the button is pressed now (the release may come before the microphone is ready)
  const pressedAt = useRef(0);
  const stopRef = useRef<() => void>(() => {});

  useEffect(() => {
    if (state !== 'rec') return;
    const started = Date.now();
    const id = window.setInterval(() => {
      const s = Math.floor((Date.now() - started) / 1000);
      setSecs(s);
      if (s >= MAX_SECONDS) stopRef.current(); // the recording stops by itself at the length limit
    }, 250);
    return () => window.clearInterval(id);
  }, [state]);
  useEffect(() => () => rec.current?.cancel(), []);

  const stop = async () => {
    const r = rec.current;
    rec.current = null;
    if (!r) return;
    if (Date.now() - pressedAt.current < MIN_HOLD_MS) {
      r.cancel();
      setState('idle');
      setError(t.voiceHold);
      return;
    }
    setState('busy');
    try {
      const wav = await r.stop();
      // the spoken language decides (detected between uk and en), like the language of a typed question
      const res = await fetch(`/api/games/${gameId}/transcribe?lang=auto`, {
        method: 'POST',
        headers: { 'Content-Type': 'audio/wav' },
        body: wav,
      });
      if (!res.ok) throw new Error(String(res.status));
      const { text } = (await res.json()) as { text: string };
      if (text.trim()) onText(text.trim());
      else setError(t.voiceNothing);
    } catch {
      setError(t.voiceFailed);
    } finally {
      setState('idle');
    }
  };

  const press = async () => {
    if (held.current || state !== 'idle' || disabled) return;
    held.current = true;
    pressedAt.current = Date.now();
    setError(null);
    setSecs(0);
    try {
      const r = await startRecording();
      rec.current = r;
      setState('rec');
      if (!held.current) void stop(); // released while the microphone was starting
    } catch {
      held.current = false;
      setError(t.voiceNoMic);
    }
  };
  const release = () => {
    if (!held.current) return;
    held.current = false;
    void stop();
  };

  useEffect(() => {
    stopRef.current = () => {
      held.current = false;
      void stop();
    };
  });

  if (!asr) return null;
  const label = state === 'rec' ? t.voiceRelease : t.voiceStart;
  const isKey = (e: React.KeyboardEvent) => e.key === ' ' || e.key === 'Enter';
  return (
    <>
      <Tooltip label={label} withArrow disabled={state === 'busy'} opened={state === 'rec' ? true : undefined}>
        <Button
          variant={state === 'rec' ? 'filled' : 'subtle'}
          color={state === 'rec' ? 'red' : 'gray'}
          radius="xl"
          h={36}
          loading={state === 'busy'}
          disabled={disabled && state === 'idle'}
          onPointerDown={(e) => {
            if (e.button !== 0) return;
            e.preventDefault();
            e.currentTarget.setPointerCapture(e.pointerId); // the release counts even off the button
            void press();
          }}
          onPointerUp={release}
          onPointerCancel={release}
          onKeyDown={(e) => {
            if (!isKey(e)) return;
            e.preventDefault();
            if (!e.repeat) void press();
          }}
          onKeyUp={(e) => isKey(e) && release()}
          onBlur={release}
          onContextMenu={(e) => e.preventDefault()} // a long touch must not open the menu
          aria-label={label}
          aria-pressed={state === 'rec'}
          data-testid="mic-button"
          px={10}
          style={{ touchAction: 'none', userSelect: 'none', WebkitUserSelect: 'none' }}
        >
          {state === 'rec' ? (
            `● ${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, '0')}`
          ) : (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
            </svg>
          )}
        </Button>
      </Tooltip>
      {error && (
        <Text size="xs" c="red" data-testid="mic-error" role="status" style={{ position: 'absolute', bottom: -18, left: 0 }}>
          {error}
        </Text>
      )}
    </>
  );
}

let playing: HTMLAudioElement | null = null;
let stopPlaying: (() => void) | null = null;

/** Reads a stored answer aloud (the server makes the speech; one answer at a time). */
export function SpeakButton({ messageId, lang }: { messageId: number; lang: string }) {
  const t = useT().ask;
  const { tts } = useVoiceStatus();
  const [state, setState] = useState<'idle' | 'loading' | 'playing' | 'error'>('idle');
  useEffect(
    () => () => {
      if (stopPlaying && playing?.dataset.mid === String(messageId)) stopPlaying();
    },
    [messageId],
  );
  if (!tts.includes(lang)) return null;

  const play = () => {
    stopPlaying?.();
    const a = new Audio(`/api/messages/${messageId}/speech`);
    a.dataset.mid = String(messageId);
    playing = a;
    const done = (s: 'idle' | 'error') => () => {
      if (playing === a) {
        playing = null;
        stopPlaying = null;
      }
      setState(s);
    };
    stopPlaying = () => {
      a.pause();
      done('idle')();
    };
    a.onplaying = () => setState('playing');
    a.onended = done('idle');
    a.onerror = done('error');
    setState('loading');
    void a.play().catch(done('error'));
  };

  const on = state === 'playing' || state === 'loading';
  const label = state === 'error' ? t.speakFailed : on ? t.speakStop : t.speak;
  return (
    <Tooltip label={label} withArrow openDelay={300}>
      <ActionIcon
        size="lg"
        variant={on ? 'light' : 'subtle'}
        color={state === 'error' ? 'red' : 'gray'}
        loading={state === 'loading'}
        onClick={() => (on ? stopPlaying?.() : play())}
        aria-label={label}
        aria-pressed={on}
        data-testid="speak-button"
      >
        {on ? (
          <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden><rect x="6" y="6" width="12" height="12" rx="2" /></svg>
        ) : (
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M11 5 6 9H3v6h3l5 4z" />
            <path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" />
          </svg>
        )}
      </ActionIcon>
    </Tooltip>
  );
}
