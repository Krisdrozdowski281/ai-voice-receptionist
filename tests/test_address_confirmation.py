"""Property identity must come from a backend candidate and caller confirmation."""

import unittest

from app.address_confirmation import (
    AddressState, confirm_candidate, correct_address, decline_candidate, present_candidate,
)
from app.schemas import AddressCandidate, AddressConfirmationStatus, AddressMatchStatus


class AddressConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.candidate = AddressCandidate(
            uprn="123", line_1="10 Example Road", line_2=None,
            post_town="London", postcode="SW1A 1AA",
        )
        self.pending = present_candidate("SW1A 1AA", self.candidate)

    def test_lookup_does_not_confirm_identity(self):
        self.assertEqual(self.pending.address_text, "10 Example Road, London, SW1A 1AA")
        self.assertIs(self.pending.address_confirmation_status, AddressConfirmationStatus.PENDING)
        self.assertIsNone(self.pending.address_uprn)

    def test_confirmation_exposes_uprn_and_is_repeatable(self):
        confirmed = confirm_candidate(self.pending)
        self.assertEqual(confirmed.address_uprn, "123")
        self.assertEqual(confirm_candidate(confirmed), confirmed)
        self.assertIsNone(self.pending.address_uprn)

    def test_correction_invalidates_previously_confirmed_identity(self):
        raw = "  Flat 2, actually number 12  "
        corrected = correct_address(confirm_candidate(self.pending), raw)
        self.assertEqual(corrected.address_text, raw)
        self.assertIs(corrected.address_match_status, AddressMatchStatus.FALLBACK)
        self.assertIs(corrected.address_confirmation_status, AddressConfirmationStatus.CORRECTED)
        self.assertIsNone(corrected.candidate_uprn)
        self.assertIsNone(corrected.address_uprn)
        with self.assertRaises(ValueError):
            confirm_candidate(corrected)

    def test_decline_removes_identity_and_cannot_be_confirmed(self):
        declined = decline_candidate(confirm_candidate(self.pending))
        self.assertIsNone(declined.candidate_uprn)
        self.assertIsNone(declined.address_uprn)
        with self.assertRaises(ValueError):
            confirm_candidate(declined)

    def test_corrected_address_can_be_resolved_and_reconfirmed(self):
        corrected = correct_address(self.pending, "12 Example Road")
        new_candidate = self.candidate.model_copy(update={"uprn": "456", "line_1": corrected.address_text})
        pending = present_candidate(corrected.postcode_normalised, new_candidate)
        self.assertIsNone(pending.address_uprn)
        self.assertEqual(confirm_candidate(pending).address_uprn, "456")

    def test_invalid_non_normalised_or_mismatched_postcode_is_rejected(self):
        for postcode in ("bad", "sw1a1aa", "B33 8TH"):
            with self.subTest(postcode=postcode), self.assertRaises(ValueError):
                present_candidate(postcode, self.candidate)

    def test_blank_correction_is_rejected(self):
        with self.assertRaises(ValueError):
            correct_address(self.pending, "   ")

    def test_unresolved_states_cannot_be_confirmed(self):
        for status in (AddressMatchStatus.AMBIGUOUS, AddressMatchStatus.NOT_FOUND, AddressMatchStatus.FALLBACK):
            state = AddressState(
                postcode_normalised="SW1A 1AA", address_match_status=status,
                address_confirmation_status=AddressConfirmationStatus.PENDING,
                address_text="Caller supplied address",
            )
            with self.subTest(status=status), self.assertRaises(ValueError):
                confirm_candidate(state)

    def test_forged_confirmed_state_is_rejected(self):
        for updates in ({"candidate_uprn": None}, {"address_match_status": AddressMatchStatus.AMBIGUOUS}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                AddressState(**{
                    **self.pending.model_dump(),
                    "address_confirmation_status": AddressConfirmationStatus.CONFIRMED,
                    **updates,
                })


if __name__ == "__main__":
    unittest.main()
