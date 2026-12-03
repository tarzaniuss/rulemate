import { useCallback, useRef, useState } from 'react';
import type { components } from '../api/schema';

type AskResponse = components['schemas']['AskResponse'];
type WebAnswer = components['schemas']['WebAnswerResponse'];
type ConversationDetail = components['schemas']['ConversationDetail'];

export interface Turn {
  key: number;
  question: string;
  status: 'pending' | 'done' | 'error';
  /** asked in the dispute mode (verdict per position) */
  dispute?: boolean;
  res?: AskResponse;
  errorKind?: 'network' | 'limit' | 'indexing' | 'unavailable';
  rating?: 1 | -1;
  ratingError?: boolean;
  /** web fallback (unofficial) answer that followed a refusal */
  web?: WebAnswer;
  webStatus?: 'pending' | 'error';
  webError?: 'limit_month' | 'limit_day' | 'unavailable' | 'network';
  webRating?: 1 | -1;
  webRatingError?: boolean;
  /** follow-up question chips under the answer (loaded after the answer is shown; [] = none) */
  followups?: string[];
}

let seq = 0;
const activeKey = (gameId: number) => `rules.activeConv.v1.${gameId}`;

export function loadActiveConversation(gameId: number): number | null {
  try {
    const n = Number(localStorage.getItem(activeKey(gameId)));
    return Number.isInteger(n) && n > 0 ? n : null;
  } catch {
    return null;
  }
}

function saveActive(gameId: number, id: number | null) {
  try {
    if (id == null) localStorage.removeItem(activeKey(gameId));
    else localStorage.setItem(activeKey(gameId), String(id));
  } catch {
    /* storage unavailable */
  }
}

/** Stored conversation -> turns (user message + the assistant message that follows; web answers attach to their refusal). */
export function turnsFromConversation(d: ConversationDetail): Turn[] {
  const turns: Turn[] = [];
  for (const m of d.messages) {
    if (m.role === 'user') {
      turns.push({ key: m.id, question: m.text, status: 'error', errorKind: 'network' });
      continue;
    }
    if (m.web_answer) {
      const target =
        turns.find((x) => x.res?.message_id === m.web_for) ?? (turns.length ? turns[turns.length - 1] : undefined);
      if (target) target.web = m.web_answer;
      continue;
    }
    const last = turns[turns.length - 1];
    if (last && m.answer) {
      last.status = 'done';
      last.errorKind = undefined;
      last.res = m.answer;
      last.dispute = m.answer.mode === 'dispute';
      last.web = m.answer.web ?? undefined;
    }
  }
  return turns;
}

/**
 * Chat of one game, kept above the tabs. The server stores the history; here it is only
 * the open conversation (in memory, so it keeps working when the history endpoints fail).
 */
export function useChatHistory(gameId: number) {
  const [state, setState] = useState<{ conversationId: number | null; turns: Turn[] }>({
    conversationId: null,
    turns: [],
  });
  const conversationRef = useRef<number | null>(null);

  const updateTurns = useCallback(
    (fn: (ts: Turn[]) => Turn[]) => setState((c) => ({ ...c, turns: fn(c.turns) })),
    [],
  );
  const setConversationId = useCallback(
    (id: number | null) => {
      conversationRef.current = id;
      saveActive(gameId, id);
      setState((c) => ({ ...c, conversationId: id }));
    },
    [gameId],
  );
  const reset = useCallback(() => {
    conversationRef.current = null;
    saveActive(gameId, null);
    setState({ conversationId: null, turns: [] });
  }, [gameId]);
  const load = useCallback(
    (id: number, turns: Turn[]) => {
      conversationRef.current = id;
      saveActive(gameId, id);
      setState({ conversationId: id, turns });
    },
    [gameId],
  );
  const nextKey = useCallback(() => Date.now() * 100 + (seq++ % 100), []);

  return {
    turns: state.turns,
    conversationId: state.conversationId,
    conversationRef,
    updateTurns,
    setConversationId,
    reset,
    load,
    nextKey,
  };
}

export type ChatHistory = ReturnType<typeof useChatHistory>;
