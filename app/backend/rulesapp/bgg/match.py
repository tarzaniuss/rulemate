"""Pure functions: title cleaning, BGG XML parsing, signals against OUR rulebook text, scoring, the auto/review decision.

No network, no DB. Decision (auto): name matches AND canonical (most-rated same-name candidate, >= 5x the next) AND no
strong contradiction AND >= 1 independent corroboration (credits | semantic | strict numeric); uploaded games need >= 2."""
from __future__ import annotations

import html
import re
import unicodedata
import xml.etree.ElementTree as ET

DESC_MAX = 2000
_NOISE_PHRASES = [r"colors? rule", r"game rules?", r"rule ?book", r"rules?", r"instructions?", r"manual",
                  r"mattel", r"hasbro", r"ravensburger", r"asmodee", r"fantasy flight( games)?", r"z[- ]?man( games)?",
                  r"stonemaier( games)?", r"rio grande( games)?", r"english", r"pdf", r"v\d+(\.\d+)*"]
_NOISE = re.compile(r"(?<![a-z0-9])(?:" + "|".join(_NOISE_PHRASES) + r")(?![a-z0-9])")


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def norm_name(s: str) -> str:
    """Case/punctuation/accent-insensitive, leading article dropped, '&' -> 'and'."""
    t = _fold(html.unescape(s or "")).lower().replace("&", " and ")
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    return re.sub(r"^(the|a|an) ", "", t)


def clean_title(title: str) -> str:
    """'Rules UNO Colors Rule Mattel' -> 'uno'; 'Catan Rulebook' -> 'catan'."""
    t = re.sub(r"[^a-z0-9]+", " ", _fold(title or "").lower())
    t = re.sub(r"\s+", " ", _NOISE.sub(" ", t)).strip()
    return t or norm_name(title)


# ---------------- BGG XML ----------------

def _int(v) -> int | None:
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        return None
    return n or None


def parse_search_xml(xml: str) -> list[dict]:
    root = ET.fromstring(xml)
    out = []
    for it in root.iter("item"):
        nm = it.find("name")
        yr = it.find("yearpublished")
        out.append({"id": int(it.get("id")), "name": nm.get("value") if nm is not None else "",
                    "year": _int(yr.get("value")) if yr is not None else None})
    return out


def parse_thing_xml(xml: str) -> list[dict]:
    """-> [{id, name, names[], year, min_players, max_players, playing_time, min_age, thumbnail, image, description,
    expansion, designers[], publishers[], usersrated, rank}] ; numeric 0 -> None; stats only with stats=1."""
    root = ET.fromstring(xml)
    out = []
    for it in root.iter("item"):
        names = [(n.get("value") or "") for n in it.findall("name")]
        prim = next((n.get("value") for n in it.findall("name") if n.get("type") == "primary"),
                    names[0] if names else "")

        def val(tag, it=it):
            e = it.find(tag)
            return _int(e.get("value")) if e is not None else None

        def links(t, it=it):
            return [html.unescape(x.get("value") or "") for x in it.findall("link") if x.get("type") == t]
        desc = html.unescape(it.findtext("description") or "")
        desc = re.sub(r"<[^>]+>", " ", html.unescape(desc))
        desc = re.sub(r"\s+", " ", desc).strip()
        if len(desc) > DESC_MAX:
            desc = desc[:DESC_MAX - 1].rstrip() + "…"
        ur = it.find("statistics/ratings/usersrated")
        rank = next((_int(r.get("value")) for r in it.findall("statistics/ratings/ranks/rank")
                     if r.get("name") == "boardgame"), None)
        out.append({"id": int(it.get("id")), "name": prim, "names": names, "year": val("yearpublished"),
                    "min_players": val("minplayers"), "max_players": val("maxplayers"),
                    "playing_time": val("playingtime"), "min_age": val("minage"),
                    "thumbnail": (it.findtext("thumbnail") or "").strip() or None,
                    "image": (it.findtext("image") or "").strip() or None, "description": desc,
                    "expansion": it.get("type") == "boardgameexpansion",
                    "designers": links("boardgamedesigner"), "publishers": links("boardgamepublisher"),
                    "usersrated": (_int(ur.get("value")) or 0) if ur is not None else None, "rank": rank})
    return out


# ---------------- signals computed against OUR rulebook text ----------------
SEM_THRESHOLD = 0.65          # calibrated by scripts/bgg_calibrate.py (reports/system/bgg_calibration.md)
CANON_RATIO = 5.0
HEAD_PAGES = 6
STRICT_PAGES = 3
TAIL_PAGES = 3                 # credits / (c) / 'ages' usually sit in the last pages

