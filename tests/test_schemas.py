"""Deterministic tests for the clause-7 Pydantic contracts."""

import unittest
from datetime import datetime, timezone

from pydantic import ValidationError

from app.schemas import (
    AddressCandidate,
    AddressConfirmationStatus,
    AddressMatchStatus,
    CreateLeadPayload,
    CreateLeadRequest,
    CreateLeadResult,
    FailureReason,
    LeadSource,
    ProblemCategory,
    ProblemSubcategory,
    SafetyStatus,
    SendOwnerSmsRequest,
    SendOwnerSmsResult,
    SmsDeliveryStatus,
    TOOL_MODELS,
    ToolFailure,
    ToolTimeout,
    Urgency,
    timeout_response,
)


class SchemaContractTests(unittest.TestCase):
    def test_address_candidate_required_values_are_nonblank_and_preserved(self) -> None:
        candidate = AddressCandidate(
            uprn=" 100012345678 ", line_1=" 12 High Street ", line_2=None,
            post_town=" London ", postcode=" SW1A 1AA ",
        )
        self.assertEqual(candidate.line_1, " 12 High Street ")

        values = {
            "uprn": "123", "line_1": "12 High Street", "line_2": None,
            "post_town": "London", "postcode": "SW1A 1AA",
        }
        for field_name in ("uprn", "line_1", "post_town", "postcode"):
            with self.subTest(field_name=field_name), self.assertRaises(ValidationError):
                AddressCandidate(**{**values, field_name: "   "})

    def test_exactly_the_fourteen_normative_tools_are_mapped(self) -> None:
        self.assertEqual(
            set(TOOL_MODELS),
            {
                "capture_problem", "reassess_safety", "get_safety_script",
                "validate_postcode", "lookup_addresses", "cleanse_address",
                "get_pricing", "check_availability", "hold_slot",
                "confirm_booking", "release_hold", "create_lead",
                "send_owner_sms", "escalate_to_human",
            },
        )

    def test_each_tool_model_uses_the_documented_field_names(self) -> None:
        expected_requests = {
            "capture_problem": {"raw_text", "session_id"},
            "reassess_safety": {"problem_id", "new_utterance"},
            "get_safety_script": {"safety_script_id"},
            "validate_postcode": {"postcode_raw"},
            "lookup_addresses": {"postcode"},
            "cleanse_address": {"freeform"},
            "get_pricing": {"issue_category", "urgency", "postcode_area"},
            "check_availability": {"job_type", "date_range"},
            "hold_slot": {"slot_id", "ttl_seconds"},
            "confirm_booking": {"hold_id", "lead_id"},
            "release_hold": {"hold_id"},
            "create_lead": {"payload", "idempotency_key"},
            "send_owner_sms": {"lead_id", "template", "idempotency_key"},
            "escalate_to_human": {"reason", "lead_id"},
        }
        expected_results = {
            "capture_problem": {"ok", "problem_id", "raw_text", "category", "subcategory", "safety_flag", "safety_script_id"},
            "reassess_safety": {"ok", "safety_flag", "safety_script_id"},
            "get_safety_script": {"ok", "script_text"},
            "validate_postcode": {"ok", "postcode_normalised"},
            "lookup_addresses": {"ok", "addresses"},
            "cleanse_address": {"ok", "match", "confidence"},
            "get_pricing": {"ok", "ranges", "disclaimers"},
            "check_availability": {"ok", "slots"},
            "hold_slot": {"ok", "hold_id", "expires_at"},
            "confirm_booking": {"ok", "booking_id", "confirmed_at"},
            "release_hold": {"ok"},
            "create_lead": {"ok", "lead_id"},
            "send_owner_sms": {"ok", "delivery_status", "delivered_at"},
            "escalate_to_human": {"ok", "method"},
        }
        for name, (request_model, result_model) in TOOL_MODELS.items():
            with self.subTest(tool=name):
                self.assertEqual(set(request_model.model_fields), expected_requests[name])
                self.assertEqual(set(result_model.model_fields), expected_results[name])

    def test_create_lead_payload_has_all_normative_fields(self) -> None:
        self.assertEqual(
            set(CreateLeadPayload.model_fields),
            {
                "session_id", "raw_problem_text", "problem_category",
                "problem_subcategory", "urgency", "safety_status",
                "postcode_normalised", "address_match_status",
                "address_confirmation_status", "address_uprn", "address_text",
                "caller_name", "caller_phone", "consent_status", "source",
            },
        )
        self.assertTrue(CreateLeadPayload.model_fields["address_uprn"].is_required())
        self.assertTrue(CreateLeadPayload.model_fields["caller_name"].is_required())
        self.assertTrue(CreateLeadPayload.model_fields["raw_problem_text"].is_required())
        self.assertTrue(CreateLeadPayload.model_fields["caller_phone"].is_required())

    def test_unresolved_fields_are_required_but_nullable(self) -> None:
        data = self._lead_payload()
        data.update(postcode_normalised=None, address_text=None,
                    address_match_status="not_found", address_confirmation_status="pending", address_uprn=None)
        result = CreateLeadPayload.model_validate(data)
        self.assertIsNone(result.postcode_normalised)
        self.assertIsNone(result.address_text)
        for key in ("postcode_normalised", "address_text"):
            self.assertTrue(CreateLeadPayload.model_fields[key].is_required())
            with self.subTest(key=key), self.assertRaises(ValidationError):
                CreateLeadPayload.model_validate({field: value for field, value in data.items() if field != key})

    def test_unresolved_address_cannot_claim_confirmed_identity(self) -> None:
        data = self._lead_payload()
        data.update(postcode_normalised=None, address_text=None)
        for overrides in (
            {"address_match_status": "matched", "address_confirmation_status": "pending", "address_uprn": None},
            {"address_match_status": "not_found", "address_confirmation_status": "confirmed", "address_uprn": None},
            {"address_match_status": "not_found", "address_confirmation_status": "pending", "address_uprn": "123"},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                CreateLeadPayload.model_validate({**data, **overrides})

    def test_create_lead_keeps_nullable_values_and_raw_text(self) -> None:
        payload = CreateLeadPayload(
            session_id="session-1", raw_problem_text="Water through kitchen light",
            problem_category="plumbing", problem_subcategory="leak",
            urgency="urgent", safety_status="safety_concern",
            postcode_normalised="SW1A 1AA", address_match_status="not_found",
            address_confirmation_status="pending", address_uprn=None,
            address_text="Caller has not confirmed an address", caller_name=None,
            caller_phone="+447700900123", consent_status="granted",
            source="after_hours",
        )
        self.assertEqual(payload.raw_problem_text, "Water through kitchen light")
        self.assertIsNone(payload.address_uprn)
        self.assertIsNone(payload.caller_name)

    def test_invalid_enum_values_are_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            CreateLeadPayload(
                session_id="s", raw_problem_text="x", problem_category="electrical",
                problem_subcategory="unknown", urgency="soon", safety_status="safe",
                postcode_normalised="SW1A 1AA", address_match_status="matched",
                address_confirmation_status="confirmed", address_uprn=None,
                address_text="address", caller_name=None, caller_phone="phone",
                consent_status="granted", source="after_hours",
            )

    def test_subcategory_must_belong_to_its_configured_trade(self) -> None:
        with self.assertRaises(ValidationError):
            CreateLeadPayload(
                session_id="s", raw_problem_text="x", problem_category="plumbing",
                problem_subcategory="lockout", urgency="routine", safety_status="safe",
                postcode_normalised="SW1A 1AA", address_match_status="not_found",
                address_confirmation_status="pending", address_uprn=None,
                address_text="address", caller_name=None, caller_phone="phone",
                consent_status="granted", source="after_hours",
            )

    def test_create_lead_requires_idempotency_key(self) -> None:
        payload = self._lead_payload()
        with self.assertRaises(ValidationError):
            CreateLeadRequest(payload=payload)
        with self.assertRaises(ValidationError):
            CreateLeadRequest(payload=payload, idempotency_key="   ")
        self.assertEqual(
            CreateLeadRequest(payload=payload, idempotency_key="lead-action-1").idempotency_key,
            "lead-action-1",
        )

    def test_send_sms_requires_idempotency_key(self) -> None:
        with self.assertRaises(ValidationError):
            SendOwnerSmsRequest(lead_id="lead-1", template="lead_alert")
        with self.assertRaises(ValidationError):
            SendOwnerSmsRequest(lead_id="lead-1", template="lead_alert", idempotency_key=" ")

    def test_success_failure_and_timeout_envelopes(self) -> None:
        self.assertEqual(CreateLeadResult(lead_id="lead-1").model_dump(), {"ok": True, "lead_id": "lead-1"})
        self.assertEqual(ToolFailure(reason=FailureReason.UNAVAILABLE).model_dump(), {"ok": False, "reason": "unavailable"})
        timeout = {"ok": False, "reason": "timeout"}
        self.assertEqual(timeout_response(), timeout)
        self.assertEqual(ToolTimeout().model_dump(), timeout)

    def test_timeout_does_not_allow_claiming_action_failed(self) -> None:
        response = ToolTimeout()
        self.assertEqual(response.reason, "timeout")
        self.assertEqual(set(response.model_dump()), {"ok", "reason"})

    def test_sms_delivery_timestamp_matches_confirmed_delivery(self) -> None:
        SendOwnerSmsResult(delivery_status=SmsDeliveryStatus.PENDING, delivered_at=None)
        SendOwnerSmsResult(
            delivery_status=SmsDeliveryStatus.DELIVERED,
            delivered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        with self.assertRaises(ValidationError):
            SendOwnerSmsResult(delivery_status="delivered", delivered_at=None)

    def test_address_uprn_requires_matched_and_confirmed_address(self) -> None:
        values = self._lead_payload()
        values.update(
            address_match_status=AddressMatchStatus.MATCHED,
            address_confirmation_status=AddressConfirmationStatus.CONFIRMED,
            address_uprn="100012345678",
        )
        CreateLeadPayload(**values)
        values["address_confirmation_status"] = AddressConfirmationStatus.PENDING
        with self.assertRaises(ValidationError):
            CreateLeadPayload(**values)

    @staticmethod
    def _lead_payload() -> dict[str, object]:
        return {
            "session_id": "session-1", "raw_problem_text": "Tap leaking",
            "problem_category": ProblemCategory.PLUMBING,
            "problem_subcategory": ProblemSubcategory.TAP,
            "urgency": Urgency.ROUTINE, "safety_status": SafetyStatus.SAFE,
            "postcode_normalised": "SW1A 1AA",
            "address_match_status": AddressMatchStatus.NOT_FOUND,
            "address_confirmation_status": AddressConfirmationStatus.PENDING,
            "address_uprn": None, "address_text": "Address not resolved",
            "caller_name": None, "caller_phone": "+447700900123",
            "consent_status": "granted", "source": LeadSource.AFTER_HOURS,
        }


if __name__ == "__main__":
    unittest.main()
