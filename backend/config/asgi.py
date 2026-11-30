"""
ASGI entry point: HTTP (Django/DRF) and WebSockets (Channels) on one server.
Run: uvicorn config.asgi:application
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

# Django must be set up before importing anything that touches models or settings.
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402

from apps.realtime.origins import SiteOriginValidator  # noqa: E402
from config.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        # Rejects browser connections from any page but the API's hosts and the web app.
        "websocket": SiteOriginValidator(URLRouter(websocket_urlpatterns)),
    }
)
