const KEY = 'rulemate.clientId';
let memo: string | null = null;

function makeId(): string {
  try {
    if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  } catch {
    /* fall through */
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = Math.floor(Math.random() * 16);
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
  });
}

/** Anonymous browser id (uuid4), generated once and kept in localStorage. */
export function getClientId(): string {
  if (memo) return memo;
  try {
    const saved = localStorage.getItem(KEY);
    if (saved) return (memo = saved);
  } catch {
    /* storage unavailable: id lives for this page only */
  }
  memo = makeId();
  try {
    localStorage.setItem(KEY, memo);
  } catch {
    /* ignore */
  }
  return memo;
}
