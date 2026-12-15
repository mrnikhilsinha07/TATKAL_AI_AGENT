"""Single-user loopback boundary for the dashboard and simulator."""

import logging
import re
from ipaddress import ip_address

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

MAX_BODY = 16384


def local(scope, headers):
    peer = scope.get("client")
    host = headers.get("host", "")
    if not peer or len(headers.getlist("host")) != 1:
        return False
    # Starlette's in-process transport has no IP address.
    if peer[0] == "testclient":
        return host == "testserver"
    try:
        return ip_address(peer[0]).is_loopback and bool(
            re.fullmatch(
                r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?", host, re.I
            )
        )
    except ValueError:
        return False


class LocalBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        path = scope["path"]

        async def respond(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                h["X-Content-Type-Options"] = "nosniff"
                h["Referrer-Policy"] = "no-referrer"
                h["Cross-Origin-Resource-Policy"] = "same-origin"
                h["X-Frame-Options"] = "DENY"
                h["Cache-Control"] = (
                    "no-store" if path.startswith("/api") else "no-cache"
                )
                if path not in {"/docs", "/redoc", "/docs/oauth2-redirect"}:
                    h["Content-Security-Policy"] = (
                        "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
                    )
            await send(message)

        async def reject(code):
            await JSONResponse({"detail": "Request rejected."}, status_code=code)(
                scope, receive, respond
            )

        expected = scope["scheme"] + "://" + headers.get("host", "")
        if (
            not local(scope, headers)
            or headers.get("sec-fetch-site") not in (None, "none", "same-origin")
            or any(value != expected for value in headers.getlist("origin"))
        ):
            return await reject(403)
        if scope["method"] in ("POST", "PUT", "PATCH", "DELETE") and path.startswith(
            "/api/"
        ):
            if (
                scope["method"] != "DELETE"
                and headers.get("content-type", "").split(";")[0].strip().lower()
                != "application/json"
            ):
                return await reject(415)
            body = bytearray()
            while True:
                part = await receive()
                if part["type"] == "http.disconnect":
                    return
                if len(body) + len(part["body"]) > MAX_BODY:
                    return await reject(413)
                body.extend(part["body"])
                if not part.get("more_body"):
                    break

            async def replay():
                nonlocal body
                if body is None:
                    return await receive()
                data, body = bytes(body), None
                return {"type": "http.request", "body": data}

            return await self.app(scope, replay, respond)
        return await self.app(scope, receive, respond)


def redact_validation(request, exc):
    return JSONResponse(
        {"detail": "Check the supplied fields, types and allowed values."},
        status_code=422,
    )


def disable_access_log():
    # Uvicorn's default formatter records complete URLs, including query strings.
    logging.getLogger("uvicorn.access").disabled = True
