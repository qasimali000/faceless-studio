"""Reaching the dashboard from your phone over Tailscale.

`data/phone.json` names this computer's private address and the one Tailscale account allowed to use it:
{"host": "my-mac.tailnet.ts.net", "login": "me@example.com"}. Without the file, only this computer is served.
"""

from __future__ import annotations

import json

from ..infra.settings import get_settings


def allowed() -> tuple[str, str]:
    try:
        data = json.loads((get_settings().data_dir / "phone.json").read_text())
        host, login = data["host"].strip().rstrip(".").lower(), data["login"].strip()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "", ""
    return (host, login) if host.endswith(".ts.net") and login else ("", "")
