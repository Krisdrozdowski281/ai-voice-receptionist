"""Deterministic Stage 2 orchestration tests; adapters here are TEST ONLY."""

import asyncio
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from app.backend_tools import (
    BackendTools, Classification, DeliveryReceipt, OutboxClaim, OutboxWorker,
    ProblemRecord, RecordNotFound, RepositoryConflict,
)
from app.config import ToolBudget
from app.schemas import (
    ProblemCategory, ProblemSubcategory, SafetyStatus, SendOwnerSmsResult,
    SmsDeliveryStatus,
)


def lead_arguments(key="lead-1"):
    return {"idempotency_key": key, "payload": {
        "session_id": "s", "raw_problem_text": "  Tap dripping  ",
        "problem_category": "plumbing", "problem_subcategory": "tap",
        "urgency": "routine", "safety_status": "safe", "postcode_normalised": "SW1A 1AA",
        "address_match_status": "fallback", "address_confirmation_status": "pending",
        "address_uprn": None, "address_text": "Caller supplied address", "caller_name": None,
        "caller_phone": "+447700900000", "consent_status": "not_asked", "source": "after_hours",
    }}


class MemoryProblems:
    def __init__(self):
        self.records = {}

    async def save(self, key, record):
        self.records[key] = record

    async def load(self, key):
        return self.records.get(key)

    async def append(self, key, utterance, status, script_id, *, priority=False):
        previous = self.records.get(key)
        if previous is None:
            return None
        if previous.status is SafetyStatus.EMERGENCY:
            status, script_id = previous.status, previous.script_id
        record = ProblemRecord(previous.session_id, previous.utterances + (utterance,), status, script_id,
                               priority or previous.priority)
        self.records[key] = record
        return record


class MemoryRepository:
    """In-memory fake, never a production persistence substitute."""
    def __init__(self):
        self.leads = {}
        self.sms = {}
        self.lock = asyncio.Lock()

    async def create_lead(self, request):
        async with self.lock:
            key = request.idempotency_key
            payload = request.payload.model_dump(mode="json")
            if key in self.leads and self.leads[key] != payload:
                raise RepositoryConflict()
            self.leads[key] = payload
            return key

    async def has_lead(self, lead_id):
        return lead_id in self.leads

    async def enqueue_sms(self, request):
        async with self.lock:
            if not await self.has_lead(request.lead_id):
                raise RecordNotFound()
            key = request.idempotency_key
            if key in self.sms:
                if self.sms[key][0] != request.model_dump():
                    raise RepositoryConflict()
            else:
                self.sms[key] = (request.model_dump(), SendOwnerSmsResult(
                    delivery_status=SmsDeliveryStatus.PENDING, delivered_at=None,
                ))
            return self.sms[key][1]


class FixedAssessor:
    async def classify(self, raw_text):
        return Classification(category=ProblemCategory.PLUMBING,
                              subcategory=ProblemSubcategory.TAP, safety_status=SafetyStatus.SAFE)


class MemoryAudit:
    def __init__(self):
        self.events = []

    async def record(self, session_id, tool, arguments, result, latency_seconds):
        self.events.append((session_id, tool, arguments, result, latency_seconds))


