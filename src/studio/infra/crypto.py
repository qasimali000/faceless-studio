"""Encrypts platform logins at rest."""

from __future__ import annotations

import json
import os
from functools import lru_cache

from cryptography.fernet import Fernet

from .settings import get_settings


@lru_cache
def _box() -> Fernet:
    path = get_settings().data_dir / "secret.key"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(Fernet.generate_key())
    except FileExistsError:
        pass
    return Fernet(path.read_bytes())


def seal(data: dict) -> str:
    return _box().encrypt(json.dumps(data).encode()).decode()


def unseal(token: str, ttl: int | None = None) -> dict:
    return json.loads(_box().decrypt(token.encode(), ttl=ttl))
