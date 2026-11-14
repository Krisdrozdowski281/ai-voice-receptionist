# Layer: backend application composition. Implements ARCHITECTURE.md clauses
# 6.2, 6.3, 7, 8.5, 8.8, 8.9 and 9; no live authority is granted by assembly.
"""Wire explicit pilot dependencies without connections, migrations or scheduling."""

from __future__ import annotations

from dataclasses import dataclass, field
from time import monotonic
from typing import Any, Callable

from fastapi import FastAPI
from tac.core.tac import TAC

from app.backend_tools import Assessor, BackendTools, SmsProvider
from app.main import create_application
from app.owner_notifications import OwnerNotificationService
from app.postgres_repository import PostgresRepository
from app.redis_problem_store import RedisProblemStore
from app.twilio_app import TACVoiceApplication, create_tac_voice_application
from app.twilio_call_context import TranscriptProvider
from app.twilio_receptionist_copy import build_receptionist_copy
from app.twilio_voice_config import ReceptionistTACConfig, build_tac_voice_config
from app.voice_credentials import VoiceCredentials, load_voice_credentials


@dataclass(frozen=True)
class PilotBackendRuntime:
    repository: PostgresRepository = field(repr=False)
    problems: RedisProblemStore = field(repr=False)
    assessor: Assessor | None = field(repr=False)
    approved_scripts: frozenset[str]

    def backend_for_call(self, call_sid: str) -> BackendTools:
        # Each call owns triage, lock and acknowledged lead IDs. Durable adapters
        # are shared only within this explicitly selected business.
        return BackendTools(
            self.problems, self.repository, self.assessor, session_id=call_sid,
            audit=self.repository, approved_scripts=self.approved_scripts,
        )

    def notification_service(self, provider: SmsProvider) -> OwnerNotificationService:
        return OwnerNotificationService(self.repository, provider)


def build_pilot_backend_runtime(
    *, db_connect: Callable[[], Any], redis_client: Any, business_id: str,
    approved_templates: frozenset[str], assessor: Assessor | None = None,
    approved_scripts: frozenset[str] = frozenset(),
) -> PilotBackendRuntime:
    if not callable(db_connect):
        raise ValueError("explicit database connection factory required")
    if not isinstance(business_id, str) or not business_id.strip():
        raise ValueError("explicit business_id required")
    if not all(callable(getattr(redis_client, name, None)) for name in ("set", "get", "eval")):
        raise ValueError("explicit async Redis client required")
    if assessor is not None and not callable(getattr(assessor, "classify", None)):
        raise ValueError("explicit assessor must implement classify")
    for name, allowlist in (("approved_templates", approved_templates), ("approved_scripts", approved_scripts)):
        if not isinstance(allowlist, frozenset) or any(
            not isinstance(value, str) or not value.strip() for value in allowlist
        ):
            raise ValueError(f"{name} must be an explicit frozenset of nonblank names")
    return PilotBackendRuntime(
        PostgresRepository(db_connect, business_id, approved_templates=approved_templates),
        RedisProblemStore(redis_client, business_id), assessor, approved_scripts,
    )


@dataclass(frozen=True)
class PilotApplication:
    host: FastAPI = field(repr=False)
    voice: TACVoiceApplication = field(repr=False)
    backend: PilotBackendRuntime = field(repr=False)


def compose_pilot_application(
    *, tac: TAC, credentials: VoiceCredentials, backend: PilotBackendRuntime,
    business_name: str, backend_model: str, transcript_provider: TranscriptProvider,
    clock: Callable[[], float] = monotonic, lifespan: Any = None,
) -> PilotApplication:
    """Explicit opt-in host composition; caller owns client setup/live approval.

    Uses approved copy and the existing direct GPT-Live factory. No runtime is
    selected by default, no driver is imported, and no SMS worker starts here.
    This assembly does not accept Stage 4 or start a pilot.
    """
    if not isinstance(credentials, VoiceCredentials) or not isinstance(backend, PilotBackendRuntime):
        raise ValueError("explicit credentials and backend runtime required")
    checked = load_voice_credentials({
        "OPENAI_API_KEY": credentials.openai_api_key.get_secret_value(),
        "TWILIO_ACCOUNT_SID": credentials.twilio_account_sid.get_secret_value(),
        "TWILIO_AUTH_TOKEN": credentials.twilio_auth_token.get_secret_value(),
    })
    if not isinstance(tac.config, ReceptionistTACConfig) or (
        tac.config.account_sid != checked.twilio_account_sid.get_secret_value()
        or tac.config.auth_token != checked.twilio_auth_token.get_secret_value()
    ):
        raise ValueError("protected TAC config must match the explicit credentials")
    validated_config = build_tac_voice_config(
        checked, twilio_api_key=tac.config.api_key, twilio_api_secret=tac.config.api_secret,
        phone_number=tac.config.phone_number, voice_public_domain=tac.config.voice_public_domain,
    )
    if tac.config.voice_public_domain != validated_config.voice_public_domain:
        raise ValueError("TWILIO_VOICE_PUBLIC_DOMAIN must use the normalized TLS hostname")
    if any(getattr(tac.config, name) is not None for name in (
        "conversation_configuration_id", "knowledge_base_id", "studio_handoff_flow_sid",
        "conversation_intelligence_config",
    )):
        raise ValueError("Orchestrator, Knowledge and transfer configuration must remain disabled")
    copy = build_receptionist_copy(business_name)
    voice = create_tac_voice_application(
        tac=tac, openai_api_key=checked.openai_api_key.get_secret_value(),
        backend_model=backend_model, session_instructions=copy.session_instructions,
        disclosure_text=copy.disclosure_text, tool_descriptions=dict(copy.tool_descriptions),
        backend_factory=backend.backend_for_call, transcript_provider=transcript_provider, clock=clock,
    )
    return PilotApplication(create_application(tac_voice_app=voice.app, lifespan=lifespan), voice, backend)
