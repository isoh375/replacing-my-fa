"""Recent headlines for the schemes that apply to a client.

Uses the public Google News RSS search feed, which needs no API key. Only the
scheme's generic search phrase is sent; nothing about the client leaves the app.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from calendar import timegm
from urllib.parse import quote_plus

import feedparser

FEED = "https://news.google.com/rss/search?q={query}+when:30d&hl=en-SG&gl=SG&ceid=SG:en"


@dataclass
class Headline:
    title: str
    source: str
    link: str
    published: datetime
    topic: str


def fetch(topic: str, query: str, limit: int = 4) -> list[Headline]:
    """Headlines from the past 30 days. Returns [] if the feed can't be reached."""
    try:
        feed = feedparser.parse(FEED.format(query=quote_plus(query + " Singapore")))
    except Exception:
        return []
    headlines = []
    for entry in feed.entries:
        published = entry.get("published_parsed")
        if not published:
            continue
        source = entry.get("source", {}).get("title", "")
        title = entry.get("title", "")
        if source and title.endswith(" - " + source):
            title = title[: -len(" - " + source)]
        headlines.append(Headline(
            title=title,
            source=source,
            link=entry.get("link", ""),
            published=datetime.fromtimestamp(timegm(published), tz=timezone.utc),
            topic=topic,
        ))
    headlines.sort(key=lambda h: h.published, reverse=True)
    return headlines[:limit]
