"""Whose IP the audit log and sign-in history record (common/http.py#client_ip)."""

import pytest
from django.test import RequestFactory
from rest_framework.settings import api_settings

from common.http import client_ip


def request(forwarded: str | None = None) -> object:
    extra = {"HTTP_X_FORWARDED_FOR": forwarded} if forwarded else {}
    return RequestFactory().get("/", REMOTE_ADDR="10.0.0.9", **extra)


def test_without_a_proxy_the_connection_is_the_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_settings, "NUM_PROXIES", 0)
    assert client_ip(request()) == "10.0.0.9"
    assert client_ip(request("203.0.113.7")) == "10.0.0.9"  # a header anyone could send


def test_behind_one_proxy_the_address_it_saw_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_settings, "NUM_PROXIES", 1)  # TRUST_PROXY=1 (Vercel, nginx)
    assert client_ip(request("198.51.100.4")) == "198.51.100.4"
    # A client that forges the header only adds to the front; the proxy's entry is last.
    assert client_ip(request("6.6.6.6, 198.51.100.4")) == "198.51.100.4"
    assert client_ip(request("not-an-ip")) is None
