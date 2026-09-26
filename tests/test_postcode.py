"""Tests for the deterministic postcode gate."""

import unittest

from app.config import TOOL_TIMEOUT_BUDGETS
from app.postcode import normalise_postcode, validate_postcode


class PostcodeTests(unittest.TestCase):
    def test_numeric_outward_codes_are_accepted(self) -> None:
        self.assertEqual(validate_postcode("B33 8TH"), (True, "B33 8TH"))
        self.assertEqual(validate_postcode("DN55 1PT"), (True, "DN55 1PT"))


    def test_postcode_is_normalised_without_external_lookup(self) -> None:
        self.assertEqual(normalise_postcode(" sw1a   1aa "), "SW1A 1AA")
        self.assertEqual(validate_postcode("sw1a1aa"), (True, "SW1A 1AA"))


    def test_known_special_postcode_is_accepted(self) -> None:
        self.assertEqual(validate_postcode("gir 0aa"), (True, "GIR 0AA"))


    def test_invalid_or_unsafe_input_is_rejected(self) -> None:
        self.assertEqual(validate_postcode("SW1A-1AA"), (False, None))
        self.assertEqual(validate_postcode("SW1A\t1AA"), (False, None))
        self.assertEqual(validate_postcode("INVALID"), (False, None))
        self.assertEqual(validate_postcode(None), (False, None))  # type: ignore[arg-type]


    def test_every_normative_tool_has_a_positive_timeout_budget(self) -> None:
        expected_tools = {
            "capture_problem",
            "reassess_safety",
            "get_safety_script",
            "validate_postcode",
            "lookup_addresses",
            "cleanse_address",
            "get_pricing",
            "check_availability",
            "hold_slot",
            "confirm_booking",
            "release_hold",
            "create_lead",
            "send_owner_sms",
            "escalate_to_human",
        }

        self.assertEqual(set(TOOL_TIMEOUT_BUDGETS), expected_tools)
        self.assertTrue(
            all(item.budget_seconds > 0 for item in TOOL_TIMEOUT_BUDGETS.values())
        )
