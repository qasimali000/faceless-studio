"""Publishing against fake platforms that fail at the worst moments. The rule: never post twice."""

import time

import httpx
import pytest

from studio.domain.errors import PermanentError, RetryableError, WaitError
from studio.publishing import base, instagram, youtube
from studio.publishing.base import LoginExpired, Upload

BODY = bytes(range(256)) * 4096  # 1 MB


@pytest.fixture
def upload(tmp_path):
    file = tmp_path / "v.mp4"
    file.write_bytes(BODY)
    saved = {}

    def make(**changes):
        fields = dict(
            file=file, title="T", description="D", hashtags=["tag"], privacy="public", synthetic=False,
            secret={"access_token": "t", "expires_at": time.time() + 9999, "token": "t", "user": "7"},
            resume=dict(saved), save_resume=lambda v: (saved.clear(), saved.update(v)),
        )  # fmt: skip
        return Upload(**{**fields, **changes})

    make.saved = saved
    return make


@pytest.fixture
def serve(monkeypatch):
    def install(handler):
        monkeypatch.setattr(base, "http", lambda timeout=60: httpx.Client(transport=httpx.MockTransport(handler)))

    return install


class FakeYouTube:
    def __init__(self, privacy="public"):
        self.data, self.videos, self.privacy = b"", 0, privacy
        self.drop_after = self.lose_reply = None
        self.gone = False

    def __call__(self, r):
        if r.method == "POST":
            return httpx.Response(200, headers={"Location": "https://up.test/session"})
        if self.gone:
            return httpx.Response(404)
        span = r.headers["Content-Range"]
        if not span.startswith("bytes */"):
            assert int(span.split()[1].split("-")[0]) == len(self.data), "must resume at the right byte"
            chunk = r.read()
            if self.drop_after:
                self.data += chunk[: self.drop_after]
                self.drop_after = None
                raise httpx.ReadError("dropped")
            self.data += chunk
        if len(self.data) < len(BODY):
            headers = {"Range": f"bytes=0-{len(self.data) - 1}"} if self.data else {}
            return httpx.Response(308, headers=headers)
        self.videos = 1
        if self.lose_reply:
            self.lose_reply = False
            raise httpx.ReadError("dropped")
        return httpx.Response(200, json={"id": "abc", "status": {"privacyStatus": self.privacy}})


def test_youtube_resumes_after_a_drop(serve, upload):
    fake = FakeYouTube()
    fake.drop_after = 300_000
    serve(fake)
    with pytest.raises(RetryableError):
        youtube.publish(upload())
    assert youtube.publish(upload()).external_id == "abc"
    assert fake.data == BODY


def test_youtube_lost_reply_does_not_upload_twice(serve, upload):
    fake = FakeYouTube()
    fake.lose_reply = True
    serve(fake)
    with pytest.raises(RetryableError):
        youtube.publish(upload())
    assert youtube.publish(upload()).external_id == "abc"
    assert len(fake.data) == len(BODY)


def test_youtube_stops_when_outcome_is_unknowable(serve, upload):
    fake = FakeYouTube()
    fake.lose_reply = True
    serve(fake)
    with pytest.raises(RetryableError):
        youtube.publish(upload())
    fake.gone = True
    with pytest.raises(PermanentError, match="may already be"):
        youtube.publish(upload())
    fake.gone, fake.data = False, b""
    assert youtube.publish(upload()).external_id == "abc"  # a person chose to retry


def test_youtube_forced_private_is_reported(serve, upload):
    serve(FakeYouTube(privacy="private"))
    assert "private instead of public" in youtube.publish(upload()).note


def test_youtube_quota_waits_and_revoked_login_stops(serve, upload):
    error = {"error": {"message": "m", "errors": [{"reason": "quotaExceeded"}]}}
    serve(lambda r: httpx.Response(403, json=error))
    with pytest.raises(WaitError):
        youtube.publish(upload())
    serve(lambda r: httpx.Response(400, json={"error": "invalid_grant"}))
    with pytest.raises(LoginExpired):
        youtube.publish(upload(secret={"refresh_token": "r"}))


class FakeInstagram:
    def __init__(self):
        self.status, self.posts, self.received = "IN_PROGRESS", 0, 0
        self.lose_reply = False
        self.refuse = None

    def __call__(self, r):
        path = r.url.path
        if r.url.host == "rupload.facebook.com":
            self.received += len(r.read())
            return httpx.Response(200, json={"success": True})
        if path.endswith("/media_publish"):
            if self.refuse:
                return httpx.Response(400, json={"error": {"code": self.refuse, "message": "limit"}})
            self.posts, self.status = self.posts + 1, "PUBLISHED"
            if self.lose_reply:
                raise httpx.ReadError("dropped")
            return httpx.Response(200, json={"id": "900"})
        if path.endswith("/7/media"):
            if r.method == "POST":
                return httpx.Response(200, json={"id": "55"})
            return httpx.Response(200, json={"data": [{"id": "900", "caption": "D\n\n#tag", "permalink": "u"}]})
        if path.endswith("/55"):
            return httpx.Response(200, json={"status_code": self.status})
        return httpx.Response(200, json={"permalink": "u"})


