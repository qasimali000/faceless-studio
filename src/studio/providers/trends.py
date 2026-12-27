"""What is working on the Instagram accounts a channel watches."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from statistics import median

from ..domain.errors import StudioError
from ..publishing import instagram

log = logging.getLogger(__name__)
RECENT = timedelta(days=14)


def _strength(post: dict) -> int:
    return post.get("view_count") or (post.get("like_count") or 0) + 3 * (post.get("comments_count") or 0)


def standouts(account: str, posts: list[dict], now: datetime) -> list[tuple[float, str]]:
    """Recent posts scored against what is normal for that account, so small accounts count too."""
    usual = median([_strength(p) for p in posts] or [0]) or 1
    out = []
    for post in posts:
        try:
            age = now - datetime.strptime(post["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        except (KeyError, ValueError):
            continue
        caption = " ".join(str(post.get("caption") or "").split()).replace("<", " ").replace(">", " ")
        if age <= RECENT and caption:
            score = _strength(post) / usual
            out.append((score, f"@{account}, {age.days}d ago, {score:.1f}x their usual: {caption[:240]}"))
    return out


def instagram_watch(secret: dict, accounts: list[str], limit: int = 12) -> tuple[list[str], list[str]]:
    """(best recent posts, problems). A broken account never stops the ideas."""
    found, problems, now = [], [], datetime.now(UTC)
    for account in accounts[:10]:
        try:
            found += standouts(account, instagram.recent_posts(secret, account), now)
        except StudioError as e:
            log.warning("Could not read @%s: %s", account, e)
            problems.append(f"@{account}: {e}")
    return [line for _, line in sorted(found, reverse=True)[:limit]], problems
