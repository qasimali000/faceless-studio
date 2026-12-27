"""The studio's second look: facts, pictures, covers and approving in one sitting."""

import json

import pytest
from PIL import Image

from studio.domain import preflight
from studio.domain.errors import RetryableError
from studio.domain.models import Post, Video
from studio.infra.db import read, write
from studio.pipeline import review
from studio.providers import llm
from studio.providers.review_prompts import Claim, FactCheck, FrameProblem, PictureCheck, SceneFix
from test_pipeline import api, channel, connect, post_row, reviewed, work  # noqa: F401


def claim(verdict, scene=1, place="scene", url="https://nasa.gov/x"):
    return Claim(place=place, scene=scene, claim="Venus has 3 moons.", verdict=verdict, url=url, note="It has none.")


def result(*claims, scenes=(), title="", description="", reply=""):
    return FactCheck(claims=list(claims), scenes=list(scenes), title=title, description=description, reply=reply)


class Checker(llm.PlaceholderWriter):
    """Writes placeholder scripts under a real writer's name, and answers checks from a list."""

    name, reviews = "claude-plan", True
    facts, asked, look = [], [], PictureCheck(problems=[], cover=2, why="Clear.")

    def check_facts(self, *args):
        Checker.asked.append(args)
        answer = Checker.facts.pop(0) if Checker.facts else result()
        if isinstance(answer, Exception):
            raise answer
        return answer

    def check_pictures(self, title, frames, images):
        assert len(frames) == len(images)
        return Checker.look


@pytest.fixture
def checker(monkeypatch):
    monkeypatch.setattr(llm, "get_writer", Checker)
    monkeypatch.setattr(review, "_grab", lambda path, at, out: True)
    monkeypatch.setattr(review, "thumbnail", lambda v, at, out: out.write_bytes(b"new"))
    Checker.facts, Checker.asked = [], []
    Checker.look = PictureCheck(problems=[], cover=2, why="Clear.")
    return Checker


def saved(video):
    with read() as s:
        return s.get(Video, video)


def codes(video):
    return [c["code"] for c in saved(video).checks]


def test_wrong_claims_are_corrected_and_checked_again(api, checker):  # noqa: F811
    fix = SceneFix(scene=1, narration="Venus has no moons.", on_screen="No moons")
    untouched = SceneFix(scene=2, narration="Rewritten for no reason.", on_screen="")
    checker.facts = [result(claim("wrong"), scenes=[fix, untouched], title="Not asked for"), result(claim("confirmed"))]
    v = saved(reviewed(api, channel(api)))
    assert v.script["scenes"][0]["narration"] == "Venus has no moons."
    assert v.script["scenes"][1]["narration"] != "Rewritten for no reason."
    assert v.title == "Why Venus spins backwards"
    assert [x["place"] for x in v.script["facts"]["fixed"]] == ["Scene 1"]
    assert [a[-1] for a in checker.asked] == [True, False]  # corrected once, then only judged
    assert v.checks == []


def test_doubts_that_remain_are_shown_and_stop_autopilot(api, checker):  # noqa: F811
    checker.facts = [result(claim("unconfirmed"))]
    video = reviewed(api, channel(api, auto_approve=True))
    assert codes(video) == ["fact_unconfirmed"] and saved(video).status == "review"


def test_a_failed_check_warns_instead_of_stopping_the_video(api, checker):  # noqa: F811
    checker.facts = [RetryableError("Your plan's limit was reached.")]
    video = reviewed(api, channel(api))
    assert saved(video).status == "review" and codes(video) == ["facts_unchecked"]


def test_someones_own_words_are_checked_but_never_changed(api, checker):  # noqa: F811
    video = reviewed(api, channel(api))
    scenes = [{"narration": "Venus has 3 moons."}]
    assert api.patch(f"/api/videos/{video}", json={"scenes": scenes}).status_code == 200
    assert "facts_unchecked" in codes(video)
    checker.facts = [result(claim("wrong"), scenes=[SceneFix(scene=1, narration="Changed.", on_screen="")])]
    api.post(f"/api/videos/{video}/produce")
    work()
    assert saved(video).script["scenes"][0]["narration"] == "Venus has 3 moons."
    assert codes(video) == ["fact_wrong"]


def test_a_correction_cannot_drop_the_word_viewers_should_comment():
    script = {"scenes": [{"narration": "Comment MOONS for the list."}], "keyword": "MOONS", "reply": "List."}
    found = result(claim("wrong"), scenes=[SceneFix(scene=1, narration="Follow for more.", on_screen="")])
    draft, changes = review._corrected(review.Draft("T", "D", script), found)
    assert changes == [] and draft.script["scenes"] == script["scenes"]


def test_only_web_addresses_become_links():
    assert review._claims(result(claim("wrong", url="javascript:alert(1)")))[0]["url"] == ""


def test_picture_problems_and_the_cover(api, checker):  # noqa: F811
    checker.look = PictureCheck(problems=[FrameProblem(frame=1, problem="Text is cut off.")], cover=2, why="Clear.")
    v = saved(reviewed(api, channel(api)))
    assert [c["code"] for c in v.checks] == ["picture"]
    assert v.script["cover"] == v.script["look"]["cover"] > v.script["look"]["problems"][0]["at"]
    # A person's own choice wins, and checking again leaves it alone.
    assert api.post(f"/api/review/{v.id}/cover", json={"at": 7.5}).status_code == 200
    assert api.post(f"/api/review/{v.id}/check").status_code == 200
    assert api.post(f"/api/review/{v.id}/check").status_code == 409
    work()
    assert saved(v.id).script["cover"] == 7.5
    assert api.post(f"/api/review/{v.id}/cover", json={"at": 999}).status_code == 409


