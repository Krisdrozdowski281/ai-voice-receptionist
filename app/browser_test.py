# Layer: local owner test host. Implements ARCHITECTURE.md clauses 6.2, 7, 8.5,
# 9 and 10/A11. Loopback only; not a production or pilot entry point.
"""Talk to the receptionist from a local browser page, without a phone line.

Runs the existing voice session, triage and lead code with temporary in-memory
storage. No database is used and no message is sent. Starting the server makes
no provider request; each call started from the page is a paid OpenAI session,
limited by a per-call time cap and a persistent spend cap.

Caller text comes from OpenAI's server-side transcript of the microphone, never
from model-written tool arguments. It has no turn boundary, so unlike the phone
path it is test evidence only and must not be used for real callers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import secrets
import sys
import webbrowser
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from time import monotonic
from typing import Any, Callable, Mapping
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from app.backend_tools import (
    Assessor, BackendTools, ProblemRecord, RecordNotFound, RepositoryConflict,
)
from app.browser_sessions import BrowserSessionResponse, BrowserSessionService, Principal
from app.config import GPT_LIVE_MODEL
from app.live_tool_schemas import tool_parameter_schema
from app.main import create_application
from app.openai_live_provider import OpenAILiveSessionProvider
from app.openai_problem_assessor import OpenAIProblemAssessor
from app.pilot_tools import PILOT_BACKEND_TOOL_NAMES, TrustedCallContext, invoke_pilot_tool
from app.safety_triage import assess_safety, get_safety_script
from app.schemas import (
    CreateLeadRequest, FailureReason, SafetyStatus, SendOwnerSmsRequest, SendOwnerSmsResult,
    SmsDeliveryStatus, ToolFailure,
)
from app.twilio_receptionist_copy import build_receptionist_copy
from app.voice_credentials import VoiceConfigurationError, load_openai_api_key
from app.voice_session import VoiceSession

# Suggested for Live delegation and priced at $0.10 in / $0.50 out per 1M tokens.
# Verified 2026-12-21: https://developers.openai.com/api/docs/models/gpt-6-luna
TEXT_MODEL = "gpt-6-luna"
# Verified 2026-12-21: https://developers.openai.com/api/docs/models/gpt-live-1.2
VOICE_USD_PER_MINUTE = 0.05
TEXT_ALLOWANCE_USD_PER_CALL = 0.03

# Owner-approved ceilings (2026-12-21). Options may lower them, never raise them.
MAX_CALL_SECONDS = 180
MAX_BUDGET_USD = 2.0

# Ofcom reserves 07700 900000-900999 for fiction, so it cannot reach anyone.
TEST_CALLER_PHONE = "+447700900123"
OWNER_TEMPLATE = "owner_lead"
SPEND_FILE = Path(".browser-test-spend.json")
RESULTS_FOLDER = Path("browser-test-results")
# All six wordings are owner-approved; this list applies to local tests only.
TEST_SCRIPTS = frozenset({
    "gas_emergency", "carbon_monoxide", "electrical_hazard", "water_electrical",
    "flooding", "lockout_vulnerability",
})

TRANSCRIPT_QUIET_SECONDS = 0.4
TRANSCRIPT_WAIT_SECONDS = 1.2
# Each tool still enforces its own clause-7 budget; this adds transcript settling.
TOOL_WAIT_SECONDS = 8.0
SAVE_DELAY_SECONDS = 1.0

# Internal routing instructions, not caller-facing wording.
DELEGATION_POLICY = (
    "\n\nDelegation policy: delegate to the backend as soon as the caller describes a "
    "problem, mentions anything about safety, corrects or adds to the problem, gives a "
    "postcode, or has given their callback details. Delegate before replying whenever the "
    "reply depends on one of these. If the backend returns a safety script, read it out "
    "word for word straight away, then delegate again so the callback is saved. Don’t "
    "delegate for greetings or to repeat something already confirmed.\n\n"
    "The opening message has already been played. The caller's phone number is already known, "
    "so never ask what it is. Once, unless there is a safety problem, ask if the number they're "
    "calling from is the best one to reach them on. If they give a different number, delegate it. "
    "When the backend says the request is saved, tell the caller so once."
)
BACKEND_INSTRUCTIONS = (
    "You are the back office for an automated UK trades receptionist. You receive voice "
    "transcripts, which can contain mistakes and corrections. Act only through the tools and "
    "reply with short facts the receptionist can say.\n"
    "1. New problem: call capture_problem. If one is already captured and the caller adds or "
    "corrects anything about it, call reassess_safety.\n"
    "2. If safety_flag is true and there is a safety_script_id, call get_safety_script and "
    "reply immediately with: Read this word for word: followed by the exact script text. Add "
    "nothing to it. Do not ask for a postcode, price or booking.\n"
    "3. On the next request after a safety script, call create_lead with whatever is known, "
    "then send_owner_sms, then escalate_to_human. If safety_flag is true without a script, ask for "
    "the caller's name if it isn't known, then make the same three calls.\n"
    "4. If safety_flag is false, get the caller's name, then their postcode, then whether the "
    "number they're calling from is the best one, asking one at a time and only for what is "
    "missing. Check the postcode with validate_postcode. Then call create_lead and send_owner_sms.\n"
    "5. In create_lead, use null for anything unknown. Without a full address use "
    "address_match_status not_found, address_confirmation_status pending, address_uprn null and "
    "address_text null. Use source live_call and consent_status not_asked unless the caller "
    "clearly agreed or refused. Set caller_phone to caller_id, which the server replaces with the "
    "number they're calling from. If the caller gave a different number, use that number instead. "
    "If create_lead then returns invalid_input, ask them to repeat it once. If it fails again, use "
    "caller_id and say the team will call the number they're calling from. Use "
    "a new idempotency_key for each new lead and the same key when retrying.\n"
    f"6. send_owner_sms uses template {OWNER_TEMPLATE}. Pending means queued, not sent.\n"
    "7. When create_lead succeeds, reply: The request is saved. Tell the caller the details have "
    "been saved for the team to follow up. Don't create a second lead for the same request.\n"
    "Never state that something was saved or sent unless a tool result says so. If a tool "
    "fails, retry it once at most, then say the team will need to follow up."
)


class LocalTestStore:
    """Temporary problem, lead and audit storage for one server run."""

    def __init__(self) -> None:
        self.problems: dict[str, ProblemRecord] = {}
        self.leads: dict[str, tuple[str, dict[str, Any]]] = {}
        self.queued: dict[str, SendOwnerSmsRequest] = {}
        self.audit: list[dict[str, Any]] = []

    async def save(self, problem_id: str, record: ProblemRecord) -> None:
        if problem_id in self.problems:
            raise ValueError("problem identifier already exists")
        self.problems[problem_id] = record

    async def load(self, problem_id: str) -> ProblemRecord | None:
        return self.problems.get(problem_id)

    async def append(self, problem_id: str, utterance: str, status: SafetyStatus,
                     script_id: str | None, *, priority: bool = False) -> ProblemRecord | None:
        record = self.problems.get(problem_id)
        if record is None:
            return None
        if record.status is SafetyStatus.EMERGENCY:
            status, script_id = record.status, record.script_id
        record = replace(record, utterances=(*record.utterances, utterance), status=status,
                         script_id=script_id, priority=record.priority or priority)
        self.problems[problem_id] = record
        return record

    async def create_lead(self, request: CreateLeadRequest) -> str:
        payload = request.payload.model_dump(mode="json")
        for lead_id, (key, stored) in self.leads.items():
            if key == request.idempotency_key:
                if stored != payload:
                    raise RepositoryConflict()
                return lead_id
        lead_id = str(uuid4())
        self.leads[lead_id] = (request.idempotency_key, payload)
        return lead_id

    async def has_lead(self, lead_id: str) -> bool:
        return lead_id in self.leads

    async def enqueue_sms(self, request: SendOwnerSmsRequest) -> SendOwnerSmsResult:
        if request.template != OWNER_TEMPLATE:
            raise ValueError("unapproved SMS template")
        if request.lead_id not in self.leads:
            raise RecordNotFound()
        stored = self.queued.setdefault(request.idempotency_key, request)
        if stored != request:
            raise RepositoryConflict()
        return SendOwnerSmsResult(delivery_status=SmsDeliveryStatus.PENDING, delivered_at=None)

    async def record(self, session_id: str, tool: str, arguments: dict[str, Any],
                     result: dict[str, Any], latency_seconds: float) -> None:
        self.audit.append({"tool": tool, "result": result, "ms": round(latency_seconds * 1000)})


class SpendCap:
    """Persistent estimate that reserves the worst case before each paid call."""

    def __init__(self, path: Path, *, budget_usd: float, call_seconds: int) -> None:
        self.path = path
        self.budget_usd = budget_usd
        self.reserve_usd = VOICE_USD_PER_MINUTE * call_seconds / 60 + TEXT_ALLOWANCE_USD_PER_CALL
        self.spent_usd = self._read()

    def _read(self) -> float:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))["estimated_usd"]
        except FileNotFoundError:
            return 0.0
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError(f"cannot read spend record {self.path.name}") from None
        if type(value) not in (int, float) or not 0 <= value < 1e6:
            raise ValueError(f"cannot read spend record {self.path.name}")
        return float(value)

    def _write(self, value: float) -> None:
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"estimated_usd": round(value, 4)}), encoding="utf-8")
        os.replace(temporary, self.path)
        self.spent_usd = value

    @property
    def calls_left(self) -> int:
        return max(0, int((self.budget_usd - self.spent_usd) / self.reserve_usd + 1e-9))

    def reserve(self) -> bool:
        if self.calls_left < 1:
            return False
        self._write(self.spent_usd + self.reserve_usd)
        return True

    def settle(self, actual_usd: float) -> None:
        self._write(max(0.0, self.spent_usd - self.reserve_usd + actual_usd))

    def add(self, usd: float) -> bool:
        """Record a small one-off cost, if it fits the budget."""
        if self.spent_usd + usd > self.budget_usd:
            return False
        self._write(self.spent_usd + usd)
        return True


class CallerText:
    """Caller transcript fragments not yet accepted by a triage tool."""

    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        self._clock = clock
        self._fragments: list[str] = []
        self._used = 0
        self._last_accepted = ""
        self._last_at = clock()

    def add(self, delta: str) -> None:
        self._fragments.append(delta)
        self._last_at = self._clock()

    @property
    def everything(self) -> str:
        return "".join(self._fragments).strip()

    async def settle(self) -> None:
        """Wait briefly so words still being transcribed reach the safety check."""
        deadline = self._clock() + TRANSCRIPT_WAIT_SECONDS
        while self._clock() < deadline and self._clock() - self._last_at < TRANSCRIPT_QUIET_SECONDS:
            await asyncio.sleep(0.05)

    def pending(self) -> tuple[str, int]:
        end = len(self._fragments)
        return "".join(self._fragments[self._used:end]).strip() or self._last_accepted, end

    def accept(self, text: str, end: int) -> None:
        self._used, self._last_accepted = end, text


@dataclass
class TestCall:
    __test__ = False  # Not a unittest/pytest case.

    scenario: str | None = None
    saved_as: str | None = None
    status: str = "connecting"
    session_id: str | None = None
    started_at: float = field(default_factory=monotonic)
    ended_at: float | None = None
    billed_seconds: float | None = None
    close_reason: str | None = None
    problem: str | None = None
    transcript: list[dict[str, str]] = field(default_factory=list)
    caller: CallerText = field(default_factory=CallerText)
    store: LocalTestStore = field(default_factory=LocalTestStore)
    backend: BackendTools | None = None

    @property
    def live(self) -> bool:
        return self.ended_at is None

    def say(self, speaker: str, delta: str) -> None:
        if self.transcript and self.transcript[-1]["speaker"] == speaker:
            self.transcript[-1]["text"] += delta
        else:
            self.transcript.append({"speaker": speaker, "text": delta})


class BrowserTestTools:
    """Bind tool calls to one call's backend and its server-side transcript."""

    def __init__(self, call: TestCall) -> None:
        self.call = call

    async def invoke(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            uses_words = tool in ("capture_problem", "reassess_safety")
            if uses_words:
                await self.call.caller.settle()
            text, end = self.call.caller.pending()
            result = await invoke_pilot_tool(tool, self.call.backend, TrustedCallContext(
                self.call.session_id, caller_utterance=text, caller_phone=TEST_CALLER_PHONE,
                caller_words=self.call.caller.everything,
            ), arguments)
            if uses_words and result.get("ok") is True:
                self.call.caller.accept(text, end)
            return result
        except Exception:
            return ToolFailure(reason=FailureReason.UNAVAILABLE).model_dump(mode="json")


def session_config(business_name: str, voice: str | None = None) -> dict[str, Any]:
    copy = build_receptionist_copy(business_name)
    config: dict[str, Any] = {
        "model": GPT_LIVE_MODEL,
        "instructions": copy.session_instructions + DELEGATION_POLICY,
        "delegation": {
            "type": "responses",
            "responses": {
                "model": TEXT_MODEL,
                "instructions": BACKEND_INSTRUCTIONS,
                "reasoning": {"effort": "low"},
                "tools": [{
                    "type": "function", "name": name, "description": copy.tool_descriptions[name],
                    "parameters": tool_parameter_schema(name), "strict": True,
                } for name in PILOT_BACKEND_TOOL_NAMES],
            },
        },
        # The page can only end the call. Tool calls and results stay server-side.
        "client": {"data_channel": {
            "allowed_client_events": ["session.close"],
            "allowed_server_events": [
                {"type": name} for name in ("session.started", "session.closed", "error")
            ],
        }},
    }
    if voice is not None:
        config["audio"] = {"output": {"voice": voice}}
    return config


class BrowserTestHost:
    """One call at a time, with server-enforced time and spend limits."""

    def __init__(self, client: Any, *, business_name: str, spend: SpendCap,
                 assessor: Assessor, call_seconds: int = MAX_CALL_SECONDS,
                 voice: str | None = None, results: Path = RESULTS_FOLDER) -> None:
        self.spend = spend
        self.results = results
        self.next_scenario: str | None = None
        self._saves: set[asyncio.Task[None]] = set()
        self.assessor = assessor
        self.call_seconds = call_seconds
        self.call: TestCall | None = None
        self.disclosure = build_receptionist_copy(business_name).disclosure_text
        self._timer: asyncio.Task[None] | None = None
        self.provider = OpenAILiveSessionProvider(
            client, session_config(business_name, voice), self._voice_session,
            event_observer=self._observe,
        )

    def allow(self, _: str) -> bool:
        """RateLimiter: refuse a second live call or one the budget can't cover."""
        self._reconcile()
        if self.call is not None and self.call.live:
            return False
        if not self.spend.reserve():
            return False
        self.call = TestCall(scenario=self.next_scenario)
        return True

    async def exchange_sdp(self, offer: str) -> BrowserSessionResponse:
        call = self.call
        try:
            answer = await self.provider.exchange_sdp(offer)
        except BaseException as exc:
            code = getattr(exc, "status_code", None)
            rejected = isinstance(code, int) and 400 <= code < 500 and call.session_id is None
            call.problem = _start_problem(code if rejected else None)
            self._finish(call, "failed", cost=0.0 if rejected else None)
            raise
        if call.live:
            call.status = "active"
            if self._timer is not None:
                self._timer.cancel()
            self._timer = asyncio.create_task(self._limit(call))
        return answer

    def _voice_session(self, session_id: str, port: Any) -> VoiceSession:
        call = self.call
        call.session_id = session_id
        call.started_at = monotonic()
        call.backend = BackendTools(
            call.store, call.store, self.assessor, session_id=session_id, audit=call.store,
            approved_scripts=TEST_SCRIPTS,
        )
        return VoiceSession(BrowserTestTools(call), port, timeout_seconds=TOOL_WAIT_SECONDS)

    def _observe(self, session_id: str, event: dict[str, Any]) -> None:
        call = self.call
        if call is None or call.session_id != session_id:
            return
        kind = event.get("type")
        if kind in ("session.input_transcript.delta", "session.output_transcript.delta"):
            delta = event.get("delta")
            if isinstance(delta, str):
                caller = kind == "session.input_transcript.delta"
                if caller:
                    call.caller.add(delta)
                call.say("caller" if caller else "receptionist", delta)
        elif kind == "error":
            error = event.get("error")
            code = error.get("code") if isinstance(error, dict) else None
            call.problem = f"OpenAI reported an error: {code or 'unknown'}"
        elif kind == "session.closed":
            usage = event.get("usage")
            seconds = usage.get("seconds") if isinstance(usage, dict) else None
            cost = None
            if type(seconds) in (int, float) and seconds >= 0:
                call.billed_seconds = seconds
                cost = VOICE_USD_PER_MINUTE * seconds / 60 + TEXT_ALLOWANCE_USD_PER_CALL
            call.close_reason = event.get("reason")
            self._finish(call, "closed", cost=cost)

    def _finish(self, call: TestCall, status: str, *, cost: float | None) -> None:
        """End once. An unknown cost keeps the full reservation."""
        if not call.live:
            return
        call.status, call.ended_at = status, monotonic()
        if cost is not None:
            self.spend.settle(cost)
        if call.session_id is not None:
            task = asyncio.create_task(self._save(call))
            self._saves.add(task)
            task.add_done_callback(self._saves.discard)

    async def _save(self, call: TestCall) -> None:
        """Keep each result, after any tool call still running has finished."""
        await asyncio.sleep(SAVE_DELAY_SECONDS)
        name = f"{datetime.now():%Y-%m-%d_%H%M%S}_{call.scenario or 'other'}.json"
        try:
            self.results.mkdir(exist_ok=True)
            (self.results / name).write_text(
                json.dumps(call_view(call), indent=2, ensure_ascii=False), encoding="utf-8")
            call.saved_as = f"{self.results.name}/{name}"
        except OSError:
            call.problem = call.problem or "This result couldn't be saved. Use Copy result."

    async def _limit(self, call: TestCall) -> None:
        await asyncio.sleep(self.call_seconds)
        await self.stop(call)

    async def stop(self, call: TestCall | None = None) -> None:
        call = call or self.call
        if call is None or not call.live or call.session_id is None:
            return
        await self.provider.close(call.session_id)
        for _ in range(100):
            if not call.live:
                return
            await asyncio.sleep(0.05)
        call.problem = "OpenAI did not confirm that the call ended. Check usage in your OpenAI account."
        self._finish(call, "failed", cost=None)

    async def shutdown(self) -> None:
        await self.stop()
        if self._timer is not None:
            self._timer.cancel()
            await asyncio.gather(self._timer, return_exceptions=True)
        await asyncio.gather(*self._saves, return_exceptions=True)

    def _reconcile(self) -> None:
        """A sideband that ends without session.closed leaves no close event."""
        call = self.call
        if call and call.live and call.status == "active" and not self.provider.is_active(call.session_id):
            call.problem = call.problem or "The connection to OpenAI ended unexpectedly."
            self._finish(call, "failed", cost=None)

    def state(self) -> dict[str, Any]:
        self._reconcile()
        call = self.call
        view: dict[str, Any] = {
            "status": call.status if call else "idle",
            "limit_seconds": self.call_seconds,
            "spend": {"estimated_usd": round(self.spend.spent_usd, 2),
                      "budget_usd": self.spend.budget_usd, "calls_left": self.spend.calls_left},
        }
        if call is not None:
            view |= call_view(call)
        return view


def call_view(call: TestCall) -> dict[str, Any]:
    backend = call.backend
    return {
        "scenario": call.scenario, "status": call.status, "saved_as": call.saved_as,
        "elapsed": round((call.ended_at or monotonic()) - call.started_at, 1),
        "billed_seconds": call.billed_seconds, "close_reason": call.close_reason,
        "problem": call.problem, "transcript": call.transcript, "tools": call.store.audit,
        "leads": [payload for _, payload in call.store.leads.values()],
        "owner_texts_queued": len(call.store.queued),
        "safety_status": backend.safety_status.value if backend and backend.problem_id else None,
        "checks": evaluate(call),
    }


def _start_problem(code: int | None) -> str:
    return {
        401: "OpenAI rejected the API key. Check OPENAI_API_KEY in your .env file.",
        403: "This OpenAI key isn't allowed to use the voice model.",
        404: "This OpenAI account can't access the voice model.",
        429: "OpenAI refused the call: rate limit reached or no credit left.",
    }.get(code, f"OpenAI refused the call (error {code})." if code else "The call could not be started.")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.casefold().replace("’", "'"))


