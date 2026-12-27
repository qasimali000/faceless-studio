"""Platform registry. A platform module provides login_url, finish_login, publish and metrics."""

from . import instagram, youtube

PLATFORM_APIS = {"youtube": youtube, "instagram": instagram}
