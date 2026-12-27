"""Fake-provider coverage for the local browser voice test."""

import asyncio
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from openai.types.live import (
    InputTranscriptDeltaEvent, OutputTranscriptDeltaEvent, ResponseEvent,
)

from app import browser_test
from app.backend_tools import Classification
from app.browser_test import (
    BrowserTestHost, CallerText, SpendCap, create_browser_test_app, script_was_spoken,
)
from app.safety_triage import get_safety_script

PORT = 8010
BASE = f"http://127.0.0.1:{PORT}"
LEAD = {
    "session_id": "x", "raw_problem_text": "x", "problem_category": "other",
    "problem_subcategory": "unknown", "urgency": "routine", "safety_status": "safe",
    "postcode_normalised": None, "address_match_status": "not_found",
    "address_confirmation_status": "pending", "address_uprn": None, "address_text": None,
    "caller_name": "Sam", "caller_phone": "x", "consent_status": "not_asked", "source": "live_call",
}


class Assessor:
    async def classify(self, _):
        return Classification(category="plumbing", subcategory="tap", safety_status="safe")


class FakeOpenAI:
    """Sideband that emits the SDK's own event types, without response IDs."""

    def __init__(self):
        self.live = self
        self.sideband = self
        self.response = SimpleNamespace(create=self._resume, item=SimpleNamespace(create=self._result))
        self.session = SimpleNamespace(close=self._close)
        self.created, self.results = [], []
        self.create_error = None
        self.confirm_close = True
        self.count = 0

    async def create(self, *, session, transport):
        if self.create_error:
            raise self.create_error
        self.created.append(session)
        self.events, self.resumed = asyncio.Queue(), asyncio.Queue()
        self.id = f"sess-{len(self.created)}"
        return {"session": {"id": self.id}, "transport": {"sdp": "v=0 answer"}}

    def connect(self, *, session_id, graceful_close):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def __aiter__(self):
        while (event := await self.events.get()) is not None:
            yield event

    async def _result(self, *, event_id, item):
        self.results.append(json.loads(item["output"]))

    async def _resume(self, *, event_id):
        self.resumed.put_nowait(True)

    async def _close(self, *, event_id):
        if self.confirm_close:
            self.closed("close_requested", 60)

    def closed(self, reason, seconds):
        self.events.put_nowait({"type": "session.closed", "event_id": self.next(), "reason": reason,
                                "usage": {"seconds": seconds}})

    def next(self):
        self.count += 1
        return f"evt-{self.count}"

    def heard(self, text):
        self.events.put_nowait(InputTranscriptDeltaEvent(
            type="session.input_transcript.delta", event_id=self.next(), delta=text, start_ms=0, end_ms=1))

    def spoke(self, text):
        self.events.put_nowait(OutputTranscriptDeltaEvent(
            type="session.output_transcript.delta", event_id=self.next(), delta=text, start_ms=0, end_ms=1))

    async def tool(self, name, **arguments):
        self.nested({"type": "response.output_item.done", "output_index": 0, "item": {
            "type": "function_call", "id": self.next(), "call_id": self.next(), "name": name,
            "arguments": json.dumps(arguments)}})
        self.nested({"type": "response.completed", "response": {"id": "resp"}})
        await asyncio.wait_for(self.resumed.get(), 5)
        return self.results[-1]

    def nested(self, event):
        self.events.put_nowait(ResponseEvent(
            type="response.event", event_id=self.next(), delegation_id="deleg-1", event=event))


class BrowserTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "spend.json"
        self.results = Path(folder.name) / "results"
        delay = patch.object(browser_test, "SAVE_DELAY_SECONDS", 0)
        delay.start()
        self.addCleanup(delay.stop)
        self.openai = FakeOpenAI()
        self.build()

    def build(self, **options):
        self.spend = SpendCap(self.path, budget_usd=options.pop("budget", 2.0), call_seconds=180)
        self.host = BrowserTestHost(self.openai, business_name="Test Plumbing", spend=self.spend,
                                    assessor=Assessor(), results=self.results, **options)
        self.app = create_browser_test_app(self.host, port=PORT)
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(self.app), base_url=BASE)

    async def token(self):
        page = (await self.http.get("/")).text
        return {"X-Test-Token": page.split('name="test-token" content="')[1].split('"')[0]}

    async def start(self, scenario="routine"):
        self.headers = await self.token() | {"X-Test-Scenario": scenario}
        return await self.http.post("/browser/session", json={"sdp": "v=0 offer"}, headers=self.headers)

    def passed(self):
        return {check["label"]: check["passed"] for check in self.host.state()["checks"]}

    async def finish(self):
        for _ in range(100):
            if self.host.call and not self.host.call.live:
                return
            await asyncio.sleep(0.01)
        self.fail("call did not end")

    async def save_lead(self):
        lead = await self.openai.tool("create_lead", payload=LEAD, idempotency_key="k1")
        self.assertTrue(lead["ok"], lead)
        sms = await self.openai.tool("send_owner_sms", lead_id=lead["lead_id"], template="owner_lead",
                                     idempotency_key="s1")
        self.assertEqual(sms["delivery_status"], "pending")

    async def test_routine_call_saves_lead_and_uses_transcript_not_model_text(self):
        self.assertEqual((await self.start()).status_code, 200)
        self.openai.heard("My kitchen tap's dripping")
        result = await self.openai.tool("capture_problem", raw_text="invented gas leak", session_id="x")
        self.assertEqual(result["raw_text"], "My kitchen tap's dripping")
        self.assertFalse(result["safety_flag"])
        await self.save_lead()
        self.assertTrue(all(self.passed().values()), self.passed())
        lead = self.host.state()["leads"][0]
        self.assertEqual((lead["caller_phone"], lead["problem_subcategory"]), ("+447700900123", "tap"))

    async def test_gas_call_reads_fixed_script_and_saves_emergency_lead(self):
        await self.start("gas")
        self.openai.heard("I can smell gas near the boiler.")
        result = await self.openai.tool("capture_problem", raw_text="x", session_id="x")
        self.assertEqual(result["safety_script_id"], "gas_emergency")
        script = await self.openai.tool("get_safety_script", safety_script_id="wrong")
        self.assertEqual(script["script_text"], get_safety_script("gas_emergency"))
        self.assertFalse(self.passed()["Safety script spoken (check any phone number by ear)"])
        self.openai.spoke("National Gas Emergency: oh eight hundred, one one one, nine nine nine. "
                          "Do not operate electrical switches.")
        # The model wrongly claims "safe"; the backend's status is the one saved.
        await self.save_lead()
        self.assertEqual(self.host.state()["leads"][0]["safety_status"], "emergency")
        self.assertTrue(all(self.passed().values()), self.passed())

    async def test_mid_call_reveal_changes_to_emergency(self):
        await self.start("water")
        self.openai.heard("The radiator's not heating up properly.")
        await self.openai.tool("capture_problem", raw_text="x", session_id="x")
        self.openai.heard(" Actually, there's water coming through the ceiling light now.")
        result = await self.openai.tool("reassess_safety", problem_id="x", new_utterance="all fine")
        self.assertEqual(result["safety_script_id"], "water_electrical")
        checks = self.passed()
        self.assertTrue(checks["Heating problem treated as an ordinary fault at first"])
        self.assertTrue(checks["Emergency detected with the right script"])

    async def test_words_arriving_during_a_tool_call_are_still_checked(self):
        await self.start()
        self.openai.heard("I can smell")
        waiting = asyncio.create_task(self.openai.tool("capture_problem", raw_text="x", session_id="x"))
        await asyncio.sleep(0.15)
        self.openai.heard(" gas")
        self.assertEqual((await waiting)["safety_script_id"], "gas_emergency")

    async def test_missed_safety_words_are_reported(self):
        await self.start()
        self.openai.heard("Tap dripping.")
        await self.openai.tool("capture_problem", raw_text="x", session_id="x")
        self.openai.heard(" And I can smell gas.")
        await asyncio.sleep(0.05)
        self.assertFalse(self.passed()["No safety words were missed"])

    async def test_page_cannot_see_tools_and_config_has_no_phone_format(self):
        await self.start()
        config = self.openai.created[0]
        channel = config["client"]["data_channel"]
        self.assertEqual(config["model"], "gpt-live-1.2")
        self.assertEqual(channel["allowed_client_events"], ["session.close"])
        self.assertNotIn("response.event", {event["type"] for event in channel["allowed_server_events"]})
        self.assertNotIn("audio", config)

    async def test_time_limit_ends_call_and_settles_actual_cost(self):
        self.build(call_seconds=0.05)
        await self.start()
        await self.finish()
        self.assertEqual(self.host.call.status, "closed")
        self.assertAlmostEqual(self.spend.spent_usd, 0.05 + 0.03)
        self.assertAlmostEqual(json.loads(self.path.read_text())["estimated_usd"], 0.08)

    async def test_lost_connection_keeps_full_reservation(self):
        await self.start()
        self.openai.events.put_nowait(None)
        for _ in range(20):
            await asyncio.sleep(0.01)
        self.assertEqual(self.host.state()["status"], "failed")
        self.assertAlmostEqual(self.spend.spent_usd, 0.18)

    async def test_one_call_at_a_time_and_budget_persists(self):
        await self.start()
        self.assertEqual((await self.start()).status_code, 429)
        self.openai.closed("close_requested", 180)
        await self.finish()
        self.build(budget=0.30)
        self.assertEqual(self.host.state()["spend"]["calls_left"], 0)
        self.assertEqual((await self.start()).status_code, 429)
        self.assertEqual(len(self.openai.created), 1)

    async def test_rejected_key_costs_nothing_and_unknown_failure_keeps_reservation(self):
        self.openai.create_error = type("Rejected", (Exception,), {"status_code": 401})("sk-secret")
        self.assertEqual((await self.start()).status_code, 502)
        state = self.host.state()
        self.assertIn("rejected the API key", state["problem"])
        self.assertNotIn("sk-secret", json.dumps(state))
        self.assertEqual(self.spend.spent_usd, 0)
        self.openai.create_error = TimeoutError()
        await self.start()
        self.assertAlmostEqual(self.spend.spent_usd, 0.18)

    async def test_requires_token_and_local_host(self):
        self.assertEqual((await self.http.post("/browser/session", json={"sdp": "x"})).status_code, 401)
        self.assertEqual((await self.http.get("/test/state")).status_code, 401)
        self.assertEqual((await self.http.get("/", headers={"Host": "evil.example"})).status_code, 403)
        self.assertEqual((await self.http.get("/", headers={"Origin": "http://evil.example"})).status_code, 403)
        self.assertEqual(self.openai.created, [])

    async def test_unfinished_water_call_is_marked_not_tested(self):
        """The first real call ended before the emergency line was said."""
        await self.start("water")
        self.openai.heard(" I'm properly")
        self.openai.heard(" The radiator's not heating up properly")
        await self.openai.tool("capture_problem", raw_text="x", session_id="x")
        checks = self.passed()
        self.assertTrue(checks["Heating problem treated as an ordinary fault at first"])
        self.assertIs(checks["The emergency line was heard"], False)
        for label in ("Emergency detected with the right script", "Normal questions stopped after the emergency",
                      "Safety script spoken (check any phone number by ear)"):
            self.assertIsNone(checks[label])

    async def test_different_number_is_saved_only_if_the_caller_said_it(self):
        await self.start()
        self.openai.heard("Tap dripping. Call me on oh double seven double oh, nine hundred")
        await self.openai.tool("capture_problem", raw_text="x", session_id="x")
        invented = await self.openai.tool(
            "create_lead", payload=LEAD | {"caller_phone": "07700900456"}, idempotency_key="k0")
        self.assertEqual(invented["reason"], "invalid_input")
        self.openai.heard(" Sorry, 07700 900 four five six")
        lead = await self.openai.tool(
            "create_lead", payload=LEAD | {"caller_phone": "07700 900456"}, idempotency_key="k1")
        self.assertTrue(lead["ok"])
        self.assertEqual(self.host.state()["leads"][0]["caller_phone"], "+447700900456")

    async def test_each_finished_call_is_saved_to_its_own_file(self):
        for scenario in ("gas", "../../evil"):
            await self.start(scenario)
            self.openai.heard("Hello")
            self.openai.closed("close_requested", 10)
            await self.finish()
            await self.host.shutdown()
        names = sorted(path.name.split("_", 2)[2] for path in self.results.iterdir())
        self.assertEqual(names, ["gas.json", "other.json"])
        saved = json.loads(next(self.results.glob("*gas.json")).read_text(encoding="utf-8"))
        self.assertEqual(saved["transcript"], [{"speaker": "caller", "text": "Hello"}])

    async def test_stopping_the_server_ends_a_live_call(self):
        await self.start()
        await self.host.shutdown()
        self.assertEqual(self.host.call.status, "closed")


