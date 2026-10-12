# Layer: installed SDK boundary tests; clauses 6.2, 7.1, 8.8 and 9.
"""All HTTP is intercepted in memory. No credential files/provider requests."""
import json
import inspect
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

import httpx2
from openai import AsyncOpenAI
from twilio.http.async_http_client import AsyncTwilioHttpClient
from twilio.http.response import Response
from twilio.rest import Client

from app.openai_problem_assessor import OpenAIProblemAssessor
from app.schemas import SafetyStatus, SmsDeliveryStatus
from app.twilio_owner_sms import TwilioOwnerSmsProvider, TwilioSmsTransport
from app.twilio_owner_sms import SmsOutcomeUnknown
from app.owner_sms import render_owner_sms
from tests.test_twilio_owner_sms import ACCOUNT, REFERENCE, OWNER, SENDER, FakeDispatchRepository, owner_config


class ProviderAdapterSdkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.openai_requests = []
        self.openai_response = {
            "id": "resp_fake", "object": "response", "created_at": 0, "status": "completed",
            "error": None, "incomplete_details": None, "model": "test-model-only",
            "output": [{"id": "msg_fake", "type": "message", "role": "assistant", "status": "completed",
                        "content": [{"type": "output_text", "annotations": [],
                                     "text": '{"category":"plumbing","subcategory":"tap","safety_status":"safe"}'}]}],
        }
        self.openai_status = 200

        def response(request):
            self.openai_requests.append(request)
            return httpx2.Response(self.openai_status, json=self.openai_response, request=request)
        self.openai = AsyncOpenAI(api_key="sk-test-only-not-a-secret", max_retries=2,
                                  http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(response)))
        self.twilio_http = AsyncTwilioHttpClient(pool_connections=False, timeout=3)
        self.twilio_http.request = AsyncMock(return_value=self.sms_response("queued"))
        self.twilio = Client(ACCOUNT, "test-only-not-a-secret", http_client=self.twilio_http)
        self.transport = TwilioSmsTransport(self.twilio)
        self.repository = FakeDispatchRepository()
        self.provider = TwilioOwnerSmsProvider(self.repository, self.transport, config=owner_config(), account_sid=ACCOUNT)

    async def asyncTearDown(self):
        await self.openai.close()

    def sms_response(self, status):
        return Response(200, json.dumps({
            "sid": REFERENCE, "account_sid": ACCOUNT, "to": OWNER, "from": SENDER,
            "direction": "outbound-api", "status": status,
            "date_sent": "Mon, 12 Oct 2026 12:00:00 +0000",
            "date_updated": "Mon, 12 Oct 2026 12:00:01 +0000",
        }))

    async def test_responses_parse_uses_installed_sdk_strict_schema_and_preserves_text(self):
        assessor = OpenAIProblemAssessor(self.openai, model="test-model-only")
        raw = "  Tap dripping  "
        result = await assessor.classify(raw)
        self.assertIs(result.safety_status, SafetyStatus.SAFE)
        self.assertEqual(result.subcategory.value, "tap")
        self.assertEqual(len(self.openai_requests), 1)
        request = self.openai_requests[0]
        self.assertEqual((request.method, request.url.path), ("POST", "/v1/responses"))
        payload = json.loads(request.content)
        self.assertEqual(payload["model"], "test-model-only")
        self.assertEqual(payload["input"][1], {"role": "user", "content": raw})
        self.assertFalse(payload["store"])
        format_ = payload["text"]["format"]
        self.assertEqual(format_["type"], "json_schema")
        self.assertTrue(format_["strict"])
        self.assertFalse(format_["schema"]["additionalProperties"])
        self.assertEqual(set(format_["schema"]["required"]), {"category", "subcategory", "safety_status"})

    async def test_responses_server_failure_does_not_use_sdk_default_retries(self):
        self.openai_status = 500
        self.openai_response = {"error": {"message": "fake-private-error", "type": "server_error"}}
        result = await OpenAIProblemAssessor(self.openai, model="test-model-only").classify("Tap dripping")
        self.assertIs(result.safety_status, SafetyStatus.UNKNOWN)
        self.assertEqual(len(self.openai_requests), 1)
        self.assertNotIn("fake-private-error", repr(result))

    async def test_responses_refusal_remains_unknown(self):
        self.openai_response["output"][0]["content"] = [{"type": "refusal", "refusal": "fake-private-refusal"}]
        result = await OpenAIProblemAssessor(self.openai, model="test-model-only").classify("Tap dripping")
        self.assertIs(result.safety_status, SafetyStatus.UNKNOWN)

    async def test_twilio_create_and_fetch_use_real_sdk_shapes_without_network(self):
        self.twilio_http.request.assert_not_awaited()
        receipt = await self.provider.send("lead-id", "owner_lead", "sms-key")
        self.assertIs(receipt.status, SmsDeliveryStatus.PENDING)
        create = inspect.signature(AsyncTwilioHttpClient.request).bind(
            None, *self.twilio_http.request.await_args.args, **self.twilio_http.request.await_args.kwargs).arguments
        self.assertEqual(create["method"], "POST")
        self.assertTrue(create["url"].endswith(f"/Accounts/{ACCOUNT}/Messages.json"))
        self.assertEqual(create["data"]["To"], OWNER)
        self.assertEqual(create["data"]["From"], SENDER)
        self.assertIn("Problem: Tap dripping", create["data"]["Body"])
        self.assertNotIn("StatusCallback", create["data"])
        self.twilio_http.request.return_value = self.sms_response("delivered")
        delivered = await self.provider.lookup("sms-key")
        self.assertIs(delivered.status, SmsDeliveryStatus.DELIVERED)
        fetch = inspect.signature(AsyncTwilioHttpClient.request).bind(
            None, *self.twilio_http.request.await_args.args, **self.twilio_http.request.await_args.kwargs).arguments
        self.assertEqual(fetch["method"], "GET")
        self.assertTrue(fetch["url"].endswith(f"/Messages/{REFERENCE}.json"))
        self.assertEqual(self.twilio_http.request.await_count, 2)
        self.assertIsNone(self.twilio_http.session)

    async def test_twilio_http_error_is_unknown_and_post_is_not_retried(self):
        self.twilio_http.request.return_value = Response(500, '{"code":20500,"message":"fake-private-error"}')
        from app.backend_tools import OutboxWorker
        worker = OutboxWorker(self.repository, self.provider)
        await worker.deliver("sms-key")
        await worker.deliver("sms-key")
        self.twilio_http.request.assert_awaited_once()
        self.repository.finish.assert_not_awaited()

    async def test_manual_recovery_uses_one_installed_sdk_get_with_exact_body(self):
        self.repository.context = replace(self.repository.context, dispatch_started=True)
        self.repository.recover_sms_reference = AsyncMock()
        data = json.loads(self.sms_response("delivered").text)
        data["body"] = render_owner_sms(owner_config(), self.repository.context)
        self.twilio_http.request.return_value = Response(200, json.dumps(data))
        receipt = await self.provider.recover_unknown("sms-key", REFERENCE, operator_id="operator")
        self.assertIs(receipt.status, SmsDeliveryStatus.DELIVERED)
        self.repository.recover_sms_reference.assert_awaited_once_with("sms-key", REFERENCE, "operator")
        request = inspect.signature(AsyncTwilioHttpClient.request).bind(
            None, *self.twilio_http.request.await_args.args, **self.twilio_http.request.await_args.kwargs).arguments
        self.assertEqual(request["method"], "GET")
        self.twilio_http.request.assert_awaited_once()
        self.repository.finish.assert_not_awaited()

    async def test_manual_recovery_installed_sdk_missing_body_remains_unknown(self):
        self.repository.context = replace(self.repository.context, dispatch_started=True)
        self.repository.recover_sms_reference = AsyncMock()
        with self.assertRaises(SmsOutcomeUnknown):
            await self.provider.recover_unknown("sms-key", REFERENCE, operator_id="operator")
        self.repository.recover_sms_reference.assert_not_awaited()
        self.twilio_http.request.assert_awaited_once()

    async def test_twilio_transport_rejects_unsafe_client_without_request(self):
        from types import SimpleNamespace
        for http in (None, SimpleNamespace(session=None, timeout=3),
                     AsyncTwilioHttpClient(pool_connections=False, timeout=4)):
            with self.assertRaises(ValueError):
                TwilioSmsTransport(SimpleNamespace(http_client=http))
        self.twilio_http.request.assert_not_awaited()

    async def test_mutated_twilio_http_config_cannot_bypass_transport_guard(self):
        self.twilio_http.timeout = 10
        with self.assertRaises(ValueError):
            await self.transport.create(to=OWNER, from_=SENDER, body="offline draft")
        self.twilio_http.request.assert_not_awaited()

    async def test_transport_enforces_http_deadline_even_if_sdk_does_not_forward_it(self):
        import asyncio
        self.twilio_http.timeout = 0.01
        async def hang(*args, **kwargs):
            await asyncio.Event().wait()
        self.twilio_http.request.side_effect = hang
        async with asyncio.timeout(0.2):
            with self.assertRaises(TimeoutError):
                await self.transport.create(to=OWNER, from_=SENDER, body="offline draft")
        self.twilio_http.request.assert_awaited_once()
