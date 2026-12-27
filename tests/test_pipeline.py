"""Whole flows through the API and real workers' code, with speech and rendering faked for speed."""

import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from studio.domain.models import Channel, Connection, Idea, Job, Post, Source, Video
from studio.infra import queue
from studio.infra.crypto import seal
from studio.infra.db import read, write
from studio.pipeline import handlers, scheduler, worker
from studio.providers.media import Info
from studio.publishing import youtube
from studio.publishing.base import LoginExpired, Published
from studio.web.app import create_app


@pytest.fixture
def api(monkeypatch):
    info = Info(20, 1080, 1920, True)
    for module in (handlers, handlers.services):
        monkeypatch.setattr(module, "probe", lambda path: info)
    monkeypatch.setattr(handlers, "_speak", lambda c, text, folder: (folder / "v.wav", [("hi", 0, 1)]))
    monkeypatch.setattr(handlers.visuals, "find", lambda *a: ("bg.mp4", {"source": "library", "file": "bg.mp4"}))
    monkeypatch.setattr(handlers, "render", lambda segs, out, *a: out.write_bytes(b"x") and 20.0)
    monkeypatch.setattr(handlers, "thumbnail", lambda v, at, out: out.write_bytes(b"x"))
    return TestClient(create_app(), base_url="http://localhost:8787", headers={"x-studio": "1"})


def work():
    """Run everything that is due."""
    for _ in range(50):
        job = queue.claim("io", "t") or queue.claim("cpu", "t")
        if job is None:
            return
        worker.run_job(job)


def channel(api, **changes):
    body = {"name": "C", "platform": "youtube", "kind": "narrated", "niche": "space", **changes}
    reply = api.post("/api/channels", json=body)
    assert reply.status_code == 200, reply.text
    return reply.json()["id"]


def connect(status="ok"):
    with write() as s:
        c = Connection(platform="youtube", external_id="UC1", label="L", secret=seal({"a": 1}), status=status)
        s.add(c)
        s.flush()
        return c.id


def reviewed(api, channel_id, own_script=False):
    idea = api.post("/api/ideas", json={"channel_id": channel_id, "title": "Why Venus spins backwards"}).json()
    video = api.post(f"/api/ideas/{idea['id']}/video").json()["id"]
    work()
    if own_script:
        scenes = [{"narration": f"Unique words number {video} about planets and storms."}]
        assert api.patch(f"/api/videos/{video}", json={"scenes": scenes}).status_code == 200
    if api.get(f"/api/videos/{video}").json()["status"] == "script_review":
        assert api.post(f"/api/videos/{video}/produce").status_code == 200
        work()
    return video


def post_row(video):
    with read() as s:
        return s.scalar(select(Post).where(Post.video_id == video))


def test_idea_to_sandbox_post(api):
    c = channel(api)
    video = reviewed(api, c)
    assert api.get(f"/api/videos/{video}").json()["status"] == "review"
    assert api.post(f"/api/videos/{video}/approve").status_code == 200
    post = api.post(f"/api/videos/{video}/posts/schedule", json={"channel_ids": [c]}).json()[0]
    assert post["scheduled_at"] > time.time()
    api.post(f"/api/posts/{post['id']}/now")
    work()
    done = post_row(video)
    assert (done.status, done.mode) == ("published", "sandbox")


def test_live_channel_refuses_placeholder_and_unconnected(api):
    assert api.post("/api/channels", json={"name": "C", "platform": "youtube", "kind": "narrated", "mode": "live"})\
        .status_code == 409  # fmt: skip
    c = channel(api, mode="live", connection_id=connect())
    video = reviewed(api, c)
    reply = api.post(f"/api/videos/{video}/approve")
    assert reply.status_code == 409 and "placeholder" in reply.json()["error"]


def live_post(api, monkeypatch, outcome):
    monkeypatch.setattr(youtube, "publish", outcome)
    c = channel(api, mode="live", connection_id=connect())
    video = reviewed(api, c, own_script=True)
    assert api.post(f"/api/videos/{video}/approve").status_code == 200
    post = api.post(f"/api/videos/{video}/posts/schedule", json={"channel_ids": [c]}).json()[0]
    api.post(f"/api/posts/{post['id']}/now")
    work()
    return post_row(video)


def test_live_post_is_published_once_and_locked(api, monkeypatch):
    calls = []
    post = live_post(api, monkeypatch, lambda up: calls.append(up) or Published("abc", "https://youtu.be/abc"))
    assert (post.status, post.mode, post.external_id, len(calls)) == ("published", "live", "abc", 1)
    assert api.post(f"/api/posts/{post.id}/now").status_code == 409
    assert api.post(f"/api/videos/{post.video_id}/produce").status_code == 409


