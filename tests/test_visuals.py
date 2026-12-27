"""Stock footage: where clips come from, what is recorded, and what happens when there are none."""

import random

import httpx
import pytest

from studio.domain import preflight
from studio.domain.formats import LONG, SHORT
from studio.domain.models import Video
from studio.infra import settings
from studio.infra.db import write
from studio.providers import llm, matching, stock, visuals
from test_pipeline import api, channel, reviewed  # noqa: F401


def clip(id_, link="https://videos.pexels.com/a.mp4", **extra):
    files = [{"file_type": "video/mp4", "height": 1920, "link": link}]
    user = {"name": "Ana", "url": "https://www.pexels.com/@ana"}
    return {
        "id": id_,
        "duration": 9,
        "url": f"https://www.pexels.com/video/{id_}/",
        "user": user,
        "video_files": files,
        **extra,
    }


@pytest.fixture
def pexels(monkeypatch):
    """A fake Pexels. Set .status and .videos."""
    monkeypatch.setenv("PEXELS_API_KEY", "k")
    settings.get_settings.cache_clear()

    class Fake:
        status, videos = 200, []

    def handle(request):
        if request.url.host == "api.pexels.com":
            assert request.headers["authorization"] == "k"
            return httpx.Response(Fake.status, json={"videos": Fake.videos})
        assert "authorization" not in request.headers
        return httpx.Response(200, content=b"video")

    client = httpx.Client(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(stock.httpx, "get", client.get)
    monkeypatch.setattr(stock.httpx, "stream", client.stream)
    return Fake


def fetch(tmp_path, used=None):
    return stock.from_pexels("sunset", 4, tmp_path / "v.mp4", random.Random(1), set() if used is None else used)


def test_clip_is_saved_with_its_source(pexels, tmp_path):
    pexels.videos = [clip(7)]
    used = set()
    got = fetch(tmp_path, used)
    assert (tmp_path / "v.mp4").read_bytes() == b"video"
    assert (got["source"], got["url"], got["creator"]) == ("pexels", "https://www.pexels.com/video/7/", "Ana")
    assert "no unused clip" in fetch(tmp_path, used)["reason"]  # never the same clip twice in a video


def test_links_outside_pexels_are_never_followed_or_shown(pexels, tmp_path):
    pexels.videos = [clip(1, link="https://pexels.com.evil.test/a.mp4")]
    assert fetch(tmp_path)["source"] == "none"
    pexels.videos = [clip(2, url="javascript:alert(1)", user={"name": "x", "url": "javascript:alert(1)"})]
    got = fetch(tmp_path)
    assert (got["url"], got["creator_url"]) == ("https://www.pexels.com/video/2/", "")


@pytest.mark.parametrize(("status", "words"), [(401, "refused the key"), (429, "limit"), (500, "problem")])
def test_failures_say_why(pexels, tmp_path, status, words):
    pexels.status = status
    assert words in fetch(tmp_path)["reason"]


def test_missing_footage_is_flagged_and_credits_survive_edits(api, monkeypatch):  # noqa: F811
    none = {"source": "none", "reason": "Pexels is not set up."}
    monkeypatch.setattr(visuals, "find", lambda *a: ("bg.mp4", none))
    id_ = reviewed(api, channel(api), own_script=True)
    video = api.get(f"/api/videos/{id_}").json()
    assert video["can_find_footage"] is False
    assert "no_footage" in [c["code"] for c in video["checks"]]
    assert video["script"]["footage"][0] == {"scene": 1, **none}
    api.patch(f"/api/videos/{id_}", json={"scenes": [{"narration": "Edited words."}]})
    with write() as s:
        assert s.get(Video, id_).script["footage"]


def test_own_clips_count_as_footage(studio):
    assert not visuals.available(1)
    studio.library_dir(1).mkdir(parents=True)
    (studio.library_dir(1) / "sunset.mp4").write_bytes(b"x")
    assert visuals.available(1)


def pixabay_hit(id_, tall=False, **extra):
    def file(w, h, name):
        w, h = (h, w) if tall else (w, h)
        return {"url": f"https://cdn.pixabay.com/video/{id_}_{name}.mp4", "width": w, "height": h}

    empty = {"url": "", "width": 0, "height": 0}
    videos = {"large": empty, "medium": file(1920, 1080, "medium"), "small": file(1280, 720, "small")}
    page = f"https://pixabay.com/videos/id-{id_}/"
    return {
        "id": id_,
        "pageURL": page,
        "duration": 20,
        "user": "Ana B",
        "user_id": 5,
        "videos": videos,
        "tags": "sunset, roman",
        **extra,
    }


@pytest.fixture
def pixabay(monkeypatch):
    """A fake Pixabay. Set .hits per search phrase and .statuses for upcoming replies."""
    monkeypatch.setenv("PIXABAY_API_KEY", "secret-key")
    settings.get_settings.cache_clear()

    class Fake:
        hits, statuses, searches, downloads = {}, [], [], []

    Fake.hits, Fake.statuses, Fake.searches, Fake.downloads = {}, [], [], []

    def handle(request):
        if request.url.host == "pixabay.com":
            Fake.searches.append(request.url.params["q"])
            status = Fake.statuses.pop(0) if Fake.statuses else 200
            return httpx.Response(status, json={"hits": Fake.hits.get(request.url.params["q"], [])})
        assert "secret-key" not in str(request.url)
        Fake.downloads.append(request.url.path)
        return httpx.Response(200, content=b"video")

    client = httpx.Client(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(stock.httpx, "get", client.get)
    monkeypatch.setattr(stock.httpx, "stream", client.stream)
    monkeypatch.setattr(stock.time, "sleep", lambda s: None)
    return Fake


def pix(tmp_path, query="sunset", used=None, fmt=SHORT):
    return stock.fetch(query, 4, tmp_path / "v.mp4", random.Random(1), set() if used is None else used, fmt)


def test_pixabay_picks_the_right_shape_and_credits_it(pixabay, tmp_path):
    pixabay.hits["sunset"] = [pixabay_hit(1), pixabay_hit(2, tall=True)]
    short, long = pix(tmp_path), pix(tmp_path, fmt=LONG)
    assert (short["source"], short["id"], long["id"]) == ("pixabay", 2, 1)
    assert short["creator_url"] == "https://pixabay.com/users/Ana%20B-5/"
    assert pixabay.downloads == ["/video/2_medium.mp4", "/video/1_medium.mp4"]
    assert pixabay.searches == ["sunset"]  # the second search came from the saved copy


def test_pixabay_uses_fewer_words_and_never_repeats_a_clip(pixabay, tmp_path):
    pixabay.hits["roman soldiers"] = [pixabay_hit(1)]
    used = set()
    assert pix(tmp_path, "roman soldiers marching dawn", used)["id"] == 1
    assert "no unused clip" in pix(tmp_path, "roman soldiers marching dawn", used)["reason"]


def test_pixabay_waits_at_the_limit_and_explains_failures(pixabay, tmp_path):
    pixabay.hits["sunset"] = [pixabay_hit(1)]
    pixabay.statuses = [429, 200]
    assert pix(tmp_path)["source"] == "pixabay"
    pixabay.statuses = [400]
    assert "refused the key" in pix(tmp_path, "sea")["reason"]
    assert pix(tmp_path, "sea")["reason"].startswith("Pixabay has no")  # a failed search is not saved


def test_pixabay_links_elsewhere_are_not_followed(pixabay, tmp_path):
    bad = {"medium": {"url": "https://cdn.pixabay.com.evil.test/a.mp4", "width": 1920, "height": 1080}}
    pixabay.hits["sunset"] = [pixabay_hit(1, videos=bad)]
    assert pix(tmp_path)["source"] == "none"
    assert pixabay.downloads == []


def test_pixabay_skips_clips_that_share_no_words(pixabay, tmp_path):
    pixabay.hits["flute"] = [pixabay_hit(1, tags="turntable, vinyl"), pixabay_hit(2, tags="man, flute")]
    assert pix(tmp_path, "flute")["id"] == 2


def test_claude_picks_clips_and_searches_again(pixabay, monkeypatch):
    pixabay.hits = {"neck": [pixabay_hit(1, tags="giraffe"), pixabay_hit(2, tags="singer")], "doctor": [pixabay_hit(3)]}
    rounds = [[(1, 2, ""), (2, 0, "doctor"), (3, 2, "")], [(2, 2, ""), (9, 1, "")]]
    asked = []

    class Writer:
        name = "claude"

        def footage(self, title, scenes, clips, format_, last):
            asked.append(([i for i, _ in scenes], len(clips), last))
            return llm.FootagePicks(picks=[{"scene": a, "clip": b, "search": c} for a, b, c in rounds.pop(0)])

    monkeypatch.setattr(llm, "get_writer", Writer)
    scenes = [{"narration": "x", "visual_query": "neck"}] * 3
    got = matching.choose("t", scenes, SHORT)
    assert {i: v["id"] for i, v in got.items()} == {0: 2, 1: 3}  # scene 3 asked for a clip already taken
    assert asked == [([0, 1, 2], 2, False), ([1, 2], 2, True)]


def test_a_chosen_clip_is_the_one_downloaded(pixabay, tmp_path):
    got = stock.fetch("sea", 4, tmp_path / "v.mp4", random.Random(1), set(), SHORT, pixabay_hit(9, tags="other"))
    assert got["id"] == 9


def test_clips_claude_did_not_pick_are_held_for_a_person(pixabay, tmp_path):
    pixabay.hits["sunset"] = [pixabay_hit(1)]
    args = (1, "sunset", 4, [], tmp_path / "v.mp4", "seed")
    assert visuals.find(*args, set(), SHORT)[1]["guessed"] is True
    assert "guessed" not in visuals.find(*args, set(), SHORT, pixabay_hit(1))[1]
    credits = ({"scene": 1, "source": "pixabay", "guessed": True}, {"scene": 2, "source": "pixabay"})
    facts = preflight.Facts("youtube", "narrated", "T", "c", [], "words", 60, 1080, 1920, False, footage=credits)
    codes = {c["code"]: c["message"] for c in preflight.run(facts)}
    assert "scene 1." in codes["guessed_footage"]
