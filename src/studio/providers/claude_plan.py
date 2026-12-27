"""Writing with the owner's own Claude plan, by asking the Claude Code app installed on this computer.

For personal use only: Anthropic does not allow a plan sign-in to serve other people. Uses the plan's normal limits.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

from ..domain.errors import PermanentError, RetryableError
from ..infra.settings import get_settings
from .llm import SYSTEM, PromptWriter, T, as_base64


def _run(args: list[str], prompt: str = "", timeout: int = 60) -> subprocess.CompletedProcess:
    exe = shutil.which("claude")
    if not exe:
        raise PermanentError("Claude Code is not installed on this computer.")
    # Without these, an API key would be billed instead of the plan.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC", "CLAUDE"))}
    folder = get_settings().data_dir / "cache" / "claude"
    folder.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [exe, *args], input=prompt, capture_output=True, text=True, env=env, cwd=folder, timeout=timeout
    )


@lru_cache
def available() -> bool:
    """Whether Claude Code is here and signed in with a Claude plan, not an API account."""
    try:
        status = json.loads(_run(["auth", "status"]).stdout)
        return bool(status["loggedIn"]) and status["authMethod"] == "claude.ai"
    except (PermanentError, OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return False


class ClaudePlanWriter(PromptWriter):
    name = "claude-plan"
    web = True

    def _ask(self, prompt: str, shape: type[T], web: bool = False, images: Sequence[Path] = ()) -> T:
        # Only ever search and page reading: web pages are untrusted, so nothing that touches this computer.
        tools = "WebSearch,WebFetch" if web else ""
        args = [
            "-p", "--safe-mode", "--tools", tools, *(["--allowedTools", tools] if web else []), "--strict-mcp-config",
            "--no-session-persistence",
            "--effort", "medium", "--model", get_settings().claude_plan_model, "--system-prompt", SYSTEM,
            "--output-format", *(["stream-json", "--verbose", "--input-format", "stream-json"] if images else ["json"]),
            "--json-schema", json.dumps(shape.model_json_schema()),
        ]  # fmt: skip
        if images:  # pictures can only be sent as a message, not as plain text
            shown = [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": as_base64(x)}}
                for x in images
            ]
            content = [*shown, {"type": "text", "text": prompt}]
            prompt = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
        try:
            done = _run(args, prompt, timeout=1200 if web else 600)
        except subprocess.TimeoutExpired as e:
            raise RetryableError("Claude took too long to answer.") from e
        except OSError as e:
            raise PermanentError(f"Claude Code could not be started: {type(e).__name__}") from e
        try:
            reply = json.loads(done.stdout.strip().splitlines()[-1] if images else done.stdout)
            reply = reply[-1] if isinstance(reply, list) else reply
            failed, status = reply.get("is_error"), reply.get("api_error_status")
            message, answer = str(reply.get("result") or "no reason given")[:300], reply.get("structured_output")
        except (ValueError, AttributeError, IndexError) as e:
            raise RetryableError("Claude Code gave no usable answer.") from e
        if failed:
            if "limit" in message.lower() or status == 429:
                raise RetryableError(f"Your Claude plan's usage limit was reached. {message}")
            kind = PermanentError if status in (400, 401, 403, 404) else RetryableError
            raise kind(f"Claude Code could not answer: {message}")
        try:
            return shape.model_validate(answer)
        except ValidationError as e:
            raise RetryableError("Claude returned an incomplete answer.") from e