def test_expired_login_is_visible(api, monkeypatch):
    def expired(up):
        raise LoginExpired("Connect again")

    post = live_post(api, monkeypatch, expired)
    assert (post.status, post.error) == ("failed", "Connect again")
    assert api.get("/api/system").json()["connections"][0]["status"] == "expired"


def test_editing_an_approved_script_pulls_it_from_the_calendar(api):
    c = channel(api)
    video = reviewed(api, c)
    api.post(f"/api/videos/{video}/approve")
    api.post(f"/api/videos/{video}/posts/schedule", json={"channel_ids": [c]})
    api.patch(f"/api/videos/{video}", json={"scenes": [{"narration": "Something new."}]})
    assert post_row(video).status == "cancelled"
    assert api.get(f"/api/videos/{video}").json()["status"] == "review"


def test_late_post_is_missed_not_fired(api):
    c = channel(api)
    video = reviewed(api, c)
    api.post(f"/api/videos/{video}/approve")
    api.post(f"/api/videos/{video}/posts/schedule", json={"channel_ids": [c]})
    with write() as s:
        s.execute(update(Post).values(scheduled_at=time.time() - 7 * 3600))
    scheduler.tick()
    work()
    assert post_row(video).status == "missed"


def test_autopilot_fills_the_calendar_and_then_stops(api):
    c = channel(api, autopilot=True, review_scripts=False)
    with write() as s:
        s.add_all(Idea(channel_id=c, title=f"Idea {i}", status="approved") for i in range(9))
    for _ in range(4):
        scheduler.run_autopilot(time.time())
        work()
    with read() as s:
        videos = s.scalars(select(Video)).all()
    assert len(videos) == 3  # one slot a day, three days ahead
    assert {v.status for v in videos} == {"review"}  # a person still approves


def test_autopilot_pauses_after_repeated_failures(api):
    c = channel(api, autopilot=True)
    with write() as s:
        s.add_all(Video(channel_id=c, kind="narrated", title="x", status="failed") for _ in range(3))
    scheduler.run_autopilot(time.time())
    with read() as s:
        assert s.get(Channel, c).autopilot is False


def test_clip_flow_flags_missing_commentary(api, tmp_path):
    c = channel(api, platform="instagram", kind="clips")
    words = [[f"word{i}{'.' if i % 9 == 8 else ''}", i * 0.5, i * 0.5 + 0.4] for i in range(200)]
    footage = tmp_path / "f.mp4"
    footage.write_bytes(b"x")
    with write() as s:
        source = Source(title="Pod", path=str(footage), duration=100, rights="campaign", words=words)
        s.add(source)
        s.flush()
        handlers.retry_source(s, _ready(source))
    work()
    found = api.get("/api/sources").json()[0]
    assert found["status"] == "ready" and found["highlights"]
    video = api.post(f"/api/highlights/{found['highlights'][0]['id']}/clip", json={"channel_id": c}).json()["id"]
    work()
    checks = api.get(f"/api/videos/{video}").json()["checks"]
    assert "unoriginal" in [x["code"] for x in checks]


def _ready(source):
    source.status = "ready"
    return source


def test_unexpected_crash_retries_then_shows_on_the_video(api, monkeypatch):
    monkeypatch.setattr(handlers, "render", lambda *a: 1 / 0)
    video = reviewed(api, channel(api))
    for _ in range(3):
        with write() as s:
            s.execute(update(Job).values(run_at=0))
        work()
    row = api.get(f"/api/videos/{video}").json()
    assert row["status"] == "failed" and "ZeroDivisionError" in row["error"]


@pytest.mark.parametrize(
    "headers",
    [{"x-studio": ""}, {"origin": "https://evil.test"}, {"host": "evil.test"}],
)
def test_other_websites_cannot_drive_the_studio(api, headers):
    assert api.post("/api/ideas", json={}, headers=headers).status_code == 403


def test_secrets_never_reach_the_browser(api):
    connect()
    assert "secret" not in api.get("/api/system").json()["connections"][0]


def test_oauth_callback_needs_the_browser_that_started_it(api):
    start = api.get("/oauth/youtube/start", follow_redirects=False)
    state = httpx_param(start.headers["location"], "state")
    api.cookies.clear()
    assert api.get("/oauth/youtube/callback", params={"state": state, "code": "x"}).status_code == 409


def httpx_param(url, name):
    import httpx

    return httpx.URL(url).params[name]
