"""Phone alerts: encryption, who they go to, and one per batch."""

import time

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select, update

from studio.domain.models import Device, Job, Video
from studio.infra import webpush
from studio.infra.db import read, write
from studio.pipeline import alerts
from test_pipeline import api, channel, reviewed, work  # noqa: F401

# The worked example in RFC 8291, appendix A.
PHONE = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
SENDER = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
WANTED = (
    "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3"
    "jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
)
ENDPOINT = "https://web.push.apple.com/abc"


def test_encryption_matches_the_published_example():
    key = ec.derive_private_key(int.from_bytes(webpush.unb64(SENDER)), ec.SECP256R1())
    text = b"When I grow up, I want to be a watermelon"
    assert webpush.b64(webpush.encrypt(text, PHONE, AUTH, webpush.unb64("DGv6ra1nlYgDCS1FRnbzlw"), key)) == WANTED


@pytest.mark.parametrize(
    "address",
    ["http://web.push.apple.com/a", "https://evil.test/a", "https://localhost/a", "https://apushapple.com/a",
     "https://web.push.apple.com.evil.test/a", "https://web.push.apple.com:8787/a", "https://x@fcm.googleapis.com/a"],
)  # fmt: skip
def test_only_browsers_own_services_are_contacted(api, address):  # noqa: F811
    assert api.post("/api/alerts", json={"endpoint": address, "p256dh": PHONE, "auth": AUTH}).status_code == 409


@pytest.fixture
def phone(api, monkeypatch):  # noqa: F811
    class Fake:
        status, sent = 201, []

    def handle(request):
        assert request.headers["authorization"].startswith("vapid t=")
        Fake.sent.append(request)
        return httpx.Response(Fake.status)

    Fake.sent = []
    monkeypatch.setattr(webpush.httpx, "post", httpx.Client(transport=httpx.MockTransport(handle)).post)
    webpush._identity.cache_clear()
    agent = {"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0)"}
    reply = api.post("/api/alerts", json={"endpoint": ENDPOINT, "p256dh": PHONE, "auth": AUTH}, headers=agent)
    assert reply.json()["label"] == "iPhone"
    yield Fake
    webpush._identity.cache_clear()


def messages():
    with read() as s:
        return [j.payload["message"] for j in s.scalars(select(Job).where(Job.kind == "alert.send"))]


def test_one_alert_for_a_whole_batch(api, phone):  # noqa: F811
    c = channel(api)
    ids = [reviewed(api, c) for _ in range(2)]
    with write() as s:
        busy = Video(channel_id=c, kind="narrated", title="Third", status="producing")
        s.add(busy)
        s.flush()
        before = s.get(Video, ids[0]).updated_at
    alerts.plan(time.time())
    assert messages() == []  # one is still being made
    with write() as s:
        s.execute(update(Video).where(Video.id == busy.id).values(status="rejected"))
    alerts.plan(time.time())
    alerts.plan(time.time())
    work()
    assert [m["title"] for m in messages()] == ["2 videos ready for you"] and len(phone.sent) == 1
    assert b"Venus" not in phone.sent[0].content
    with read() as s:
        assert s.get(Video, ids[0]).updated_at == before


def test_a_stuck_render_does_not_silence_alerts(api, phone):  # noqa: F811
    c = channel(api)
    reviewed(api, c)
    with write() as s:
        s.add(Video(channel_id=c, kind="narrated", title="Stuck", status="producing"))
    alerts.plan(time.time() + alerts.HOLD + 60)
    assert len(messages()) == 1


def test_a_phone_that_turned_alerts_off_is_forgotten(api, phone):  # noqa: F811
    phone.status = 410
    api.post("/api/alerts/test")
    work()
    with read() as s:
        assert s.scalar(select(Device.id)) is None


def test_addresses_never_reach_the_browser(api, phone):  # noqa: F811
    assert ENDPOINT not in api.get("/api/alerts").text and "secret" not in api.get("/api/alerts").text


def test_without_a_phone_nothing_is_queued(api):  # noqa: F811
    reviewed(api, channel(api))
    alerts.plan(time.time())
    assert messages() == [] and api.post("/api/alerts/test").status_code == 409
