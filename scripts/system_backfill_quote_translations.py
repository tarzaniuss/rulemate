"""One-off backfill: chat answers stored before quote translations existed get them now, like new answers do.

A citation is translated when ALL hold: the message is an assistant answer with a language; the cited document has a
known language that differs from it; the citation has a non-empty quote, is not marked `verified: false` (the UI hides
translations of those anyway), has no `quote_translation` yet and no `translation_checked` decision yet (a translation
that was already rejected by the code check is not retried).

Translation = the same code new answers use for passages added after generation (qa/service.py translate_new):
`quote_translation.translate_quotes` (chat role model, router mode="system") + `quote_translation.finalize` (code check,
term memory of the game in that language). Only `quote_translation` / `translation_checked` of the selected citations are
written; everything else in `answer_json` stays as it was. A failed call leaves the citation untouched (retried on the
next run); results are committed after every batch, so the script is idempotent and resumable.

  python scripts/system_backfill_quote_translations.py --dry-run          # counts only, no LLM
  python scripts/system_backfill_quote_translations.py [--game ID] [--limit N] [--log PATH]

--limit N = at most N messages. The log (JSONL, no quote texts) gets one line per batch and a final summary with LLM calls
and tokens."""
from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]

BATCH_QUOTES = 6           # quotes per translation call (as content/quiz.TRANSLATE_BATCH)
BATCH_CHARS = 2400         # source characters per call: keeps the reply under quote_translation.MAX_COMPLETION
STOP_AFTER_FAILED = 3      # consecutive batches with no translation at all (quota / provider down) -> stop
DEFAULT_LOG = ROOT / "runs" / "2026-12-01_backfill_quote_translations" / "log.jsonl"


@dataclass
class Todo:
    """Citations of one message that need a translation."""
    message_id: int
    game_id: int
    lang: str
    idx: list[int]
    quotes: list[str]


@dataclass
class Stats:
    messages: int = 0
    citations: int = 0
    translated: int = 0
    rejected: int = 0
    failed: int = 0
    calls: int = 0
    cached_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    batches: int = 0
    stopped: str | None = None
    by_game: dict = field(default_factory=dict)


class CountingRouter:
    """Router proxy that counts calls and tokens (translate_quotes swallows the response)."""

    def __init__(self, router, stats: Stats):
        self._r, self._s = router, stats

    def model_for(self, role):
        return self._r.model_for(role)

    def complete(self, *a, **kw):
        self._s.calls += 1
        r = self._r.complete(*a, **kw)
        self._s.cached_calls += int(bool(getattr(r, "cached", False)))
        self._s.prompt_tokens += int(getattr(r, "prompt_tokens", 0) or 0)
        self._s.completion_tokens += int(getattr(r, "completion_tokens", 0) or 0)
        return r


def _same_text(a: str | None, b: str | None) -> bool:
    return " ".join((a or "").split()).lower() == " ".join((b or "").split()).lower()


def is_copy(c: dict) -> bool:
    """A "translation" that is the quote itself (document in another language than the answer): not a translation.
    The first run of this script produced such copies for messages stored with lang='unknown'; they are redone."""
    return bool((c.get("quote_translation") or "").strip()) and _same_text(c.get("quote_translation"), c.get("quote"))


def open_slot(c: dict) -> bool:
    """No translation decision yet, or an untranslated copy."""
    return is_copy(c) or (c.get("translation_checked") is None and not (c.get("quote_translation") or "").strip())


def needs_translation(c: dict, doc_lang: str | None, msg_lang: str | None) -> bool:
    if not isinstance(c, dict) or not msg_lang or doc_lang in (None, "", "unknown") or doc_lang == msg_lang:
        return False
    if not (c.get("quote") or "").strip() or c.get("verified") is False:
        return False
    return open_slot(c)


def answer_lang(text: str | None, lang: str | None) -> str:
    """Language of the answer as the live code decides it (qa/service: terms.guess_lang); old messages may be stored
    with lang='unknown' while the answer is Ukrainian."""
    from rulesapp.qa import terms
    return terms.guess_lang(text or "", lang or "")


