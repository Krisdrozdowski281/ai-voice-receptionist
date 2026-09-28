# Layer: tests for the backend policy.
# Implements: deterministic tests for the fail-safe safety escalation policy
# (ARCHITECTURE.md clause 8.5, clause 6.2 rule 1, amendment A6).
"""Deterministic tests for the pure fail-safe safety escalation policy."""

import unittest

from app.safety_policy import requires_safety_escalation
from app.schemas import SafetyStatus


class SafetyPolicyTests(unittest.TestCase):
    def test_safe_does_not_require_escalation(self) -> None:
        self.assertIs(requires_safety_escalation(SafetyStatus.SAFE), False)

    def test_safety_concern_requires_escalation(self) -> None:
        self.assertIs(
            requires_safety_escalation(SafetyStatus.SAFETY_CONCERN), True
        )

    def test_emergency_requires_escalation(self) -> None:
        self.assertIs(requires_safety_escalation(SafetyStatus.EMERGENCY), True)

    def test_unknown_fails_safely_and_requires_escalation(self) -> None:
        # Ambiguous or failed assessment stops normal flow (A6).
        self.assertIs(requires_safety_escalation(SafetyStatus.UNKNOWN), True)

    def test_exactly_one_status_is_safe(self) -> None:
        for status in SafetyStatus:
            with self.subTest(status=status):
                self.assertEqual(
                    requires_safety_escalation(status),
                    status is not SafetyStatus.SAFE,
                )

    def test_result_is_pure_bool_not_str_enum(self) -> None:
        # SafetyStatus is a str-enum; a plain `==` comparison could mask a
        # return value that is actually the enum member.
        for status in SafetyStatus:
            with self.subTest(status=status):
                self.assertIsInstance(
                    requires_safety_escalation(status), bool
                )


if __name__ == "__main__":
    unittest.main()
