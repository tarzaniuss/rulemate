"""Stack Exchange API 2.3, site boardgames (Board & Card Games Stack Exchange). Content is CC BY-SA 4.0:
every fragment keeps author, link and the license note.

Method: GET /search/advanced (site=boardgames, q=..., sort=relevance, filter=withbody) -> questions, then
GET /questions/{ids}/answers (filter=withbody, sort=votes) for those questions. Limits: 300 requests/day without
key, 10 000/day with STACKEXCHANGE_KEY (optional); a `backoff` field in a response must be respected
(we sleep that many seconds). Answers are kept if accepted or with score >= min_score."""
from __future__ import annotations

import json
import os
import time
from typing import Callable

from ragrules.forum.common import HttpClient, chunk_words, html_to_text, question_keywords

BASE = "https://api.stackexchange.com/2.3"
SITE = "boardgames"
LICENSE = "CC BY-SA 4.0"


def parse_questions(text: str) -> list[dict]:
    d = json.loads(text)
    if "error_id" in d:
        raise ValueError(f"Stack Exchange API error {d.get('error_id')}: {d.get('error_name')}")
    return [{"question_id": str(x["question_id"]), "title": html_to_text(x.get("title")),
             "body": html_to_text(x.get("body")), "accepted_answer_id": x.get("accepted_answer_id"),
             "score": x.get("score", 0),
             "link": x.get("link") or f"https://{SITE}.stackexchange.com/q/{x['question_id']}",
             "author": (x.get("owner") or {}).get("display_name", "")}
            for x in d.get("items", [])]


def parse_answers(text: str) -> tuple[list[dict], float]:
    """-> (answers, backoff_seconds)."""
    d = json.loads(text)
    if "error_id" in d:
        raise ValueError(f"Stack Exchange API error {d.get('error_id')}: {d.get('error_name')}")
    out = [{"answer_id": str(x["answer_id"]), "question_id": str(x["question_id"]), "score": x.get("score", 0),
            "is_accepted": bool(x.get("is_accepted")), "body": html_to_text(x.get("body")),
            "author": (x.get("owner") or {}).get("display_name", ""),
            "link": f"https://{SITE}.stackexchange.com/a/{x['answer_id']}"} for x in d.get("items", [])]
    return out, float(d.get("backoff", 0) or 0)


class SEClient:
    def __init__(self, http: HttpClient, env=None, sleep: Callable[[float], None] = time.sleep):
        env = os.environ if env is None else env
        self.key = (env.get("STACKEXCHANGE_KEY") or "").strip() or None      # optional
        self.http, self.sleep = http, sleep

    def _get(self, path: str, params: dict, ns: str) -> str:
        return self.http.request("GET", f"{BASE}{path}", params={**params, "site": SITE},
                                 secret_params={"key": self.key} if self.key else None, namespace=ns)

    def search(self, query: str, pagesize: int = 8) -> list[dict]:
        txt = self._get("/search/advanced", {"q": query[:300], "order": "desc", "sort": "relevance",
                                              "pagesize": pagesize, "filter": "withbody", "answers": 1}, "se_search")
        return parse_questions(txt)

    def search_keywords(self, game: str, question_en: str, pagesize: int = 8, min_hits: int = 3) -> list[dict]:
        """/search/advanced ANDs every term, so a sentence returns nothing. Try '<game> + 6/4/3/2/1 keywords' (longest
        words kept), stop once >= min_hits questions are found; at most 5 requests, unique questions in order."""
        seen: dict[str, dict] = {}
        tried: set[str] = set()
        for k in (6, 4, 3, 2, 1):
            q = " ".join([game] + question_keywords(question_en, game, k))
            if q in tried:
                continue
            tried.add(q)
            for x in self.search(q, pagesize):
                seen.setdefault(x["question_id"], x)
            if len(seen) >= min_hits:
                break
        return list(seen.values())[:pagesize]

    def answers(self, question_ids: list[str]) -> list[dict]:
        if not question_ids:
            return []
        txt = self._get(f"/questions/{';'.join(question_ids)}/answers",
                        {"order": "desc", "sort": "votes", "pagesize": 100, "filter": "withbody"}, "se_answers")
        out, backoff = parse_answers(txt)
        if backoff:
            self.sleep(backoff)
        return out


def select_answers(answers: list[dict], min_score: int = 3, per_question: int = 2) -> list[dict]:
    """Accepted answers or score >= min_score; at most `per_question` per question, accepted first, then by score."""
    by_q: dict[str, list[dict]] = {}
    for a in answers:
        if a["body"] and (a["is_accepted"] or a["score"] >= min_score):
            by_q.setdefault(a["question_id"], []).append(a)
    out = []
    for lst in by_q.values():
        lst.sort(key=lambda a: (not a["is_accepted"], -a["score"]))
        out += lst[:per_question]
    return out


def answer_fragments(questions: list[dict], answers: list[dict], excluded=frozenset(),
                     max_words: int = 150) -> list[dict]:
    qmap = {q["question_id"]: q for q in questions}
    out = []
    for a in answers:
        q = qmap.get(a["question_id"])
        if q is None or a["question_id"] in excluded:
            continue
        for i, ch in enumerate(chunk_words(a["body"], max_words)):
            out.append({"source": "se", "ref": f"se-{a['question_id']}",
                        "frag_id": f"se-{a['question_id']}-{a['answer_id']}-{i}",
                        "thread_id": a["question_id"], "post_id": a["answer_id"], "author": a["author"],
                        "title": q["title"], "url": a["link"], "accepted": a["is_accepted"], "score": a["score"],
                        "license": LICENSE, "text": f"Question: {q['title']}\nAnswer: {ch}"})
    return out