def find_todos(db, game_id: int | None = None, limit: int | None = None) -> list[Todo]:
    from sqlalchemy import select

    from rulesapp import models as m
    doc_lang = {i: lg for i, lg in db.execute(select(m.Document.id, m.Document.language))}
    q = (select(m.Message.id, m.Message.lang, m.Message.text, m.Message.answer_json, m.Conversation.game_id)
         .join(m.Conversation, m.Conversation.id == m.Message.conversation_id)
         .where(m.Message.role == m.MessageRole.assistant).order_by(m.Message.id))
    if game_id is not None:
        q = q.where(m.Conversation.game_id == game_id)
    out: list[Todo] = []
    for mid, mlang, mtext, aj, gid in db.execute(q):
        lang = answer_lang(mtext, mlang)
        cits = (aj or {}).get("citations") if isinstance(aj, dict) else None
        if not isinstance(cits, list):
            continue
        idx = [i for i, c in enumerate(cits) if needs_translation(c, doc_lang.get((c or {}).get("document_id")), lang)]
        if idx:
            out.append(Todo(mid, gid, lang, idx, [cits[i]["quote"] for i in idx]))
            if limit and len(out) >= limit:
                break
    return out


def batches(todos: list[Todo]) -> list[tuple[int, str, list[tuple[int, int, str]]]]:
    """(game_id, lang, [(message_id, citation_index, quote), ...]) with at most BATCH_QUOTES distinct quotes and about
    BATCH_CHARS characters each; one game and language per batch (term memory is per game and language)."""
    groups: dict[tuple[int, str], list[tuple[int, int, str]]] = {}
    for t in todos:
        groups.setdefault((t.game_id, t.lang), []).extend((t.message_id, i, q) for i, q in zip(t.idx, t.quotes))
    out = []
    for (gid, lang), items in groups.items():
        cur, distinct, chars = [], set(), 0
        for it in items:
            new = it[2] not in distinct
            if cur and new and (len(distinct) >= BATCH_QUOTES or chars + len(it[2]) > BATCH_CHARS):
                out.append((gid, lang, cur))
                cur, distinct, chars = [], set(), 0
            cur.append(it)
            if it[2] not in distinct:
                distinct.add(it[2])
                chars += len(it[2])
        if cur:
            out.append((gid, lang, cur))
    return out


def write_back(db, results: dict[tuple[int, int], tuple[str | None, bool | None]]) -> int:
    """results: (message_id, citation_index) -> (quote_translation, translation_checked). Re-reads each message and writes
    only these two fields of citations that still need them. Returns the number of citations written."""
    from sqlalchemy.orm.attributes import flag_modified

    from rulesapp import models as m
    by_msg: dict[int, dict[int, tuple]] = {}
    for (mid, i), v in results.items():
        by_msg.setdefault(mid, {})[i] = v
    n = 0
    for mid, vals in by_msg.items():
        msg = db.get(m.Message, mid, populate_existing=True)
        if msg is None or not isinstance(msg.answer_json, dict):
            continue
        aj = copy.deepcopy(msg.answer_json)
        cits = aj.get("citations") or []
        changed = False
        for i, (qt, chk) in vals.items():
            if i < len(cits) and isinstance(cits[i], dict) and open_slot(cits[i]):
                cits[i]["quote_translation"], cits[i]["translation_checked"] = qt, chk
                changed, n = True, n + 1
        if changed:
            msg.answer_json = aj
            flag_modified(msg, "answer_json")
    db.commit()
    return n


def undo_same_lang(db, message_ids: set[int], write: bool = True) -> int:
    """Clears quote_translation / translation_checked (back to None, as stored by the live code for such citations) of
    citations whose document is in the answer language. Only for messages this script wrote (`message_ids` from its log):
    the first run took messages stored with lang='unknown' as foreign to every document."""
    from sqlalchemy import select
    from sqlalchemy.orm.attributes import flag_modified

    from rulesapp import models as m
    doc_lang = {i: lg for i, lg in db.execute(select(m.Document.id, m.Document.language))}
    n = 0
    for msg in db.scalars(select(m.Message).where(m.Message.id.in_(message_ids))):
        if not isinstance(msg.answer_json, dict):
            continue
        lang = answer_lang(msg.text, msg.lang)
        aj = copy.deepcopy(msg.answer_json)
        changed = False
        for c in aj.get("citations") or []:
            if isinstance(c, dict) and doc_lang.get(c.get("document_id")) == lang and (
                    c.get("quote_translation") is not None or c.get("translation_checked") is not None):
                c["quote_translation"], c["translation_checked"] = None, None
                changed, n = True, n + 1
        if changed and write:
            msg.answer_json = aj
            flag_modified(msg, "answer_json")
    if write:
        db.commit()
    return n


def logged_messages(path: Path) -> set[int]:
    out: set[int] = set()
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            v = json.loads(line).get("messages") if line.strip().startswith("{") else None
            out |= set(v) if isinstance(v, list) else set()        # batch records list message ids
    return out


