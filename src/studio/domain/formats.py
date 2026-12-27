"""The two shapes of video, and where text sits in each."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Format:
    name: str
    width: int
    height: int
    caption_y: int
    caption_h: int
    caption_size: int
    caption_words: int
    caption_chars: int
    header_y: int
    header_h: int
    header_size: int
    margin: int  # kept clear of text, both sides together

    @property
    def wide(self) -> bool:
        return self.width > self.height


# Text stays clear of the Shorts and Reels buttons.
SHORT = Format("short", 1080, 1920, 1130, 420, 96, 3, 18, 150, 420, 64, 160)
# Text stays clear of the YouTube player's progress bar.
LONG = Format("long", 1920, 1080, 770, 210, 62, 6, 34, 50, 220, 50, 360)
FORMATS = {f.name: f for f in (SHORT, LONG)}
MIDROLL_SECONDS = 480  # YouTube allows ads in the middle of videos from 8 minutes


def target_seconds(style: dict, name: str) -> int:
    if name == "long":
        return int(style.get("long_seconds", MIDROLL_SECONDS))
    return min(int(style.get("seconds", 60)), 180)
