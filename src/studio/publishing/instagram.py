"""Instagram Graph API through Facebook Login: login, Reels upload, insights."""

from __future__ import annotations

import re
import time
from pathlib import Path
from urllib.parse import urlencode

import httpx

from ..domain.errors import PermanentError, RetryableError, WaitError
from ..infra.settings import get_settings
from ..providers.media import ffmpeg
from . import base
from .base import LoginExpired, Published, Upload

SCOPES = (
    "instagram_basic,instagram_content_publish,instagram_manage_insights,"
    "pages_show_list,pages_read_engagement,business_management"
)
RATE_CODES = {4, 9, 17, 32, 613}


def _graph(path: str) -> str:
    return f"https://graph.facebook.com/{get_settings().graph_version}/{path}"


def redirect_uri() -> str:
    return f"{get_settings().base_url}/oauth/instagram/callback"


def login_url(state: str) -> str:
    s = get_settings()
    query = {
        "client_id": s.meta_app_id,
        "redirect_uri": redirect_uri(),
        "state": state,
        "scope": SCOPES,
        "response_type": "code",
    }
    return f"https://www.facebook.com/{s.graph_version}/dialog/oauth?{urlencode(query)}"


def _check(r: httpx.Response) -> dict:
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.is_success and "error" not in data:
        return data
    error = data.get("error") or {}
    error = error if isinstance(error, dict) else {"message": str(error)}
    code, message = error.get("code"), error.get("error_user_msg") or error.get("message") or r.text[:200]
    if code == 190:
        raise LoginExpired("Instagram no longer accepts this login. Connect the account again.")
    if code in RATE_CODES:
        raise WaitError(f"Instagram limit reached: {message}", 3600)
    if r.status_code >= 500 or error.get("is_transient"):
        raise RetryableError(f"Instagram is having problems: {message}")
    raise PermanentError(f"Instagram refused: {message}")


def recent_posts(secret: dict, username: str) -> list[dict]:
    """Another professional account's public posts (Meta calls this Business Discovery)."""
    if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", username):
        raise PermanentError(f"'{username}' is not an Instagram username.")
    media = "media.limit(25){caption,permalink,timestamp,like_count,comments_count,view_count}"
    params = {"fields": f"business_discovery.username({username}){{{media}}}"}
    with base.http() as client:
        try:
            auth = {"Authorization": f"OAuth {secret['token']}"}
            data = _check(client.get(_graph(secret["user"]), params=params, headers=auth))
        except httpx.HTTPError as e:
            raise RetryableError(f"Instagram could not be reached: {type(e).__name__}") from e
    return data.get("business_discovery", {}).get("media", {}).get("data", [])


def finish_login(code: str) -> list[dict]:
    s = get_settings()
    app = {"client_id": s.meta_app_id, "client_secret": s.meta_app_secret}
    found, url = [], _graph("me/accounts")
    with base.http() as client:
        short = _check(
            client.get(_graph("oauth/access_token"), params={**app, "redirect_uri": redirect_uri(), "code": code})
        )
        # Page tokens issued from a long-lived user token do not expire on a timer.
        long = _check(
            client.get(
                _graph("oauth/access_token"),
                params={**app, "grant_type": "fb_exchange_token", "fb_exchange_token": short["access_token"]},
            )
        )
        params = {
            "fields": "name,access_token,instagram_business_account{id,username}",
            "limit": 100,
            "access_token": long["access_token"],
        }
        while url:
            page = _check(client.get(url, params=params))
            for item in page.get("data", []):
                account = item.get("instagram_business_account")
                if account:
                    label = "@" + account.get("username", item["name"])
                    secret = {"token": item["access_token"], "user": account["id"]}
                    secret["login"] = long["access_token"]  # the person's own key, see _send
                    found.append({"external_id": account["id"], "label": label, "secret": secret})
            after = page.get("paging", {}).get("cursors", {}).get("after")
            url = url if after and page["paging"].get("next") else None
            params = {**params, "after": after}
    if not found:
        raise PermanentError(
            "No Instagram professional accounts found. Each one must be linked to a Facebook Page you manage."
        )
    return found