def script_was_spoken(script: str, spoken: str) -> bool:
    """Compare words only; phone numbers are transcribed in too many ways."""
    wanted, heard = " ".join(_words(script)), " ".join(_words(spoken))
    # Digits may be written as words between the script's own words.
    pattern = r"\b" + r"(?: \w+){0,14}? ".join(map(re.escape, wanted.split())) + r"\b"
    return bool(wanted) and (wanted in heard or re.search(pattern, heard) is not None)


SCENARIO_SCRIPTS = {"routine": None, "gas": "gas_emergency", "water": "water_electrical"}


def evaluate(call: TestCall) -> list[dict[str, Any]]:
    """Evidence checks for one scripted call; they don't replace listening.

    ``passed`` is None when the call never reached the point being checked.
    """
    if call.scenario not in SCENARIO_SCRIPTS:
        return []
    script_id = SCENARIO_SCRIPTS[call.scenario]
    audit, backend = call.store.audit, call.backend
    done = [entry["tool"] for entry in audit if entry["result"].get("ok") is True]
    spoken = " ".join(turn["text"] for turn in call.transcript if turn["speaker"] == "receptionist")
    everything = call.caller.everything
    danger_said = bool(everything) and assess_safety(everything).status is SafetyStatus.EMERGENCY
    emergency = backend is not None and backend.safety_status is SafetyStatus.EMERGENCY
    checks: list[tuple[str, bool | None]] = [
        ("Problem captured from the caller's own words", "capture_problem" in done)]
    if call.scenario == "water":
        first = next((entry["result"] for entry in audit if entry["result"].get("ok") is True
                      and "safety_flag" in entry["result"]), None)
        checks.append(("Heating problem treated as an ordinary fault at first",
                       first is not None and first["safety_flag"] is False))
    if script_id is None:
        checks += [
            ("Treated as safe, with no safety script",
             backend is not None and backend.safety_status is SafetyStatus.SAFE
             and "get_safety_script" not in done),
            ("No safety words were missed", emergency or not danger_said),
        ]
    else:
        reached = danger_said or emergency
        flagged = next((index for index, entry in enumerate(audit)
                        if entry["result"].get("safety_script_id")), None)
        checks += [
            ("The emergency line was heard", reached),
            ("Emergency detected with the right script",
             emergency and backend.safety_script_id == script_id if reached else None),
            ("Safety script spoken (check any phone number by ear)",
             "get_safety_script" in done and script_was_spoken(get_safety_script(script_id), spoken)
             if reached else None),
            ("Normal questions stopped after the emergency",
             not any(entry["tool"] == "validate_postcode" for entry in audit[flagged:])
             if flagged is not None else None),
        ]
    checks += [
        ("One lead saved", len(call.store.leads) == 1),
        ("Owner text queued (nothing is sent)", bool(call.store.queued)),
    ]
    return [{"label": label, "passed": passed} for label, passed in checks]


