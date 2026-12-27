"""Background job handlers. Slow work happens outside database transactions."""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import time
from datetime import date
from pathlib import Path

from sqlalchemy import select

from ..domain.errors import PermanentError, RetryableError, StudioError
from ..domain.formats import FORMATS, target_seconds
from ..domain.models import Channel, Connection, Highlight, Idea, Post, Source, Video
from ..domain.states import move
from ..infra.crypto import unseal
from ..infra.db import log, read, write
from ..infra.queue import enqueue
from ..infra.settings import get_settings
from ..providers import llm, matching, news, research, transcribe, trends, visuals
from ..providers.media import probe
from ..providers.voice import get_voice
from . import alerts, animate, proof, review, services
from .posting import publish_post, sync_metrics
from .render import Segment, render, thumbnail

logger = logging.getLogger(__name__)


def brief(c: Channel) -> str:
    place = "YouTube" if c.platform == "youtube" else "Instagram Reels"
    lines = [f"Channel: {c.name} ({place})", f"Niche: {c.niche}"]
    lines += [f"Audience: {c.audience}"] if c.audience else []
    lines += [f"Tone: {c.tone}"] if c.tone else []
    lines += [f"Write in: {c.style['language']}"] if c.style.get("language") else []
    return "\n".join(lines)


def _need_web(writer) -> None:
    if not getattr(writer, "web", False):
        raise PermanentError("News channels need the Claude plan writer, which can search the web.")


def _watched(channel: Channel) -> list[str]:
    """Standout posts from the Instagram accounts this channel watches, if any account is connected."""
    accounts = channel.style.get("watch") or []
    if not accounts:
        return []
    with read() as s:
        found = select(Connection).where(Connection.platform == "instagram", Connection.status == "ok")
        connection = s.scalar(found.order_by(Connection.id))
    if connection is None:
        lines, problems = [], ["Connect an Instagram account to read the accounts you watch."]
    else:
        lines, problems = trends.instagram_watch(unseal(connection.secret), accounts)
    if problems:
        with write() as s:
            log(s, "channel", channel.id, f"Instagram trends: {problems[0]}", "warn")
    return lines


def generate_ideas(p: dict) -> None:
    with read() as s:
        channel = services.need(s, Channel, p["channel_id"])
        avoid = list(
            s.scalars(select(Idea.title).where(Idea.channel_id == channel.id).order_by(Idea.id.desc()).limit(150))
        )
        posts = s.scalars(select(Post).where(Post.channel_id == channel.id, Post.status == "published")).all()
        ranked = sorted((x for x in posts if x.metrics.get("views")), key=lambda x: -x.metrics["views"])
        winners = [f"{x.video.title} ({x.metrics['views']} views)" for x in ranked[:5]]
    text = brief(channel) + (f"\nFocus this batch on: {p['topic']}" if p.get("topic") else "")
    writer, news_channel = llm.get_writer(), bool(channel.style.get("news"))
    extra = {"watched": _watched(channel)}
    if news_channel:
        _need_web(writer)
        extra["today"] = date.today().isoformat()
    trending = research.headlines() if p.get("trends") else []
    result = writer.ideas(text, p["count"], avoid, winners, trending, **{k: v for k, v in extra.items() if v})
    drafts = [(d, news.clean(getattr(d, "sources", []))) for d in result.ideas]
    if news_channel:
        drafts = [(d, links) for d, links in drafts if news.fresh(links, date.today())]
        if not drafts:
            raise RetryableError("No news from the last week could be confirmed with a dated source.")
    with write() as s:
        for d, links in drafts[: p["count"]]:
            s.add(
                Idea(
                    channel_id=channel.id,
                    title=d.title[:200],
                    hook=d.hook,
                    angle=d.angle,
                    subject=d.subject[:200],
                    score=max(0, min(d.score, 100)),
                    origin=writer.name,
                    sources=links,
                )
            )
        log(s, "channel", channel.id, f"{len(drafts[: p['count']])} new ideas for {channel.name}", "good")


