# Layer: backend orchestrator (ARCHITECTURE.md clause 5/6: the backend owns all
# writes and all external actions).
"""Fail-closed application entry point with explicit optional voice composition.

The module-level ``app`` exposes only health and the disabled browser-session
route. ``create_application`` can compose a separately configured TAC ASGI app
when the caller explicitly supplies it; it never reads credentials, constructs
providers, or starts a server itself.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.browser_sessions import (
    BrowserSessionRequest,
    BrowserSessionResponse,
    BrowserSessionService,
    unavailable_authenticator,
)

APP_TITLE = "uk-trades-ai-receptionist"
APP_VERSION = "0.1.0"

def create_application(*, tac_voice_app: FastAPI | None = None, lifespan: Any = None) -> FastAPI:
    """Create the host app, optionally composing an explicitly built TAC app.

    The voice app is mounted at the root after the host's own routes so its
    configured TwiML and WebSocket paths remain unchanged. The default global
    app below passes no voice app and therefore remains fail-closed. An
    explicit host may supply a lifespan to own its worker and client shutdown.
    """
    host_app = FastAPI(
        title=APP_TITLE,
        version=APP_VERSION,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    host_app.state.browser_session_service = None

    @host_app.get("/health")
    def health() -> JSONResponse:
        """Static health probe. No external dependencies are contacted."""
        return JSONResponse(status_code=200, content={"status": "ok"})

    @host_app.post("/browser/session", response_model=BrowserSessionResponse)
    async def create_browser_session(
        payload: BrowserSessionRequest, request: Request
    ) -> BrowserSessionResponse:
        """Authenticated SDP exchange; unavailable until real adapters are wired."""
        if len(payload.sdp.encode("utf-8")) > 128 * 1024:
            raise HTTPException(status_code=413, detail="SDP offer too large")
        service: BrowserSessionService | None = (
            request.app.state.browser_session_service
        )
        if service is None:
            # Fail closed. No placeholder auth, limiter, provider, or API key exists.
            await unavailable_authenticator(request)
            raise HTTPException(status_code=503, detail="Browser sessions unavailable")
        return await service.create(request, payload.sdp)

    if tac_voice_app is not None:
        host_app.mount("/", tac_voice_app, name="tac-voice")

    return host_app


app = create_application()
