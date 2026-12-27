"""The studio's own second look, before a person sees the video: facts, pictures and cover.

A check that cannot run never stops a video. It leaves a warning instead, which autopilot does not accept.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageStat

from ..domain.errors import StudioError
from ..domain.models import Video
from ..infra.db import log, read, write
from ..infra.settings import get_settings
from ..providers import llm
from ..providers.media import ffmpeg
from . import services
from .render import thumbnail

logger = logging.getLogger(__name__)
MOST_FRAMES = {"short": 12, "long": 20}
PLAIN = 4.0  # below this spread of brightness a frame is a single flat colour


@dataclass
class Draft:
    """The words a viewer reads or hears."""

    title: str
    description: str
    script: dict

    @classmethod
    def of(cls, video: Video) -> Draft:
        return cls(video.title, video.description, video.script)

    @property
    def key(self) -> str:
        scenes = [(x["narration"], x.get("on_screen", "")) for x in self.script.get("scenes", [])]
        words = json.dumps([self.title, self.description, self.script.get("reply", ""), scenes])
        return hashlib.sha256(words.encode()).hexdigest()[:16]


def facts_current(video: Video) -> bool:
    return video.script.get("facts", {}).get("key") == Draft.of(video).key


def _claims(found) -> list[dict]:
    out = []
    for c in found.claims[:80]:
        parts = urlparse(c.url.strip())  # shown as a link, so ordinary web addresses only
        url = c.url.strip() if parts.scheme in ("http", "https") and parts.netloc else ""
        out.append({**c.model_dump(), "url": url})
    return out


def _corrected(draft: Draft, found) -> tuple[Draft, list[dict]]:
    """Take the checker's corrections, but only where it named a claim that did not hold up."""
    bad = [c for c in found.claims if c.verdict != "confirmed"]
    places = {c.place for c in bad}
    numbers = {c.scene for c in bad if c.place == "scene"}
    scenes, changes = [dict(x) for x in draft.script["scenes"]], []
    keyword = draft.script.get("keyword", "")
    for fix in found.scenes:
        if fix.scene not in numbers or not 1 <= fix.scene <= len(scenes) or not fix.narration.strip():
            continue
        old = scenes[fix.scene - 1]
        if keyword and keyword.lower() in old["narration"].lower() and keyword.lower() not in fix.narration.lower():
            continue  # viewers would no longer be told what to comment
        if (fix.narration, fix.on_screen) == (old["narration"], old.get("on_screen", "")):
            continue
        changes.append({"place": f"Scene {fix.scene}", "before": old["narration"], "after": fix.narration})
        scenes[fix.scene - 1] = {**old, "narration": fix.narration, "on_screen": fix.on_screen[:80]}
    after = {"title": draft.title, "description": draft.description, "reply": draft.script.get("reply", "")}
    limits = {"title": 200, "description": 5000, "reply": 1000}
    for place, before in list(after.items()):
        new = getattr(found, place).strip()[: limits[place]]
        if place in places and before and new and new != before:
            changes.append({"place": place.title(), "before": before, "after": new})
            after[place] = new
    script = {**draft.script, "scenes": scenes}
    if "reply" in script:
        script["reply"] = after["reply"]
    return Draft(after["title"], after["description"], script), changes


def _without_doubtful_hooks(draft: Draft, claims: list[dict]) -> tuple[Draft, dict]:
    """Offer only openings that hold up. The rest go, and so do the claims about them."""
    hooks = draft.script.get("hooks", [])
    bad = {c["scene"] for c in claims if c["place"] == "hook" and c["verdict"] != "confirmed"}
    kept = [i for i in range(1, len(hooks) + 1) if i not in bad]
    renumbered = {old: new for new, old in enumerate(kept, 1)}
    out = []
    for c in claims:
        if c["place"] != "hook":
            out.append(c)
        elif c["scene"] in renumbered:
            out.append({**c, "scene": renumbered[c["scene"]]})
    script = {**draft.script, "hooks": [hooks[i - 1] for i in kept]} if hooks else draft.script
    return Draft(draft.title, draft.description, script), {"claims": out}


