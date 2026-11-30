# Import the Celery app only when Celery is actually installed (Celery workers).
# Vercel serverless WSGI functions don't run workers, so we skip this import
# there to avoid a crash when the celery package is not needed at request time.
try:
    from .celery import app as celery_app  # noqa: F401

    __all__ = ("celery_app",)
except Exception:  # noqa: BLE001
    pass
