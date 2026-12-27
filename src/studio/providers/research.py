"""Background facts and trending topics from free public sources.

The approach (ground scripts in Wikipedia, feed trends to ideation) is inspired by the MIT-licensed
github.com/raunakpatil/youtube-agentic-ai-studio. Failures here never stop a video: it is just less informed.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta

import httpx

log = logging.getLogger(__name__)
AGENT = {"User-Agent": "faceless-studio/0.1"}
WIKI = "https://en.wikipedia.org"
SKIP = ("Main_Page", "Special:", "Wikipedia:", "Portal:", "File:", "Deaths_in_")


STOP = set(
    "a an and are as at be but by can did do does for from had has have how in into is it its of on or so than that "
    "the their them then there these they this to was we were what when where which who why will with you your "
    "actually ever every first most never nobody one really secret story truth reason thing things".split()
)


def _keywords(text: str) -> list[str]:
    return [w for w in dict.fromkeys(re.findall(r"[^\W_]{3,}", text.lower())) if w not in STOP]


def _extracts(**query) -> list[dict]:
    params = {
        "action": "query",
        "format": "json",
        "prop": "extracts|info|pageprops",
        "exintro": 1,
        "explaintext": 1,
        "exlimit": "max",
        "inprop": "url",
        "redirects": 1,
        **query,
    }
    reply = httpx.get(f"{WIKI}/w/api.php", params=params, headers=AGENT, timeout=12)
    reply.raise_for_status()
    pages = reply.json().get("query", {}).get("pages", {}).values()
    return [
        {"title": x["title"], "url": x["fullurl"], "text": x["extract"][:2500]}
        for x in sorted(pages, key=lambda x: x.get("index", 99))
        if x.get("extract", "").strip() and "disambiguation" not in x.get("pageprops", {})
    ]


def background(topic: str, subject: str = "", limit: int = 3) -> list[dict]:
    """[{title, url, text}] from the subject's own article plus closely related ones."""
    words = _keywords(topic)[:10]
    found: list[dict] = []
    try:
        # Without a named subject, capitalised words inside the title are the best guess ("Why Venus ...").
        names = [subject] if subject else re.findall(r"(?<=\s)[A-Z][\w-]{2,}", topic)[:3]
        if names:
            found += _extracts(titles="|".join(names))
        if words and not found:
            for page in _extracts(generator="search", gsrsearch=" OR ".join(words), gsrlimit=10):
                # Search always returns something. Unrelated background is worse than none.
                if set(_keywords(page["title"])) & set(words) and page["url"] not in {x["url"] for x in found}:
                    found.append(page)
    except (httpx.HTTPError, ValueError, KeyError) as e:
        log.warning("Background research failed for %r: %s", topic, e)
    return found[:limit]


def _most_read() -> list[str]:
    day = datetime.now(UTC) - timedelta(days=1)
    reply = httpx.get(f"{WIKI}/api/rest_v1/feed/featured/{day:%Y/%m/%d}", headers=AGENT, timeout=12)
    reply.raise_for_status()
    articles = reply.json().get("mostread", {}).get("articles", [])
    return [f"{a['normalizedtitle']}: {a.get('description', '')}" for a in articles if not a["title"].startswith(SKIP)][
        :20
    ]


def _hacker_news() -> list[str]:
    params = {"tags": "front_page", "hitsPerPage": 15}
    reply = httpx.get("https://hn.algolia.com/api/v1/search", params=params, headers=AGENT, timeout=12)
    reply.raise_for_status()
    return [x["title"] for x in reply.json()["hits"] if x.get("title")]


def headlines() -> list[str]:
    found: list[str] = []
    for source in (_most_read, _hacker_news):
        try:
            found += source()
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("Trends source %s failed: %s", source.__name__, e)
    return found
