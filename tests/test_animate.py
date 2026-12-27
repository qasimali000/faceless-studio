"""Animated scenes, calls to action and downloads."""


from PIL import Image

from studio.domain.models import Video
from studio.infra.db import read, write
from studio.pipeline import animate, handlers, proof
from studio.providers import llm
from test_pipeline import api, channel, work  # noqa: F401


def test_videos_and_repeated_scenes_look_different():
    boards = [{"style": "list", "heading": "H", "items": []}] * 2
    scenes = [(b, [], 2.0, f"{i}.mp4") for i, b in enumerate(boards)]
    first, second = animate.scene_props(1, scenes), animate.scene_props(2, scenes)
    assert first[0]["theme"] != second[0]["theme"]
    assert first[0]["variant"] != first[1]["variant"]
    assert first[0]["frames"] == 61 and first[1]["number"] == 1


def test_items_appear_as_their_word_is_spoken():
    words = [("Check", 0.2, 0.5), ("the", 0.5, 0.6), ("publisher,", 2.0, 2.5)]
    assert animate._times([{"cue": "publisher"}], words, 5) == [2.0]
    assert 0 < animate._times([{"cue": "missing"}], words, 5)[0] < 5


def test_the_first_item_does_not_keep_the_screen_waiting():
    board = {"style": "list", "heading": "H", "items": [{"cue": "late"}, {"cue": "later"}]}
    words = [("late", 4.0, 4.3), ("later", 5.0, 5.3)]
    assert animate.scene_props(1, [(board, words, 8.0, "a.mp4")])[0]["at"] == [1.0, 5.0]


def test_only_words_that_are_on_the_page_get_highlighted():
    words = [["We", 0, 0, 10, 20], ["found", 12, 0, 30, 20], ["8,000", 0, 30, 40, 20], ["skills.", 44, 30, 40, 20]]
    assert proof.find(words, "found 8,000 skills") == [[12, 0, 30, 20], [0, 30, 84, 20]]
    assert proof.find(words, "found 10,000 skills") == []
    assert proof.find(words, "found") == []
    assert not proof._public_link("file:///etc/passwd") and not proof._public_link("http://localhost:8787/")


class Writer(llm.PlaceholderWriter):
    name, asked, designs = "claude-plan", {}, 0

    def script(self, *args, **extra):
        Writer.asked = extra
        out = super().script(*args)
        return out.model_copy(update={"keyword": "FAKE", "reply": "The checklist."})

    def storyboard(self, title, scenes):
        Writer.designs += 1
        first = llm.Board(scene=1, style="statement", heading="Hi", figure="", icon="none", items=[])
        return llm.Storyboard(boards=[first])


def test_instagram_gets_a_hook_a_promise_and_animation(api, monkeypatch):  # noqa: F811
    drawn = []
    monkeypatch.setattr(llm, "get_writer", Writer)
    monkeypatch.setattr(handlers.animate, "draw_all", lambda video_id, jobs, look: drawn.append(jobs))
    id_ = channel(api, platform="instagram", style={"visuals": "animated"}, review_scripts=False)
    idea = api.post("/api/ideas", json={"channel_id": id_, "title": "Fake skills"}).json()
    video = api.post(f"/api/ideas/{idea['id']}/video", json={"format": "short"}).json()["id"]
    work()
    assert Writer.asked == {"hook": True, "cta": "comment"}
    with read() as s:
        v = s.get(Video, video)
        assert v.script["keyword"] == "FAKE" and v.script["storyboard"]["boards"]
        assert {"promise", "plain_animation"} <= {c["code"] for c in v.checks}
    assert len(drawn) == 1 and len(drawn[0]) == 3
    # A new reply needs no new render, and the same words keep the same design.
    assert api.patch(f"/api/videos/{video}", json={"reply": "Better checklist."}).status_code == 200
    api.post(f"/api/videos/{video}/produce")
    work()
    assert Writer.designs == 1
    with read() as s:
        assert s.get(Video, video).script["reply"] == "Better checklist."


def test_a_proof_video_highlights_its_source_and_saves_the_choice(api, monkeypatch, tmp_path):  # noqa: F811
    drawn, shot = [], tmp_path / "page.png"
    Image.new("RGB", (920, 2000), "white").save(shot)
    words = [["placeholder", 0, 9, 8, 3], ["narration,", 9, 9, 8, 3]]
    page = {"url": "https://example.com/post", "png": str(shot), "words": words}

    class Quoting(Writer):
        def quotes(self, scenes, pages):
            return llm.Quotes(quotes=[llm.Quote(scene=2, page=1, quote="placeholder narration")])

    monkeypatch.setattr(llm, "get_writer", Quoting)
    monkeypatch.setattr(proof, "capture", lambda urls, folder: [page])
    monkeypatch.setattr(handlers.animate, "draw_all", lambda video_id, jobs, look: drawn.append((jobs, look)))
    id_ = channel(api, platform="instagram", style={"visuals": "proof"}, review_scripts=False)
    idea = api.post("/api/ideas", json={"channel_id": id_, "title": "Fake skills"}).json()
    video = api.post(f"/api/ideas/{idea['id']}/video", json={"format": "short"}).json()["id"]
    work()
    jobs, look = drawn[0]
    assert look == "sky" and [j[0]["style"] for j in jobs] == ["statement", "proof", "statement"]
    assert jobs[1][0]["domain"] == "example.com" and jobs[1][0]["boxes"]
    with read() as s:
        assert s.get(Video, video).script["quotes"]["picks"][0]["url"] == page["url"]


def test_download_has_a_safe_file_name(api, studio):  # noqa: F811
    id_ = channel(api)
    idea = api.post("/api/ideas", json={"channel_id": id_, "title": "x"}).json()
    video = api.post(f"/api/ideas/{idea['id']}/video").json()["id"]
    path = studio.data_dir / "v.mp4"
    path.write_bytes(b"x")
    with write() as s:
        row = s.get(Video, video)
        row.output_path, row.title = str(path), '../..\\ "Bad": name/?'
    header = api.get(f"/media/videos/{video}?download=1").headers["content-disposition"]
    assert header.startswith("attachment") and "Bad" in header and "name.mp4" in header
    assert "/" not in header and ".." not in header
    assert "attachment" not in api.get(f"/media/videos/{video}").headers.get("content-disposition", "")