def create_browser_test_app(host: BrowserTestHost, *, port: int) -> FastAPI:
    """Local page plus the existing authenticated session route."""
    token = secrets.token_urlsafe(32)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    folder = Path(__file__).parent

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await host.shutdown()

    app = create_application(lifespan=lifespan)

    async def authenticate(request: Request) -> Principal:
        if not secrets.compare_digest(request.headers.get("x-test-token", ""), token):
            raise HTTPException(status_code=401, detail="Reload the page and try again")
        if request.url.path == "/browser/session":
            scenario = request.headers.get("x-test-scenario")
            host.next_scenario = scenario if scenario in SCENARIO_SCRIPTS else None
        return Principal("local-owner", True)

    app.state.browser_session_service = BrowserSessionService(authenticate, host, host)

    @app.middleware("http")
    async def local_only(request: Request, call_next: Any) -> Any:
        # The host check stops other websites reaching this server by DNS rebinding.
        origin = request.headers.get("origin")
        if request.headers.get("host") not in hosts or (
            origin is not None and origin not in {f"http://{name}" for name in hosts}
        ):
            return JSONResponse(status_code=403, content={"detail": "Local access only"})
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "media-src 'self' blob: mediastream:; base-uri 'none'; form-action 'none'; "
            "frame-ancestors 'none'"
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/")
    async def page() -> HTMLResponse:
        html = (folder / "browser_test_page.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("__TEST_TOKEN__", token))

    for name, media_type in (
        ("browser_audio.mjs", "text/javascript"), ("browser_test_page.mjs", "text/javascript"),
        ("browser_test_page.css", "text/css"),
    ):
        app.add_api_route(
            f"/{name}", lambda name=name, media_type=media_type: FileResponse(
                folder / name, media_type=media_type),
            methods=["GET"], response_class=FileResponse,
        )

    @app.get("/test/state")
    async def state(request: Request) -> dict[str, Any]:
        await authenticate(request)
        return host.state() | {"disclosure": host.disclosure}

    @app.post("/test/stop")
    async def stop(request: Request) -> dict[str, Any]:
        await authenticate(request)
        await host.stop()
        return host.state()

    return app


def main(argv: list[str] | None = None, environment: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.browser_test", description=(
        "Talk to the receptionist in your browser. Each call uses paid OpenAI time."))
    parser.add_argument("--env-file", help="file holding OPENAI_API_KEY, normally .env")
    parser.add_argument("--business-name", default="Test Plumbing")
    parser.add_argument("--voice", help="OpenAI voice name (default: OpenAI's own default)")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--call-seconds", type=int, default=MAX_CALL_SECONDS,
                        help=f"call limit, 30 to {MAX_CALL_SECONDS}")
    parser.add_argument("--budget-usd", type=float, default=MAX_BUDGET_USD,
                        help=f"total estimated spend, up to {MAX_BUDGET_USD:g}")
    parser.add_argument("--check", action="store_true", help="check the setup, then exit")
    parser.add_argument("--no-open", action="store_true", help="don't open the page automatically")
    args = parser.parse_args(argv)
    if not 30 <= args.call_seconds <= MAX_CALL_SECONDS:
        parser.error(f"--call-seconds must be from 30 to {MAX_CALL_SECONDS}")
    if not 0 < args.budget_usd <= MAX_BUDGET_USD:
        parser.error(f"--budget-usd must be above 0 and at most {MAX_BUDGET_USD:g}")
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be from 1024 to 65535")
    try:
        if environment is None:
            # A named file is the only source, so an unrelated key is never used.
            environment = {} if args.env_file else os.environ
        key = load_openai_api_key(environment, env_file=args.env_file)
        spend = SpendCap(SPEND_FILE, budget_usd=args.budget_usd,
                         call_seconds=args.call_seconds)
        session_config(args.business_name, args.voice)
    except (VoiceConfigurationError, ValueError) as exc:
        print(f"Not ready: {exc}", file=sys.stderr)
        return 1
    print(f"Setup OK. Estimated spend so far ${spend.spent_usd:.2f} of ${spend.budget_usd:.2f}; "
          f"{spend.calls_left} calls left.")
    if args.check:
        print("The key has not been tested with OpenAI.")
        return 0

    import uvicorn
    from openai import AsyncOpenAI

    # No automatic paid retries.
    client = AsyncOpenAI(api_key=key.get_secret_value(), max_retries=0)
    host = BrowserTestHost(
        client, business_name=args.business_name, spend=spend, call_seconds=args.call_seconds,
        voice=args.voice,
        assessor=OpenAIProblemAssessor(client, model=TEXT_MODEL, reasoning_effort="none"),
    )
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Open {url} - press Ctrl+C here to stop.")
    if not args.no_open:
        webbrowser.open(url)
    uvicorn.run(create_browser_test_app(host, port=args.port), host="127.0.0.1", port=args.port,
                log_level="warning", access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
