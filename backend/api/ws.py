"""
Vercel entry for the WebSocket (`/ws/`, Django Channels over ASGI). Needs Fluid compute and a
hosted Redis (REDIS_URL): connections land on different instances, and the channel layer
carries each order update to whichever instance holds the customer's socket. Vercel closes a
connection at the function's maximum duration; the web app reconnects on its own.

Every other request stays on api/index.py (WSGI): under ASGI, Django runs its sync views one at
a time per instance.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")

from config.asgi import application as app

__all__ = ["app"]
