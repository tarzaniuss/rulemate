"""Page text handling for the web fallback: cleaning, windows (paragraph aware, with page title + nearest heading),
domain policy (official publisher / community / other / blocked), game-match check."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from ragrules.textnorm import normalize

# Publisher / designer sites that host official FAQ, errata and rulebooks (label shown to the player: "publisher site").
OFFICIAL = (
    "catan.com", "catanstudio.com", "zmangames.com", "images-cdn.zmangames.com", "riograndegames.com", "czechgames.com",
    "hans-im-glueck.de", "stonemaiergames.com", "fryxgames.com", "capstone-games.com", "lookout-spiele.de",
    "fantasyflightgames.com", "asmodee.com", "asmodee.us", "asmodee-na.com", "ludofact.com", "cdn.1j1ju.com",
    "wizkids.com", "kosmos.de", "devir.com", "albi.cz", "mindok.cz", "geekach.com.ua", "lordofboards.com",
)
COMMUNITY = ("boardgamegeek.com", "boardgames.stackexchange.com", "reddit.com", "fandom.com", "wikidot.com",
             "dominionstrategy.com", "wiki.dominionstrategy.com", "wikipedia.org", "bgg.cc")
# Cannot give readable rule text through a text search (video/social/shops): excluded in the Tavily request.
BLOCKED = ("youtube.com", "youtu.be", "facebook.com", "instagram.com", "tiktok.com", "pinterest.com", "twitter.com",
           "x.com", "amazon.com", "amazon.de", "amazon.co.uk", "ebay.com", "walmart.com", "etsy.com", "aliexpress.com")
# Digital-version store pages and online platforms: their text describes the app, whose rules/contents differ from the
# physical game (found in research: Steam page of the Wingspan Asia app said the base game is required, the box does not).
# Dropped AFTER the search (keeps the Tavily request, hence the cache, unchanged).
DIGITAL = ("store.steampowered.com", "steampowered.com", "steamcommunity.com", "gog.com", "nintendo.com", "dekudeals.com",
           "apps.apple.com", "play.google.com", "epicgames.com", "boardgamearena.com", "tabletopia.com", "xbox.com",
           "playstation.com", "itch.io")


def domain_of(url: str) -> str:
    h = (urlparse(url or "").netloc or "").lower()
    return h[4:] if h.startswith("www.") else h


def _match(dom: str, group: tuple[str, ...]) -> bool:
    return any(dom == d or dom.endswith("." + d) for d in group)


def kind_of(url: str) -> str:
    d = domain_of(url)
    if _match(d, OFFICIAL):
        return "publisher"
    if _match(d, BLOCKED):
        return "blocked"
    if _match(d, DIGITAL):
        return "digital"
    if _match(d, COMMUNITY):
        return "community"
    return "other"


_IMG = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+")
_BOILER = re.compile(r"(cookie|privacy policy|terms of (use|service)|all rights reserved|subscribe to|newsletter|"
                     r"sign (in|up)|log ?in|add to cart|free shipping|copyright ©|skip to (main )?content)", re.I)


def clean_page(text: str, max_words: int = 6000) -> str:
    """Markdown/URL noise and navigation boilerplate removed; paragraphs kept (blank-line separated)."""
    if not text:
        return ""
    t = _IMG.sub(" ", text)
    t = _LINK.sub(r"\1", t)
    t = _URL.sub(" ", t)
    t = t.replace("\r", "")
    lines = [re.sub(r"[ \t\u00a0]+", " ", ln).strip() for ln in t.split("\n")]
    out: list[str] = []
    short: list[str] = []                  # buffer of consecutive short lines without sentence punctuation

    def flush_short():
        # menus come as runs of >= 3 short lines; a lone short line is a heading and stays
        if 0 < len(short) < 3:
            out.extend(short)
        short.clear()

    for ln in lines:
        ln = re.sub(r"^#{1,6}\s*", "", ln)
        if not ln:
            flush_short()
            if out and out[-1] != "":
                out.append("")
            continue
        nw = len(ln.split())
        if _BOILER.search(ln) and nw <= 14:
            continue
        if nw <= 3 and not re.search(r"[.!?:]$", ln):
            short.append(ln)
            continue
        flush_short()
        out.append(ln)
    flush_short()
    words = " ".join(out).split()
    if len(words) > max_words:
        keep, n = [], 0
        for ln in out:
            n += len(ln.split())
            if n > max_words:
                break
            keep.append(ln)
        out = keep
    return "\n".join(out).strip()


def _is_heading(ln: str) -> bool:
    nw = len(ln.split())
    return 0 < nw <= 12 and not re.search(r"[.!?]$", ln)


def make_windows(text: str, title: str = "", words: int = 220, overlap_words: int = 40) -> list[dict]:
    """Paragraph-aware windows of ~`words` words. Each window text starts with `title — heading` (context for the reader
    and the reranker). A window never cuts a sentence in the middle unless a single paragraph is longer than `words`."""
    paras, head = [], ""
    for blk in re.split(r"\n\s*\n|\n", text):
        blk = blk.strip()
        if not blk:
            continue
        if _is_heading(blk):
            head = blk
            continue
        paras.append((head, blk))
    wins: list[dict] = []
    cur: list[str] = []
    cur_head, n = "", 0

    def flush():
        nonlocal cur, n, cur_head
        if cur:
            body = " ".join(cur)
            lead = " — ".join(x for x in (title.strip(), cur_head) if x)
            wins.append({"text": (lead + ": " if lead else "") + body, "heading": cur_head})
        cur, n = [], 0

    for head, p in paras:
        pw = p.split()
        pieces = [p] if len(pw) <= words else _split_sentences(p, words)
        for piece in pieces:
            k = len(piece.split())
            if n and n + k > words:
                tail = " ".join(" ".join(cur).split()[-overlap_words:]) if overlap_words else ""
                flush()
                if tail:
                    cur, n = [tail], len(tail.split())
            if not cur:
                cur_head = head
            cur.append(piece)
            n += k
    flush()
    return wins


def _split_sentences(p: str, words: int) -> list[str]:
    sents = re.split(r"(?<=[.!?])\s+", p)
    out, cur, n = [], [], 0
    for s in sents:
        k = len(s.split())
        if cur and n + k > words:
            out.append(" ".join(cur))
            cur, n = [], 0
        if k > words:                      # very long sentence: hard split
            ws = s.split()
            for i in range(0, len(ws), words):
                out.append(" ".join(ws[i:i + words]))
            continue
        cur.append(s)
        n += k
    if cur:
        out.append(" ".join(cur))
    return out


def game_aliases(game: str) -> list[str]:
    g = normalize(game)
    al = {g}
    if g.startswith("a game of thrones"):
        al |= {"game of thrones", "a game of thrones"}
    if g == "terraforming mars":
        al.add("terraforming")
    return [a for a in al if a]


def mentions_game(game: str, *texts: str) -> bool:
    blob = " " + normalize(" ".join(t for t in texts if t)) + " "
    return any(f" {a} " in blob for a in game_aliases(game))
