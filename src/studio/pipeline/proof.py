"""Scenes that show the source itself: a real web page with the sentence behind the narration highlighted.

A highlight is only drawn for words found on the captured page, so the writer cannot invent a quotation.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

from ..domain.models import Video
from ..infra.db import write
from ..providers import llm
from . import services
from .animate import MOTION

log = logging.getLogger(__name__)
CROP_W, CROP_H = 920, 1000  # source pixels shown in the window
MOST_PAGES, MOST_TEXT = 4, 14000


def _public_link(url: str) -> bool:
    """A first check only: the capture script also checks the address behind every request."""
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and "." in (parts.hostname or "") and parts.username is None


def capture(urls: list[str], folder: Path) -> list[dict]:
    """Screenshot each page once and keep it with the video, so a re-render shows the same pictures."""
    pages = []
    for url in [u for u in dict.fromkeys(urls) if _public_link(u)][:MOST_PAGES]:
        key = hashlib.sha256(url.encode()).hexdigest()[:16]
        pages.append({"url": url, "png": str(folder / f"page_{key}.png"), "json": str(folder / f"page_{key}.json")})
    missing = [p for p in pages if not Path(p["json"]).exists()]
    node = shutil.which("node")
    if missing and node:
        with tempfile.TemporaryDirectory() as work:
            job = Path(work) / "job.json"
            job.write_text(json.dumps({"pages": missing}))
            try:
                command = [node, str(MOTION / "capture.mjs"), str(job)]
                done = subprocess.run(command, cwd=MOTION, capture_output=True, text=True, timeout=300)
                if done.stderr.strip():
                    log.warning("Pages not captured: %s", done.stderr.strip()[-500:])
            except subprocess.TimeoutExpired:
                log.warning("Capturing the source pages took too long.")
    return [
        {**p, **json.loads(Path(p["json"]).read_text())}
        for p in pages
        if Path(p["json"]).exists() and Path(p["png"]).exists()
    ]


def text_of(page: dict) -> str:
    return " ".join(w[0] for w in page["words"])[:MOST_TEXT]


def _plain(word: str) -> str:
    return "".join(c for c in word.lower() if c.isalnum())


def find(words: list, quote: str) -> list[list[float]]:
    """One box per line of the quote, or nothing when the page does not say exactly that."""
    wanted = [p for p in map(_plain, quote.split()) if p]
    here = [(_plain(w[0]), w) for w in words if _plain(w[0])]
    if len(wanted) < 2:
        return []
    for start in range(len(here) - len(wanted) + 1):
        run = here[start : start + len(wanted)]
        if all(a == b for (a, _), b in zip(run, wanted, strict=True)):
            lines: list[list[float]] = []
            for _, (_, x, y, w, h) in run:
                if lines and abs(lines[-1][1] - y) < h * 0.6:
                    lines[-1][2] = max(lines[-1][2], x + w - lines[-1][0])
                else:
                    lines.append([x, y, w, h])
            return lines
    return []


def board(page: dict, boxes: list, heading: str) -> dict:
    """What the renderer draws: the part of the page around the quote, with the boxes moved to match."""
    with Image.open(page["png"]) as shot:
        middle = (boxes[0][1] + boxes[-1][1] + boxes[-1][3]) / 2
        top = int(max(min(middle - CROP_H / 2, shot.height - CROP_H), 0))
        piece = shot.crop((0, top, CROP_W, top + CROP_H)).convert("RGB")
    data = io.BytesIO()
    piece.save(data, "JPEG", quality=88)
    return {
        "style": "proof",
        "heading": heading,
        "items": [],
        "icon": "none",
        "image": "data:image/jpeg;base64," + base64.b64encode(data.getvalue()).decode(),
        "boxes": [[x, y - top, w, h] for x, y, w, h in boxes if 0 <= y - top < CROP_H],
        "domain": urlsplit(page["url"]).hostname.removeprefix("www."),
    }


def for_video(video: Video, folder: Path, scenes: list[dict], key: str) -> dict[int, dict]:
    """Scene number to a highlighted source page. The opening and closing scenes stay animated."""
    pages = capture([x["url"] for x in video.script.get("sources", []) if x.get("url")], folder)
    if not pages:
        return {}
    saved = video.script.get("quotes", {})
    if saved.get("key") != key:  # kept with the script, so the same words give the same highlights
        numbered = [(i + 1, x["narration"]) for i, x in enumerate(scenes)][1:-1]
        texts = [(n, text_of(p)) for n, p in enumerate(pages, 1)]
        picked = llm.get_writer().quotes(numbered, texts).quotes
        picks = [q.model_dump() | {"url": pages[q.page - 1]["url"]} for q in picked if 0 < q.page <= len(pages)]
        saved = {"key": key, "picks": picks}
        with write() as s:
            row = services.need(s, Video, video.id)
            row.script = {**row.script, "quotes": saved}
    by_url, out = {p["url"]: p for p in pages}, {}
    for pick in saved["picks"]:
        page = by_url.get(pick["url"])
        boxes = find(page["words"], pick["quote"]) if page else []
        if boxes and 1 < pick["scene"] < len(scenes):
            out[pick["scene"]] = board(page, boxes, scenes[pick["scene"] - 1].get("on_screen", ""))
    return out
