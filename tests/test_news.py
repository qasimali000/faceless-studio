"""News channels and watched Instagram accounts."""

from datetime import UTC, date, datetime, timedelta

from studio.domain.models import Idea, Video
from studio.infra.db import read, write
from studio.providers import llm, news, research, trends
from test_pipeline import api, channel, work  # noqa: F401


def link(days_old=0, url="https://example.com/a"):
    return {"title": "T", "url": url, "date": (date.today() - timedelta(days=days_old)).isoformat()}


def test_only_recent_ordinary_links_count():
    bad = [news.Link(**link(url="javascript:alert(1)")), news.Link(**link(url="file:///etc/passwd"))]
    assert news.clean(bad) == []
    assert news.fresh([link(2)], date.today())
    assert not news.fresh([link(30), {**link(), "date": "recently"}], date.today())


class Researcher(llm.PlaceholderWriter):
    name, web, seen = "claude-plan", True, {}

    def ideas(self, brief, count, avoid, winners, trends_, watched=(), today=""):
        Researcher.seen["today"] = today
        draft = dict(hook="h", angle="a", subject="", score=70)
        old = llm.NewsIdea(title="Old", sources=[link(400)], **draft)
        new = llm.NewsIdea(title="New", sources=[link(1)], **draft)
        return llm.NewsIdeaList(ideas=[old, new])

    def script(self, brief, idea, seconds, words, format_, feedback, facts, sources=(), today=""):
        Researcher.seen["script"] = (list(sources), today, facts)
        scenes = [llm.Scene(narration="Something happened.", visual_query="laptop", on_screen="")]
        return llm.NewsScript(title="New", description="d", hashtags=[], scenes=scenes, sources=[link(0)])


def test_news_channel_keeps_only_fresh_ideas_and_sourced_scripts(api, monkeypatch):  # noqa: F811
    monkeypatch.setattr(llm, "get_writer", Researcher)
    monkeypatch.setattr(research, "background", lambda *a: (_ for _ in ()).throw(AssertionError("not used")))
    id_ = channel(api, style={"news": True}, review_scripts=True)
    api.post("/api/ideas/generate", json={"channel_id": id_, "count": 5})
    work()
    with read() as s:
        ideas = s.query(Idea).all()
        assert [i.title for i in ideas] == ["New"] and ideas[0].sources[0]["url"]
    api.post(f"/api/ideas/{ideas[0].id}/video", json={"format": "short"})
    work()
    with write() as s:
        video = s.query(Video).one()
        assert video.script["sources"][0]["date"] == date.today().isoformat()
    assert Researcher.seen["script"][0][0]["url"] == "https://example.com/a"
    assert Researcher.seen["today"] == date.today().isoformat()


def test_standout_posts_are_ranked_against_their_own_account():
    now = datetime.now(UTC)

    def post(views, days, caption="c"):
        stamp = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S%z")
        return {"view_count": views, "timestamp": stamp, "caption": caption}

    got = trends.standouts("a", [post(100, d) for d in (1, 2, 4, 5)] + [post(900, 3, "big <x>"), post(9999, 60)], now)
    best = max(got)
    assert len(got) == 5 and best[0] > 3 and "big" in best[1] and "<" not in best[1]


def test_bad_usernames_are_refused(api):  # noqa: F811
    body = {"name": "n", "platform": "youtube", "kind": "narrated", "style": {"watch": ["a){token}"]}}
    assert api.post("/api/channels", json=body).status_code == 422