def write_script(p: dict) -> None:
    with read() as s:
        video = services.need(s, Video, p["video_id"])
        if video.status != "scripting":
            return
        channel, idea = video.channel, s.get(Idea, video.idea_id) if video.idea_id else None
        topic = {"title": video.title, "hook": idea.hook if idea else "", "angle": idea.angle if idea else ""}
        leads = list(idea.sources or []) if idea else []
        pace = services.speaking_pace(s, channel)
    writer = llm.get_writer()
    seconds = target_seconds(channel.style, video.format)
    words = round(seconds * pace * (1.05 if video.format == "long" else 1))  # a little over, to clear 8 minutes
    news_channel, extra = bool(channel.style.get("news")), {}
    if news_channel:
        _need_web(writer)
        extra = {"sources": leads, "today": date.today().isoformat()}
    facts = [] if news_channel else research.background(topic["title"], idea.subject if idea else "")
    feedback = p.get("feedback", "")
    cta = channel.style.get("cta") or ("comment" if channel.platform == "instagram" else "")
    if channel.platform == "instagram":
        extra["hook"] = True
    if cta in ("comment", "follow"):
        extra["cta"] = cta
    result = writer.script(brief(channel), topic, seconds, words, video.format, feedback, facts, **extra)
    if not result.scenes:
        raise PermanentError("The script came back empty.")
    draft = _checked(p["video_id"], channel, result, facts, leads, cta)
    with write() as s:
        video = services.need(s, Video, p["video_id"])
        if video.status != "scripting":
            return
        fixed = channel.style.get("hashtags", [])
        tags = [t.lstrip("#").replace(" ", "") for t in [*result.hashtags, *fixed]]
        video.title, video.description, video.script = draft.title, draft.description, draft.script
        video.hashtags = list(dict.fromkeys(t for t in tags if t))
        video.placeholder = writer.name == "demo"
        if channel.review_scripts:
            move(video, "script_review")
            video.stage = ""
            log(s, "video", video.id, f"Script ready to review: '{video.title}'")
        else:
            services.produce(s, video)


def _checked(video_id: int, channel: Channel, result, facts: list[dict], leads: list, cta: str) -> review.Draft:
    """The script as it will be stored, with its claims checked and corrected."""
    sources = [{"title": x["title"], "url": x["url"]} for x in facts]
    if channel.style.get("news"):
        sources = news.clean(getattr(result, "sources", [])) or leads
    script = {"scenes": [x.model_dump() for x in result.scenes], "sources": sources}
    if len(result.scenes[0].narration.split()) <= 20:  # a longer first scene says more than the hook
        script["hooks"] = [{"line": x.line.strip(), "on_screen": x.on_screen[:80]} for x in result.hooks[:2] if x.line]
    if cta == "comment" and result.keyword.strip() and result.reply.strip():
        script |= {"keyword": result.keyword.strip()[:30], "reply": result.reply[:1000]}
    _stage(video_id, "Checking the facts")
    return review.facts(review.Draft(result.title[:200], result.description, script), facts, fix=True)


def _stage(video_id: int, text: str) -> None:
    with write() as s:
        services.need(s, Video, video_id).stage = text


def _speak(channel: Channel, text: str, folder: Path) -> tuple[Path, list]:
    """Speech is cached by content, so a retry or small edit never pays twice."""
    provider, name = channel.style.get("voice_provider", "macos"), channel.style.get("voice", "")
    key = hashlib.sha256(f"{provider}|{name}|{text}".encode()).hexdigest()[:16]
    wav, timing = folder / f"voice_{key}.wav", folder / f"voice_{key}.json"
    if not timing.exists():
        words = get_voice(provider).speak(text, name, wav)
        timing.write_text(json.dumps(words))
    return wav, json.loads(timing.read_text())


def _narrated(video: Video, channel: Channel, folder: Path, footage: list[dict]) -> list[Segment]:
    scenes = [x for x in video.script["scenes"] if x["narration"].strip()]
    if channel.style.get("visuals") in ("animated", "proof") and video.format == "short":
        return _animated(video, channel, folder, scenes, footage)
    used: set[str] = set()
    out = []
    _stage(video.id, "Choosing footage")
    chosen = matching.choose(video.title, scenes, FORMATS[video.format])
    for i, scene in enumerate(scenes):
        _stage(video.id, f"Voice and visuals {i + 1} of {len(scenes)}")
        wav, words = _speak(channel, scene["narration"], folder)
        seconds = probe(wav).duration + (0.6 if i == len(scenes) - 1 else 0.12)
        query = scene.get("visual_query") or channel.niche
        clip, credit = visuals.find(
            channel.id, query, seconds, channel.style.get("colors", []), folder / f"visual_{i}.mp4",
            f"{video.id}-{i}", used, FORMATS[video.format], chosen.get(i),
        )  # fmt: skip
        footage.append({"scene": i + 1, **credit})
        out.append(Segment(clip, seconds, audio=wav, words=words, header=scene.get("on_screen", "")))
    return out


