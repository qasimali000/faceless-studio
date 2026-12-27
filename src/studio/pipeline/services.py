"""What the studio can do. Used by both the web API and the background jobs."""

from __future__ import annotations

import time
from pathlib import Path
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domain import preflight
from ..domain.errors import PermanentError, StudioError
from ..domain.models import Channel, Highlight, Idea, Post, Source, Video
from ..domain.schedule import next_free_slot
from ..domain.states import move
from ..infra.db import log
from ..infra.queue import enqueue
from ..providers.media import probe
from ..publishing.base import caption


def need(s: Session, model, id_: int):
    row = s.get(model, id_)
    if row is None:
        raise StudioError(f"That {model.__name__.lower()} no longer exists.")
    return row


def start_ideas(s: Session, channel: Channel, count: int, topic: str = "", trends: bool = False) -> bool:
    payload = {"channel_id": channel.id, "count": count, "topic": topic, "trends": trends}
    return enqueue(s, "ideas.generate", str(channel.id), payload) is not None


def check_format(channel: Channel, name: str) -> None:
    if name == "long" and channel.platform != "youtube":
        raise StudioError("Long widescreen videos are for YouTube channels.")


def voice_name(channel: Channel) -> str:
    return f"{channel.style.get('voice_provider', 'macos')}:{channel.style.get('voice', '')}"


def speaking_pace(s: Session, channel: Channel) -> float:
    """Words per second in recent videos with the channel's current voice, so scripts come out at the right length."""
    recent = s.scalars(
        select(Video)
        .where(Video.channel_id == channel.id, Video.kind == "narrated", Video.duration > 20)
        .order_by(Video.id.desc())
        .limit(20)
    )
    voice = voice_name(channel)
    paces = [len(spoken_text(v).split()) / v.duration for v in recent if v.script.get("voice") == voice][:5]
    usual = 2.6 if voice.startswith("kokoro") else 3.0
    return min(max(median(paces), 2.0), 4.0) if paces else usual


def start_video(s: Session, idea: Idea, format_: str | None = None) -> Video:
    if idea.status in ("used", "archived"):
        raise StudioError("This idea has already been used or archived.")
    channel = need(s, Channel, idea.channel_id)
    format_ = format_ or ("long" if channel.style.get("format") == "long" else "short")
    check_format(channel, format_)
    video = Video(
        channel_id=idea.channel_id,
        idea_id=idea.id,
        kind="narrated",
        format=format_,
        title=idea.title,
        synthetic=bool(channel.style.get("synthetic")),
    )
    s.add(video)
    s.flush()
    idea.status = "used"
    write_script(s, video)
    log(s, "video", video.id, f"Started '{video.title}'")
    return video


def write_script(s: Session, video: Video, feedback: str = "") -> None:
    if video.kind != "narrated":
        raise StudioError("Only narrated videos have a generated script.")
    move(video, "scripting")
    video.stage = "Writing the script"
    enqueue(s, "video.script", str(video.id), {"video_id": video.id, "feedback": feedback})


def refuse_if_posted(s: Session, video: Video) -> None:
    pending = select(Post).where(Post.video_id == video.id, Post.status.in_(("publishing", "published")))
    if s.scalars(pending).first():
        raise StudioError("This video has already been posted, so it cannot be changed.")


def check_again(s: Session, video: Video) -> None:
    if video.status not in ("script_review", "review", "approved"):
        raise StudioError("There is nothing to check yet.")
    if enqueue(s, "video.check", str(video.id), {"video_id": video.id}, max_attempts=2) is None:
        raise StudioError("It is already being checked.")


def produce(s: Session, video: Video) -> None:
    refuse_if_posted(s, video)
    if video.kind == "narrated" and not any(x["narration"].strip() for x in video.script.get("scenes", [])):
        raise StudioError("The script is empty.")
    for post in s.scalars(select(Post).where(Post.video_id == video.id)):
        post.resume = {}  # any half-finished upload belongs to the old file
    move(video, "producing")
    video.stage = "Waiting for a render slot"
    enqueue(s, "video.produce", str(video.id), {"video_id": video.id}, max_attempts=3)


def make_clip(s: Session, pick: Highlight, channel: Channel) -> Video:
    source = need(s, Source, pick.source_id)
    if channel.kind != "clips":
        raise StudioError("Choose a clipping channel.")
    video = Video(
        channel_id=channel.id,
        source_id=source.id,
        kind="clip",
        title=pick.title,
        description=pick.title + (f"\n\nCredit: {source.credit}" if source.credit else ""),
        hashtags=list(channel.style.get("hashtags", [])),
        script={"start": pick.start, "end": pick.end, "header": pick.header, "commentary": pick.commentary},
        synthetic=bool(channel.style.get("synthetic")),
    )
    s.add(video)
    s.flush()
    pick.status = "used"
    produce(s, video)
    log(s, "video", video.id, f"Started clip '{video.title}'")
    return video


