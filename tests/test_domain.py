from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from studio.domain import preflight
from studio.domain.errors import InvalidTransition
from studio.domain.schedule import next_free_slot, slots_between
from studio.domain.states import move
from studio.publishing.youtube import fit_tags


def facts(**changes):
    base = dict(
        platform="instagram", kind="narrated", title="T", caption="c", hashtags=[], text="one two three four five",
        duration=30, width=1080, height=1920, placeholder=False, facts={"claims": []}, look={"problems": []},
    )  # fmt: skip
    return preflight.Facts(**{**base, **changes})


def codes(**changes):
    return {(c["level"], c["code"]) for c in preflight.run(facts(**changes))}


def test_clean_video_passes():
    assert codes() == set()


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"placeholder": True}, ("block", "placeholder")),
        ({"duration": 1}, ("block", "duration")),
        ({"platform": "youtube", "title": "x" * 101}, ("block", "title")),
        ({"platform": "youtube", "caption": "a <b>"}, ("block", "characters")),
        ({"kind": "clip"}, ("block", "rights")),
        ({"kind": "clip", "rights": "campaign", "commentary": "too short"}, ("warn", "unoriginal")),
        ({"earlier": (("Old", "one two three four five"),)}, ("block", "duplicate")),
    ],
)
def test_problems_are_caught(changes, expected):
    assert expected in codes(**changes)


def test_own_footage_needs_no_commentary():
    assert codes(kind="clip", rights="own") == set()


def test_slots_keep_local_time_across_dst():
    zone = ZoneInfo("Europe/London")
    start = datetime(2027, 3, 27, 0, 0, tzinfo=zone).timestamp()
    found = slots_between(list(range(7)), ["18:00"], "Europe/London", start, start + 3 * 86400)
    assert [datetime.fromtimestamp(x, zone).hour for x in found] == [18, 18, 18]


def test_next_slot_skips_taken_and_handles_no_slots():
    now = datetime(2027, 1, 4, 12, 0, tzinfo=ZoneInfo("UTC")).timestamp()
    first = next_free_slot([0, 1], ["18:00"], "UTC", [], now)
    assert next_free_slot([0, 1], ["18:00"], "UTC", [first], now) == first + 86400
    assert next_free_slot([], ["18:00"], "UTC", [], now) is None


def test_state_machine_refuses_shortcuts():
    video = SimpleNamespace(status="scripting", error="")
    with pytest.raises(InvalidTransition):
        move(video, "approved")


def test_tags_fit_youtube_limit():
    kept = fit_tags(["a" * 300, "b" * 300, "c" * 100])
    assert kept == ["a" * 300, "c" * 100]