_RANGE = re.compile(r"\b(\d{1,2})\s*(?:-|–|—|to)\s*(\d{1,2})\s+players\b", re.I)
_AGES = [re.compile(r"\bages?\s*:?\s*(\d{1,2})\s*(?:\+|and\s+up|and\s+older|or\s+older|years)", re.I),
         re.compile(r"\b(\d{1,2})\s*\+\s*(?:years|yrs)", re.I),
         re.compile(r"\b(\d{1,2})\s*(?:years?|yrs?)\s*(?:old\s*)?(?:and\s+up|and\s+older|or\s+older|\+)", re.I)]
_COPY = re.compile(r"(?:©|\(c\)|copyright)([^\n]{0,60})", re.I)
_YR = re.compile(r"\b((?:19|20)\d{2})\b")
_GENERIC_PUB = {"self published", "web published", "unpublished", "public domain", "unknown", "uncredited"}
_PUB_SUFFIX = {"games", "game", "publishing", "publishers", "publisher", "editions", "edition", "studio", "studios",
               "inc", "llc", "ltd", "gmbh", "verlag", "co", "company", "entertainment", "international"}


def _flat(s: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", _fold(html.unescape(s or "")).lower()).strip() + " "


def split_rule_text(chunks: list[tuple[list[int], str]], total_pages: int | None) -> dict[str, str]:
    """chunks = [(pages, text)] of the base document -> {'head': pages<=6 + last 3 pages, 'tail': last 3 pages, 'strict': pages<=3 + last 3 pages,
    'book': whole text in page order (the caller cuts ~1500 words)}."""
    ch = sorted(((min(p) if p else 9999, t) for p, t in chunks), key=lambda x: x[0])
    last = total_pages or max((a for a, _ in ch if a != 9999), default=0)
    def in_tail(a):
        return a != 9999 and a > last - TAIL_PAGES
    return {"head": "\n".join(t for a, t in ch if a <= HEAD_PAGES or in_tail(a)),
            "tail": "\n".join(t for a, t in ch if in_tail(a)),
            "strict": "\n".join(t for a, t in ch if a <= STRICT_PAGES or in_tail(a)),
            "book": "\n".join(t for _, t in ch)}


def strict_numbers(text: str) -> dict[str, list]:
    """Only unambiguous patterns ('2-4 players', '2 to 5 players', 'ages 8+', '10+ years', 'age 8 and up')."""
    players = sorted({(int(a), int(b)) for a, b in _RANGE.findall(text or "") if 1 <= int(a) < int(b) <= 12})
    ages = set()
    for rx in _AGES:
        ages.update(int(g) for g in rx.findall(text or "") if 3 <= int(g) <= 18)
    return {"players": [list(p) for p in players], "ages": sorted(ages)}


def copyright_years(text: str) -> list[int]:
    return sorted({int(y) for m_ in _COPY.finditer(text or "") for y in _YR.findall(m_.group(1))})


def _players_check(sig: list, lo, hi) -> str | None:
    if not sig or lo is None or hi is None:
        return None
    if any(b == hi and lo <= a <= b for a, b in sig):
        return "agree"                     # stated range inside BGG's with the same maximum (solo mode tolerated)
    if len(sig) == 1 and (sig[0][1] < lo or sig[0][0] > hi):
        return "contradict"                # a single stated range that does not overlap BGG's
    return None


def _age_check(ages: list, min_age) -> str | None:
    if not ages or min_age is None:
        return None
    if any(abs(a - min_age) <= 1 for a in ages):
        return "agree"
    if len(ages) == 1 and abs(ages[0] - min_age) >= 4:
        return "contradict"
    return None


def year_check(years: list[int], year) -> str | None:
    """consistent if any (c) year >= game year; contradiction only if every (c) year < game year - 1."""
    if not years or year is None:
        return None
    if any(y >= year for y in years):
        return "agree"
    if all(y < year - 1 for y in years):
        return "contradict"
    return None


def credits_found(thing: dict, text: str) -> list[str]:
    """BGG designer surnames / publisher names found as whole words in our text (accent/case-insensitive)."""
    flat = _flat(text)
    found = []
    for d in thing.get("designers") or []:
        toks = re.sub(r"[^a-z0-9 ]+", " ", _fold(d).lower()).split()
        if toks and "uncredited" not in toks and len(toks[-1]) >= 4 and f" {toks[-1]} " in flat:
            found.append("designer:" + d)
    for p in thing.get("publishers") or []:
        toks = re.sub(r"[^a-z0-9 ]+", " ", _fold(p).lower()).split()
        if " ".join(toks) in _GENERIC_PUB:
            continue
        while len(toks) > 1 and toks[-1] in _PUB_SUFFIX:
            toks.pop()
        name = " ".join(toks)
        if len(name) >= 4 and f" {name} " in flat:
            found.append("publisher:" + p)
    return found


def name_match(ours: str, cand_names: list[str], primary: str) -> str:
    """'exact' (primary name equals), 'alt' (an alternate name equals), 'weak' (token overlap), 'none'."""
    o, n = clean_title(ours), norm_name(ours)
    if o == norm_name(primary) or n == norm_name(primary):
        return "exact"
    if any(o == norm_name(x) or n == norm_name(x) for x in cand_names):
        return "alt"
    ot, ct = set(o.split()), set(norm_name(primary).split())
    if ot and ct and (ot <= ct or ct <= ot) and len(ot & ct) / len(ot | ct) >= 0.5:
        return "weak"
    return "none"


def score_candidate(ours: str, thing: dict, ctx: dict) -> dict:
    """ctx = {'head': str, 'strict': str, 'sem': {bgg_id: cosine}}: signals of one candidate against our text."""
    nm = name_match(ours, thing.get("names") or [thing["name"]], thing["name"])
    st = strict_numbers(ctx.get("strict", ""))
    cr = credits_found(thing, ctx.get("head", ""))
    cy = copyright_years(ctx.get("head", ""))
    sem = (ctx.get("sem") or {}).get(thing["id"])
    checks = {"players": _players_check(st["players"], thing.get("min_players"), thing.get("max_players")),
              "min_age": _age_check(st["ages"], thing.get("min_age")),
              "year": year_check(cy, thing.get("year"))}
    corr = []
    cr_end = credits_found(thing, ctx.get("tail", ""))
    if cr:
        corr.append("credits_end" if cr_end else "credits")   # end-of-document credits: strongest
    if sem is not None and sem >= SEM_THRESHOLD:
        corr.append("semantic")
    if "agree" in (checks["players"], checks["min_age"]):
        corr.append("numeric")
    return {"id": thing["id"], "name": thing["name"], "year": thing.get("year"),
            "min_players": thing.get("min_players"), "max_players": thing.get("max_players"),
            "playing_time": thing.get("playing_time"), "min_age": thing.get("min_age"),
            "thumbnail": thing.get("thumbnail"), "usersrated": thing.get("usersrated"), "rank": thing.get("rank"),
            "name_match": nm, "credits": cr, "credits_end": cr_end, "semantic": None if sem is None else round(float(sem), 3),
            "strict": st, "copyright_years": cy, "checks": {k: v for k, v in checks.items() if v},
            "corroborations": corr, "agreed": corr, "contradicted": [k for k, v in checks.items() if v == "contradict"]}


def decide(ours: str, things: list[dict], ctx: dict, is_custom: bool = False) -> dict:
    """-> {status: auto|review|no_match, best, candidates, reason, confidence, canonical}. Expansions are ignored."""
    cands = [score_candidate(ours, t, ctx) for t in things if not t.get("expansion")]
    cands.sort(key=lambda c: (c["name_match"] not in ("exact", "alt"), -(c["usersrated"] or 0)))
    named = [c for c in cands if c["name_match"] in ("exact", "alt")]

    def out(status, best, reason, canon=None):
        conf = 0.0
        if best:
            w = sum(2 if c == "credits_end" else 1 for c in best["corroborations"])
            conf = 0.4 + (0.2 if canon else 0) + 0.12 * min(w, 4) - 0.3 * len(best["contradicted"])
        return {"status": status, "best": best, "candidates": cands, "reason": reason,
                "confidence": round(max(0.0, min(1.0, conf)), 3), "canonical": canon}
    if not named:
        return out("no_match", None, "no candidate with the same name" if cands else "no candidates")
    top = named[0]
    nxt = (named[1]["usersrated"] or 0) if len(named) > 1 else 0
    canon = len(named) == 1 or (top["usersrated"] or 0) >= CANON_RATIO * max(nxt, 1)
    if not canon:
        return out("review", top, "several same-name candidates, none clearly canonical", canon)
    if top["contradicted"]:
        return out("review", top, "strong contradiction: " + ",".join(top["contradicted"]), canon)
    need = 2 if is_custom else 1
    weight = sum(2 if c == "credits_end" else 1 for c in top["corroborations"])   # end-of-document credits count double
    if weight < need:
        return out("review", top, f"only {len(top['corroborations'])} independent corroboration(s), need {need}", canon)
    return out("auto", top, "name + canonical + " + "+".join(top["corroborations"]), canon)
