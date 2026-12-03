/** Link to the rules viewer; `quote` (if any) makes the viewer highlight the place. */
export function rulesHref(gameId: number, doc: string, page: number, quote?: string | null, chunk?: string | null): string {
  const base = `/games/${gameId}?tab=rules&doc=${encodeURIComponent(doc)}&page=${page}`;
  if (!quote) return base;
  return `${base}&quote=${encodeURIComponent(quote)}${chunk ? `&chunk=${encodeURIComponent(chunk)}` : ''}`;
}
