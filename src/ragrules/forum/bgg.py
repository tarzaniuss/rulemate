"""BoardGameGeek XML API 2: thread texts (GET /xmlapi2/thread?id=...) with a Bearer token.

BGG requires a registered application and an access token for XML API 2 (Authorization: Bearer <token>); site
pages are NOT downloaded (Cloudflare is not bypassed). Rate limit: BGG asks for roughly one request per few seconds;
the script defaults to 5 s. A 202 ("queued") or 429 answer is retried by HttpClient.
Only the `thread` call is needed (thread ids come from web search); forumlist/forum are not used.
Verify the current API terms on https://boardgamegeek.com/wiki/page/BGG_XML_API2 before a real run."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from ragrules.forum.common import HttpClient, chunk_words, html_to_text, require_env

BASE = "https://boardgamegeek.com/xmlapi2"
ENV = ["BGG_API_TOKEN"]


def parse_thread_xml(xml: str, thread_id: str | None = None) -> dict:
    """-> {thread_id, subject, articles:[{article_id, author, date, subject, text}]}. Raises ValueError on bad XML."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise ValueError(f"bad BGG XML: {e}") from e
    if root.tag != "thread":
        raise ValueError(f"unexpected root element {root.tag!r}")
    arts = []
    for a in root.iter("article"):
        body = html_to_text(a.findtext("body"))
        if not body:
            continue
        arts.append({"article_id": a.get("id", ""), "author": a.get("username", ""), "date": a.get("postdate", ""),
                     "subject": html_to_text(a.findtext("subject")), "text": body})
    return {"thread_id": root.get("id") or thread_id or "", "subject": html_to_text(root.findtext("subject")),
            "articles": arts}


class BggClient:
    def __init__(self, http: HttpClient, env=None):
        self.token = require_env(ENV, "BoardGameGeek XML API 2", env)["BGG_API_TOKEN"]
        self.http = http

    def thread(self, thread_id: str) -> dict:
        xml = self.http.request("GET", f"{BASE}/thread", params={"id": thread_id},
                                headers={"Authorization": f"Bearer {self.token}"}, namespace="bgg_thread")
        return parse_thread_xml(xml, thread_id)


def thread_fragments(thread: dict, max_articles: int = 40, max_words: int = 150) -> list[dict]:
    """Fragments of the first `max_articles` posts. Each: source, ref (id used in citations), url, author, text."""
    tid = thread["thread_id"]
    out = []
    for a in thread["articles"][:max_articles]:
        head = a["subject"] or thread["subject"]
        for i, ch in enumerate(chunk_words(a["text"], max_words)):
            out.append({"source": "bgg", "ref": f"bgg-{tid}", "frag_id": f"bgg-{tid}-{a['article_id']}-{i}",
                        "thread_id": tid, "post_id": a["article_id"], "author": a["author"], "date": a["date"],
                        "title": thread["subject"], "url": f"https://boardgamegeek.com/thread/{tid}",
                        "text": (f"{head}: " if head and i == 0 and head not in ch else "") + ch})
    return out
