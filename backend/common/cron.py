"""
Scheduled jobs on a host without Celery beat (Vercel): GET /api/v1/cron/<group>.

Celery beat (config/celery.py) stays the schedule where a worker runs. Here a scheduler (Vercel
Cron, or any HTTP cron) calls a group instead, with `Authorization: Bearer <CRON_SECRET>`; Vercel
Cron sends that header itself when the project has a CRON_SECRET variable. Without the secret
(or with CRON_SECRET unset) the route answers 404, as if it didn't exist.
"""

import hmac
import logging
from typing import Any

from django.conf import settings
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import PUBLIC
from common.schema import envelope, errors
from config.celery import app as celery_app

from .api import ApiError, ok

logger = logging.getLogger(__name__)

# The beat schedule's jobs, by how often they should run.
GROUPS: dict[str, list[str]] = {
    # Every few minutes: offers and order timeouts, notification retries, missed payments, coins.
    "frequent": [
        "dispatch.sweep",
        "notifications.retry",
        "payments.reconcile",
        "coins.rewards_sweep",
        "coins.birthday_sweep",
    ],
    # Once a day: clean-ups.
    "daily": ["notifications.purge", "tracking.purge", "accounts.purge"],
}


def authorised(request: Request) -> bool:
    secret = settings.CRON_SECRET
    given = request.META.get("HTTP_AUTHORIZATION", "")
    return bool(secret) and hmac.compare_digest(given, f"Bearer {secret}")


def run(group: str) -> dict[str, list[str]]:
    """Runs each job of the group in turn; one failing doesn't stop the others."""
    done: list[str] = []
    failed: list[str] = []
    for name in GROUPS[group]:
        try:
            celery_app.tasks[name]()
            done.append(name)
        except Exception:
            logger.exception("Scheduled job %s failed", name)
            failed.append(name)
    return {"ran": done, "failed": failed}


class CronView(APIView):
    # The secret, not a user, authorises it; and its `Bearer <secret>` header is no sign-in token,
    # so the token check must not read it.
    authentication_classes: list[Any] = []
    permission_classes = PUBLIC

    @extend_schema(
        tags=["Health"],
        summary="Run a group of scheduled jobs (needs the cron secret)",
        responses={
            200: envelope(
                "CronRun",
                inline_serializer(
                    "CronRunData",
                    {
                        "ran": serializers.ListField(child=serializers.CharField()),
                        "failed": serializers.ListField(child=serializers.CharField()),
                    },
                ),
            ),
            **errors(404),
        },
    )
    def get(self, request: Request, group: str) -> Response:
        if group not in GROUPS or not authorised(request):
            raise ApiError.not_found()
        return ok(run(group))
