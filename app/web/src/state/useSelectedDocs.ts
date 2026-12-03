import { useCallback, useState } from 'react';
import { saveLocal } from './userSync';

const VERSION = 1;
const keyFor = (gameId: number | string) => `rules.selected.${gameId}`;

function load(gameId: number | string): string[] {
  try {
    const raw = localStorage.getItem(keyFor(gameId));
    if (!raw) return [];
    const data = JSON.parse(raw) as { v?: number; ids?: unknown };
    if (data.v !== VERSION || !Array.isArray(data.ids)) return [];
    return data.ids.filter((x): x is string => typeof x === 'string');
  } catch {
    return [];
  }
}

function save(gameId: number | string, ids: string[]) {
  saveLocal(keyFor(gameId), { v: VERSION, ids }); // + the account, when signed in
}

/** Ids of optional documents (expansions, compatible, unknown) the user owns. */
export function useSelectedDocs(gameId: number | string) {
  const [state, setState] = useState(() => ({ gameId, ids: load(gameId) }));
  let ids = state.ids;
  if (state.gameId !== gameId) {
    ids = load(gameId);
    setState({ gameId, ids });
  }

  const toggle = useCallback(
    (docId: string) => {
      const next = ids.includes(docId) ? ids.filter((x) => x !== docId) : [...ids, docId];
      save(gameId, next);
      setState({ gameId, ids: next });
    },
    [ids, gameId],
  );

  return { selected: ids, isSelected: (id: string) => ids.includes(id), toggle };
}