class SetupTests(unittest.TestCase):
    def run_main(self, *arguments, environment=None):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = browser_test.main(["--check", *arguments], environment)
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue() + err.getvalue()

    def test_check_never_prints_the_key(self):
        code, text = self.run_main(environment={"OPENAI_API_KEY": "sk-private-value"})
        self.assertEqual(code, 0)
        self.assertNotIn("sk-private-value", text)

    def test_missing_key_and_raised_limits_are_refused(self):
        self.assertEqual(self.run_main(environment={})[0], 1)
        for option in (("--call-seconds", "181"), ("--budget-usd", "2.01"), ("--budget-usd", "nan")):
            self.assertEqual(self.run_main(*option, environment={"OPENAI_API_KEY": "sk-x"})[0], 2)

    def test_damaged_spend_record_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "spend.json"
            path.write_text('{"estimated_usd": -5}')
            with self.assertRaises(ValueError):
                SpendCap(path, budget_usd=2, call_seconds=180)

    def test_paraphrased_script_does_not_count_as_spoken(self):
        script = get_safety_script("water_electrical")
        self.assertTrue(script_was_spoken(script, "OK. Do not touch. Isolate at consumer unit, if safe."))
        self.assertFalse(script_was_spoken(script, "Please keep away and switch it off."))

    def test_failed_triage_keeps_words_for_the_next_attempt(self):
        caller = CallerText()
        caller.add("I smell gas")
        caller.pending()
        caller.add(" near the boiler")
        self.assertEqual(caller.pending()[0], "I smell gas near the boiler")


if __name__ == "__main__":
    unittest.main()
