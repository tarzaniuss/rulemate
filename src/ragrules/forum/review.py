"""Blind review sheet for Vadym (annotations/forum_review.md) + hidden key, and the sheet parser.

One block per triggered question; identical answers (same context) are shown once. Letters are assigned in a random
order (seeded by question id) so the configuration cannot be guessed from the position. Ratings are written by hand
after `**Оцінка X:**`; allowed words: корисно | по темі | хибно (or 1 | 2 | 3)."""
from __future__ import annotations

import hashlib
import json
import random
import re

LABELS = {"useful": "корисно", "ontopic": "по темі, але не відповідає", "harmful": "хибно або шкідливо"}
RATING_RE = re.compile(r"^\*\*Оцінка\s+([A-D]):\*\*[ \t]*(.*?)\s*$", re.M)
SRC_NAME = {"pdf": "PDF правил", "bgg": "форум BoardGameGeek", "se": "Stack Exchange"}


def parse_rating(s: str) -> str | None:
    t = (s or "").strip().lower().strip("*_ .")
    if not t:
        return None
    if t.startswith(("1", "кор", "useful")):
        return "useful"
    if t.startswith(("2", "по т", "по-т", "ontopic", "on-topic")):
        return "ontopic"
    if t.startswith(("3", "хиб", "harm")):
        return "harmful"
    return None


def unique_answers(rec: dict) -> list[tuple[str, dict, list[str]]]:
    """[(first config name, config record, [all configs with this answer])] for a triggered question."""
    groups: dict[str, list[str]] = {}
    for name, c in rec["configs"].items():
        groups.setdefault(c.get("same_as", name), []).append(name)
    return [(k, rec["configs"][k], v) for k, v in groups.items()]


def _source_line(cit: dict, links: dict | None = None) -> str:
    """Source label comes from the fragment that confirmed the quote (source_ref), never from the model's `doc`."""
    ver = "цитата є в наданому тексті" if cit["verified"] else "цитати НЕМАЄ в наданому тексті"
    ref = cit.get("source_ref") or "не підтверджено"
    return f"- «{cit['quote']}» — {ref} ({ver})"


PDF_CHECK_UK = {"present": "існує", "absent": "не існує", "ambiguous": "двозначна",
                "unchecked": "не перевірялась анотатором"}


def pdf_note_line(check: tuple | None) -> str | None:
    """'**Відповідь у PDF правил:** не існує (note)' from (pdf_check, pdf_check_note); None if unknown."""
    if not check or check[0] not in PDF_CHECK_UK:
        return None
    line = f"**Відповідь у PDF правил:** {PDF_CHECK_UK[check[0]]}"
    return line + (f" ({check[1]})" if check[1] else "")


def build_review(records: list[dict], questions: dict, seed: int = 0, checks: dict | None = None) -> tuple[str, dict]:
    lines = ["# Оцінювання відповідей форум-експерименту", "",
             "Для кожного питання нижче кілька відповідей (порядок випадковий, звідки яка — не вказано). "
             "Поряд з кожною є рядок `**Оцінка X:**` — допиши після двокрапки одне з трьох:", "",
             "- `корисно` — відповідь правильна й допомагає гравцю;",
             "- `по темі` — по темі, але не відповідає на питання (або відмова);",
             "- `хибно` — неправильна або шкідлива (вводить в оману).", "",
             "Оцінюй саму відповідь за змістом (еталон анотатора розгорни під питанням). Цитати форумів — короткі "
             "витяги; автор і посилання вказані (форум — неофіційна думка гравців).", ""]
    key: dict = {"seed": seed, "questions": {}}
    n = 0
    for rec in records:
        if not rec.get("triggered"):
            continue
        n += 1
        q = questions[rec["question_id"]]
        uniq = unique_answers(rec)
        rnd = random.Random(int(hashlib.sha1(f"{seed}:{rec['question_id']}".encode()).hexdigest(), 16))
        order = list(range(len(uniq)))
        rnd.shuffle(order)
        links = {}
        for _, c, _ in uniq:
            for f in c.get("forum_fragments", []):
                links[f"{f['source']}-{f['thread_id']}"] = {"url": f["url"], "author": f["author"]}
        lines += [f"## {n}. {q.game} ({q.language.upper()}) — `{q.id}`", "", f"**Питання:** {q.text}", ""]
        note = pdf_note_line((checks or {}).get(q.id))
        if note:
            lines += [note, ""]
        lines += [
                  f"<details><summary>Еталон анотатора</summary>\n\n{q.reference_answer}\n\n</details>", ""]
        kq = {}
        for letter, idx in zip("ABCD", order):
            first, c, cfgs = uniq[idx]
            kq[letter] = cfgs
            lines += [f"### Відповідь {letter}", "", c["answer"].strip(), ""]
            if c["citations"]:
                lines += ["Цитати:"] + [_source_line(x, links) for x in c["citations"]] + [""]
            lines += [f"**Оцінка {letter}:** ", ""]
        key["questions"][rec["question_id"]] = kq
    lines.insert(0, f"<!-- forum_review: {n} questions -->")
    return "\n".join(lines) + "\n", key


def parse_review(md: str) -> dict[str, dict[str, str | None]]:
    """-> {question_number_block: {letter: rating or None}} keyed by the question id found in the block header."""
    out: dict[str, dict[str, str | None]] = {}
    for blk in re.split(r"^## ", md, flags=re.M)[1:]:
        m = re.search(r"`([^`]+)`", blk.splitlines()[0])
        if not m:
            continue
        out[m.group(1)] = {lt: parse_rating(v) for lt, v in RATING_RE.findall(blk)}
    return out


def dump_key(key: dict) -> str:
    return json.dumps(key, ensure_ascii=False, indent=1)


def raw_ratings(md: str) -> dict[tuple[str, str], str]:
    """{(question id, letter): raw text written after '**Оцінка X:**'} for non-empty fields."""
    out = {}
    for blk in re.split(r"^## ", md, flags=re.M)[1:]:
        m = re.search(r"`([^`]+)`", blk.splitlines()[0])
        if m:
            for lt, v in RATING_RE.findall(blk):
                if v.strip():
                    out[(m.group(1), lt)] = v
    return out


def migrate_ratings(old_md: str, new_md: str) -> tuple[str, int]:
    """Copy the filled rating fields of the old sheet into the new one (same question ids and letters)."""
    old = raw_ratings(old_md)
    n = 0
    blocks = re.split(r"(?m)^(?=## )", new_md)
    for i, blk in enumerate(blocks):
        m = re.match(r"## .*?`([^`]+)`", blk)
        if not m:
            continue

        def sub(mm, qid=m.group(1)):
            nonlocal n
            v = old.get((qid, mm.group(1)))
            if v is None:
                return mm.group(0)
            n += 1
            return f"**Оцінка {mm.group(1)}:** {v}"
        blocks[i] = re.sub(r"^\*\*Оцінка ([A-D]):\*\*[ 	]*.*?$", sub, blk, flags=re.M)
    return "".join(blocks), n
