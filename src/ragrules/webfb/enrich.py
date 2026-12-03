"""Full text for community pages that Tavily cannot read: BoardGameGeek threads (official XML API 2, token from .env) and
Stack Exchange answers (official API, CC BY-SA). Both are free; reddit/facebook/video stay snippet-only."""
from __future__ import annotations

import re


def bgg_thread_id(url: str) -> str | None:
    m = re.search(r"boardgamegeek\.com/(?:thread|boardgame/\d+/[^/]+/forums?)/(\d+)", url or "")
    if m:
        return m.group(1)
    m = re.search(r"boardgamegeek\.com/thread/(\d+)", url or "")
    return m.group(1) if m else None


def se_question_id(url: str) -> str | None:
    m = re.search(r"boardgames\.stackexchange\.com/(?:q|questions)/(\d+)", url or "")
    return m.group(1) if m else None


def bgg_text(thread: dict, max_posts: int = 25, max_words: int = 2500) -> str:
    parts = [thread.get("subject", "")]
    for a in thread.get("articles", [])[:max_posts]:
        parts.append(f"Post by {a['author']} ({a['date'][:10]}): {a['text']}")
    return "\n\n".join(parts)[:max_words * 8]


def se_text(title: str, answers: list[dict], per_q: int = 3) -> str:
    good = sorted((a for a in answers if a["body"]), key=lambda a: (not a["is_accepted"], -a["score"]))[:per_q]
    parts = [f"Question: {title}"]
    for a in good:
        tag = "accepted answer" if a["is_accepted"] else "answer"
        parts.append(f"Stack Exchange {tag} (score {a['score']}): {a['body']}")
    return "\n\n".join(parts)


def enrich(results: list[dict], bgg=None, se=None, limit: int = 4) -> list[dict]:
    """Returns results with `raw` filled (a copy) for BGG threads and SE questions whose raw text is missing; at most
    `limit` API-enriched pages per call. Errors on one page never stop the run (page stays snippet-only)."""
    out, used = [], 0
    for r in results:
        r = dict(r)
        if not r.get("raw") and used < limit:
            try:
                tid = bgg_thread_id(r["url"])
                qid = se_question_id(r["url"])
                if tid and bgg is not None:
                    r["raw"] = bgg_text(bgg.thread(tid))
                    r["enriched"] = "bgg_api"
                    used += 1
                elif qid and se is not None:
                    r["raw"] = se_text(r.get("title", ""), se.answers([qid]))
                    r["enriched"] = "se_api"
                    used += 1
            except Exception as e:  # noqa: BLE001 - network/API errors are not fatal for one page
                r["enrich_error"] = str(e)[:120]
        out.append(r)
    return out
