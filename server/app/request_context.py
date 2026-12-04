"""Per-request values that the activity log records: a request id and the client's IP address.

Set by the middleware in main.py; empty outside a request (jobs, commands).
"""

import uuid
from contextvars import ContextVar

from fastapi import Request

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)


def ip_of(request: Request) -> str | None:
    """Cloudflare puts the visitor's address in CF-Connecting-IP. Only cloudflared reaches Caddy (every port is bound to
    127.0.0.1), so the header cannot be forged from outside. Without Cloudflare (deployment variant B), Caddy's
    X-Forwarded-For is used, which uvicorn has already applied to request.client."""
    forwarded = request.headers.get("cf-connecting-ip")
    if forwarded:
        return forwarded.strip()[:45]
    return request.client.host if request.client else None


def new_request_id(request: Request) -> str:
    # Cloudflare's ray id ties our log line to Cloudflare's, when there is one.
    return (request.headers.get("cf-ray") or uuid.uuid4().hex)[:64]
