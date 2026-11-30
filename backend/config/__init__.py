# Load the Celery app with Django so @shared_task binds to it (celery is in requirements.txt, so
# this also works on Vercel, where no worker runs: see common/cron.py and CELERY_TASK_ALWAYS_EAGER).
from .celery import app as celery_app

__all__ = ("celery_app",)
