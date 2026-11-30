import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings.production",
)

from django.core.wsgi import get_wsgi_application  # noqa: E402 (after the settings module)

app = get_wsgi_application()
