"""YouTube Data API v3: login, resumable upload, statistics."""

from __future__ import annotations

import time
from urllib.parse import urlencode

import httpx

from ..domain.errors import PermanentError, RetryableError, WaitError
from ..infra.settings import get_settings
from . import base
from .base import LoginExpired, Published, Upload

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
WAIT_REASONS = {"quotaExceeded", "uploadLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"}


def redirect_uri() -> str:
    return f"{get_settings().base_url}/oauth/youtube/callback"


def login_url(state: str) -> str:
    return f"{AUTH}?" + urlencode(
        {
            "client_id": get_settings().youtube_client_id,
            "redirect_uri": redirect_uri(),
            "response_type": "code",
            "scope": SCOPES,
            "access_type": "offline",
            "prompt": "consent select_account",
            "state": state,
        }
    )


def _token(client: httpx.Client, **fields) -> dict:
    s = get_settings()
    try:
        r = client.post(
            TOKEN, data={"client_id": s.youtube_client_id, "client_secret": s.youtube_client_secret, **fields}
        )
    except httpx.HTTPError as e:
        raise RetryableError(f"Google login is unreachable: {e}") from e
    if r.status_code >= 500:
        raise RetryableError("Google login is having problems.")
    if r.is_error:
        raise LoginExpired("YouTube access was revoked or has expired. Connect the channel again.")
    data = r.json()
    return {"access_token": data["access_token"], "expires_at": time.time() + data["expires_in"], **(
        {"refresh_token": data["refresh_token"]} if "refresh_token" in data else {}
    )}  # fmt: skip


def finish_login(code: str) -> list[dict]:
    with base.http() as client:
        secret = _token(client, grant_type="authorization_code", code=code, redirect_uri=redirect_uri())
        r = client.get(
            f"{API}/channels",
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {secret['access_token']}"},
        )
        _check(r)
        items = r.json().get("items", [])
    if not items:
        raise PermanentError("That Google account has no YouTube channel.")
    return [{"external_id": c["id"], "label": c["snippet"]["title"], "secret": secret} for c in items]


def _check(r: httpx.Response) -> None:
    if r.is_success:
        return
    try:
        error = r.json()["error"]
        message, reason = error["message"], (error.get("errors") or [{}])[0].get("reason", "")
    except (ValueError, KeyError, TypeError, AttributeError):
        message, reason = r.text[:200], ""
    if r.status_code == 401:
        raise LoginExpired("YouTube no longer accepts this login. Connect the channel again.")
    if reason in WAIT_REASONS:
        raise WaitError(f"YouTube limit reached ({reason}). Trying again later.", 3 * 3600)
    if r.status_code >= 500 or r.status_code == 429:
        raise RetryableError(f"YouTube is having problems ({r.status_code}).")
    raise PermanentError(f"YouTube refused: {message}")


def _access(client: httpx.Client, secret: dict, save) -> str:
    if secret.get("expires_at", 0) < time.time() + 300:
        secret.update(_token(client, grant_type="refresh_token", refresh_token=secret.get("refresh_token", "")))
        save(secret)
    return secret["access_token"]


def fit_tags(tags: list[str], limit: int = 500) -> list[str]:
    """YouTube rejects the whole upload if tags, commas and implied quotes exceed 500 characters."""
    kept, used = [], 0
    for tag in tags:
        cost = len(tag) + (2 if " " in tag else 0) + (1 if kept else 0)
        if used + cost <= limit:
            kept.append(tag)
            used += cost
    return kept


def _metadata(up: Upload) -> dict:
    return {
        "snippet": {
            "title": up.title,
            "description": up.caption,
            "tags": fit_tags(up.hashtags),
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": up.privacy,
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": up.synthetic,
        },
    }


def _received(r: httpx.Response) -> int:
    value = r.headers.get("Range", "")
    return int(value.rsplit("-", 1)[1]) + 1 if "-" in value else 0


