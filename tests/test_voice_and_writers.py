"""The Kokoro voice's reading of numbers and caption timing, and writing with Gemini."""

import json
from types import SimpleNamespace

import httpx
import numpy as np
import pytest

from studio.domain.errors import PermanentError, RetryableError
from studio.domain.models import Channel, Video
from studio.infra import settings
from studio.infra.db import write
from studio.pipeline import services
from studio.providers import claude_plan, gemini, kokoro, llm
from studio.providers.media import probe
from studio.providers.voice import get_voice


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("In 1941, he", "In nineteen forty one, he"),
        ("the 1960s. By 1905", "the nineteen sixties. By nineteen oh five"),
        ("1900 and 2005 and 2026", "nineteen hundred and two thousand and five and twenty twenty six"),
        ("$25 for ($1) or $3.50.", "25 dollars for (1 dollar) or 3 dollars 50."),
        ("£2.5 million, gone", "2.5 million pounds, gone"),
        ("at f/64.", "at f 64."),
        ("Zone 5 has 1,200 of 3000", "Zone 5 has 1,200 of 3000"),
    ],
)
def test_numbers_are_said_naturally(written, said):
    words = written.split()
    out = kokoro.spoken(words)
    assert len(out) == len(words)
    assert " ".join(out) == said


@pytest.fixture
def fake_model(monkeypatch):
    class Fake:
        tokenizer = SimpleNamespace(phonemize=lambda text, lang: text)

        def create_timed(self, text, voice, lang):
            sounds = [SimpleNamespace(phoneme=c, start=i * 0.1, end=i * 0.1 + 0.1) for i, c in enumerate(text)]
            return np.zeros(int(24000 * len(text) * 0.1), np.float32), 24000, sounds

    monkeypatch.setattr(kokoro, "_model", Fake)


def test_captions_keep_the_written_words_and_follow_the_sound(fake_model, tmp_path):
    out = tmp_path / "v.wav"
    words = get_voice("kokoro").speak("It cost $25 then", "bm_george", out)
    assert [w[0] for w in words] == ["It", "cost", "$25", "then"]
    starts = [round(w[1], 1) for w in words]
    assert starts == [0.0, 0.3, 0.8, 1.9]  # exactly where each word begins in "It cost 25 dollars then"
    assert words[-1][2] <= probe(out).duration + 0.01


def test_kokoro_refuses_unknown_voices(fake_model, tmp_path):
    with pytest.raises(PermanentError):
        get_voice("kokoro").speak("Hi", "../x", tmp_path / "v.wav")
    with pytest.raises(PermanentError):
        kokoro.sample("../../secret")


@pytest.fixture
def google(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    monkeypatch.setenv("STUDIO_LLM", "auto")
    settings.get_settings.cache_clear()
    llm.get_writer.cache_clear()

    class Fake:
        status, reply, sent = 200, {}, None

    def handle(request):
        assert request.headers["x-goog-api-key"] == "g-key" and "g-key" not in str(request.url)
        Fake.sent = json.loads(request.content)
        return httpx.Response(Fake.status, json=Fake.reply)

    monkeypatch.setattr(gemini.httpx, "post", httpx.Client(transport=httpx.MockTransport(handle)).post)
    return Fake


def says(text, stop="STOP"):
    parts = [{"text": "thinking", "thought": True}, {"text": text}]
    return {"candidates": [{"finishReason": stop, "content": {"parts": parts}}]}


def test_gemini_writes_when_its_key_is_set(google):
    writer = llm.get_writer()
    google.reply = says('{"picks": [{"scene": 1, "clip": 2, "search": ""}]}')
    got = writer.footage("T", [(0, "words")], [(1, "a"), (2, "b")], "short", False)
    assert (writer.name, got.picks[0].clip) == ("gemini", 2)
    assert google.sent["generationConfig"]["responseFormat"]["text"]["mimeType"] == "APPLICATION_JSON"


@pytest.mark.parametrize(
    ("status", "reply", "error"),
    [
        (429, {"error": {"message": "quota"}}, RetryableError),
        (400, {"error": {"message": "API key not valid."}}, PermanentError),
        (200, says("{", "MAX_TOKENS"), RetryableError),
        (200, {"candidates": [{"finishReason": "SAFETY"}]}, PermanentError),
        (200, {"promptFeedback": {"blockReason": "OTHER"}}, PermanentError),
    ],
)
def test_gemini_failures(google, status, reply, error):
    google.status, google.reply = status, reply
    with pytest.raises(error):
        llm.get_writer().footage("T", [], [], "short", False)


def test_speaking_pace_only_counts_the_current_voice(studio):
    scenes = [{"narration": "word " * 100}]
    with write() as s:
        channel = Channel(
            name="c", platform="youtube", kind="narrated", style={"voice_provider": "kokoro", "voice": "af_heart"}
        )
        s.add(channel)
        s.flush()
        old = {"scenes": scenes, "voice": "macos:Daniel"}
        s.add(Video(channel_id=channel.id, kind="narrated", title="a", duration=30, script=old))
        s.flush()
        assert services.speaking_pace(s, channel) == 2.6
        new = {"scenes": scenes, "voice": "kokoro:af_heart"}
        s.add(Video(channel_id=channel.id, kind="narrated", title="b", duration=40, script=new))
        s.flush()
        assert services.speaking_pace(s, channel) == 2.5


@pytest.fixture
def claude_code(monkeypatch):
    """A fake Claude Code. Set .reply."""
    monkeypatch.setenv("STUDIO_LLM", "auto")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "must-not-be-used")
    monkeypatch.setattr(claude_plan, "available", lambda: True)
    monkeypatch.setattr(claude_plan.shutil, "which", lambda name: "/bin/claude")
    settings.get_settings.cache_clear()
    llm.get_writer.cache_clear()

    class Fake:
        reply, args, env, prompt = {}, None, None, None

    def run(args, input, env, **_):
        Fake.args, Fake.env, Fake.prompt = args, env, input
        return SimpleNamespace(stdout=json.dumps(Fake.reply))

    monkeypatch.setattr(claude_plan.subprocess, "run", run)
    return Fake


def test_claude_plan_writes_without_the_api_key_or_any_tools(claude_code):
    claude_code.reply = {"is_error": False, "structured_output": {"picks": [{"scene": 1, "clip": 1, "search": ""}]}}
    writer = llm.get_writer()
    assert writer.footage("T", [(0, "words")], [(1, "a")], "short", False).picks[0].clip == 1
    assert writer.name == "claude-plan"
    assert "ANTHROPIC_API_KEY" not in claude_code.env
    assert claude_code.args[claude_code.args.index("--tools") + 1] == ""
    assert "words" in claude_code.prompt and "words" not in claude_code.args


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        ({"is_error": True, "result": "You've hit your session limit"}, RetryableError),
        ({"is_error": True, "api_error_status": 404, "result": "no such model"}, PermanentError),
        ({"is_error": False, "result": "Sorry"}, RetryableError),
    ],
)
def test_claude_plan_failures(claude_code, reply, error):
    claude_code.reply = reply
    with pytest.raises(error):
        llm.get_writer().footage("T", [], [], "short", False)