def _animated(video: Video, channel: Channel, folder: Path, scenes: list[dict], footage: list) -> list[Segment]:
    voiced = []
    for i, scene in enumerate(scenes):
        _stage(video.id, f"Voice {i + 1} of {len(scenes)}")
        wav, words = _speak(channel, scene["narration"], folder)
        voiced.append((wav, words, probe(wav).duration + (0.6 if i == len(scenes) - 1 else 0.12)))
    # Kept with the script, so rendering again with the same words gives the same pictures.
    key = hashlib.sha256("\n".join(x["narration"] for x in scenes).encode()).hexdigest()[:16]
    saved = video.script.get("storyboard", {})
    if saved.get("key") != key:
        _stage(video.id, "Designing animations")
        numbered = [(i + 1, x["narration"]) for i, x in enumerate(scenes)]
        design = llm.get_writer().storyboard(video.title, numbered)
        saved = {"key": key, "boards": [b.model_dump() for b in design.boards]}
        with write() as s:
            row = services.need(s, Video, video.id)
            row.script = {**row.script, "storyboard": saved}
        video.script = {**video.script, "storyboard": saved}
    designed = {b["scene"]: b for b in saved["boards"]}
    proving = channel.style.get("visuals") == "proof"
    if proving:
        _stage(video.id, "Reading the sources")
    proofs = proof.for_video(video, folder, scenes, key) if proving else {}
    look = "sky" if proving else animate.look_for(video.id)
    jobs, out = [], []
    for i, (scene, (wav, words, seconds)) in enumerate(zip(scenes, voiced, strict=True)):
        board = designed.get(i + 1)
        heading = scene.get("on_screen") or " ".join(scene["narration"].split()[:7])
        plain = {"style": "statement", "heading": heading, "items": [], "icon": "none"}
        clip = folder / f"visual_{i}.mp4"
        jobs.append((proofs.get(i + 1) or board or plain, words, seconds, clip))
        made = {"scene": i + 1, "source": "animation", "look": look, "plain": board is None and i + 1 not in proofs}
        footage.append(made | ({"page": proofs[i + 1]["domain"]} if i + 1 in proofs else {}))
        out.append(Segment(clip, seconds, audio=wav, words=words))
    _stage(video.id, "Drawing animations")
    animate.draw_all(video.id, jobs, look)
    return out


def _clip(video: Video, channel: Channel, folder: Path) -> list[Segment]:
    script, source = video.script, video.source
    path = Path(source.path)
    if not path.exists():
        raise PermanentError(f"The footage file is gone: {path}")
    start, end, out = script["start"], script["end"], []
    fit = channel.style.get("fit", "blur")
    if script.get("commentary", "").strip():
        _stage(video.id, "Recording commentary")
        wav, words = _speak(channel, script["commentary"], folder)
        seconds = probe(wav).duration + 0.25
        out.append(Segment(path, seconds, start, wav, 0, "crop", True, script.get("header", ""), words))
    words = [(w, a - start, b - start) for w, a, b in source.words if a >= start - 0.05 and a < end]
    out.append(Segment(path, end - start, start, path, start, fit, False, script.get("header", ""), words))
    return out


def _music(channel: Channel, video_id: int) -> Path | None:
    folder = get_settings().library_dir(channel.id) / "music"
    files = sorted(p for p in folder.glob("*") if p.suffix.lower() in {".mp3", ".m4a", ".wav"})
    return files[video_id % len(files)] if files else None


def produce(p: dict) -> None:
    with read() as s:
        video = services.need(s, Video, p["video_id"])
        if video.status != "producing":
            return
        channel, _ = video.channel, video.source
    folder = get_settings().video_dir(video.id)
    footage: list[dict] = []
    if video.kind == "clip":
        segments = _clip(video, channel, folder)
    else:
        if not review.facts_current(video):  # edited since. Someone's own words are checked, never changed
            _stage(video.id, "Checking the facts")
            checked = review.facts(review.Draft.of(video)).script["facts"]
            with write() as s:
                row = services.need(s, Video, video.id)
                row.script = {**row.script, "facts": checked}
            video.script = {**video.script, "facts": checked}
        segments = _narrated(video, channel, folder, footage)
    _stage(video.id, "Rendering")
    # A new name per render means an approved file can never change underneath a scheduled post.
    out = folder / f"video_{int(time.time())}.mp4"
    for stale in folder.glob("work_*"):
        shutil.rmtree(stale, ignore_errors=True)
    work = folder / f"work_{time.time_ns()}"  # a killed worker's ffmpeg may still be writing to the last one
    accent = channel.style.get("accent", "#FFD60A")
    if footage and footage[0].get("source") == "animation":
        accent = animate.CAPTION_COLORS[footage[0]["look"]]  # the channel colour may vanish into the animation
    music = _music(channel, video.id) if video.kind == "narrated" else None
    pill = bool(footage) and footage[0].get("look") == "sky"
    duration = render(segments, out, work, accent, music, FORMATS[video.format], pill)
    thumb = out.with_suffix(".jpg")
    _stage(video.id, "Checking the pictures")
    cuts = [0.0]
    for segment in segments:
        cuts.append(round(cuts[-1] + segment.seconds, 2))
    look = review.pictures(video, out, duration, cuts)
    thumbnail(out, look["cover"], thumb)
    shutil.rmtree(work, ignore_errors=True)
    with write() as s:
        video = services.need(s, Video, p["video_id"])
        if video.kind == "clip":
            script = video.script
            text = " ".join(w[0] for w in video.source.words if script["start"] <= w[1] < script["end"])
            video.script = {**script, "text": text}
        else:
            voice = services.voice_name(channel)  # so its speaking speed can be learned
            video.script = {**video.script, "voice": voice, "footage": footage}  # footage: proof if ever claimed
        video.script = {**video.script, "cuts": cuts, "look": look, "cover": look["cover"], "cover_by_hand": False}
        old = [Path(x) for x in (video.output_path, video.thumb_path) if x]
        video.output_path, video.thumb_path, video.duration = str(out), str(thumb), duration
        video.checks = services.run_checks(s, video)
        move(video, "review")
        video.stage = ""
        channel = video.channel
        log(s, "video", video.id, f"Ready to review: '{video.title}'", "good")
        if channel.auto_approve and not video.checks:
            services.approve(s, video)
            if channel.autopilot:
                services.schedule(s, video, channel)
    for path in old:
        if path not in (out, thumb):
            path.unlink(missing_ok=True)


