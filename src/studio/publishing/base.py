from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from ..domain.errors import PermanentError


class LoginExpired(PermanentError):
    """The user has to connect the account again."""


@dataclass
class Upload:
    file: Path
    title: str
    description: str
    hashtags: list[str]
    privacy: str
    synthetic: bool
    secret: dict
    resume: dict
    save_resume: Callable[[dict], None]
    save_secret: Callable[[dict], None] = lambda _: None
    cover_at: float = 0  # the moment, in seconds, to use as the cover
    cover: Path | None = None  # the cover as a picture, for widescreen videos

    def remember(self, **changes) -> None:
        """Persist progress before relying on it, so a restarted worker knows what already happened."""
        self.resume = {k: v for k, v in {**self.resume, **changes}.items() if v is not None}
        self.save_resume(self.resume)

    @property
    def caption(self) -> str:
        return caption(self.description, self.hashtags)


def caption(description: str, hashtags: list[str]) -> str:
    return f"{description.strip()}\n\n{' '.join('#' + t for t in hashtags)}".strip()


@dataclass
class Published:
    external_id: str
    url: str
    note: str = ""
    metrics: dict = field(default_factory=dict)


def http(timeout: float = 60) -> httpx.Client:
    """Single place that builds clients, so tests can swap the transport."""
    return httpx.Client(timeout=httpx.Timeout(timeout, connect=15))
