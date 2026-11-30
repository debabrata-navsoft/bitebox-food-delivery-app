"""Which pages may open the socket (apps/realtime/origins.py): the API's hosts and the web app."""

from urllib.parse import urlparse

from django.test import override_settings

from apps.realtime.origins import SiteOriginValidator


def allows(origin: str) -> bool:
    return bool(SiteOriginValidator(None).valid_origin(urlparse(origin)))


@override_settings(ALLOWED_HOSTS=["api.example"], CLIENT_URLS=["https://app.example"])
def test_the_api_hosts_and_the_web_app_may_connect_but_no_other_page() -> None:
    assert allows("https://api.example")
    assert allows("https://app.example")  # the web app on its own site (Vercel)
    assert not allows("https://evil.example")
    assert not allows("http://app.example")  # the web app's address includes its scheme
