import ipaddress
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle

PUBLIC_CACHE = "public, max-age=0, s-maxage=60, stale-while-revalidate=600"


class PublicCacheMixin:
    """
    Public catalogue reads may be shared by a CDN for 60 s (Node: publicCache). Browsers always
    revalidate, and errors stay `no-store` (set by the exception handler).
    """

    def finalize_response(
        self, request: Request, response: Response, *args: Any, **kwargs: Any
    ) -> Response:
        response = super().finalize_response(request, response, *args, **kwargs)  # type: ignore[misc]
        if request.method == "GET" and response.status_code < 400:
            response["Cache-Control"] = PUBLIC_CACHE
        return response


def client_ip(request: Any) -> str | None:
    """
    The client's IP, as the rate limits see it: behind TRUST_PROXY proxies (Vercel, nginx), the
    address the nearest one passed on in X-Forwarded-For, which a client can't forge; otherwise the
    connection's own. None when it isn't a valid address.
    """
    try:
        return str(ipaddress.ip_address(BaseThrottle().get_ident(request)))
    except ValueError:
        return None