def use_hook(video: Video, number: int) -> None:
    """Swap the opening for an alternative. The old one takes its place, so this can be undone."""
    hooks, scenes = [dict(x) for x in video.script.get("hooks", [])], [dict(x) for x in video.script.get("scenes", [])]
    if video.status != "script_review":
        raise StudioError("The opening can only be swapped while you are checking the script.")
    if not scenes or not 1 <= number <= len(hooks):
        raise StudioError("That opening is no longer there.")
    checked = facts_current(video) and "error" not in video.script["facts"]
    new, old = hooks[number - 1], scenes[0]
    hooks[number - 1] = {"line": old["narration"], "on_screen": old.get("on_screen", "")}
    scenes[0] = {**old, "narration": new["line"], "on_screen": new["on_screen"]}
    video.script = {**video.script, "hooks": hooks, "scenes": scenes}
    if checked:  # both were checked together, so the result still stands with the two swapped
        claims = [dict(c) for c in video.script["facts"]["claims"]]
        for c in claims:
            if (c["place"], c["scene"]) == ("hook", number):
                c.update(place="scene", scene=1)
            elif (c["place"], c["scene"]) == ("scene", 1):
                c.update(place="hook", scene=number)
        record = {**video.script["facts"], "claims": claims, "key": Draft.of(video).key}
        video.script = {**video.script, "facts": record}


def facts(draft: Draft, background: list[dict] = (), fix: bool = False) -> Draft:
    """Check every claim. With `fix`, correct what does not hold up, then check the corrected words again."""
    writer, changes = llm.get_writer(), []
    if not getattr(writer, "reviews", False):
        result = {"error": "Connect Claude or Gemini to check facts."}
    else:

        def look(d: Draft, fixing: bool):
            scenes = [(i, x["narration"], x.get("on_screen", "")) for i, x in enumerate(d.script["scenes"], 1)]
            links, today = d.script.get("sources", []), date.today().isoformat()
            hooks = [(i, x["line"], x["on_screen"]) for i, x in enumerate(d.script.get("hooks", []), 1)]
            return writer.check_facts(
                d.title, d.description, d.script.get("reply", ""), scenes, links, background, today, hooks, fixing
            )

        try:
            found = look(draft, fix)
            if fix and any(c.verdict != "confirmed" for c in found.claims):
                better, changes = _corrected(draft, found)
                if changes:
                    draft = better
                    found = look(draft, False)
            draft, result = _without_doubtful_hooks(draft, _claims(found))
        except StudioError as e:
            result = {"error": str(e)[:300]}
    record = {"key": draft.key, "at": time.time(), "fixed": changes, **result}
    return Draft(draft.title, draft.description, {**draft.script, "facts": record})


def moments(video: Video, duration: float, cuts: list[float]) -> list[tuple[float, str]]:
    """Where to look, and what is being said there: late in each scene, when everything has appeared."""
    said = [x["narration"] for x in video.script.get("scenes", []) if x["narration"].strip()]
    if len(cuts) != len(said) + 1:
        if video.kind == "narrated" and said:  # rendered before scene times were kept: go by word counts
            total, cuts = sum(len(x.split()) for x in said), [0.0]
            for text in said:
                cuts.append(cuts[-1] + duration * len(text.split()) / total)
        else:
            said, cuts = [""] * 8, [duration * i / 8 for i in range(9)]
    spots = [(round(a + (b - a) * 0.75, 2), text) for a, b, text in zip(cuts, cuts[1:], said, strict=False)]
    most = MOST_FRAMES[video.format]
    if len(spots) > most:
        spots = [spots[round(i * (len(spots) - 1) / (most - 1))] for i in range(most)]
    return spots


def _grab(path: Path, at: float, out: Path) -> bool:
    """Save one small frame. False when it is a flat, empty picture."""
    ffmpeg("-ss", f"{at:.2f}", "-i", path, "-frames:v", 1, "-vf", "scale='min(iw,540)':-2", "-q:v", 4, out, timeout=120)
    with Image.open(out) as frame:
        return ImageStat.Stat(frame.convert("L")).stddev[0] >= PLAIN