def analyse_source(p: dict) -> None:
    with write() as s:
        source = services.need(s, Source, p["source_id"])
        source.status, source.error = "working", ""
    words = source.words or transcribe.transcribe(source.path)
    if not words:
        raise PermanentError("No speech was found in this footage.")
    with write() as s:
        services.need(s, Source, source.id).words = words  # keep it even if picking clips fails
    lines = transcribe.to_lines(words)
    context = f"Footage: {source.title}\nCreator: {source.credit or 'unknown'}"
    result = llm.get_writer().picks(context, lines, p.get("count", 8))
    with write() as s:
        source = services.need(s, Source, source.id)
        found = 0
        for pick in result.picks:
            if not 0 <= pick.first_line <= pick.last_line < len(lines):
                continue
            start = max(lines[pick.first_line][1] - 0.15, 0)
            end = min(lines[pick.last_line][2] + 0.3, source.duration)
            if not 3 <= end - start <= 180:
                continue
            found += 1
            s.add(
                Highlight(
                    source_id=source.id,
                    start=round(start, 2),
                    end=round(end, 2),
                    title=pick.title[:200],
                    header=pick.header[:200],
                    commentary=pick.commentary,
                    reason=pick.reason,
                    score=max(0, min(pick.score, 100)),
                )
            )
        source.status = "ready"
        log(s, "source", source.id, f"{found} moments found in '{source.title}'", "good")


HANDLERS = {
    "ideas.generate": generate_ideas,
    "video.script": write_script,
    "video.produce": produce,
    "video.check": review.recheck,
    "source.analyse": analyse_source,
    "post.publish": publish_post,
    "metrics.sync": sync_metrics,
    "alert.send": alerts.send,
}


def on_final_failure(kind: str, payload: dict, message: str) -> None:
    """Show the failure on the thing the user cares about, not only in the job list."""
    if kind == "alert.send":
        with write() as s:
            log(s, "alert", None, f"A phone alert could not be delivered: {message}"[:600], "warn")
        return
    targets = {
        "video.check": (Video, "video_id"),
        "video.script": (Video, "video_id"),
        "video.produce": (Video, "video_id"),
        "source.analyse": (Source, "source_id"),
        "post.publish": (Post, "post_id"),
        "ideas.generate": (Channel, "channel_id"),
        "metrics.sync": (Connection, "connection_id"),
    }
    model, key = targets[kind]
    with write() as s:
        row = s.get(model, payload[key])
        if row is None:
            return
        name = getattr(row, "title", None) or getattr(row, "name", None) or getattr(row, "label", None)
        if model in (Video, Source, Post) and kind != "video.check":
            row.error = message
            row.status = "failed"
        if model is Video and kind != "video.check":
            row.stage = ""
        if model is Post:
            name = row.video.title
        log(s, model.__name__.lower(), row.id, f"{kind} failed for '{name}': {message}"[:600], "error")


def retry_source(s, source: Source, count: int = 8) -> None:
    if source.status in ("queued", "working"):
        raise StudioError("This footage is already being analysed.")
    source.status, source.error = "queued", ""
    enqueue(s, "source.analyse", str(source.id), {"source_id": source.id, "count": count}, max_attempts=3)
