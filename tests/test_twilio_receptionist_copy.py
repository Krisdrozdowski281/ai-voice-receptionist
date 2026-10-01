"""Tests for the approved, side-effect-free receptionist copy builder."""

from __future__ import annotations

import unittest

from app.twilio_backend_tools import PILOT_BACKEND_TOOL_NAMES
from app.twilio_receptionist_copy import build_receptionist_copy


class ReceptionistCopyTests(unittest.TestCase):
    def test_builds_approved_copy_for_supplied_fictional_business_name(self) -> None:
        name = "Foxglove & Finch Heating"

        copy = build_receptionist_copy(name)

        self.assertEqual(
            copy.disclosure_text,
            "This is an automated assistant for Foxglove & Finch Heating. "
            "I can take your details and ask the team to follow up.",
        )
        self.assertIn(
            "You are an automated receptionist for Foxglove & Finch Heating.",
            copy.session_instructions,
        )
        self.assertIn("Read any returned safety script verbatim", copy.session_instructions)
        self.assertNotIn("price", copy.disclosure_text.lower())

    def test_supplies_exact_descriptions_for_all_seven_pilot_tools(self) -> None:
        copy = build_receptionist_copy("Copper Kite Plumbing")

        self.assertEqual(
            dict(copy.tool_descriptions),
            {
                "capture_problem": (
                    "Submit the caller’s latest description for backend capture and "
                    "classification. Use the caller’s words; don’t replace them with a "
                    "model-written summary."
                ),
                "reassess_safety": (
                    "Recheck the current problem after the caller provides new "
                    "safety-relevant information or a correction. Follow the backend result."
                ),
                "get_safety_script": (
                    "Retrieve the fixed safety wording selected by the backend. Read the "
                    "returned script verbatim; don’t paraphrase or add instructions."
                ),
                "validate_postcode": (
                    "Ask for the caller’s postcode and send it for backend format "
                    "validation. Say it is valid only if the backend confirms."
                ),
                "create_lead": (
                    "Save the callback request after collecting and confirming the details "
                    "the backend requires. Don’t imply that an appointment or price is "
                    "confirmed."
                ),
                "send_owner_sms": (
                    "Queue the backend-authorized owner notification for a saved lead. "
                    "Don’t claim delivery unless the backend confirms it."
                ),
                "escalate_to_human": (
                    "Request human escalation through the backend when its policy "
                    "indicates it. Don’t promise a transfer or callback time unless the "
                    "backend confirms it."
                ),
            },
        )
        self.assertEqual(set(copy.tool_descriptions), set(PILOT_BACKEND_TOOL_NAMES))
        with self.assertRaises(TypeError):
            copy.tool_descriptions["capture_problem"] = "changed"  # type: ignore[index]

    def test_trims_business_name_and_rejects_blank_or_multiline_names(self) -> None:
        self.assertIn(
            "for Juniper Vale Locksmiths.",
            build_receptionist_copy("  Juniper Vale Locksmiths  ").session_instructions,
        )
        for name in ("", "   ", "Northside\nHeating", "Northside\rHeating", None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                build_receptionist_copy(name)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
