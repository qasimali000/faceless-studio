"""Only this computer, or the owner through Tailscale, may use the dashboard."""

import json

import pytest
from fastapi.testclient import TestClient

from studio.web.app import create_app

HOST, ME = "mac.tail1.ts.net", "me@example.com"


def client(studio, config):
    if config:
        (studio.data_dir / "phone.json").write_text(json.dumps(config))
    return TestClient(create_app(), base_url=f"https://{HOST}")


@pytest.mark.parametrize(
    ("config", "login", "status"),
    [
        (None, ME, 403),
        ({"host": HOST, "login": ME}, ME, 200),
        ({"host": HOST + ".", "login": ME}, ME, 200),
        ({"host": HOST, "login": ME}, "friend@example.com", 403),
        ({"host": HOST, "login": ME}, None, 403),
        ({"host": "evil.example.com", "login": ME}, ME, 403),
    ],
)
def test_only_the_owner_gets_in(studio, config, login, status):
    headers = {"tailscale-user-login": login} if login else {}
    assert client(studio, config).get("/api/channels", headers=headers).status_code == status


def test_other_websites_cannot_post_through_the_phone_address(studio):
    web = client(studio, {"host": HOST, "login": ME})
    headers = {"tailscale-user-login": ME, "x-studio": "1", "origin": "https://evil.example.com"}
    assert web.post("/api/ideas/generate", json={}, headers=headers).status_code == 403
