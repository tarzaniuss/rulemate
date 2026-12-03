// Per-user values live in localStorage (works for guests and offline) and, for a signed-in user, are copied to the
// server (/api/me/state) so they follow the account to another device (DECISIONS 35).
import { api } from '../api/client';

let signedIn = false;

export function setSignedIn(v: boolean) {
  signedIn = v;
}

/** localStorage key <-> server key. */
const MAP: { local: RegExp; server: (id: string) => string; toLocal: (id: string) => string; server_re: RegExp }[] = [
  { local: /^rules\.quiz\.(\d+)$/, server: (id) => `quiz:${id}`, toLocal: (id) => `rules.quiz.${id}`, server_re: /^quiz:(\d+)$/ },
  { local: /^rules\.selected\.(\d+)$/, server: (id) => `selected:${id}`, toLocal: (id) => `rules.selected.${id}`, server_re: /^selected:(\d+)$/ },
];

export interface Settings {
  lang?: 'uk' | 'en';
  theme?: 'light' | 'dark';
}

function put(key: string, value: unknown) {
  if (!signedIn) return;
  void api.PUT('/api/me/state/{key}', { params: { path: { key } }, body: value as never }).catch(() => undefined);
}

/** Write a per-user value to localStorage and (signed in) to the account. */
export function saveLocal(localKey: string, value: unknown) {
  try {
    localStorage.setItem(localKey, JSON.stringify(value));
  } catch {
    /* storage unavailable */
  }
  for (const m of MAP) {
    const hit = localKey.match(m.local);
    if (hit) put(m.server(hit[1]!), value);
  }
}

let settings: Settings = {};
export function saveSettings(patch: Settings) {
  settings = { ...settings, ...patch };
  put('settings', settings);
}

/**
 * After sign-in: the account's values replace this browser's ones; values only this browser has go up to the
 * account. Returns the account settings (language, theme) for the caller to apply.
 */
export async function pullState(): Promise<Settings> {
  const res = await api.GET('/api/me/state');
  const server = (res.data ?? {}) as Record<string, unknown>;
  for (const [key, value] of Object.entries(server)) {
    for (const m of MAP) {
      const hit = key.match(m.server_re);
      if (hit) {
        try {
          localStorage.setItem(m.toLocal(hit[1]!), JSON.stringify(value));
        } catch {
          /* ignore */
        }
      }
    }
  }
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i)!;
      for (const m of MAP) {
        const hit = k.match(m.local);
        if (hit && !(m.server(hit[1]!) in server)) put(m.server(hit[1]!), JSON.parse(localStorage.getItem(k)!));
      }
    }
  } catch {
    /* ignore */
  }
  settings = (server.settings as Settings) ?? {};
  return settings;
}

/** After sign-out: this browser forgets the account's quiz results and choices (a shared computer). */
export function forgetLocal() {
  settings = {};
  try {
    const drop: string[] = [];
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i)!;
      if (MAP.some((m) => m.local.test(k))) drop.push(k);
    }
    drop.forEach((k) => localStorage.removeItem(k));
  } catch {
    /* ignore */
  }
}
