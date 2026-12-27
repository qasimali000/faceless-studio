"""Checks before a human (or autopilot) approves a video.

block: cannot be posted live. warn: a human may accept it, autopilot may not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .formats import MIDROLL_SECONDS

LIMITS = {
    "youtube": {"min": 1, "max": 43200, "title": 100, "text": 5000},
    "instagram": {"min": 3, "max": 900, "title": 200, "text": 2200},
}
MIN_COMMENTARY_WORDS = 12


@dataclass
class Facts:
    platform: str
    kind: str
    title: str
    caption: str
    hashtags: list[str]
    text: str
    duration: float
    width: int
    height: int
    placeholder: bool
    rights: str = ""
    commentary: str = ""
    format: str = "short"
    news: bool = False
    keyword: str = ""  # viewers were asked to comment this
    footage: tuple[dict, ...] = ()  # where each scene's visuals came from
    facts: dict | None = None  # what the fact check found, or None if the words changed since
    look: dict | None = None  # what the picture check found, or None if the file changed since
    earlier: tuple[tuple[str, str], ...] = ()  # (title, text) of the channel's other videos


def _shingles(text: str, size: int = 3) -> set[tuple[str, ...]]:
    words = re.findall(r"[\w']+", text.lower())
    return {tuple(words[i : i + size]) for i in range(max(len(words) - size + 1, 0))}


def similarity(a: str, b: str) -> float:
    left, right = _shingles(a), _shingles(b)
    return len(left & right) / min(len(left), len(right)) if left and right else 0.0


def _second_look(f: Facts, add) -> None:
    """Warnings, never blocks: the checker is an AI too, so a person has the last word."""
    if f.kind == "narrated" and not f.placeholder:
        if f.facts is None:
            add("warn", "facts_unchecked", "The words have not been fact checked as they are now. Use Check again.")
        elif f.facts.get("error"):
            add("warn", "facts_unchecked", f"The facts could not be checked: {f.facts['error']}")
        else:
            for verdict, text in (("wrong", "Probably wrong"), ("unconfirmed", "Could not be confirmed")):
                for c in [x for x in f.facts["claims"] if x["verdict"] == verdict]:
                    where = f"scene {c['scene']}" if c["place"] == "scene" else f"the {c['place']}"
                    add("warn", f"fact_{verdict}", f"{text}, in {where}: {c['claim']} {c['note']}".strip())
    if f.look is None:
        add("warn", "pictures_unchecked", "The pictures have not been checked. Use Check again.")
        return
    for p in f.look["problems"]:
        at = int(p["at"])
        add("warn", "picture", f"At {at // 60}:{at % 60:02d}: {p['problem']}")
    if f.look.get("error") and not f.placeholder:
        add("warn", "pictures_unchecked", f"The pictures could not be checked: {f.look['error']}")


def run(f: Facts) -> list[dict]:
    out: list[dict] = []

    def add(level: str, code: str, message: str) -> None:
        out.append({"level": level, "code": code, "message": message})

    limit = LIMITS[f.platform]
    if not limit["min"] <= f.duration <= limit["max"]:
        add("block", "duration", f"{f.duration:.0f}s is outside what {f.platform.title()} accepts.")
    wide = f.format == "long"
    if wide and f.platform != "youtube":
        add("block", "format", "Long widescreen videos are for YouTube only.")
    if wide and f.duration < MIDROLL_SECONDS:
        add("warn", "too_short", "Under 8 minutes, so YouTube will not place ads in the middle of it.")
    if not wide and f.platform == "youtube" and f.duration > 180:
        add("warn", "not_a_short", "Over 3 minutes, so YouTube will treat this as a regular video, not a Short.")
    if (f.width * 9 != f.height * 16) if wide else (f.width * 16 != f.height * 9):
        shape = "widescreen" if wide else "vertical"
        add("warn", "aspect", f"The rendered file is {f.width}x{f.height}, not {shape}. Render it again.")
    if not f.title.strip():
        add("block", "title", "The title is empty.")
    if len(f.title) > limit["title"]:
        add("block", "title", f"Title is over {limit['title']} characters.")
    if re.search(r"[<>]", f.title + f.caption) and f.platform == "youtube":
        add("block", "characters", "YouTube rejects < and > in titles and descriptions.")
    if len(f.caption) > limit["text"]:
        add("block", "caption", f"Caption is over {limit['text']} characters.")
    if f.platform == "instagram" and len(f.hashtags) > 30:
        add("block", "hashtags", "Instagram allows at most 30 hashtags.")
    if f.placeholder:
        add("block", "placeholder", "The script is placeholder text. Connect Claude or Gemini, or write your own.")

    if f.kind == "clip":
        if not f.rights:
            add("block", "rights", "No usage rights recorded for this footage.")
        if f.rights != "own" and len(f.commentary.split()) < MIN_COMMENTARY_WORDS:
            add(
                "warn",
                "unoriginal",
                "No real commentary added. Captions, borders and credits alone do not count as original on "
                "Instagram, and reposting accounts lose recommendations.",
            )

    guessed = [str(x["scene"]) for x in f.footage if x.get("guessed")]
    if guessed:
        where = "every scene" if len(guessed) == len(f.footage) else f"scene {', '.join(guessed)}"
        add("warn", "guessed_footage", f"The AI did not pick the clips for {where}. Check that they suit the words.")
    _second_look(f, add)
    if f.news:
        add("warn", "news", "News video. Check what it says against the sources before approving.")

    if f.keyword:
        add("warn", "promise", f"Asks viewers to comment {f.keyword}. You need to send the reply to everyone who does.")
    plain = [str(x["scene"]) for x in f.footage if x.get("plain")]
    if plain:
        add("warn", "plain_animation", f"No animation was designed for scene {', '.join(plain)}: only a title card.")

    bare = [x for x in f.footage if x.get("source") == "none"]
    if bare:
        which = (
            "No scene has footage"
            if len(bare) == len(f.footage)
            else f"{len(bare)} of {len(f.footage)} scenes have no footage"
        )
        reasons = " ".join(dict.fromkeys(x.get("reason", "") for x in bare[:3]))
        add("warn", "no_footage", f"{which}, only a plain moving background. {reasons}".strip())

    best, title = 0.0, ""
    for other_title, other_text in f.earlier:
        score = similarity(f.text, other_text)
        if score > best:
            best, title = score, other_title
    if best >= 0.8:
        add("block", "duplicate", f"Almost the same words as '{title}' ({best:.0%} overlap).")
    elif best >= 0.4:
        add(
            "warn",
            "repetitive",
            f"Reads a lot like '{title}' ({best:.0%} overlap). Repetition risks demonetisation.",
        )
    return out


def blocked(checks: list[dict]) -> bool:
    return any(c["level"] == "block" for c in checks)
