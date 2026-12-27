"""Writing with Google's Gemini API. It has a free allowance; Google may use what is sent on it to improve products."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import httpx
from pydantic import ValidationError

from ..domain.errors import PermanentError, RetryableError
from ..infra.settings import get_settings
from .llm import SYSTEM, PromptWriter, T, as_base64

URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


class GeminiWriter(PromptWriter):
    name = "gemini"

    def _ask(self, prompt: str, shape: type[T], images: Sequence[Path] = ()) -> T:
        settings = get_settings()
        shown = [{"inlineData": {"mimeType": "image/jpeg", "data": as_base64(x)}} for x in images]
        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [*shown, {"text": prompt}]}],
            "generationConfig": {
                "maxOutputTokens": 32000,
                "responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": shape.model_json_schema()}},
            },
        }
        try:
            reply = httpx.post(
                URL.format(settings.gemini_model),
                headers={"x-goog-api-key": settings.gemini_key},
                json=body,
                timeout=300,
            )
        except httpx.HTTPError as e:
            raise RetryableError(f"Gemini is unreachable: {type(e).__name__}") from e
        if reply.is_error:
            try:
                message = str(reply.json()["error"]["message"])[:300]
            except (ValueError, KeyError, TypeError):
                message = "no reason given"
            if reply.status_code == 429:
                raise RetryableError(f"Gemini's usage limit was reached. {message}")
            kind = RetryableError if reply.status_code >= 500 else PermanentError
            raise kind(f"Gemini rejected the request ({reply.status_code}): {message}")
        try:
            data = reply.json()
            candidates = data.get("candidates") or []
            stop = candidates[0].get("finishReason") if candidates else "SAFETY"
            if stop not in ("STOP", "MAX_TOKENS", None):
                raise PermanentError("Gemini declined to write this. Change the topic or brief.")
            parts = candidates[0]["content"]["parts"]
            return shape.model_validate_json("".join(p.get("text", "") for p in parts if not p.get("thought")))
        except (ValidationError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise RetryableError("Gemini returned an incomplete answer.") from e