class BackendTests(unittest.IsolatedAsyncioTestCase):
    async def test_emergency_lead_without_postcode_or_address_is_saved(self):
        await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "I smell gas"})
        request = lead_arguments()
        request["payload"].update(
            raw_problem_text="\n".join(self.backend.utterances), safety_status="emergency",
            postcode_normalised=None, address_text=None, address_match_status="not_found",
        )
        result = await self.backend.invoke("create_lead", request)
        self.assertTrue(result["ok"])
        self.assertIsNone(self.repo.leads["lead-1"]["postcode_normalised"])
        self.assertIsNone(self.repo.leads["lead-1"]["address_text"])
        self.assertEqual(self.repo.leads["lead-1"]["problem_category"], "other")
        self.assertEqual(self.repo.leads["lead-1"]["problem_subcategory"], "unknown")
        self.assertEqual(self.repo.leads["lead-1"]["urgency"], "emergency")
        sms = await self.backend.invoke("send_owner_sms", {
            "lead_id": "lead-1", "template": "owner_lead", "idempotency_key": "sms-emergency",
        })
        self.assertEqual(sms["delivery_status"], "pending")

    async def test_priority_only_call_is_urgent_without_safety_stop(self):
        result = await self.backend.invoke("capture_problem", {
            "session_id": "s", "raw_text": "No heating and an elderly occupant",
        })
        self.assertFalse(result["safety_flag"])
        self.assertTrue(self.backend.priority)
        self.assertTrue((await self.backend.invoke("validate_postcode", {"postcode_raw": "B33 8TH"}))["ok"])
        request = lead_arguments()
        request["payload"]["raw_problem_text"] = "\n".join(self.backend.utterances)
        result = await self.backend.invoke("create_lead", request)
        self.assertTrue(result["ok"])
        self.assertEqual(self.repo.leads["lead-1"]["urgency"], "urgent")

    async def test_priority_never_overrides_unknown_assessment(self):
        self.backend.assessor = None
        result = await self.backend.invoke("capture_problem", {
            "session_id": "s", "raw_text": "No heating and an elderly occupant",
        })
        self.assertTrue(result["safety_flag"])
        self.assertIs(self.backend.safety_status, SafetyStatus.UNKNOWN)

    async def test_unknown_assessment_callback_lead_may_have_unresolved_address(self):
        self.backend.assessor = None
        await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "Unclear smell near boiler"})
        request = lead_arguments()
        request["payload"].update(raw_problem_text="\n".join(self.backend.utterances),
                                  safety_status="unknown", postcode_normalised=None, address_text=None,
                                  address_match_status="not_found", urgency="unknown")
        self.assertTrue((await self.backend.invoke("create_lead", request))["ok"])
        self.assertEqual(self.repo.leads["lead-1"]["urgency"], "unknown")

    async def test_emergency_still_overrides_existing_priority(self):
        await self.backend.invoke("capture_problem", {
            "session_id": "s", "raw_text": "No heating with an elderly occupant",
        })
        result = await self.backend.invoke("reassess_safety", {
            "problem_id": self.backend.problem_id, "new_utterance": "Actually water through the light fitting",
        })
        self.assertTrue(result["safety_flag"])
        self.assertIs(self.backend.safety_status, SafetyStatus.EMERGENCY)
        request = lead_arguments()
        request["payload"].update(
            raw_problem_text="\n".join(self.backend.utterances), safety_status="emergency",
            urgency="urgent", postcode_normalised=None, address_text=None,
            address_match_status="not_found",
        )
        self.assertTrue((await self.backend.invoke("create_lead", request))["ok"])
        self.assertEqual(self.repo.leads["lead-1"]["urgency"], "emergency")

    async def asyncSetUp(self):
        self.problems = MemoryProblems()
        self.repo = MemoryRepository()
        self.audit = MemoryAudit()
        self.backend = BackendTools(self.problems, self.repo, FixedAssessor(), session_id="s", audit=self.audit)
        await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "  Tap dripping  "})
        self.audit.events.clear()

    async def test_caller_cannot_override_backend_emergency_in_lead(self):
        await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "I smell gas"})
        self.assertEqual(await self.backend.invoke("create_lead", lead_arguments()),
                         {"ok": False, "reason": "conflict"})
        self.assertEqual(self.repo.leads, {})

    async def test_problem_from_another_session_is_not_accessible(self):
        self.problems.records["foreign"] = ProblemRecord("other-session", ("tap",), SafetyStatus.SAFE, None)
        self.assertEqual(await self.backend.invoke("reassess_safety", {
            "problem_id": "foreign", "new_utterance": "tap",
        }), {"ok": False, "reason": "not_found"})

    async def test_success_and_failure_are_audited_with_session_and_latency(self):
        await self.backend.invoke("validate_postcode", {"postcode_raw": "B33 8TH"})
        await self.backend.invoke("invented", {})
        self.assertEqual(len(self.audit.events), 2)
        self.assertEqual(self.audit.events[0][:2], ("s", "validate_postcode"))
        self.assertGreaterEqual(self.audit.events[0][-1], 0)
        self.assertFalse(self.audit.events[1][3]["ok"])

    async def test_invalid_postcode_never_writes_a_lead(self):
        request = lead_arguments()
        request["payload"]["postcode_normalised"] = "not valid"
        self.assertEqual(await self.backend.invoke("create_lead", request), {"ok": False, "reason": "invalid_input"})
        self.assertEqual(self.repo.leads, {})

    async def test_timeout_after_commit_reconciles_existing_lead(self):
        repository = self.repo
        class LateReply:
            def __init__(self): self.first = True
            async def create_lead(self, request):
                lead_id = await repository.create_lead(request)
                if self.first:
                    self.first = False
                    await asyncio.Event().wait()
                return lead_id
            async def enqueue_sms(self, request):
                return await repository.enqueue_sms(request)
            async def has_lead(self, lead_id):
                return await repository.has_lead(lead_id)
        self.backend.repository = LateReply()
        with patch.dict("app.backend_tools.TOOL_TIMEOUT_BUDGETS", {
            "create_lead": ToolBudget("create_lead", 0.02, "test"),
        }):
            first = await self.backend.invoke("create_lead", lead_arguments())
            pending_sms = await self.backend.invoke("send_owner_sms", {
                "lead_id": "lead-1", "template": "owner_lead", "idempotency_key": "sms-after-timeout",
            })
            second = await self.backend.invoke("create_lead", lead_arguments())
        self.assertEqual(first, {"ok": False, "reason": "timeout"})
        self.assertEqual(pending_sms, {"ok": False, "reason": "not_found"})
        self.assertEqual(second, {"ok": True, "lead_id": "lead-1"})
        self.assertEqual(len(repository.leads), 1)
        self.assertEqual((await self.backend.invoke("send_owner_sms", {
            "lead_id": "lead-1", "template": "owner_lead", "idempotency_key": "sms-after-timeout",
        }))["delivery_status"], "pending")

    async def test_new_capture_cannot_erase_emergency_script(self):
        await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "I smell gas"})
        class Forbidden:
            async def classify(self, _text):
                raise AssertionError("latched emergency must not call the assessor")
        self.backend.assessor = Forbidden()
        result = await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "tap drips"})
        self.assertTrue(result["safety_flag"])
        self.assertEqual(result["safety_script_id"], "gas_emergency")
        self.assertEqual((result["category"], result["subcategory"]), ("other", "unknown"))

    async def test_audit_failure_does_not_claim_capture_success(self):
        class BrokenAudit:
            async def record(self, *args): raise RuntimeError("internal audit error")
        self.backend.audit = BrokenAudit()
        self.assertEqual(await self.backend.invoke("create_lead", lead_arguments()),
                         {"ok": False, "reason": "unavailable"})
        self.assertIn("lead-1", self.repo.leads)
        self.backend.audit = MemoryAudit()
        self.assertEqual(await self.backend.invoke("send_owner_sms", {
            "lead_id": "lead-1", "template": "owner_lead", "idempotency_key": "sms-after-audit-failure",
        }), {"ok": False, "reason": "not_found"})
        self.assertEqual(await self.backend.invoke("create_lead", lead_arguments()),
                         {"ok": True, "lead_id": "lead-1"})

    async def test_raw_problem_is_preserved_and_classified_by_backend(self):
        raw = "  My tap drips.  "
        result = await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": raw})
        self.assertTrue(result["ok"])
        self.assertEqual(result["raw_text"], raw)
        self.assertEqual(result["category"], "plumbing")
        self.assertFalse(result["safety_flag"])
        self.assertEqual(self.problems.records[result["problem_id"]].utterances[-1], raw)

    async def test_deterministic_emergency_does_not_call_assessor(self):
        class Forbidden:
            async def classify(self, text):
                raise AssertionError("emergency delayed for model")
        self.backend.assessor = Forbidden()
        result = await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "I smell gas"})
        self.assertTrue(result["ok"])
        self.assertTrue(result["safety_flag"])
        self.assertEqual(result["safety_script_id"], "gas_emergency")

    async def test_later_emergency_is_assessed_and_cannot_be_downgraded(self):
        result = await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "tap drips"})
        key = result["problem_id"]
        later = await self.backend.invoke("reassess_safety", {"problem_id": key, "new_utterance": "I smell gas"})
        class Forbidden:
            async def classify(self, _text):
                raise AssertionError("latched emergency must not call the assessor")
        self.backend.assessor = Forbidden()
        corrected = await self.backend.invoke("reassess_safety", {"problem_id": key, "new_utterance": "Actually only a tap"})
        self.assertTrue(later["safety_flag"])
        self.assertTrue(corrected["safety_flag"])
        self.assertEqual(corrected["safety_script_id"], "gas_emergency")
        self.assertEqual(len(self.problems.records[key].utterances), 4)

    async def test_emergency_stops_normal_flow(self):
        await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "gas smell"})
        self.assertEqual(await self.backend.invoke("validate_postcode", {"postcode_raw": "B33 8TH"}),
                         {"ok": False, "reason": "unavailable"})

    async def test_lead_cannot_replace_raw_problem_with_summary(self):
        request = lead_arguments()
        request["payload"]["raw_problem_text"] = "plumbing tap issue"
        self.assertEqual(await self.backend.invoke("create_lead", request), {"ok": False, "reason": "conflict"})

    async def test_lead_uses_backend_classification_over_valid_model_category(self):
        request = lead_arguments()
        request["payload"].update(problem_category="locksmith", problem_subcategory="lockout")
        self.assertEqual(await self.backend.invoke("create_lead", request), {"ok": True, "lead_id": "lead-1"})
        self.assertEqual(self.repo.leads["lead-1"]["problem_category"], "plumbing")
        self.assertEqual(self.repo.leads["lead-1"]["problem_subcategory"], "tap")

    async def test_failed_reclassification_cannot_replace_last_backend_category(self):
        class Broken:
            async def classify(self, _text):
                raise RuntimeError("classifier unavailable")

        self.backend.assessor = Broken()
        self.assertEqual(
            await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "A new issue"}),
            {"ok": False, "reason": "unavailable"},
        )
        request = lead_arguments()
        request["payload"].update(
            safety_status="unknown", problem_category="locksmith", problem_subcategory="lockout",
            postcode_normalised=None, address_match_status="not_found", address_text=None,
        )
        self.assertEqual(await self.backend.invoke("create_lead", request), {"ok": True, "lead_id": "lead-1"})
        self.assertEqual(self.repo.leads["lead-1"]["problem_category"], "plumbing")
        self.assertEqual(self.repo.leads["lead-1"]["problem_subcategory"], "tap")

    async def test_missing_assessor_fails_safe(self):
        self.backend.assessor = None
        result = await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "Smell near boiler"})
        self.assertTrue(result["safety_flag"])
        self.assertIs(self.problems.records[result["problem_id"]].status, SafetyStatus.UNKNOWN)

    async def test_missing_problem_returns_failure(self):
        result = await self.backend.invoke("reassess_safety", {"problem_id": "absent", "new_utterance": "tap"})
        self.assertEqual(result, {"ok": False, "reason": "not_found"})

    async def test_scripts_require_explicit_approval_and_return_verbatim(self):
        request = {"safety_script_id": "gas_emergency"}
        await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "I smell gas"})
        self.assertEqual(await self.backend.invoke("get_safety_script", request), {"ok": False, "reason": "unavailable"})
        self.backend.approved_scripts = frozenset({"gas_emergency"})
        result = await self.backend.invoke("get_safety_script", request)
        self.assertEqual(result, {"ok": True, "script_text": "National Gas Emergency: 0800 111 999. Do not operate electrical switches."})

    async def test_approved_script_is_unavailable_without_matching_triage_selection(self):
        self.backend.approved_scripts = frozenset({"gas_emergency", "flooding"})
        self.assertEqual(
            await self.backend.invoke("get_safety_script", {"safety_script_id": "gas_emergency"}),
            {"ok": False, "reason": "unavailable"},
        )
        await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "I smell gas"})
        self.assertEqual(
            await self.backend.invoke("get_safety_script", {"safety_script_id": "flooding"}),
            {"ok": False, "reason": "unavailable"},
        )
        self.assertTrue((await self.backend.invoke(
            "get_safety_script", {"safety_script_id": "gas_emergency"},
        ))["ok"])

    async def test_lockout_script_requires_per_call_approval_and_emergency_flow_stops(self):
        self.backend.approved_scripts = frozenset({
            "gas_emergency",
            "carbon_monoxide",
            "electrical_hazard",
            "water_electrical",
            "flooding",
        })

        captured = await self.backend.invoke("capture_problem", {
            "session_id": "s",
            "raw_text": "A child is locked inside and needs medical equipment.",
        })

        self.assertTrue(captured["safety_flag"])
        self.assertEqual(captured["safety_script_id"], "lockout_vulnerability")
        self.assertIs(self.backend.safety_status, SafetyStatus.EMERGENCY)
        self.assertEqual(
            await self.backend.invoke("get_safety_script", {
                "safety_script_id": "lockout_vulnerability",
            }),
            {"ok": False, "reason": "unavailable"},
        )
        self.backend.approved_scripts = frozenset({
            "lockout_vulnerability",
        })
        self.assertEqual(
            await self.backend.invoke("get_safety_script", {
                "safety_script_id": "lockout_vulnerability",
            }),
            {
                "ok": True,
                "script_text": (
                    "If a child, vulnerable adult, or someone needing medical help is locked inside "
                    "and may be in immediate danger, call 999 now. Please do not wait for a "
                    "locksmith or for this service."
                ),
            },
        )
        self.assertEqual(
            await self.backend.invoke("validate_postcode", {"postcode_raw": "B33 8TH"}),
            {"ok": False, "reason": "unavailable"},
        )
        self.assertEqual(
            await self.backend.invoke("validate_postcode", {"postcode_raw": "SW1A 1AA"}),
            {"ok": False, "reason": "unavailable"},
        )

    async def test_added_detail_is_classified_with_its_problem(self):
        seen = []

        class Recording:
            async def classify(self, text):
                seen.append(text)
                return Classification(category="plumbing", subcategory="tap", safety_status="safe")
        self.backend.assessor = Recording()
        result = await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "tap drips"})
        await self.backend.invoke("reassess_safety", {
            "problem_id": result["problem_id"], "new_utterance": "since Tuesday"})
        await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "upstairs"})
        captured = "  Tap dripping  \ntap drips"  # The first line comes from setUp.
        self.assertEqual(seen, [
            captured, f"{captured}\nsince Tuesday", f"{captured}\nsince Tuesday\nupstairs"])

    async def test_classifier_exception_is_sanitised(self):
        class Broken:
            async def classify(self, text):
                raise RuntimeError("sensitive provider error")
        self.backend.assessor = Broken()
        result = await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "tap"})
        self.assertEqual(result, {"ok": False, "reason": "unavailable"})

    async def test_invalid_configured_category_is_rejected(self):
        class Wrong:
            async def classify(self, text):
                return Classification(category="locksmith", subcategory="tap", safety_status="safe")
        self.backend.assessor = Wrong()
        self.assertEqual(await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "tap"}),
                         {"ok": False, "reason": "invalid_input"})

    async def test_timeout_envelope(self):
        class Slow:
            async def classify(self, text):
                await asyncio.Event().wait()
        self.backend.assessor = Slow()
        with patch.dict("app.backend_tools.TOOL_TIMEOUT_BUDGETS", {
            "capture_problem": ToolBudget("capture_problem", 0.01, "test"),
        }):
            self.assertEqual(await self.backend.invoke("capture_problem", {"session_id": "s", "raw_text": "tap"}),
                             {"ok": False, "reason": "timeout"})

    async def test_duplicate_leads_and_conflicting_key(self):
        request = lead_arguments()
        results = await asyncio.gather(*(self.backend.invoke("create_lead", request) for _ in range(5)))
        self.assertTrue(all(result == {"ok": True, "lead_id": "lead-1"} for result in results))
        self.assertEqual(len(self.repo.leads), 1)
        self.assertEqual(self.repo.leads["lead-1"]["raw_problem_text"], "  Tap dripping  ")
        request["payload"]["caller_phone"] = "+447700900001"
        self.assertEqual(await self.backend.invoke("create_lead", request), {"ok": False, "reason": "conflict"})

    async def test_enqueue_is_pending_not_delivered_and_is_idempotent(self):
        await self.backend.invoke("create_lead", lead_arguments())
        request = {"lead_id": "lead-1", "template": "owner_lead", "idempotency_key": "sms-1"}
        first = await self.backend.invoke("send_owner_sms", request)
        self.assertEqual(first, {"ok": True, "delivery_status": "pending", "delivered_at": None})
        self.assertEqual(first, await self.backend.invoke("send_owner_sms", request))
        self.assertEqual(len(self.repo.sms), 1)
        request["template"] = "different"
        self.assertEqual(await self.backend.invoke("send_owner_sms", request), {"ok": False, "reason": "conflict"})

    async def test_sms_and_callback_require_committed_lead(self):
        self.assertEqual(await self.backend.invoke("send_owner_sms", {
            "lead_id": "missing", "template": "owner_lead", "idempotency_key": "sms-1",
        }), {"ok": False, "reason": "not_found"})
        request = {"lead_id": "lead-1", "reason": "safety"}
        self.assertFalse((await self.backend.invoke("escalate_to_human", request))["ok"])
        await self.backend.invoke("create_lead", lead_arguments())
        self.assertEqual(await self.backend.invoke("escalate_to_human", request), {"ok": True, "method": "callback"})

    async def test_call_cannot_notify_or_escalate_another_calls_lead(self):
        self.assertEqual(await self.backend.invoke("create_lead", lead_arguments()),
                         {"ok": True, "lead_id": "lead-1"})
        other = BackendTools(MemoryProblems(), self.repo, FixedAssessor(),
                             session_id="other", audit=MemoryAudit())
        await other.invoke("capture_problem", {"session_id": "other", "raw_text": "Other tap dripping"})
        other_request = lead_arguments("lead-2")
        other_request["payload"].update(session_id="other", raw_problem_text="Other tap dripping")
        self.assertEqual(await other.invoke("create_lead", other_request),
                         {"ok": True, "lead_id": "lead-2"})
        self.assertEqual(await other.invoke("send_owner_sms", {
            "lead_id": "lead-1", "template": "owner_lead", "idempotency_key": "cross-call-sms",
        }), {"ok": False, "reason": "not_found"})
        self.assertEqual(await other.invoke("escalate_to_human", {
            "lead_id": "lead-1", "reason": "safety",
        }), {"ok": False, "reason": "not_found"})
        self.assertEqual(self.repo.sms, {})
        self.assertEqual((await other.invoke("send_owner_sms", {
            "lead_id": "lead-2", "template": "owner_lead", "idempotency_key": "own-call-sms",
        }))["delivery_status"], "pending")
        self.assertEqual(await other.invoke("escalate_to_human", {
            "lead_id": "lead-2", "reason": "safety",
        }), {"ok": True, "method": "callback"})

    async def test_invalid_and_pilot_gated_tools(self):
        self.assertEqual(await self.backend.invoke("invented", {}), {"ok": False, "reason": "invalid_input"})
        self.assertEqual(await self.backend.invoke("validate_postcode", {"postcode_raw": "B33 8TH"}),
                         {"ok": True, "postcode_normalised": "B33 8TH"})
        self.assertEqual(await self.backend.invoke("get_pricing", {
            "issue_category": "tap", "urgency": "routine", "postcode_area": "B33",
        }), {"ok": False, "reason": "unavailable"})
        request = lead_arguments()
        request["idempotency_key"] = "   "
        self.assertEqual(await self.backend.invoke("create_lead", request), {"ok": False, "reason": "invalid_input"})


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_delivery_keeps_claim_for_reconciliation(self):
        events = []
        class Repo:
            async def claim(self, key):
                return OutboxClaim(key, "lead", "template", 1, "token")
            async def release_unknown(self, claim): events.append("released")
        class Provider:
            async def send(self, *args): raise asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await OutboxWorker(Repo(), Provider()).deliver("key")
        self.assertEqual(events, [])
    async def run_worker(self, attempts, lookup=None, error=False):
        events = []
        class Repo:
            async def claim(self, key):
                events.append("claim_committed")
                return OutboxClaim(key, "lead", "template", attempts, "token")
            async def finish(self, claim, receipt):
                events.append(receipt.status.value)
            async def release_unknown(self, claim):
                events.append("unknown")
        class Provider:
            async def lookup(self, key):
                events.append("lookup")
                if error:
                    raise TimeoutError()
                return lookup
            async def send(self, lead, template, key):
                events.append("send")
                if error:
                    raise TimeoutError()
                return DeliveryReceipt(SmsDeliveryStatus.DELIVERED, datetime.now(timezone.utc))
        await OutboxWorker(Repo(), Provider()).deliver("key")
        return events

    async def test_first_delivery_is_after_claim_commit(self):
        self.assertEqual(await self.run_worker(1), ["claim_committed", "send", "delivered"])

    async def test_timeout_leaves_unknown_not_failed(self):
        self.assertEqual(await self.run_worker(1, error=True), ["claim_committed", "send", "unknown"])

    async def test_retry_reconciles_delivered_without_resending(self):
        receipt = DeliveryReceipt(SmsDeliveryStatus.DELIVERED, datetime.now(timezone.utc))
        self.assertEqual(await self.run_worker(2, receipt), ["claim_committed", "lookup", "delivered"])

    async def test_retry_pending_does_not_resend(self):
        self.assertEqual(await self.run_worker(2, DeliveryReceipt(SmsDeliveryStatus.PENDING)),
                         ["claim_committed", "lookup", "pending"])

    async def test_confirmed_failure_can_retry_after_reconciliation(self):
        self.assertEqual(await self.run_worker(2, DeliveryReceipt(SmsDeliveryStatus.FAILED)),
                         ["claim_committed", "lookup", "send", "delivered"])

    async def test_authoritatively_absent_can_send(self):
        self.assertEqual(await self.run_worker(2), ["claim_committed", "lookup", "send", "delivered"])

    async def test_reconciliation_failure_never_sends(self):
        self.assertEqual(await self.run_worker(2, error=True), ["claim_committed", "lookup", "unknown"])

    async def test_claimed_or_delivered_record_is_skipped(self):
        class Repo:
            async def claim(self, key): return None
        await OutboxWorker(Repo(), object()).deliver("key")


if __name__ == "__main__":
    unittest.main()
