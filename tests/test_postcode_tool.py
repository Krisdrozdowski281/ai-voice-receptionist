# Layer: tests for the backend orchestrator.
# Implements: deterministic tests for the clause-7 ``validate_postcode``
# handler (ARCHITECTURE.md clauses 6.2 rule 1, 7, 8.2; amendment A4).
"""Deterministic tests for the pure validate_postcode tool handler."""

import unittest

from app.postcode_tool import handle_validate_postcode
from app.schemas import (
    FailureReason,
    ToolFailure,
    ValidatePostcodeRequest,
    ValidatePostcodeResult,
)


class ValidatePostcodeHandlerTests(unittest.TestCase):
    def test_valid_input_is_normalised(self) -> None:
        result = handle_validate_postcode(
            ValidatePostcodeRequest(postcode_raw="sw1a  1aa")
        )
        self.assertIsInstance(result, ValidatePostcodeResult)
        self.assertEqual(result.model_dump(), {"ok": True, "postcode_normalised": "SW1A 1AA"})

    def test_numeric_outward_codes_are_accepted(self) -> None:
        for raw, normalised in (
            ("b33 8th", "B33 8TH"),
            ("DN55 1PT", "DN55 1PT"),
            ("gir 0aa", "GIR 0AA"),
        ):
            with self.subTest(raw=raw):
                result = handle_validate_postcode(
                    ValidatePostcodeRequest(postcode_raw=raw)
                )
                self.assertIsInstance(result, ValidatePostcodeResult)
                self.assertEqual(result.postcode_normalised, normalised)

    def test_invalid_input_returns_failure_envelope(self) -> None:
        for raw in (
            "SW1A-1AA",
            "INVALID",
            "SW1A 1AA EXTRA",
            "12345",
            "B338TH01",  # no inward code
        ):
            with self.subTest(raw=raw):
                result = handle_validate_postcode(
                    ValidatePostcodeRequest(postcode_raw=raw)
                )
                self.assertIsInstance(result, ToolFailure)
                self.assertEqual(result.reason, FailureReason.INVALID_INPUT)

    def test_success_envelope_contains_exactly_ok_and_postcode_normalised(self) -> None:
        result = handle_validate_postcode(
            ValidatePostcodeRequest(postcode_raw="b338th")
        )
        self.assertIsInstance(result, ValidatePostcodeResult)
        serialised = result.model_dump()
        self.assertEqual(set(serialised), {"ok", "postcode_normalised"})
        self.assertEqual(serialised, {"ok": True, "postcode_normalised": "B33 8TH"})

    def test_failure_envelope_is_machine_readable(self) -> None:
        result = handle_validate_postcode(
            ValidatePostcodeRequest(postcode_raw="not a postcode")
        )
        self.assertIsInstance(result, ToolFailure)
        serialised = result.model_dump()
        self.assertEqual(set(serialised), {"ok", "reason"})
        self.assertEqual(serialised, {"ok": False, "reason": "invalid_input"})


if __name__ == "__main__":
    unittest.main()
