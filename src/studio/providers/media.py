"""Thin, strict wrappers around ffmpeg and ffprobe."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..domain.errors import PermanentError, RetryableError

FPS = 30


def ffmpeg(*args: object, timeout: int = 3600) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *map(str, args)]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as e:
        raise PermanentError("ffmpeg is not installed.") from e
    except subprocess.TimeoutExpired as e:
        raise RetryableError("ffmpeg took too long.") from e
    if done.returncode:
        raise RetryableError("ffmpeg failed: " + done.stderr.strip()[-600:])


@dataclass(frozen=True)
class Info:
    duration: float
    width: int
    height: int
    has_audio: bool


def probe(path: Path | str) -> Info:
    cmd = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise PermanentError(f"'{Path(path).name}' is not a readable media file.")
    data = json.loads(done.stdout)
    video = next((x for x in data["streams"] if x["codec_type"] == "video"), {})
    return Info(
        duration=float(data["format"].get("duration", 0)),
        width=int(video.get("width", 0)),
        height=int(video.get("height", 0)),
        has_audio=any(x["codec_type"] == "audio" for x in data["streams"]),
    )