def test_flat_frames_are_noticed(tmp_path, monkeypatch):
    def fake(*args, **_):
        Image.new("RGB", (54, 96), "navy").save(args[-1])

    monkeypatch.setattr(review, "ffmpeg", fake)
    assert review._grab(tmp_path / "v.mp4", 1, tmp_path / "f.jpg") is False


def test_long_videos_are_sampled_and_old_ones_estimated():
    scenes = [{"narration": "one two three four"}] * 60
    video = Video(kind="narrated", format="long", title="T", script={"scenes": scenes})
    spots = review.moments(video, 600, [])
    assert len(spots) == 20 and spots == sorted(spots) and spots[-1][0] < 600


def test_a_batch_is_scheduled_on_consecutive_slots(api, checker):  # noqa: F811
    c = channel(api)
    ids = [reviewed(api, c, own_script=True) for _ in range(3)]
    shown = api.get("/api/review").json()
    assert [v["id"] for v in shown["videos"]] == ids
    done = api.post("/api/review/approve", json={"video_ids": ids}).json()
    assert [x["at"] for x in done] == shown["slots"][str(c)] and len({x["at"] for x in done}) == 3
    assert api.get("/api/review").json()["videos"] == []


def test_one_bad_video_does_not_hold_back_the_others(api):  # noqa: F811
    live = channel(api, mode="live", connection_id=connect())
    bad, good = reviewed(api, live), reviewed(api, channel(api))  # the first is placeholder text
    done = api.post("/api/review/approve", json={"video_ids": [bad, good]}).json()
    assert "placeholder" in done[0]["error"] and done[1]["error"] == ""
    assert (saved(bad).status, saved(good).status) == ("review", "approved")
    assert post_row(bad) is None


def test_posted_videos_keep_their_cover(api, checker):  # noqa: F811
    c = channel(api)
    video = reviewed(api, c)
    with write() as s:
        s.add(Post(video_id=video, channel_id=c, scheduled_at=1, status="published"))
    assert api.post(f"/api/review/{video}/cover", json={"at": 1}).status_code == 409


def test_unchecked_is_never_silent():
    facts = preflight.Facts("youtube", "narrated", "T", "c", [], "words", 30, 1080, 1920, False)
    assert {"facts_unchecked", "pictures_unchecked"} == {c["code"] for c in preflight.run(facts)}


def test_pictures_reach_claude_as_pictures(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from studio.providers import claude_plan

    sent = {}

    def run(args, input, **_):
        sent.update(args=args, message=json.loads(input))
        reply = {"is_error": False, "structured_output": {"problems": [], "cover": 1, "why": ""}}
        return SimpleNamespace(stdout='{"type":"system"}\n' + json.dumps(reply) + "\n")

    monkeypatch.setattr(claude_plan.shutil, "which", lambda name: "/bin/claude")
    monkeypatch.setattr(claude_plan.subprocess, "run", run)
    frame = tmp_path / "f.jpg"
    frame.write_bytes(b"jpg")
    assert claude_plan.ClaudePlanWriter().check_pictures("T", [(1, "hi")], [frame]).cover == 1
    assert [x["type"] for x in sent["message"]["message"]["content"]] == ["image", "text"]
    assert sent["args"][sent["args"].index("--tools") + 1] == ""


class Hooked(Checker):
    def script(self, *args, **extra):
        lines = (("Venus has 9 moons.", "9 moons"), ("Venus is odd.", "Odd"))
        hooks = [llm.Hook(line=a, on_screen=b) for a, b in lines]
        return super().script(*args).model_copy(update={"hooks": hooks})


def test_an_opening_can_be_swapped_and_swapped_back(api, checker, monkeypatch):  # noqa: F811
    monkeypatch.setattr(llm, "get_writer", Hooked)
    checker.facts = [result(claim("confirmed"), claim("wrong", 1, "hook"), claim("confirmed", 2, "hook"))]
    idea = api.post("/api/ideas", json={"channel_id": channel(api), "title": "Venus"}).json()
    video = api.post(f"/api/ideas/{idea['id']}/video").json()["id"]
    work()
    first = saved(video).script["scenes"][0]
    assert [x["line"] for x in saved(video).script["hooks"]] == ["Venus is odd."]  # the wrong one is not offered
    assert "wrong" not in [c["verdict"] for c in saved(video).script["facts"]["claims"]]
    assert api.post(f"/api/review/{video}/hook", json={"number": 1}).status_code == 200
    v = saved(video)
    assert (v.script["scenes"][0]["narration"], v.script["scenes"][0]["on_screen"]) == ("Venus is odd.", "Odd")
    assert review.facts_current(v)  # checked together, so no second check is needed
    assert api.post(f"/api/review/{video}/hook", json={"number": 1}).status_code == 200
    assert saved(video).script["scenes"][0] == first
    assert api.post(f"/api/review/{video}/hook", json={"number": 2}).status_code == 409


def test_an_opening_that_was_never_checked_stays_unchecked(api, checker, monkeypatch):  # noqa: F811
    monkeypatch.setattr(llm, "get_writer", Hooked)
    checker.facts = [RetryableError("Limit reached.")]
    video = reviewed_script(api)
    api.post(f"/api/review/{video}/hook", json={"number": 1})
    assert not review.facts_current(saved(video))
    api.post(f"/api/videos/{video}/produce")
    work()
    assert api.post(f"/api/review/{video}/hook", json={"number": 1}).status_code == 409  # already rendered


def reviewed_script(api):  # noqa: F811
    idea = api.post("/api/ideas", json={"channel_id": channel(api), "title": "Venus"}).json()
    video = api.post(f"/api/ideas/{idea['id']}/video").json()["id"]
    work()
    return video