def run(db, router, todos: list[Todo], log=None, sleep_s: float = 0.0) -> Stats:
    from rulesapp.qa import generation, quote_translation, terms

    st = Stats(messages=len(todos), citations=sum(len(t.idx) for t in todos))
    cr = CountingRouter(router, st)
    model = cr.model_for(generation.ROLE)
    memories: dict[tuple[int, str], dict] = {}
    failed_streak = 0
    for gid, lang, items in batches(todos):
        if (gid, lang) not in memories:
            memories[(gid, lang)] = terms.load_memory(db, gid, lang)
        memory = memories[(gid, lang)]
        quotes = list(dict.fromkeys(q for _, _, q in items))
        trs = dict(zip(quotes, quote_translation.translate_quotes(cr, model, quotes, generation.lang_name(lang), memory)))
        res, ok, bad, fail = {}, 0, 0, 0
        for mid, i, q in items:
            if trs.get(q) is None or _same_text(trs[q], q):   # call failure / untranslated copy: untouched, retried later
                fail += 1
                continue
            qt, chk = quote_translation.finalize(q, trs[q], skip=False, memory=memory)
            res[(mid, i)] = (qt, chk)
            ok, bad = ok + bool(qt), bad + (not qt)
        write_back(db, res)
        st.batches += 1
        st.translated, st.rejected, st.failed = st.translated + ok, st.rejected + bad, st.failed + fail
        g = st.by_game.setdefault(str(gid), {"translated": 0, "rejected": 0, "failed": 0})
        g["translated"], g["rejected"], g["failed"] = g["translated"] + ok, g["rejected"] + bad, g["failed"] + fail
        if log:
            log({"batch": st.batches, "game_id": gid, "lang": lang, "messages": sorted({x[0] for x in items}),
                 "citations": len(items), "quotes": len(quotes), "translated": ok, "rejected": bad, "failed": fail,
                 "calls_total": st.calls, "prompt_tokens_total": st.prompt_tokens,
                 "completion_tokens_total": st.completion_tokens})
        failed_streak = failed_streak + 1 if fail == len(items) else 0
        if failed_streak >= STOP_AFTER_FAILED:
            st.stopped = f"{STOP_AFTER_FAILED} batches in a row got no translation (quota or provider down)"
            break
        if sleep_s:
            time.sleep(sleep_s)
    return st


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--game", type=int)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG)
    ap.add_argument("--sleep", type=float, default=4.0, help="pause between calls (chat model rpm 15)")
    a = ap.parse_args(argv)

    from dotenv import load_dotenv
    env = next((d / ".env" for d in (ROOT, *ROOT.parents) if (d / ".env").is_file()), None)   # a worktree: the checkout's
    if env:
        load_dotenv(env)
    from sqlalchemy.orm import Session

    from rulesapp.db import get_engine
    from rulesapp.deps import make_router

    with Session(get_engine()) as db:
        mine = logged_messages(a.log)
        n_undo = undo_same_lang(db, mine, write=False)
        print(f"same-language citations to clear in messages this script wrote: {n_undo}", flush=True)
        todos = find_todos(db, a.game, a.limit)
        bs = batches(todos)
        per_game: dict[int, list[int]] = {}
        for t in todos:
            pg = per_game.setdefault(t.game_id, [0, 0])
            pg[0], pg[1] = pg[0] + 1, pg[1] + len(t.idx)
        calls_by_game: dict[int, int] = {}
        for gid, _, _ in bs:
            calls_by_game[gid] = calls_by_game.get(gid, 0) + 1
        print(f"messages {len(todos)}, citations {sum(len(t.idx) for t in todos)}, "
              f"translation calls needed {len(bs)} (batches of <= {BATCH_QUOTES} quotes)", flush=True)
        for gid, (nm, nc) in sorted(per_game.items()):
            print(f"  game {gid}: messages {nm}, citations {nc}, calls {calls_by_game.get(gid, 0)}", flush=True)
        if a.dry_run or not (todos or n_undo):
            return
        a.log.parent.mkdir(parents=True, exist_ok=True)
        with a.log.open("a", encoding="utf-8") as fh:
            def log(rec):
                rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **rec}
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                print(json.dumps(rec, ensure_ascii=False), flush=True)

            if n_undo:
                log({"undo_same_lang": undo_same_lang(db, mine)})
            log({"start": True, "game": a.game, "limit": a.limit, "messages": len(todos),
                 "citations": sum(len(t.idx) for t in todos), "batches_planned": len(bs)})
            st = run(db, make_router(), todos, log, a.sleep)
            log({"summary": True, **{k: v for k, v in st.__dict__.items()}})


if __name__ == "__main__":
    main()
