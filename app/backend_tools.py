"""Stage 2 backend handlers (clauses 6.2, 7, 7.1, 8.5 and 8.8).

Storage and classification are injected. Production implementations must use
Redis for ephemeral problem state and PostgreSQL for leads and the SMS outbox.
No provider is configured or called by importing this module.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from time import perf_counter
from typing import Any, Protocol
from uuid import uuid4

from pydantic import ValidationError

from app.config import CONFIGURED_SUBCATEGORIES, TOOL_TIMEOUT_BUDGETS
from app.postcode_tool import handle_validate_postcode
from app.postcode import validate_postcode
from app.safety_policy import requires_safety_escalation
from app.safety_triage import SafetyScriptNotFoundError, assess_safety, get_safety_script
from app.schemas import (
    CaptureProblemResult, ContractModel, CreateLeadRequest, CreateLeadResult,
    EscalateToHumanResult, EscalationMethod, FailureReason, ProblemCategory,
    ProblemSubcategory, ReassessSafetyResult, SafetyScriptResult, SafetyStatus,
    SendOwnerSmsRequest, SendOwnerSmsResult, SmsDeliveryStatus, TOOL_MODELS,
    ToolFailure, ToolTimeout,
    Urgency,
)


class Classification(ContractModel):
    category: ProblemCategory
    subcategory: ProblemSubcategory
    safety_status: SafetyStatus

    def valid_category(self) -> bool:
        return self.subcategory is ProblemSubcategory.UNKNOWN or (
            self.subcategory.value in CONFIGURED_SUBCATEGORIES[self.category.value]
        )


@dataclass(frozen=True)
class ProblemRecord:
    session_id: str
    utterances: tuple[str, ...]
    status: SafetyStatus
    script_id: str | None
    priority: bool = False


class ProblemStore(Protocol):
    async def save(self, problem_id: str, record: ProblemRecord) -> None: ...
    async def load(self, problem_id: str) -> ProblemRecord | None: ...
    async def append(self, problem_id: str, utterance: str, status: SafetyStatus,
                     script_id: str | None, *, priority: bool = False) -> ProblemRecord | None:
        """Atomically append and preserve an existing deterministic emergency."""
        ...


class Assessor(Protocol):
    async def classify(self, raw_text: str) -> Classification: ...


class RepositoryConflict(Exception):
    """An idempotency key was reused for different arguments."""


class RecordNotFound(Exception):
    """The referenced durable lead does not exist."""


class LeadRepository(Protocol):
    async def create_lead(self, request: CreateLeadRequest) -> str: ...
    async def enqueue_sms(self, request: SendOwnerSmsRequest) -> SendOwnerSmsResult: ...
    async def has_lead(self, lead_id: str) -> bool: ...


class ToolAudit(Protocol):
    async def record(self, session_id: str, tool: str, arguments: dict[str, Any],
                     result: dict[str, Any], latency_seconds: float) -> None: ...


class BackendTools:
    """Validate normative tool payloads and bound each invocation by its budget.

    Unimplemented/provider tools and pilot-gated pricing/booking return
    unavailable. Failure messages never include internal exceptions.
    """

    def __init__(
        self, problems: ProblemStore, repository: LeadRepository,
        assessor: Assessor | None = None, *,
        session_id: str, audit: ToolAudit,
        approved_scripts: frozenset[str] = frozenset(),
    ) -> None:
        if not session_id.strip():
            raise ValueError("session_id must not be blank")
        self.session_id = session_id
        self.audit = audit
        self.safety_status = SafetyStatus.UNKNOWN
        self.priority = False
        self.safety_script_id: str | None = None
        self.problem_category = ProblemCategory.OTHER
        self.problem_subcategory = ProblemSubcategory.UNKNOWN
        self.utterances: tuple[str, ...] = ()
        self.problem_id: str | None = None
        self._acknowledged_lead_ids: set[str] = set()
        self._lock = asyncio.Lock()
        self.problems = problems
        self.repository = repository
        self.assessor = assessor
        # Explicit human approval is required before script delivery on calls.
        self.approved_scripts = approved_scripts

    async def invoke(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        started = perf_counter()
        result = await self._invoke(tool, arguments)
        if tool in ("capture_problem", "reassess_safety") and not result.get("ok"):
            if self.safety_status is not SafetyStatus.EMERGENCY:
                self.safety_status = SafetyStatus.UNKNOWN
        try:
            budget = TOOL_TIMEOUT_BUDGETS[tool].budget_seconds if tool in TOOL_TIMEOUT_BUDGETS else 1.0
            async with asyncio.timeout(max(0.001, budget - (perf_counter() - started))):
                await self.audit.record(self.session_id, tool, arguments, result, perf_counter() - started)
        except Exception:
            # A write may already have committed: reconcile by key on retry.
            return ToolFailure(reason=FailureReason.UNAVAILABLE).model_dump(mode="json")
        if tool == "create_lead" and result.get("ok") is True:
            self._acknowledged_lead_ids.add(result["lead_id"])
        return result

    async def _invoke(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool not in TOOL_MODELS:
            return ToolFailure(reason=FailureReason.INVALID_INPUT).model_dump(mode="json")
        try:
            request = TOOL_MODELS[tool][0].model_validate(arguments)
            # Reserve part of the recorded operation budget for required audit.
            async with asyncio.timeout(TOOL_TIMEOUT_BUDGETS[tool].budget_seconds * 0.9):
                async with self._lock:
                    result = await self._handle(tool, request)
                if not isinstance(result, (ToolFailure, ToolTimeout)):
                    result = TOOL_MODELS[tool][1].model_validate(result.model_dump())
                return result.model_dump(mode="json")
        except TimeoutError:
            return ToolTimeout().model_dump(mode="json")
        except (ValidationError, ValueError):
            return ToolFailure(reason=FailureReason.INVALID_INPUT).model_dump(mode="json")
        except RepositoryConflict:
            return ToolFailure(reason=FailureReason.CONFLICT).model_dump(mode="json")
        except RecordNotFound:
            return ToolFailure(reason=FailureReason.NOT_FOUND).model_dump(mode="json")
        except Exception:
            return ToolFailure(reason=FailureReason.UNAVAILABLE).model_dump(mode="json")

    async def _classify(
        self, raw_text: str, earlier: tuple[str, ...] = (),
    ) -> tuple[Classification, str | None]:
        """Fixed rules judge the new words; the model also sees earlier ones.

        A detail such as "since Tuesday" means nothing without its problem.
        """
        deterministic = assess_safety(raw_text)
        self.priority = self.priority or deterministic.priority
        default = Classification(
            category=ProblemCategory.OTHER, subcategory=ProblemSubcategory.UNKNOWN,
            safety_status=SafetyStatus.UNKNOWN,
        )
        if deterministic.status is SafetyStatus.EMERGENCY:
            # Never delay an emergency for a classification/model call.
            return default.model_copy(update={"safety_status": deterministic.status}), deterministic.safety_script_id
        if self.assessor is None:
            return default, None
        classified = Classification.model_validate((await self.assessor.classify(
            "\n".join((*earlier, raw_text)))).model_dump())
        if not classified.valid_category():
            raise ValueError("invalid configured subcategory")
        if deterministic.status is SafetyStatus.SAFETY_CONCERN:
            classified = classified.model_copy(update={"safety_status": SafetyStatus.SAFETY_CONCERN})
        return classified, None

    async def _handle(self, tool: str, request: Any) -> ContractModel:
        if tool in {"validate_postcode", "lookup_addresses", "cleanse_address", "get_pricing",
                    "check_availability", "hold_slot", "confirm_booking"}:
            if requires_safety_escalation(self.safety_status):
                return ToolFailure(reason=FailureReason.UNAVAILABLE)
        if tool == "validate_postcode":
            return handle_validate_postcode(request)
        if tool == "get_safety_script":
            if (request.safety_script_id != self.safety_script_id
                    or request.safety_script_id not in self.approved_scripts):
                return ToolFailure(reason=FailureReason.UNAVAILABLE)
            try:
                return SafetyScriptResult(script_text=get_safety_script(request.safety_script_id))
            except SafetyScriptNotFoundError:
                return ToolFailure(reason=FailureReason.NOT_FOUND)
        if tool == "capture_problem":
            if request.session_id != self.session_id:
                return ToolFailure(reason=FailureReason.INVALID_INPUT)
            was_emergency = self.safety_status is SafetyStatus.EMERGENCY
            if was_emergency:
                classified = Classification(
                    category=self.problem_category,
                    subcategory=self.problem_subcategory,
                    safety_status=SafetyStatus.EMERGENCY,
                )
                script_id = self.safety_script_id
            else:
                classified, script_id = await self._classify(
                    request.raw_text, self.utterances if self.problem_id is not None else ())
            problem_id = self.problem_id or str(uuid4())
            if self.problem_id is None:
                self.utterances = (request.raw_text,)
                await self.problems.save(problem_id, ProblemRecord(
                    request.session_id, self.utterances, classified.safety_status, script_id, self.priority,
                ))
                self.problem_id = problem_id
                status = classified.safety_status
            else:
                updated = await self.problems.append(problem_id, request.raw_text, classified.safety_status, script_id,
                                                     priority=self.priority)
                if updated is None:
                    return ToolFailure(reason=FailureReason.NOT_FOUND)
                self.utterances = updated.utterances
                status, script_id = updated.status, updated.script_id
            self.safety_status = status
            self.safety_script_id = script_id
            if not was_emergency:
                self.problem_category = classified.category
                self.problem_subcategory = classified.subcategory
            return CaptureProblemResult(
                problem_id=problem_id, raw_text=request.raw_text,
                category=self.problem_category, subcategory=self.problem_subcategory,
                safety_flag=requires_safety_escalation(status),
                safety_script_id=script_id,
            )
        if tool == "reassess_safety":
            previous = await self.problems.load(request.problem_id)
            if previous is None:
                return ToolFailure(reason=FailureReason.NOT_FOUND)
            if previous.session_id != self.session_id:
                return ToolFailure(reason=FailureReason.NOT_FOUND)
            if previous.status is SafetyStatus.EMERGENCY:
                status, script_id = previous.status, previous.script_id
            else:
                classified, script_id = await self._classify(request.new_utterance, previous.utterances)
                status = classified.safety_status
            updated = await self.problems.append(request.problem_id, request.new_utterance, status, script_id,
                                                 priority=self.priority or previous.priority)
            if updated is None:
                return ToolFailure(reason=FailureReason.NOT_FOUND)
            self.safety_status = updated.status
            self.priority = updated.priority
            self.safety_script_id = updated.script_id
            self.utterances = updated.utterances
            self.problem_id = request.problem_id
            if previous.status is not SafetyStatus.EMERGENCY:
                self.problem_category = classified.category
                self.problem_subcategory = classified.subcategory
            return ReassessSafetyResult(
                safety_flag=requires_safety_escalation(updated.status), safety_script_id=updated.script_id,
            )
        if tool == "create_lead":
            if request.payload.session_id != self.session_id or request.payload.safety_status is not self.safety_status:
                return ToolFailure(reason=FailureReason.CONFLICT)
            if request.payload.raw_problem_text != "\n".join(self.utterances):
                return ToolFailure(reason=FailureReason.CONFLICT)
            if request.payload.postcode_normalised is not None:
                valid, normalised = validate_postcode(request.payload.postcode_normalised)
                if not valid or normalised != request.payload.postcode_normalised:
                    return ToolFailure(reason=FailureReason.INVALID_INPUT)
            required_text = (request.payload.session_id, request.payload.raw_problem_text,
                             request.payload.caller_phone)
            if not all(text.strip() for text in required_text):
                return ToolFailure(reason=FailureReason.INVALID_INPUT)
            # Classification is backend-owned; the voice payload cannot change it.
            payload = request.payload.model_copy(update={
                "problem_category": self.problem_category,
                "problem_subcategory": self.problem_subcategory,
            })
            if self.safety_status is SafetyStatus.EMERGENCY:
                # Backend triage cannot be downgraded by the caller/model payload.
                payload = payload.model_copy(update={"urgency": Urgency.EMERGENCY})
            elif self.priority and self.safety_status is SafetyStatus.SAFE:
                # Priority is a backend decision, independent of caller/model urgency.
                payload = payload.model_copy(update={"urgency": Urgency.URGENT})
            request = request.model_copy(update={"payload": payload})
            # Return success only after the injected repository commits.
            return CreateLeadResult(lead_id=await self.repository.create_lead(request))
        if tool == "send_owner_sms":
            if request.lead_id not in self._acknowledged_lead_ids:
                return ToolFailure(reason=FailureReason.NOT_FOUND)
            # Enqueue is durable. Pending does not mean sent or delivered.
            return await self.repository.enqueue_sms(request)
        if tool == "escalate_to_human":
            if (request.lead_id not in self._acknowledged_lead_ids
                    or not await self.repository.has_lead(request.lead_id)):
                return ToolFailure(reason=FailureReason.NOT_FOUND)
            # No live transfer configured: a durable lead supports callback.
            return EscalateToHumanResult(method=EscalationMethod.CALLBACK)
        return ToolFailure(reason=FailureReason.UNAVAILABLE)


@dataclass(frozen=True)
class DeliveryReceipt:
    status: SmsDeliveryStatus
    delivered_at: datetime | None = None
    provider_reference: str | None = None

    def __post_init__(self) -> None:
        SendOwnerSmsResult(delivery_status=self.status, delivered_at=self.delivered_at)


@dataclass(frozen=True)
class OutboxClaim:
    key: str
    lead_id: str
    template: str
    attempts: int
    token: str


class OutboxRepository(Protocol):
    async def claim(self, key: str) -> OutboxClaim | None: ...
    async def finish(self, claim: OutboxClaim, receipt: DeliveryReceipt) -> None: ...
    async def release_unknown(self, claim: OutboxClaim) -> None: ...


class SmsProvider(Protocol):
    async def lookup(self, idempotency_key: str) -> DeliveryReceipt | None:
        """None MUST mean authoritatively absent, never unknown/unavailable."""
        ...

    async def send(self, lead_id: str, template: str, idempotency_key: str) -> DeliveryReceipt: ...


class OutboxWorker:
    """Reconcile every retry before sending; unknown outcomes remain pending."""

    def __init__(self, repository: OutboxRepository, provider: SmsProvider) -> None:
        self.repository = repository
        self.provider = provider

    async def deliver(self, key: str) -> None:
        claim = await self.repository.claim(key)
        if claim is None:
            return
        try:
            async with asyncio.timeout(TOOL_TIMEOUT_BUDGETS["send_owner_sms"].budget_seconds):
                receipt = await self.provider.lookup(key) if claim.attempts > 1 else None
                if receipt is None or receipt.status is SmsDeliveryStatus.FAILED:
                    receipt = await self.provider.send(claim.lead_id, claim.template, key)
                await self.repository.finish(claim, receipt)
        except asyncio.CancelledError:
            # The committed lease prevents an immediate retry; reconcile after expiry.
            raise
        except Exception:
            await self.repository.release_unknown(claim)
