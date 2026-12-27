"""News channels: ideas and scripts researched on the web, with dated links a person can check."""

from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import urlparse

from pydantic import BaseModel, Field

FRESH_DAYS = 7


class Link(BaseModel):
    title: str
    url: str
    date: str = Field(description="Publication date as YYYY-MM-DD, as shown on the page.")


def clean(links: list[Link]) -> list[dict]:
    """Ordinary web addresses only: these are shown as clickable links."""
    out = {}
    for link in links:
        parts = urlparse(link.url.strip())
        if parts.scheme in ("http", "https") and parts.netloc:
            out[link.url.strip()] = {"title": link.title[:200], "url": link.url.strip(), "date": link.date[:10]}
    return list(out.values())[:8]


def fresh(links: list[dict], today: date) -> bool:
    """Whether any source is from the last few days. Undated or old ones do not count."""
    for link in links:
        try:
            age = today - date.fromisoformat(link["date"])
        except ValueError:
            continue
        if timedelta(days=-1) <= age <= timedelta(days=FRESH_DAYS):
            return True
    return False