def publish(up: Upload) -> Published:
    auth = {"Authorization": f"OAuth {up.secret['token']}"}
    file = _lighter(up.file) if up.resume.get("light") else up.file
    user, size = up.secret["user"], file.stat().st_size
    with base.http(timeout=900) as client:
        try:
            if not up.resume.get("container"):
                fields = {"upload_type": "resumable", "media_type": "REELS", "caption": up.caption}
                if up.cover_at > 0:
                    fields["thumb_offset"] = str(round(up.cover_at * 1000))
                if up.synthetic:
                    fields["is_ai_generated"] = "true"
                made = _check(client.post(_graph(f"{user}/media"), headers=auth, data=fields))
                up.remember(container=made["id"])
            container = up.resume["container"]
            state = _state(client, auth, container)
            code = state.get("status_code")
            if code == "PUBLISHED":
                return _find(client, auth, user, up)
            if code in ("ERROR", "EXPIRED"):
                up.remember(container=None, uploaded=None, publish_sent=None)
                detail = state.get("status") or code
                raise RetryableError(f"Instagram could not process the video: {detail}")
            if not up.resume.get("uploaded"):
                phase = (state.get("video_status") or {}).get("uploading_phase") or {}
                start = int(phase.get("bytes_transferred") or 0)
                if start < size:
                    _send(client, auth, container, up, file, start, size)
                up.remember(uploaded=True)
                state = _state(client, auth, container)
                code = state.get("status_code")
            if code != "FINISHED":
                raise WaitError("Instagram is processing the video.", 30)
            # If a publish request went out and we never heard back, give it time to show up as PUBLISHED.
            if time.time() - up.resume.get("publish_sent", 0) < 180:
                raise WaitError("Confirming with Instagram whether the last attempt went through.", 60)
            up.remember(publish_sent=time.time())
            sent = client.post(_graph(f"{user}/media_publish"), headers=auth, data={"creation_id": container})
        except httpx.HTTPError as e:
            raise RetryableError(f"The connection to Instagram dropped: {e}") from e
        if sent.status_code < 500:
            try:
                media = _check(sent)["id"]
            except (PermanentError, WaitError):
                up.remember(publish_sent=None)  # a clear no: safe to send again later
                raise
            return Published(media, _permalink(client, auth, media))
        raise RetryableError("Instagram did not confirm the post. Checking before trying again.")


def _state(client, auth, container) -> dict:
    return _check(client.get(_graph(container), headers=auth, params={"fields": "status_code,status,video_status"}))


def _lighter(file: Path) -> Path:
    """A 720p copy. Instagram processes a video while receiving it and gives up after about 35 seconds."""
    out = file.with_name(f"{file.stem}_light.mp4")
    if not out.exists():
        part = file.with_name(f"{file.stem}_light_{time.time_ns()}.part.mp4")
        ffmpeg(
            "-i", file, "-vf", "scale=720:-2", "-c:v", "libx264", "-preset", "slow", "-crf", 23, "-bf", 0, "-g", 60,
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", part,
        )  # fmt: skip
        part.replace(out)
    return out


def _send(client, auth, container, up: Upload, file: Path, start: int, size: int) -> None:
    """Send the file with the person's own key: this step refuses the Page's, whatever Meta's guide says."""
    mine = {"Authorization": f"OAuth {up.secret['login']}"} if up.secret.get("login") else auth
    reply = _push(client, mine, container, file, start, size)
    if _refused(reply):
        if mine is auth:  # connected before this key was kept
            raise PermanentError("Connect Instagram again on the Accounts page, then retry this post.")
        first = not up.resume.get("light")
        up.remember(container=None, light=True)  # nothing was published, so start over with a clean upload
        if first:
            raise WaitError("Instagram took too long over the full-size video. Sending a lighter copy.", 5)
        raise RetryableError("Instagram is slow and refused the lighter copy too. The studio will keep trying.")
    _check(reply)


def _refused(reply: httpx.Response) -> bool:
    try:
        return reply.is_error and reply.json()["debug_info"]["type"] == "ProcessingFailedError"
    except (ValueError, KeyError, TypeError):
        return False


def _push(client, auth, container, file: Path, start: int, size: int) -> httpx.Response:
    with file.open("rb") as handle:
        handle.seek(start)
        return client.post(
            f"https://rupload.facebook.com/ig-api-upload/{get_settings().graph_version}/{container}",
            headers={
                **auth,
                "offset": str(start),
                "file_size": str(size),
                "Content-Length": str(size - start),
            },
            content=iter(lambda: handle.read(1 << 20), b""),
        )


def _permalink(client, auth, media: str) -> str:
    try:
        reply = client.get(_graph(media), headers=auth, params={"fields": "permalink"})
        return reply.json().get("permalink", "") if reply.is_success else ""
    except (httpx.HTTPError, ValueError):
        return ""  # it is live; a missing link must not fail the post


def _find(client, auth, user: str, up: Upload) -> Published:
    """The post is live but we lost the reply. Look it up by caption."""
    recent = _check(
        client.get(_graph(f"{user}/media"), headers=auth, params={"fields": "id,caption,permalink", "limit": 20})
    )
    for item in recent.get("data", []):
        if (item.get("caption") or "").strip() == up.caption:
            return Published(item["id"], item.get("permalink", ""))
    return Published("", "", "Instagram confirms this is live, but the link could not be found.")


def metrics(secret: dict, ids: list[str], save) -> dict[str, dict]:
    found = {}
    auth = {"Authorization": f"OAuth {secret['token']}"}
    with base.http() as client:
        for media in ids:
            try:
                data = _check(
                    client.get(
                        _graph(f"{media}/insights"),
                        headers=auth,
                        params={"metric": "views,reach,likes,comments,saved,shares"},
                    )
                )
            except httpx.HTTPError as e:
                raise RetryableError(f"Instagram is unreachable: {e}") from e
            except LoginExpired:
                raise
            except PermanentError:
                continue  # deleted post, or insights not ready
            found[media] = {m["name"]: m["values"][0]["value"] for m in data.get("data", []) if m.get("values")}
    return found
