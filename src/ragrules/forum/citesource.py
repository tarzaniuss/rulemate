"""Source label of a citation, decided ONLY by the context fragment that confirms the quote.

The model cites excerpts by their number in the prompt (`[9, p. 1]`), not by document id, so the `doc` field of a
citation says nothing reliable about the source. The label comes from the best-covering fragment among ALL used
contexts (>= 80% of the quote words; a tie goes to the first one in context order); no such fragment -> unverified."""
from __future__ import annotations

from ragrules.eval.citation_parse import verify_quote

KINDS = ("pdf", "bgg", "se", "web", "unverified")
UNVERIFIED = "не підтверджено"
NO_DATA = "не підтверджено (немає даних)"


def source_ref(ctx: dict) -> str:
    kind = ctx.get("source", "pdf")
    m = ctx.get("meta") or {}
    if kind == "bgg":
        tail = ", ".join(x for x in (m.get("author"), m.get("date")) if x)
        title = f" «{m['title']}»" if m.get("title") else ""
        return (f"Форум BGG: тема {m.get('thread_id', '?')}{title}, допис {m.get('post_id', '?')}"
                + (f", {tail}" if tail else "") + (f", {m['url']}" if m.get("url") else ""))
    if kind == "se":
        who = f", {m['author']}" if m.get("author") else ""
        return (f"Stack Exchange: «{m.get('title', '?')}», відповідь {m.get('post_id', '?')}{who}, "
                f"{m.get('url', '')} (CC BY-SA)")
    if kind == "web":
        extra = ", ".join(x for x in (m.get("date"), m.get("url")) if x)
        return f"Веб: {m.get('domain', '?')}" + (f", {extra}" if extra else "")
    return f"PDF правил: {ctx['document_id']}, с. {ctx['page']}"


def attribute(quote: str, contexts: list[dict], missing: bool = False) -> dict:
    """-> {verified, coverage, source_kind, source_ref}. `missing`: some contexts are unavailable (re-computation)."""
    v = verify_quote(quote, contexts)
    base = {"verified": v.verified, "coverage": round(v.coverage, 2)}
    if v.verified and v.chunk_index is not None:
        c = contexts[v.chunk_index]
        return {**base, "source_kind": c.get("source", "pdf"), "source_ref": source_ref(c)}
    return {**base, "source_kind": "unverified", "source_ref": NO_DATA if missing else UNVERIFIED}
