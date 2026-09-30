# Layer: backend orchestrator (ARCHITECTURE.md clause 5/6: the backend owns all
# writes and all external actions).
# Implements: the Stage 2 application shell only — a static health endpoint.
# It does NOT execute any clause-7 tool, perform safety triage, or contact any
# database, address/SMS provider, Ollama, or other external service. The
# 14-tool Pydantic contracts in app/schemas.py remain validation contracts and
# are deliberately not wired to routes in this stage.
"""Minimal FastAPI application shell.

Exposes exactly one route, ``GET /health``, returning a fixed body with no
dependency on databases, model providers, or telephony. This is the stable
entry point for later backend work; no tool routes or business logic live
here.
"""

from __future__ import annotations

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

app = FastAPI(
    title=APP_TITLE,
    version=APP_VERSION,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.state.browser_session_service = None


@app.get("/health")
def health() -> JSONResponse:
    """Static health probe. No external dependencies are contacted."""
    return JSONResponse(status_code=200, content={"status": "ok"})


@app.post("/browser/session", response_model=BrowserSessionResponse)
async def create_browser_session(
    payload: BrowserSessionRequest, request: Request
) -> BrowserSessionResponse:
    """Authenticated SDP exchange; unavailable until real adapters are wired."""
    if len(payload.sdp.encode("utf-8")) > 128 * 1024:
        raise HTTPException(status_code=413, detail="SDP offer too large")
    service: BrowserSessionService | None = request.app.state.browser_session_service
    if service is None:
        # Fail closed. No placeholder auth, limiter, provider, or API key exists.
        await unavailable_authenticator(request)
        raise HTTPException(status_code=503, detail="Browser sessions unavailable")
    return await service.create(request, payload.sdp)