def publish(up: Upload) -> Published:
    size = up.file.stat().st_size
    with base.http(timeout=900) as client:
        try:
            auth = {"Authorization": f"Bearer {_access(client, up.secret, up.save_secret)}"}
            start = 0
            if up.resume.get("session"):
                probe = client.put(
                    up.resume["session"], headers={**auth, "Content-Range": f"bytes */{size}"}, content=b""
                )
                if probe.status_code in (200, 201):
                    return _cover(client, auth, _done(probe.json(), up), up)
                if probe.status_code == 308:
                    start = _received(probe)
                elif probe.status_code in (404, 410):
                    if up.resume.get("sending"):
                        up.remember(session=None, sending=None)  # a person who retries has checked
                        raise PermanentError(
                            "The upload session vanished after the file was sent, so the video may already be on "
                            "YouTube. Check YouTube Studio before retrying."
                        )
                    up.remember(session=None)
                else:
                    _check(probe)
            if not up.resume.get("session"):
                r = client.post(
                    UPLOAD,
                    params={"uploadType": "resumable", "part": "snippet,status"},
                    headers={
                        **auth,
                        "X-Upload-Content-Length": str(size),
                        "X-Upload-Content-Type": "video/mp4",
                    },
                    json=_metadata(up),
                )
                _check(r)
                up.remember(session=r.headers["Location"])
            up.remember(sending=True)
            with up.file.open("rb") as handle:
                handle.seek(start)
                r = client.put(
                    up.resume["session"],
                    headers={
                        **auth,
                        "Content-Type": "video/mp4",
                        "Content-Length": str(size - start),
                        "Content-Range": f"bytes {start}-{size - 1}/{size}",
                    },
                    content=iter(lambda: handle.read(1 << 20), b""),
                )
        except httpx.HTTPError as e:
            raise RetryableError(f"The YouTube upload was interrupted and will resume: {e}") from e
        if r.status_code == 308:
            raise RetryableError("YouTube received part of the file. The upload will resume.")
        _check(r)
        return _cover(client, auth, _done(r.json(), up), up)


def _cover(client: httpx.Client, auth: dict, done: Published, up: Upload) -> Published:
    """Set the thumbnail. The video is already up, so a problem here is only ever a note."""
    if up.cover is None or not up.cover.is_file():
        return done
    try:
        r = client.post(
            "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
            params={"videoId": done.external_id, "uploadType": "media"},
            headers={**auth, "Content-Type": "image/jpeg"},
            content=up.cover.read_bytes(),
        )
        problem = "" if r.is_success else f"YouTube refused it ({r.status_code})"
    except (httpx.HTTPError, OSError) as e:
        problem = type(e).__name__
    if problem:
        hint = "Custom thumbnails need a phone-verified YouTube account."
        done.note = f"{done.note} The cover was not set: {problem}. {hint}".strip()
    return done


def _done(data: dict, up: Upload) -> Published:
    actual = data.get("status", {}).get("privacyStatus", up.privacy)
    note = ""
    if actual != up.privacy:
        note = f"YouTube set this to {actual} instead of {up.privacy}. Your API project may need Google's audit."
    return Published(data["id"], f"https://youtu.be/{data['id']}", note)


def metrics(secret: dict, ids: list[str], save) -> dict[str, dict]:
    found = {}
    with base.http() as client:
        try:
            auth = {"Authorization": f"Bearer {_access(client, secret, save)}"}
            for i in range(0, len(ids), 50):
                params = {"part": "statistics", "id": ",".join(ids[i : i + 50])}
                r = client.get(f"{API}/videos", params=params, headers=auth)
                _check(r)
                for item in r.json()["items"]:
                    stats = item["statistics"]
                    found[item["id"]] = {
                        "views": int(stats.get("viewCount", 0)),
                        "likes": int(stats.get("likeCount", 0)),
                        "comments": int(stats.get("commentCount", 0)),
                    }
        except httpx.HTTPError as e:
            raise RetryableError(f"YouTube is unreachable: {e}") from e
    return found
