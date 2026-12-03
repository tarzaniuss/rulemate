"""Fake transport for RULESAPP_LLM=fake: no network, canned `app-answer-v1` JSON {answer, refusal, citations:[{doc,page,quote}]} citing the first context fragment
(`[doc=<id> page=<n>] text` lines in the user message, see qa/generation.py).
Minimal version; extended later (S2)."""
from __future__ import annotations

import json
import re

from ragrules.llm.router import TransportResult


def _first_fragment(messages: list[dict]) -> dict:
    text = "\n".join(m["content"] for m in messages if isinstance(m.get("content"), str))
    # fragments are expected as "[doc=<id> page=<n>] <text>" lines; fall back to a placeholder
    m = re.search(r"\[(?:doc(?:ument)?[_ ]?(?:id)?=)?([^\s\]]+)[ ,]+page=(\d+)\]\s*(.+)", text)
    if m:
        return {"doc": m.group(1), "page": int(m.group(2)), "quote": m.group(3).strip()[:200]}
    return {"doc": "doc", "page": 1, "quote": text.strip()[-120:] or "n/a"}


def _overview(messages: list[dict]) -> dict:
    """Canned OverviewContent-like JSON: one paragraph per first fragments (up to 5); players/duration/age null."""
    text = "\n".join(m["content"] for m in messages if isinstance(m.get("content"), str))
    frs = re.findall(r"\[doc=([^\s\]]+) page=(\d+)\]\s*(.+)", text)[:5]
    heads = ["Goal of the game", "End of the game", "Turn structure", "What a newcomer must know", "Other rules"]
    paras = [{"heading": heads[i], "text": f"(fake) {t.strip()[:120]}", "document_id": d, "page": int(p),
              "quote": " ".join(t.split()[:10]) if i != 1 else "invented phrase that is not in any excerpt",
              "quote_translation": "(fake uk) " + " ".join(t.split()[:10])}
             for i, (d, p, t) in enumerate(frs)]
    while len(paras) < 5:
        paras.append({"heading": heads[len(paras)], "text": "(fake) no source", "document_id": None, "page": None, "quote": None})
    return {"paragraphs": paras, "players": None, "duration": None, "age": None}


def _checklist(messages: list[dict]) -> dict:
    """Canned checklist: one step per fragment (up to 8) + one step with a page that was NOT sent (must be dropped)."""
    text = "\n".join(m["content"] for m in messages if isinstance(m.get("content"), str))
    frs = re.findall(r"\[doc=([^\s\]]+) page=(\d+)\]\s*(.+)", text)[:8]
    items = [{"text": f"(fake) {t.strip()[:80]}", "document_id": d, "page": int(p),
              "quote": " ".join(t.split()[:10]) if i != 1 else "invented phrase that is not in any excerpt",
              "quote_translation": "(fake uk) " + " ".join(t.split()[:10])}
             for i, (d, p, t) in enumerate(frs)]
    d0 = frs[0][0] if frs else "doc"
    items.append({"text": "(fake) unsupported step", "document_id": d0, "page": 999})
    return {"items": items}


def _quiz(messages: list[dict]) -> dict:
    """Canned quiz: one question per first fragments (up to 6); quote = the first words of the fragment text. The question
    text carries tokens of its page, so that calls over different fragments give different (non-duplicate) questions."""
    text = "\n".join(m["content"] for m in messages if isinstance(m.get("content"), str))
    frs = re.findall(r"\[doc=([^\s\]]+) page=(\d+)\]\s*(.+)", text)[:6]
    qs = [{"question": f"(fake) Question {i + 1} {' '.join(f'w{p}{i}{k}' for k in 'abcd')}?", "options": ["A", "B", "C", "D"], "correct_index": i % 4,
           "explanation": "(fake)", "document_id": d, "page": int(p), "quote": " ".join(t.split()[:12]),
           "quote_translation": "(fake uk) " + " ".join(t.split()[:12])}
          for i, (d, p, t) in enumerate(frs)]
    return {"questions": qs}


def _plan(messages: list[dict]) -> dict:
    """Deterministic planner reply (qa/planner.py): type by keywords, queries = the question and its first words."""
    user = str(messages[-1].get("content", ""))
    q = user.rsplit("Last question:", 1)[-1].strip()
    ql = q.lower()
    term = re.match(r"^(?:що таке|what is(?: an?| the)?|co to jest)\s+(.+?)\s*\??$", ql)
    if term:
        typ = "term"
    elif re.search(r"glossary|terminology|game terms|key terms|ігров\w* термін|термін(и|ів)", ql):
        typ = "terms_overview"
    elif re.search(r"how to play|how do i play|explain the game|як грати|розкажи про гру|правила гри", ql):
        typ = "general"
    elif re.search(r"set ?up|підготов", ql):
        typ = "setup"
    elif re.search(r"my turn|свій хід|phases", ql):
        typ = "turn"
    else:
        typ = "specific"
    ids = re.findall(r"^- (\S+) \| (.*?) \| ", user, re.M)
    named = [i for i, t in ids if len(t) > 3 and t.lower() in ql]
    queries = (["goal of the game", "setup", "turn actions", "end of the game"] if typ == "general"
               else [q, " ".join(q.split()[:4]) or q])
    return {"standalone_question": q, "type": typ, "term": term.group(1) if term else None,
            "queries": queries, "documents": named,
            "meta_facts": bool(re.search(r"how many players|how long|playing time|minimum age|скільки (?:гравців|триває|часу)|вік", ql)),
            "dispute": bool(re.search(r"\b(says|каже)\b.*\b(says|каже)\b", ql))}