def test_instagram_waits_for_processing_then_posts(serve, upload):
    fake = FakeInstagram()
    serve(fake)
    with pytest.raises(WaitError):
        instagram.publish(upload())
    fake.status = "FINISHED"
    result = instagram.publish(upload())
    assert (result.external_id, result.url, fake.posts) == ("900", "u", 1)
    assert fake.received == len(BODY)


def test_instagram_lost_reply_does_not_post_twice(serve, upload):
    fake = FakeInstagram()
    fake.status, fake.lose_reply = "FINISHED", True
    serve(fake)
    with pytest.raises(RetryableError):
        instagram.publish(upload())
    assert instagram.publish(upload()).external_id == "900"
    assert fake.posts == 1


def test_instagram_unconfirmed_post_is_not_rushed(serve, upload):
    fake = FakeInstagram()
    fake.status = "FINISHED"
    serve(fake)
    upload.saved.update(container="55", uploaded=True, publish_sent=time.time())
    with pytest.raises(WaitError, match="Confirming"):
        instagram.publish(upload())
    assert fake.posts == 0


def test_instagram_limits_wait_and_expired_login_stops(serve, upload):
    fake = FakeInstagram()
    fake.status, fake.refuse = "FINISHED", 9
    serve(fake)
    with pytest.raises(WaitError):
        instagram.publish(upload())
    assert "publish_sent" not in upload.saved
    fake.refuse = 190
    with pytest.raises(LoginExpired):
        instagram.publish(upload())


def test_instagram_is_told_which_moment_is_the_cover(serve, upload):
    sent = {}

    def handler(r):
        if r.url.path.endswith("/7/media"):
            sent.update(httpx.QueryParams(r.content.decode()))
            return httpx.Response(200, json={"id": "c1"})
        return httpx.Response(200, json={"status_code": "IN_PROGRESS"})

    serve(handler)
    with pytest.raises(WaitError):
        instagram.publish(upload(cover_at=7.25))
    assert sent["thumb_offset"] == "7250"


@pytest.mark.parametrize(("status", "note"), [(200, ""), (403, "The cover was not set")])
def test_a_refused_thumbnail_never_undoes_a_post(serve, upload, tmp_path, status, note):
    fake, covers = FakeYouTube(), []
    picture = tmp_path / "c.jpg"
    picture.write_bytes(b"jpg")

    def handler(r):
        if "thumbnails" in r.url.path:
            covers.append(r.url.params["videoId"])
            return httpx.Response(status, json={})
        return fake(r)

    serve(handler)
    done = youtube.publish(upload(cover=picture))
    assert (done.external_id, covers) == ("abc", ["abc"]) and note in done.note
    assert bool(done.note) == bool(note)


@pytest.mark.parametrize("login", ["mine", None])
def test_instagram_upload_uses_the_persons_key(serve, upload, login):
    used = []

    def handler(r):
        if r.url.host == "rupload.facebook.com":
            used.append(r.headers["authorization"])
            assert r.read() == BODY
            if used[-1] == "OAuth mine":
                return httpx.Response(200, json={"success": True})
            return httpx.Response(500, json={"debug_info": {"type": "ProcessingFailedError", "message": "{}"}})
        if r.url.path.endswith("/7/media"):
            return httpx.Response(200, json={"id": "c1"})
        return httpx.Response(200, json={"status_code": "IN_PROGRESS"})

    serve(handler)
    secret = {"token": "page", "user": "7", **({"login": login} if login else {})}
    with pytest.raises(WaitError if login else PermanentError) as error:
        instagram.publish(upload(secret=secret))
    assert used == ["OAuth mine" if login else "OAuth page"]
    assert "debug_info" not in str(error.value)
    assert bool(upload.saved.get("uploaded")) == bool(login)


def test_instagram_sends_a_lighter_copy_when_the_full_one_is_refused(serve, upload, monkeypatch):
    made, sent = [], []
    monkeypatch.setattr(instagram, "ffmpeg", lambda *a: a[-1].write_bytes(b"light"))

    def handler(r):
        if r.url.host == "rupload.facebook.com":
            sent.append((r.url.path.split("/")[-1], r.read()))
            if len(sent) < 3:
                error = {"type": "ProcessingFailedError", "message": "Request processing failed"}
                return httpx.Response(400, json={"debug_info": error})
            return httpx.Response(200, json={"success": True})
        if r.url.path.endswith("/7/media"):
            made.append(1)
            return httpx.Response(200, json={"id": f"c{len(made)}"})
        if r.url.path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "m1"})
        return httpx.Response(200, json={"status_code": "FINISHED" if len(sent) == 3 else "IN_PROGRESS"})

    serve(handler)
    secret = {"token": "page", "user": "7", "login": "mine"}
    with pytest.raises(WaitError, match="lighter"):
        instagram.publish(upload(secret=secret))
    with pytest.raises(RetryableError):
        instagram.publish(upload(secret=secret))
    assert instagram.publish(upload(secret=secret)).external_id == "m1"
    assert sent == [("c1", BODY), ("c2", b"light"), ("c3", b"light")]  # a refused upload is never published
