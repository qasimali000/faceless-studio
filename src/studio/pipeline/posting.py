"""Background jobs that talk to the platforms: posting videos and reading their numbers."""

from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy import func, select

from ..domain.errors import PermanentError, WaitError
from ..domain.models import Channel, Connection, Post
from ..infra.crypto import seal, unseal
from ..infra.db import log, read, write
from ..infra.settings import get_settings
from ..publishing import PLATFORM_APIS
from ..publishing.base import LoginExpired, Published, Upload
from . import services


def _check_cap(channel: Channel) -> None:
    settings = get_settings()
    recent = (
        select(func.count(Post.id))
        .join(Channel, Channel.id == Post.channel_id)
        .where(
            Post.status == "published",
            Post.mode == "live",
            Post.published_at > time.time() - 86400,
            Channel.platform == channel.platform,
        )
    )
    cap = settings.youtube_daily_cap
    if channel.platform == "instagram":
        recent, cap = (
            recent.where(Channel.connection_id == channel.connection_id),
            settings.instagram_daily_cap,
        )
    with read() as s:
        if s.scalar(recent) >= cap:
            raise WaitError(f"Daily {channel.platform.title()} limit of {cap} posts reached.", 1800)


def publish_post(p: dict) -> None:
    with write() as s:
        post = services.need(s, Post, p["post_id"])
        if post.status not in ("scheduled", "publishing"):
            return
        video, channel, connection = post.video, post.channel, post.channel.connection
        # A post that began in one mode finishes in it, whatever the channel is switched to meanwhile.
        post.mode = post.mode if post.status == "publishing" else channel.mode
        post.status = "publishing"
    if not video.output_path or not Path(video.output_path).exists():
        raise PermanentError("The rendered video file is missing.")

    if post.mode == "sandbox":
        result = Published(f"sandbox-{post.id}", f"/media/videos/{video.id}", "Sandbox: nothing was uploaded.")
    else:
        if time.time() - post.scheduled_at > 48 * 3600:
            raise PermanentError("Gave up after two days of waiting.")
        if connection is None or connection.status != "ok":
            raise PermanentError("Connect the account again, then retry this post.")
        _check_cap(channel)

        def save_resume(value: dict) -> None:
            with write() as s:
                services.need(s, Post, post.id).resume = value

        upload = Upload(
            file=Path(video.output_path),
            title=video.title,
            description=video.description,
            hashtags=video.hashtags,
            privacy=channel.privacy,
            synthetic=video.synthetic,
            secret=unseal(connection.secret),
            resume=dict(post.resume),
            save_resume=save_resume,
            cover_at=float(video.script.get("cover") or 0),
            cover=Path(video.thumb_path) if video.format == "long" and video.thumb_path else None,
            save_secret=lambda value: _save_secret(connection.id, value),
        )
        try:
            result = PLATFORM_APIS[channel.platform].publish(upload)
        except LoginExpired:
            _expire(connection.id)
            raise
    with write() as s:
        post = services.need(s, Post, p["post_id"])
        post.status, post.published_at, post.error = "published", time.time(), ""
        post.external_id, post.url, post.note = result.external_id, result.url, result.note
        verb = "Sandbox post of" if post.mode == "sandbox" else "Posted"
        log(s, "post", post.id, f"{verb} '{video.title}' on {channel.name}", "warn" if post.mode == "live" and
            result.note else "good")  # fmt: skip


def _save_secret(connection_id: int, value: dict) -> None:
    with write() as s:
        services.need(s, Connection, connection_id).secret = seal(value)


def _expire(connection_id: int) -> None:
    with write() as s:
        connection = services.need(s, Connection, connection_id)
        connection.status = "expired"
        log(s, "connection", connection.id, f"{connection.label} needs to be connected again", "error")


def sync_metrics(p: dict) -> None:
    with read() as s:
        connection = services.need(s, Connection, p["connection_id"])
        rows = s.execute(
            select(Post.id, Post.external_id)
            .join(Channel, Channel.id == Post.channel_id)
            .where(
                Channel.connection_id == connection.id,
                Post.status == "published",
                Post.mode == "live",
                Post.external_id != "",
                Post.published_at > time.time() - 30 * 86400,
            )
        ).all()
    if not rows or connection.status != "ok":
        return
    api = PLATFORM_APIS[connection.platform]
    try:
        found = api.metrics(unseal(connection.secret), [r[1] for r in rows], lambda v: _save_secret(connection.id, v))
    except LoginExpired:
        _expire(connection.id)
        raise
    with write() as s:
        for post_id, external_id in rows:
            if external_id in found:
                services.need(s, Post, post_id).metrics = {**found[external_id], "at": time.time()}