def fake_transport(provider, model, messages, max_completion_tokens, temperature,
                   reasoning_effort, response_format) -> TransportResult:
    if "You plan the search for a board game rules chat" in str(messages[0].get("content", "")):
        text = json.dumps(_plan(messages), ensure_ascii=False)
        return TransportResult(text=text, prompt_tokens=sum(len(str(m.get("content", ""))) for m in messages) // 4,
                               completion_tokens=len(text) // 4, finish_reason="stop")
    if "'About the game'" in str(messages[0].get("content", "")):
        text = json.dumps(_overview(messages), ensure_ascii=False)
        return TransportResult(text=text, prompt_tokens=sum(len(str(m.get("content", ""))) for m in messages) // 4,
                               completion_tokens=len(text) // 4, finish_reason="stop")
    if "SETUP CHECKLIST" in str(messages[0].get("content", "")):
        text = json.dumps(_checklist(messages), ensure_ascii=False)
        return TransportResult(text=text, prompt_tokens=sum(len(str(m.get("content", ""))) for m in messages) // 4,
                               completion_tokens=len(text) // 4, finish_reason="stop")
    if "multiple-choice QUIZ" in str(messages[0].get("content", "")):
        text = json.dumps(_quiz(messages), ensure_ascii=False)
        return TransportResult(text=text, prompt_tokens=sum(len(str(m.get("content", ""))) for m in messages) // 4,
                               completion_tokens=len(text) // 4, finish_reason="stop")
    if '"search_terms"' in str(messages[0].get("content", "")):
        text = json.dumps({"search_terms": ["fake variant"]})
        return TransportResult(text=text, prompt_tokens=50, completion_tokens=10, finish_reason="stop")
    sysmsg = str(messages[0].get("content", ""))
    if "You suggest follow-up questions" in sysmsg:     # follow-up chips: three fixed questions
        text = json.dumps({"questions": ["Що буде, якщо карти закінчаться?", "1. Скільки карт можна тримати?",
                                         "Чи можна обміняти карти?", "Що ще?"]}, ensure_ascii=False)
        return TransportResult(text=text, prompt_tokens=200, completion_tokens=len(text) // 4, finish_reason="stop")
    if "You translate quotes from board game rules" in sysmsg:      # added-citation translation: prefix + the quote
        qs = json.JSONDecoder().raw_decode(str(messages[-1].get("content", "")))[0].get("quotes", [])
        text = json.dumps({"translations": ["(fake translation) " + q for q in qs]}, ensure_ascii=False)
        return TransportResult(text=text, prompt_tokens=100, completion_tokens=len(text) // 4, finish_reason="stop")
    if "You edit an answer about board game rules" in sysmsg:      # two-stage rewrite: echo the draft
        d = re.search(r"DRAFT ANSWER:\n(.*?)\n\nVERIFIED QUOTES:", str(messages[-1].get("content", "")), re.S)
        text = json.dumps({"answer": d.group(1) if d else ""}, ensure_ascii=False)
        return TransportResult(text=text, prompt_tokens=100, completion_tokens=len(text) // 4, finish_reason="stop")
    if "about_this_game" in sysmsg:                  # web guard: everything is on topic except the World Series
        off = "world series" in str(messages[-1].get("content", "")).lower()
        text = json.dumps({"about_this_game": not off, "topic": "baseball" if off else "game rules"})
        return TransportResult(text=text, prompt_tokens=60, completion_tokens=10, finish_reason="stop")
    if "numbered web excerpts" in sysmsg:           # web fallback answer (STATUS/ANSWER/SOURCES format)
        m = re.search(r"\[1\][^\n]*\n(.+)", str(messages[-1].get("content", "")))
        words = (m.group(1).split() if m else [])[:12]
        if words:
            text = "STATUS: answered\nANSWER: (fake web) " + " ".join(words) + "\nSOURCES:\n1 | " + " ".join(words)
        else:
            text = "STATUS: no_answer\nANSWER: (fake web) nothing found\nSOURCES:"
        return TransportResult(text=text, prompt_tokens=sum(len(str(m_.get("content", ""))) for m_ in messages) // 4,
                               completion_tokens=len(text) // 4, finish_reason="stop")
    if "into web search queries" in sysmsg:
        text = json.dumps({"queries": ["fake web query one", "fake web query two"]})
        return TransportResult(text=text, prompt_tokens=50, completion_tokens=10, finish_reason="stop")
    if "into one short English search query" in sysmsg:
        return TransportResult(text="fake english query", prompt_tokens=50, completion_tokens=5, finish_reason="stop")
    c = _first_fragment(messages)
    # the fake "translation" is the quote itself with a prefix: numbers and names are preserved (check passes)
    c = dict(c, quote_translation="(fake translation) " + c["quote"])
    body = {"answer": f"(fake) {c['quote']}", "refusal": False, "citations": [c]}
    if "16. DISPUTE." in sysmsg:                     # dispute mode: the first side is right, the second is not
        body = {"dispute": {"positions": [{"who": "A", "claim": "(fake) first claim", "verdict": "right"},
                                          {"who": "B", "claim": "(fake) second claim", "verdict": "wrong"}]}, **body}
    text = json.dumps(body, ensure_ascii=False)
    return TransportResult(text=text, prompt_tokens=sum(len(str(m.get("content", ""))) for m in messages) // 4,
                           completion_tokens=len(text) // 4, finish_reason="stop")
