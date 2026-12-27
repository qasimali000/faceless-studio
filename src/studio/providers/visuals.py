"""Background footage for a scene. Tries each source in order: your library, stock sites, animated gradient."""

from __future__ import annotations

import random
from pathlib import Path

from ..domain.formats import SHORT, Format
from ..infra.settings import get_settings
from . import stock
from .media import FPS, ffmpeg

VIDEO_TYPES = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


def from_library(channel_id: int, query: str, rng: random.Random, used: set[str]) -> Path | None:
    folder = get_settings().library_dir(channel_id)
    files = sorted(p for p in folder.glob("*") if p.suffix.lower() in VIDEO_TYPES) if folder.exists() else []
    fresh = [p for p in files if str(p) not in used]
    if not fresh:
        return None
    wanted = set(query.lower().split())
    rng.shuffle(fresh)
    return max(fresh, key=lambda p: len(wanted & set(p.stem.lower().replace("-", " ").replace("_", " ").split())))


def available(channel_id: int) -> bool:
    """Whether scenes can get real footage, rather than the plain animated background."""
    folder = get_settings().library_dir(channel_id)
    own = folder.exists() and any(p.suffix.lower() in VIDEO_TYPES for p in folder.glob("*"))
    return own or stock.configured()


def gradient(seconds: float, colors: list[str], out: Path, rng: random.Random, fmt: Format = SHORT) -> Path:
    picks = [c.lstrip("#") for c in colors] or ["17324d", "c8553d"]
    a, b = picks[0], picks[-1]
    size = f"{fmt.width // 2}x{fmt.height // 2}"
    ffmpeg(
        "-f", "lavfi", "-i",
        f"gradients=s={size}:r={FPS}:c0=0x{a}:c1=0x{b}:n=2:speed=0.012:seed={rng.randint(1, 9999)}",
        "-t", f"{seconds + 0.5:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", 16,
        "-pix_fmt", "yuv420p", out,
    )  # fmt: skip
    return out


def find(
    channel_id: int,
    query: str,
    seconds: float,
    colors: list[str],
    out: Path,
    seed: str,
    used: set[str],
    fmt: Format = SHORT,
    chosen: dict | None = None,
) -> tuple[Path, dict]:
    """The clip for a scene, and a record of where it came from."""
    rng = random.Random(seed)
    own = from_library(channel_id, query, rng, used)
    if own:
        used.add(str(own))
        return own, {"source": "library", "file": own.name}
    credit = stock.fetch(query, seconds, out, rng, used, fmt, chosen)
    if credit["source"] != "none" and credit["id"] != (chosen or {}).get("id"):
        credit["guessed"] = True  # matched on words alone, so a person should look
    return (out if credit["source"] != "none" else gradient(seconds, colors, out, rng, fmt)), credit
