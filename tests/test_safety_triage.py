"""Deterministic tests for the clause 8.5 safety triage boundary."""

import unittest

from app.safety_triage import (
    SafetyScriptNotFoundError,
    assess_safety,
    get_safety_script,
)
from app.schemas import SafetyStatus


class SafetyTriageTests(unittest.TestCase):
    def test_later_positive_match_after_negated_match_is_not_lost(self) -> None:
        for text in ("No gas smell earlier, but gas smell now.",
                     "No smoke from sockets, but smoke from sockets now.",
                     "No child is locked inside, but a vulnerable adult is locked inside now.",
                     "A child is not locked inside, but a vulnerable adult is locked inside now."):
            with self.subTest(text=text):
                self.assertIs(assess_safety(text).status, SafetyStatus.EMERGENCY)

    def test_negated_lockout_does_not_escalate(self) -> None:
        for text in (
            "There is no vulnerable adult locked inside.",
            "No child is locked inside and no one needs medical help.",
            "A child is not locked inside.",
            "A vulnerable adult is not locked out.",
        ):
            with self.subTest(text=text):
                self.assertIs(assess_safety(text).status, SafetyStatus.SAFE)

    def test_architecture_water_example_is_an_emergency(self) -> None:
        result = assess_safety("water dripping through kitchen ceiling light fitting, started 2 hours ago")
        self.assertIs(result.status, SafetyStatus.EMERGENCY)
        self.assertEqual(result.safety_script_id, "water_electrical")

    def test_gas_smell_is_an_emergency_with_verbatim_script(self) -> None:
        raw = "I can smell gas near the boiler."
        result = assess_safety(raw)

        self.assertEqual(result.raw_text, raw)
        self.assertIs(result.status, SafetyStatus.EMERGENCY)
        self.assertEqual(result.safety_script_id, "gas_emergency")
        self.assertEqual(
            get_safety_script(result.safety_script_id),
            "National Gas Emergency: 0800 111 999. Do not operate electrical switches.",
        )

    def test_carbon_monoxide_alarm_is_an_emergency(self) -> None:
        result = assess_safety("The CO alarm is sounding.")

        self.assertIs(result.status, SafetyStatus.EMERGENCY)
        self.assertEqual(result.safety_script_id, "carbon_monoxide")
        self.assertEqual(
            get_safety_script("carbon_monoxide"),
            "National Gas Emergency: 0800 111 999. Evacuate.",
        )

    def test_electrical_triggers_share_fixed_script(self) -> None:
        for text, script_id in (
            ("There is smoke from the sockets.", "electrical_hazard"),
            ("Water is coming through the ceiling light fitting.", "water_electrical"),
        ):
            with self.subTest(text=text):
                result = assess_safety(text)
                self.assertIs(result.status, SafetyStatus.EMERGENCY)
                self.assertEqual(result.safety_script_id, script_id)
                self.assertEqual(
                    get_safety_script(script_id),
                    "Do not touch. Isolate at consumer unit if safe.",
                )

    def test_flooding_is_an_emergency(self) -> None:
        result = assess_safety("The house is flooding and I cannot stop the water.")

        self.assertIs(result.status, SafetyStatus.EMERGENCY)
        self.assertEqual(result.safety_script_id, "flooding")
        self.assertEqual(get_safety_script("flooding"), "Locate stopcock if known.")

    def test_lockout_with_vulnerable_person_is_an_emergency(self) -> None:
        result = assess_safety("I am locked out with my disabled adult inside.")

        self.assertIs(result.status, SafetyStatus.EMERGENCY)
        self.assertEqual(result.safety_script_id, "lockout_vulnerability")
        self.assertEqual(
            get_safety_script(result.safety_script_id),
            "If a child, vulnerable adult, or someone needing medical help is locked inside "
            "and may be in immediate danger, call 999 now. Please do not wait for a "
            "locksmith or for this service.",
        )

    def test_no_heating_with_vulnerable_occupant_is_priority_not_safety_flag(self) -> None:
        result = assess_safety("There is no heating and an elderly person is here.")

        self.assertIs(result.status, SafetyStatus.SAFE)
        self.assertTrue(result.priority)
        self.assertIsNone(result.safety_script_id)

    def test_negated_trigger_does_not_escalate(self) -> None:
        for text in (
            "There is no gas smell.",
            "No smoke from the sockets.",
            "The water is not near the electrics.",
            "There is no vulnerable adult locked inside.",
        ):
            with self.subTest(text=text):
                self.assertIs(assess_safety(text).status, SafetyStatus.SAFE)

    def test_partial_noisy_phrase_still_matches(self) -> None:
        result = assess_safety("smell gas, sparks by sockets")

        self.assertIs(result.status, SafetyStatus.EMERGENCY)
        self.assertEqual(result.safety_script_id, "gas_emergency")

    def test_later_correction_is_assessed_from_new_utterance(self) -> None:
        first = assess_safety("I thought it was only a leak.")
        later = assess_safety("Actually, water is through the light now.")

        self.assertIs(first.status, SafetyStatus.SAFE)
        self.assertIs(later.status, SafetyStatus.EMERGENCY)
        self.assertEqual(later.safety_script_id, "water_electrical")

    def test_ordinary_problem_is_safe(self) -> None:
        result = assess_safety("My kitchen tap has been dripping for two days.")

        self.assertIs(result.status, SafetyStatus.SAFE)
        self.assertIsNone(result.safety_script_id)

    def test_unknown_script_id_is_rejected(self) -> None:
        with self.assertRaises(SafetyScriptNotFoundError):
            get_safety_script("not-a-real-script")

    def test_blank_input_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            assess_safety("  ")


if __name__ == "__main__":
    unittest.main()
