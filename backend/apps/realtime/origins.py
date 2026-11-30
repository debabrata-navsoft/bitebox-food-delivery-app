"""Which browser pages may open the socket (config/asgi.py)."""

from typing import Any

from channels.security.websocket import OriginValidator
from django.conf import settings


def SiteOriginValidator(application: Any) -> OriginValidator:  # named like Channels' own
    """
    The API's own hosts (ALLOWED_HOSTS) and the web app's (CLIENT_URL): on Vercel the app is
    another site (bitebox-….vercel.app) that opens `wss://<api>/ws/` directly. Any other page is
    refused (403).
    """
    hosts = list(settings.ALLOWED_HOSTS)
    if settings.DEBUG and not hosts:
        hosts = ["localhost", "127.0.0.1", "[::1]"]
    return OriginValidator(application, [*hosts, *settings.CLIENT_URLS])