def spoken_text(video: Video) -> str:
    if video.kind == "narrated":
        return " ".join(x["narration"] for x in video.script.get("scenes", []))
    return " ".join([video.script.get("commentary", ""), video.script.get("text", "")])


def run_checks(s: Session, video: Video, channel: Channel | None = None) -> list[dict]:
    from .review import facts_current  # review uses this module

    channel = channel or need(s, Channel, video.channel_id)
    look = video.script.get("look")
    info = probe(video.output_path)
    earlier = s.scalars(
        select(Video)
        .where(
            Video.channel_id == channel.id,
            Video.id != video.id,
            Video.status.in_(("review", "approved")),
        )
        .order_by(Video.id.desc())
        .limit(200)
    )
    return preflight.run(
        preflight.Facts(
            platform=channel.platform,
            kind=video.kind,
            format=video.format,
            title=video.title,
            caption=caption(video.description, video.hashtags),
            hashtags=video.hashtags,
            text=spoken_text(video),
            duration=info.duration,
            width=info.width,
            height=info.height,
            placeholder=video.placeholder,
            rights=need(s, Source, video.source_id).rights if video.source_id else "",
            commentary=video.script.get("commentary", ""),
            footage=tuple(video.script.get("footage", ())),
            news=video.kind == "narrated" and bool(channel.style.get("news")),
            keyword=video.script.get("keyword", ""),
            facts=video.script["facts"] if facts_current(video) else None,
            look=look if look and look["file"] == Path(video.output_path).name else None,
            earlier=tuple((v.title, spoken_text(v)) for v in earlier),
        )
    )


def free_slot(s: Session, channel: Channel) -> float | None:
    taken = s.scalars(select(Post.scheduled_at).where(Post.channel_id == channel.id, Post.status != "cancelled"))
    return next_free_slot(channel.slot_days, channel.slot_times, channel.timezone, taken, time.time())


def schedule(s: Session, video: Video, channel: Channel, at: float | None = None) -> Post:
    """Put an approved video on a channel's calendar. Without a time, takes the next free slot."""
    if video.status != "approved":
        raise StudioError("Approve the video before scheduling it.")
    if channel.archived:
        raise StudioError(f"{channel.name} is archived.")
    if channel.mode == "live":
        if channel.connection_id is None:
            raise StudioError(f"{channel.name} is live but has no account connected.")
        problems = [c["message"] for c in run_checks(s, video, channel) if c["level"] == "block"]
        if problems:
            raise StudioError(f"Cannot post to {channel.name}: {problems[0]}")
        same_account = (
            select(Post)
            .join(Channel, Channel.id == Post.channel_id)
            .where(
                Post.video_id == video.id,
                Post.channel_id != channel.id,
                Channel.connection_id == channel.connection_id,
                Post.status.in_(("scheduled", "publishing", "published")),
            )
        )
        if s.scalars(same_account).first():
            raise StudioError("This video is already going to that same account through another channel.")
    at = at or free_slot(s, channel)
    if at is None:
        raise StudioError(f"{channel.name} has no posting slots. Add some, or pick a time.")
    post = s.scalar(select(Post).where(Post.video_id == video.id, Post.channel_id == channel.id))
    if post is None:
        post = Post(video_id=video.id, channel_id=channel.id, scheduled_at=at)
        s.add(post)
    elif post.status in ("publishing", "published"):
        raise StudioError(f"Already posted to {channel.name}.")
    # Keep post.resume: a failed post may be half uploaded, and forgetting that risks a double post.
    post.scheduled_at, post.status, post.error = at, "scheduled", ""
    s.flush()
    log(s, "post", post.id, f"Scheduled '{video.title}' on {channel.name}")
    return post


def approve(s: Session, video: Video) -> None:
    video.checks = run_checks(s, video)
    channel = need(s, Channel, video.channel_id)
    if channel.mode == "live" and preflight.blocked(video.checks):
        first = next(c["message"] for c in video.checks if c["level"] == "block")
        raise StudioError(f"Fix this first: {first}")
    move(video, "approved")
    log(s, "video", video.id, f"Approved '{video.title}'", "good")


def cancel(s: Session, post: Post) -> None:
    if post.status not in ("scheduled", "missed", "failed"):
        raise StudioError(f"A post that is {post.status} cannot be cancelled.")
    post.status = "cancelled"
    log(s, "post", post.id, f"Cancelled '{post.video.title}' on {post.channel.name}")


def attach_script(video: Video, script: dict) -> None:
    """Replace a script with one a person edited."""
    if video.status not in ("script_review", "review", "approved", "failed", "rejected"):
        raise PermanentError("Wait for the current step to finish before editing.")
    video.script = script
    video.placeholder = False
