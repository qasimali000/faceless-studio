"""Short vertical and long widescreen videos."""

import random
import sqlite3

import pytest

from studio.domain import preflight
from studio.domain.formats import LONG, target_seconds
from studio.domain.models import Channel, Video
from studio.infra import db
from studio.infra.db import read, write
from studio.pipeline import handlers, services
from studio.pipeline.render import Segment, render
from studio.providers import llm, visuals
from studio.providers.media import Info, probe
from test_pipeline import api, channel, reviewed  # noqa: F401


def start(api, channel_id, **body):  # noqa: F811
    idea = api.post("/api/ideas", json={"channel_id": channel_id, "title": "T"}).json()
    return api.post(f"/api/ideas/{idea['id']}/video", json=body or None)


def test_one_channel_makes_both(api):  # noqa: F811
    c = channel(api)
    assert start(api, c).json()["format"] == "short"
    assert start(api, c, format="long").json()["format"] == "long"


def test_autopilot_choice_is_the_default(api):  # noqa: F811
    assert start(api, channel(api, style={"format": "long"})).json()["format"] == "long"


def test_long_is_refused_on_instagram(api):  # noqa: F811
    reply = start(api, channel(api, platform="instagram"), format="long")
    assert reply.status_code == 409 and "YouTube" in reply.text


def test_long_script_asks_for_enough_words(api, monkeypatch):  # noqa: F811
    asked = []
    original = llm.PlaceholderWriter.script

    def script(self, brief, idea, seconds, words, format_, feedback, facts):
        asked.append((seconds, words, format_))
        return original(self, brief, idea, seconds, words, format_, feedback, facts)

    monkeypatch.setattr(llm.PlaceholderWriter, "script", script)
    c = channel(api)
    with write() as s:
        narration = " ".join(["word"] * 300)
        s.add(
            Video(channel_id=c, kind="narrated", title="x", duration=100, script={"scenes": [{"narration": narration}]})
        )
    for name in ("long", "short"):
        v = start(api, c, format=name).json()["id"]
        handlers.write_script({"video_id": v})
    assert asked == [(480, 1512, "long"), (60, 180, "short")]  # three words a second, as measured


UNCHECKED = [  # new words need a new look
    {"level": "warn", "code": "facts_unchecked",
     "message": "The words have not been fact checked as they are now. Use Check again."}
]  # fmt: skip


def test_changing_format_needs_a_new_render(api, monkeypatch):  # noqa: F811
    v = reviewed(api, channel(api), own_script=True)
    assert api.post(f"/api/videos/{v}/approve").status_code == 200
    changed = api.patch(f"/api/videos/{v}", json={"format": "long"}).json()
    assert (changed["status"], changed["format"]) == ("review", "long")
    assert "aspect" in [c["code"] for c in changed["checks"]]
    monkeypatch.setattr(services, "probe", lambda path: Info(500, 1920, 1080, True))
    assert api.patch(f"/api/videos/{v}", json={"title": "New"}).json()["checks"][:1] == UNCHECKED


def test_format_change_does_not_unlock_placeholder_text(api):  # noqa: F811
    v = reviewed(api, channel(api))
    api.patch(f"/api/videos/{v}", json={"format": "long"})
    with read() as s:
        assert s.get(Video, v).placeholder


@pytest.mark.parametrize(
    ("platform", "duration", "expected"),
    [("youtube", 500, []), ("youtube", 400, ["too_short"]), ("instagram", 500, ["format"])],
)
def test_long_checks(platform, duration, expected):
    facts = preflight.Facts(platform, "narrated", "T", "c", [], "words", duration, 1920, 1080, False, format="long",
                            facts={"claims": []}, look={"problems": []})  # fmt: skip
    assert [c["code"] for c in preflight.run(facts)] == expected


def test_old_channel_lengths_are_capped_for_shorts():
    assert target_seconds({"seconds": 500}, "short") == 180
    assert target_seconds({"seconds": 500}, "long") == 480


def test_widescreen_render(tmp_path):
    bg = visuals.gradient(1, ["#17324D", "#C8553D"], tmp_path / "bg.mp4", random.Random(1), LONG)
    segments = [Segment(bg, 4, header="Part one", words=[("Hello", 0, 0.5), ("there.", 0.5, 0.9)])]
    render(segments, tmp_path / "out.mp4", tmp_path / "work", "#FFD60A", None, LONG)
    info = probe(tmp_path / "out.mp4")
    assert (info.width, info.height, info.has_audio) == (1920, 1080, True)


def test_older_database_is_upgraded_without_losing_videos(studio):
    with write() as s:
        c = Channel(name="C", platform="youtube", kind="narrated")
        s.add(c)
        s.flush()
        s.add(Video(channel_id=c.id, kind="narrated", title="Old one"))
    db.reset()
    with sqlite3.connect(studio.data_dir / "studio.db") as old:
        old.execute("ALTER TABLE videos DROP COLUMN format")
    with read() as s:
        assert [(v.title, v.format) for v in s.query(Video)] == [("Old one", "short")]
