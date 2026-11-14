# Layer: backend host assembly. Implements ARCHITECTURE.md clauses 6.2, 6.3,
# 8.9 and 9: one explicit server-side composition; assembly grants no approval.
"""Assemble the first-pilot host from explicit settings. Nothing runs on import.

`build_pilot_host` constructs lazy clients only: no connection, provider
request, migration, listener or worker starts until an operator serves the
returned app. Notifications and data operations are separate opt-ins that
default to off. Pricing, booking, transfer, Orchestrator and Knowledge stay
disabled, and the module-level `app.main.app` is untouched.

Serving this app with real credentials answers real calls. That is a live
action requiring the owner's explicit approval; no test here performs it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, TextIO

from fastapi import FastAPI
from tac.core.tac import TAC

from app.openai_problem_assessor import OpenAIProblemAssessor
from app.pilot_host_config import PilotHostSettings, load_pilot_host_settings
from app.pilot_operations import PilotOperations
from app.pilot_runtime import PilotApplication, build_pilot_backend_runtime, compose_pilot_application
from app.pilot_worker import PilotWorker, Record, WorkerSchedule, log_record
from app.storage_clients import PostgresConnectionFactory, StorageUnavailable, build_redis_client
from app.twilio_owner_sms import TwilioOwnerSmsProvider, TwilioSmsTransport
from app.voice_credentials import VoiceConfigurationError
from app.voice_preflight import _PrivateArgumentParser

TELEMETRY_SWITCH = "TAC_ANALYTICS_DISABLED"


@dataclass(frozen=True)
class PilotHost:
    application: PilotApplication = field(repr=False)
    worker: PilotWorker = field(repr=False)

    @property
    def app(self) -> FastAPI:
        return self.application.host


def sdk_telemetry_disabled() -> bool:
    """True only when the pinned TAC SDK will send no usage events.

    TAC 2.5.0 reports usage events keyed by the Twilio account SID to a
    third-party analytics service unless TAC_ANALYTICS_DISABLED=true was set
    before its first event. The SDK caches that decision, so both the variable
    and the cached state are checked. Unknown state counts as enabled.
    """
    if os.environ.get(TELEMETRY_SWITCH) != "true":
        return False
    try:
        from tac.core import analytics
        return analytics._is_disabled() is True
    except Exception:
        return False


def _openai_client(api_key: str) -> Any:
    from openai import AsyncOpenAI
    return AsyncOpenAI(api_key=api_key, max_retries=0)


def _twilio_client(account_sid: str, auth_token: str) -> Any:
    from twilio.http.async_http_client import AsyncTwilioHttpClient
    from twilio.rest import Client
    return Client(account_sid, auth_token, http_client=AsyncTwilioHttpClient(pool_connections=False, timeout=3))


def build_pilot_host(
    settings: PilotHostSettings, *, enable_notifications: bool = False, enable_operations: bool = False,
    allow_sdk_telemetry: bool = False, schedule: WorkerSchedule = WorkerSchedule(),
    record: Record = log_record, db_connect: Callable[[], Any] | None = None,
    redis_client: Any = None, openai_client: Any = None, twilio_client: Any = None,
) -> PilotHost:
    """Explicit assembly; the caller owns live approval and the serving process.

    Injected clients are for a host or test that already owns them; otherwise
    the existing protected lazy factories are used. The lifespan closes Redis
    and the OpenAI client on shutdown whether built here or injected.
    """
    if not isinstance(settings, PilotHostSettings):
        raise ValueError("explicit validated pilot host settings required")
    if any(type(flag) is not bool for flag in (enable_notifications, enable_operations, allow_sdk_telemetry)):
        raise ValueError("explicit boolean opt-ins required")
    if not allow_sdk_telemetry and not sdk_telemetry_disabled():
        raise ValueError(f"{TELEMETRY_SWITCH}=true is required before assembly unless SDK telemetry is approved")

    credentials = settings.credentials
    openai_key = credentials.openai_api_key.get_secret_value()
    account_sid = credentials.twilio_account_sid.get_secret_value()
    db_connect = db_connect or PostgresConnectionFactory(settings.postgres)
    redis_client = redis_client if redis_client is not None else build_redis_client(settings.redis)
    assessor = None
    if settings.classification_model is not None:
        openai_client = openai_client if openai_client is not None else _openai_client(openai_key)
        assessor = OpenAIProblemAssessor(openai_client, model=settings.classification_model)
    backend = build_pilot_backend_runtime(
        db_connect=db_connect, redis_client=redis_client, business_id=settings.business_id,
        approved_templates=settings.owner_sms.approved_templates, assessor=assessor,
        approved_scripts=settings.approved_scripts,
    )
    notifications = None
    if enable_notifications:
        twilio_client = twilio_client if twilio_client is not None else _twilio_client(
            account_sid, credentials.twilio_auth_token.get_secret_value())
        notifications = backend.notification_service(TwilioOwnerSmsProvider(
            backend.repository, TwilioSmsTransport(twilio_client), config=settings.owner_sms,
            account_sid=account_sid,
        ))
    worker = PilotWorker(
        notifications=notifications,
        operations=PilotOperations(backend.repository) if enable_operations else None,
        schedule=schedule, record=record,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        task = asyncio.create_task(worker.run()) if worker.enabled else None
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            for client, method in ((redis_client, "aclose"), (openai_client, "close")):
                close = getattr(client, method, None)
                if callable(close):
                    try:
                        await close()
                    except Exception:
                        pass

    application = compose_pilot_application(
        tac=TAC(settings.tac_config), credentials=credentials, backend=backend,
        business_name=settings.business_name, backend_model=settings.voice_backend_model,
        # Trusted caller text comes only from the per-call transcription sidecar.
        transcript_provider=lambda _call_sid: None, lifespan=lifespan,
    )
    return PilotHost(application, worker)


def _serve(app: FastAPI, host: str, port: int) -> None:
    import uvicorn
    # TAC validates signatures from the forwarded headers itself; the ingress
    # must overwrite them. Access logs stay off to keep caller metadata out.
    uvicorn.run(app, host=host, port=port, proxy_headers=False, server_header=False, access_log=False)


def main(
    argv: Sequence[str] | None = None, *, environment: Mapping[str, str] | None = None,
    stdout: TextIO | None = None, serve: Callable[[FastAPI, str, int], None] = _serve,
) -> int:
    parser = _PrivateArgumentParser(
        prog="python -m app.pilot_host",
        description="Assemble the first-pilot host from explicit settings. Without --serve nothing "
                    "starts. --serve answers real calls and needs the owner's explicit approval.",
    )
    parser.add_argument("--env-file", metavar="PATH", help="Read only this explicit local file.")
    parser.add_argument("--use-environment", action="store_true",
                        help="Read process variables; they override the file, including blank entries.")
    parser.add_argument("--serve", action="store_true", help="Start the listener (live action).")
    parser.add_argument("--bind-host", default="127.0.0.1", help="Listener address (default loopback).")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--enable-notifications", action="store_true",
                        help="Run owner SMS passes (real sends with real credentials).")
    parser.add_argument("--enable-operations", action="store_true",
                        help="Run monitoring snapshots and expired-record purge passes.")
    parser.add_argument("--allow-sdk-telemetry", action="store_true",
                        help="Permit the Twilio SDK's usage telemetry (off by default).")
    options = parser.parse_args(argv)
    output = sys.stdout if stdout is None else stdout

    def finish(status: str, code: int) -> int:
        print(json.dumps({"status": status, "started": False}), file=output)
        return code

    if not 1 <= options.port <= 65535:
        return finish("invalid_arguments", 2)
    inputs = (os.environ if environment is None else environment) if options.use_environment else {}
    if not options.allow_sdk_telemetry:
        # This process owns its environment; the SDK reads the switch lazily.
        os.environ[TELEMETRY_SWITCH] = "true"
    try:
        settings = load_pilot_host_settings(inputs, env_file=options.env_file)
        host = build_pilot_host(
            settings, enable_notifications=options.enable_notifications,
            enable_operations=options.enable_operations, allow_sdk_telemetry=options.allow_sdk_telemetry,
        )
    except VoiceConfigurationError:
        return finish("invalid_configuration", 1)
    except StorageUnavailable:
        return finish("storage_driver_unavailable", 1)
    except Exception:
        return finish("assembly_failed", 1)
    if not options.serve:
        return finish("assembled", 0)
    serve(host.app, options.bind_host, options.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
