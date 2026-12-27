"""Animated scenes for vertical videos, rendered by the Remotion project in `motion/`.

The writer only chooses a style and supplies short pieces of text. They reach the renderer as data
and are shown as plain text, so nothing the writer returns is run as code.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..domain.errors import PermanentError, RetryableError
from ..providers.media import FPS
from ..providers.voice import Word

MOTION = Path(__file__).resolve().parents[3] / "motion"
LOOKS = ("neon", "poster", "paper", "terminal", "aurora")  # same order as motion/src/themes.js
THEMES = (*LOOKS, "sky")  # sky is only for proof videos, so it takes no turn
# The spoken word in the captions: bright enough to read over each look, with the black outline.
CAPTION_COLORS = dict(zip(THEMES, ("#22e6ff", "#ff3b30", "#ff5a70", "#35ff7a", "#ffe45e", "#7cc4ff"), strict=True))


def look_for(video_id: int) -> str:
    """One look per video, so videos made one after another differ."""
    return LOOKS[video_id % len(LOOKS)]


def _times(items: list[dict], words: list[Word], seconds: float) -> list[float]:
    """When each item appears: as its cue word is spoken, otherwise spread across the scene."""
    out: list[float] = []
    for i, item in enumerate(items):
        cue = re.sub(r"\W", "", item.get("cue", "").split(" ")[0]).lower()
        after = out[-1] if out else -1.0
        spoken = (a for w, a, _ in words if cue and re.sub(r"\W", "", w).lower().startswith(cue) and a >= after)
        at = next(spoken, seconds * (0.15 + 0.7 * i / max(len(items), 1)))
        out.append(max(min(at, seconds - 1.2), 0.1))
    return out


def scene_props(video_id: int, scenes: list[tuple], look: str = "") -> list[dict]:
    """What the renderer needs for each (board, words, seconds, out). Repeated styles take turns at two layouts."""
    used: dict[str, int] = {}
    out = []
    for number, (board, words, seconds, path) in enumerate(scenes):
        style = board.get("style", "statement")
        used[style] = used.get(style, -1) + 1
        at = _times(board["items"], words, seconds)
        if at:
            at[0] = min(at[0], 1.0)  # a heading alone on screen for longer looks stalled
        out.append(
            {
                "board": board,
                "at": at,
                "theme": THEMES.index(look or look_for(video_id)),
                "variant": (video_id // len(LOOKS) + used[style]) % 2,
                "number": number,
                "frames": math.ceil(seconds * FPS) + 1,
                "fps": FPS,
                "out": str(Path(path).resolve()),
            }
        )
    return out


def draw_all(video_id: int, scenes: list[tuple], look: str = "") -> None:
    """Write one silent video per scene."""
    node = shutil.which("node")
    if not node or not (MOTION / "node_modules").is_dir():
        raise PermanentError(f"Animation needs Node.js and its packages. Run `npm install` in {MOTION}.")
    with tempfile.TemporaryDirectory() as folder:
        job = Path(folder) / "job.json"
        job.write_text(json.dumps({"scenes": scene_props(video_id, scenes, look)}))
        try:
            done = subprocess.run(
                [node, str(MOTION / "render.mjs"), str(job)], cwd=MOTION, capture_output=True, text=True, timeout=1500
            )
        except subprocess.TimeoutExpired as e:
            raise RetryableError("Drawing the animations took too long.") from e
    if done.returncode:
        raise RetryableError(f"The animations could not be drawn: {done.stderr.strip()[-400:]}")
