"""GET /api/v1/cron/<group>: scheduled jobs for a host without Celery beat (common/cron.py)."""

from typing import Any
from unittest import mock

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from common import cron

pytestmark = pytest.mark.django_db
SECRET = "test-cron-secret-0123456789"


def call(group: str, auth: str | None = None) -> Any:
    client = APIClient()
    if auth is not None:
        client.credentials(HTTP_AUTHORIZATION=auth)
    return client.get(f"/api/v1/cron/{group}")


@override_settings(CRON_SECRET=SECRET)
def test_runs_every_job_of_the_group_with_the_secret() -> None:
    with mock.patch.object(cron, "run", wraps=cron.run) as run:
        res = call("daily", f"Bearer {SECRET}")
    assert res.status_code == 200, res.json()
    run.assert_called_once_with("daily")
    assert res.json()["data"] == {"ran": cron.GROUPS["daily"], "failed": []}


@override_settings(CRON_SECRET=SECRET)
def test_a_failing_job_is_reported_and_the_rest_still_run() -> None:
    real = cron.celery_app.tasks
    broken = cron.GROUPS["daily"][0]

    class Tasks(dict):  # the real tasks, one of them raising
        def __getitem__(self, name: str) -> object:
            if name == broken:
                return mock.Mock(side_effect=RuntimeError("boom"))
            return real[name]

    with mock.patch.object(cron.celery_app, "tasks", Tasks()):
        data = call("daily", f"Bearer {SECRET}").json()["data"]
    assert data == {"failed": [broken], "ran": cron.GROUPS["daily"][1:]}


@pytest.mark.parametrize("auth", [None, "Bearer wrong", f"Token {SECRET}"])
@override_settings(CRON_SECRET=SECRET)
def test_without_the_secret_it_looks_like_no_route(auth: str | None) -> None:
    assert call("daily", auth).status_code == 404


@override_settings(CRON_SECRET="")
def test_off_when_no_secret_is_set() -> None:
    assert call("daily", "Bearer ").status_code == 404


@override_settings(CRON_SECRET=SECRET)
def test_an_unknown_group_is_not_found() -> None:
    assert call("hourly", f"Bearer {SECRET}").status_code == 404