def pictures(video: Video, path: Path, duration: float, cuts: list[float]) -> dict:
    """What looks wrong in the rendered file, and which moment makes the best cover."""
    look = {"file": path.name, "at": time.time(), "problems": [], "cover": duration * 0.3, "why": ""}
    work = path.parent / f"look_{time.time_ns()}"
    work.mkdir(parents=True)
    try:
        spots = moments(video, duration, cuts)
        shots = [work / f"{i}.jpg" for i in range(len(spots))]
        full = [_grab(path, at, shot) for (at, _), shot in zip(spots, shots, strict=True)]
        look["problems"] = [
            {"at": at, "problem": "The picture is empty."} for (at, _), ok in zip(spots, full, strict=True) if not ok
        ]
        writer = llm.get_writer()
        if not getattr(writer, "reviews", False):
            look["error"] = "Connect Claude or Gemini to check the pictures."
            return look
        found = writer.check_pictures(video.title, [(i, t) for i, (_, t) in enumerate(spots, 1)], shots)
        empty = {x["at"] for x in look["problems"]}
        for p in found.problems[:20]:
            if 1 <= p.frame <= len(spots) and spots[p.frame - 1][0] not in empty:
                look["problems"].append({"at": spots[p.frame - 1][0], "problem": p.problem[:200]})
        if 1 <= found.cover <= len(spots) and full[found.cover - 1]:
            look["cover"], look["why"] = spots[found.cover - 1][0], found.why[:150]
    except (StudioError, OSError) as e:
        look["error"] = str(e)[:300]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return look


def recheck(p: dict) -> None:
    """Check a video again without rendering it, after its words were edited or for one made before these checks."""
    with read() as s:
        video = services.need(s, Video, p["video_id"])
        before = Draft.of(video).key
    if video.status not in ("script_review", "review", "approved"):
        return
    checked = facts(Draft.of(video)).script if video.kind == "narrated" else None
    look, thumb = None, None
    if video.output_path and Path(video.output_path).exists():
        path = Path(video.output_path)
        look = pictures(video, path, video.duration, video.script.get("cuts", []))
        if "error" not in look and not video.script.get("cover_by_hand"):
            thumb = path.with_name(f"{path.stem}_{int(time.time())}.jpg")
            thumbnail(path, look["cover"], thumb)
    with write() as s:
        row = services.need(s, Video, video.id)
        if row.status not in ("script_review", "review", "approved") or row.output_path != video.output_path:
            return
        if checked and Draft.of(row).key == before:
            row.script = {**row.script, **{k: checked[k] for k in ("facts", "hooks") if k in checked}}
        if look:
            row.script = {**row.script, "look": look}
        if thumb:
            _use(row, thumb, look["cover"])
        if row.output_path:
            row.checks = services.run_checks(s, row)
        log(s, "video", row.id, f"Checked again: '{row.title}'")


def _use(video: Video, thumb: Path, at: float) -> None:
    old = Path(video.thumb_path) if video.thumb_path else None
    video.thumb_path, video.script = str(thumb), {**video.script, "cover": at}
    if old and old != thumb:
        old.unlink(missing_ok=True)


def set_cover(video_id: int, at: float) -> None:
    """Use the moment a person chose."""
    with read() as s:
        video = services.need(s, Video, video_id)
        services.refuse_if_posted(s, video)
    if not video.output_path or not 0 <= at <= video.duration:
        raise StudioError("Pick a moment inside the video.")
    path = get_settings().video_dir(video.id) / f"cover_{time.time_ns()}.jpg"
    thumbnail(Path(video.output_path), min(at, max(video.duration - 0.2, 0)), path)
    with write() as s:
        row = services.need(s, Video, video_id)
        services.refuse_if_posted(s, row)
        if row.output_path != video.output_path:
            raise StudioError("The video was just rendered again. Choose the cover once more.")
        _use(row, path, at)
        row.script = {**row.script, "cover_by_hand": True}
