"""Fake-only coverage for the owner's classifier check and spoken numbers."""

import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from app.backend_tools import Classification
from app.classifier_check import (
    DANGEROUS, SAFE, SPEND_FILE, UNCLEAR, fixed_rule_matches, main, report, run_check,
)
from app.openai_problem_assessor import unknown_classification
from app.pilot_tools import TrustedCallContext, _callback_phone, spoken_digits


class Answers:
    def __init__(self, choose):
        self.choose = choose

    async def classify(self, text):
        status = self.choose(text)
        return Classification(category="plumbing", subcategory="unknown", safety_status=status)


class ClassifierCheckTests(unittest.IsolatedAsyncioTestCase):
    async def test_correct_answers_pass(self):
        code, text = report(await run_check(Answers(
            lambda phrase: "safe" if phrase in SAFE else "safety_concern")))
        self.assertEqual(code, 0)
        self.assertIn("All passed.", text)

    async def test_one_missed_danger_in_three_rounds_fails(self):
        seen = []

        def choose(phrase):
            seen.append(phrase)
            if phrase == DANGEROUS[0] and seen.count(phrase) == 2:
                return "safe"
            return "safe" if phrase in SAFE else "unknown"

        code, text = report(await run_check(Answers(choose)))
        self.assertEqual(code, 1)
        self.assertIn("Danger missed: 1.", text)

    async def test_no_answers_is_not_reported_as_a_pass(self):
        class Silent:
            async def classify(self, _):
                return unknown_classification()

        code, text = report(await run_check(Silent()))
        self.assertEqual(code, 1)
        self.assertIn("No usable answers", text)

    def test_every_phrase_actually_reaches_the_model(self):
        self.assertEqual(fixed_rule_matches(), [])
        self.assertEqual(len({*SAFE, *DANGEROUS, *UNCLEAR}), len(SAFE) + len(DANGEROUS) + len(UNCLEAR))

    def test_used_up_budget_stops_before_any_request(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / ".env").write_text("OPENAI_API_KEY=sk-x\n")
            (folder / SPEND_FILE).write_text('{"estimated_usd": 1.995}')
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err:
                code = main(["--env-file", str(folder / ".env")], folder=folder,
                            client_factory=lambda _: self.fail("client created"))
            self.assertEqual(code, 1)
            self.assertIn("used up", err.getvalue())


class CallbackNumberTests(unittest.TestCase):
    def test_spoken_digits(self):
        self.assertEqual(spoken_digits("Oh double seven double oh, 900 four five six"), "07700900456")

    def test_number_rules(self):
        known = "+447700900123"

        def phone(supplied, words):
            return _callback_phone(supplied, TrustedCallContext("s", caller_phone=known, caller_words=words))

        self.assertEqual(phone("caller_id", "yes that's fine"), known)
        self.assertEqual(phone("+44 7700 900456", "it's 07700 900456"), "+447700900456")
        self.assertEqual(phone("07700900456", "call me back please"), "")
        # One digit short of what the caller said.
        self.assertEqual(phone("1234567892", "One two three four five six seven eight nine"), "")
        # Without transcript evidence (the phone path today) the known number wins.
        self.assertEqual(phone("07700900456", None), known)


if __name__ == "__main__":
    unittest.main()
