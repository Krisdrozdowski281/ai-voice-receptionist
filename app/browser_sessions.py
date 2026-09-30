# Layer: backend browser-session boundary (ARCHITECTURE.md clauses 9 and 10/A11).
# Provider creation is injected; credentials and sideband control stay server-side.
"""Fail-closed, authenticated browser SDP session boundary."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import monotonic
from typing import Protocol

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

MAX_SDP_BYTES = 128 * 1024


class BrowserSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sdp: str = Field(min_length=1, max_length=MAX_SDP_BYTES)


class BrowserSessionResponse(BaseModel):
    session: dict[str, str]
    transport: dict[str, str]


@dataclass(frozen=True)
class Principal:
    subject: str
    can_start_browser_session: bool


class RateLimiter(Protocol):
    def allow(self, key: str) -> bool: ...


class SessionProvider(Protocol):
    async def exchange_sdp(self, offer: str) -> BrowserSessionResponse: ...


Authenticator = Callable[[Request], Awaitable[Principal]]


class FixedWindowLimiter:
    """Small-process limiter for tests/single-worker development only.

    Production deployments must inject a shared atomic limiter (for example,
    Redis); this per-process implementation cannot coordinate multiple workers.
    """

    def __init__(self, *, limit: int, window_seconds: float) -> None:
        if limit < 1 or window_seconds <= 0:
            raise ValueError("limit and window_seconds must be positive")
        self.limit = limit
        self.window_seconds = window_seconds
        self._windows: dict[str, tuple[float, int]] = {}

    def allow(self, key: str) -> bool:
        now = monotonic()
        start, count = self._windows.get(key, (now, 0))
        if now - start >= self.window_seconds:
            start, count = now, 0
        if count >= self.limit:
            return False
        self._windows[key] = (start, count + 1)
        return True


class BrowserSessionService:
    def __init__(self, authenticate: Authenticator, limiter: RateLimiter,
                 provider: SessionProvider) -> None:
        self.authenticate = authenticate
        self.limiter = limiter
        self.provider = provider

    async def create(self, request: Request, sdp: str) -> BrowserSessionResponse:
        principal = await self.authenticate(request)
        if not principal.subject.strip() or not principal.can_start_browser_session:
            raise HTTPException(status_code=403, detail="Forbidden")
        if not self.limiter.allow(principal.subject):
            raise HTTPException(status_code=429, detail="Too many session requests")
        try:
            result = await self.provider.exchange_sdp(sdp)
        except Exception as exc:
            # Avoid returning provider diagnostics or credentials to the caller.
            raise HTTPException(status_code=502, detail="Session negotiation failed") from exc
        if not result.session.get("id") or not result.transport.get("sdp"):
            raise HTTPException(status_code=502, detail="Invalid session negotiation")
        return result


async def unavailable_authenticator(_: Request) -> Principal:
    """Default authentication denies access until a real auth adapter is wired."""
    raise HTTPException(status_code=401, detail="Authentication required")
