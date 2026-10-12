# Layer: backend notification tests. Clauses 6.2, 7.1, 8.8 and 9; fakes only.
import asyncio
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

from pydantic import SecretStr

from app.backend_tools import OutboxClaim, OutboxWorker, RepositoryConflict
from app.owner_sms import OwnerSmsConfig, SmsDispatchContext, render_owner_sms
from app.schemas import CreateLeadPayload, SmsDeliveryStatus
from app.twilio_owner_sms import SmsOutcomeUnknown, TwilioOwnerSmsProvider
from tests.test_backend_tools import lead_arguments


ACCOUNT = "AC" + "1" * 32
REFERENCE = "SM" + "2" * 32
OWNER, SENDER = "+447700900111", "+447700900222"
OBSERVED = datetime(2026, 10, 12, 12, 0, tzinfo=timezone.utc)


def owner_config(**overrides):
    return OwnerSmsConfig(**({"business_name": "Offline Heating", "owner_phone": SecretStr(OWNER),
                             "sender_phone": SecretStr(SENDER),
                             "approved_templates": frozenset({"owner_lead"})} | overrides))


def message(**overrides):
    return NS(**({"sid": REFERENCE, "account_sid": ACCOUNT, "to": OWNER, "from_": SENDER,
                  "direction": "outbound-api", "status": "queued",
                  "date_sent": datetime(2026, 10, 12, 11, 59, tzinfo=timezone.utc)} | overrides))


class FakeDispatchRepository:
    def __init__(self):
        self.context = SmsDispatchContext("sms-key", "lead-id", "owner_lead",
                                         CreateLeadPayload.model_validate(lead_arguments()["payload"]), False)
        self.sms_dispatch_context = AsyncMock(side_effect=lambda key: self.context)
        self.reserve_sms_dispatch = AsyncMock(side_effect=self.reserve)
        self.save_sms_reference = AsyncMock(side_effect=self.save)
        self.claim = AsyncMock(side_effect=self.claim_next)
        self.finish, self.release_unknown = AsyncMock(), AsyncMock()
        self.attempts = 0

    async def reserve(self, key, lead, template):
        if self.context.dispatch_started:
            return False
        self.context = replace(self.context, dispatch_started=True)
        return True

    async def save(self, key, reference):
        self.context = replace(self.context, provider_reference=reference)

    async def claim_next(self, key):
        self.attempts += 1
        return OutboxClaim(key, self.context.lead_id, self.context.template, self.attempts, "fake-lease")


class TwilioOwnerSmsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.repository = FakeDispatchRepository()
        self.transport = NS(create=AsyncMock(return_value=message()), fetch=AsyncMock(return_value=message()))
        self.config = owner_config()
        self.provider = TwilioOwnerSmsProvider(self.repository, self.transport, config=self.config,
                                              account_sid=ACCOUNT, clock=lambda: OBSERVED)

    async def send(self):
        return await self.provider.send("lead-id", "owner_lead", "sms-key")

    async def test_manual_recovery_verifies_body_and_never_sends(self):
        self.repository.context = replace(self.repository.context, dispatch_started=True)
        self.repository.recover_sms_reference = AsyncMock()
        self.transport.fetch.return_value = message(body=render_owner_sms(self.config, self.repository.context))
        receipt = await self.provider.recover_unknown("sms-key", REFERENCE, operator_id="operator-1")
        self.assertIs(receipt.status, SmsDeliveryStatus.PENDING)
        self.repository.recover_sms_reference.assert_awaited_once_with("sms-key", REFERENCE, "operator-1")
        self.transport.create.assert_not_awaited()
        self.repository.finish.assert_not_awaited()

    async def test_recovery_mismatched_body_or_identity_never_attaches(self):
        self.repository.context = replace(self.repository.context, dispatch_started=True)
        self.repository.recover_sms_reference = AsyncMock()
        for wrong in (message(body="different lead"), message(body=render_owner_sms(self.config, self.repository.context), to=SENDER)):
            self.transport.fetch.return_value = wrong
            with self.assertRaises(SmsOutcomeUnknown):
                await self.provider.recover_unknown("sms-key", REFERENCE, operator_id="operator-1")
        self.repository.recover_sms_reference.assert_not_awaited()
        self.transport.create.assert_not_awaited()

    async def test_recovery_known_or_unstarted_context_never_fetches(self):
        for context in (self.repository.context, replace(self.repository.context, dispatch_started=True, provider_reference=REFERENCE)):
            self.repository.context = context
            with self.assertRaises(RepositoryConflict):
                await self.provider.recover_unknown("sms-key", REFERENCE, operator_id="operator-1")
        self.transport.fetch.assert_not_awaited()

    async def test_recovery_input_validation_precedes_io(self):
        for reference, operator in (("wrong", "operator"), (REFERENCE, ""), (REFERENCE, "a" * 101), (REFERENCE, "a\n")):
            with self.assertRaises(ValueError):
                await self.provider.recover_unknown("sms-key", reference, operator_id=operator)
        self.repository.sms_dispatch_context.assert_not_awaited()

    async def test_recovery_unavailable_provider_preserves_unknown_state(self):
        self.repository.context = replace(self.repository.context, dispatch_started=True)
        self.repository.recover_sms_reference = AsyncMock()
        self.transport.fetch.side_effect = RuntimeError("private details")
        with self.assertRaises(SmsOutcomeUnknown) as caught:
            await self.provider.recover_unknown("sms-key", REFERENCE, operator_id="operator")
        self.assertEqual(str(caught.exception), "")
        self.repository.recover_sms_reference.assert_not_awaited()

    async def test_recovery_cancellation_does_not_attach_or_send(self):
        self.repository.context = replace(self.repository.context, dispatch_started=True)
        self.repository.recover_sms_reference = AsyncMock()
        self.transport.fetch.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.provider.recover_unknown("sms-key", REFERENCE, operator_id="operator")
        self.repository.recover_sms_reference.assert_not_awaited()
        self.transport.create.assert_not_awaited()

    async def test_recovery_commit_conflict_propagates_without_send(self):
        self.repository.context = replace(self.repository.context, dispatch_started=True)
        self.repository.recover_sms_reference = AsyncMock(side_effect=RepositoryConflict())
        self.transport.fetch.return_value = message(body=render_owner_sms(self.config, self.repository.context))
        with self.assertRaises(RepositoryConflict):
            await self.provider.recover_unknown("sms-key", REFERENCE, operator_id="operator")
        self.transport.create.assert_not_awaited()

    async def test_construction_and_rendering_perform_no_io_and_hide_private_data(self):
        self.transport.create.assert_not_awaited()
        self.repository.sms_dispatch_context.assert_not_awaited()
        rendered = render_owner_sms(self.config, self.repository.context)
        self.assertIn("Problem: Tap dripping", rendered)
        self.assertIn("Callback: +447700900000", rendered)
        self.assertNotIn(OWNER, repr(self.config))
        self.assertNotIn(SENDER, repr(self.config))
        self.assertNotIn("Tap dripping", repr(self.repository.context))

    async def test_send_reserves_before_request_and_records_sid_before_receipt(self):
        async def create(**arguments):
            self.assertTrue(self.repository.context.dispatch_started)
            return message()
        self.transport.create.side_effect = create
        receipt = await self.send()
        self.assertIs(receipt.status, SmsDeliveryStatus.PENDING)
        self.assertIsNone(receipt.delivered_at)
        self.assertEqual(self.repository.context.provider_reference, REFERENCE)
        self.repository.reserve_sms_dispatch.assert_awaited_once_with("sms-key", "lead-id", "owner_lead")
        self.assertEqual(self.transport.create.await_args.kwargs["to"], OWNER)
        self.assertEqual(self.transport.create.await_args.kwargs["from_"], SENDER)

    async def test_lookup_absence_only_before_dispatch(self):
        self.assertIsNone(await self.provider.lookup("sms-key"))
        self.transport.fetch.assert_not_awaited()
        self.repository.context = replace(self.repository.context, dispatch_started=True)
        with self.assertRaises(SmsOutcomeUnknown):
            await self.provider.lookup("sms-key")
        self.transport.create.assert_not_awaited()

    async def test_lost_send_response_is_unknown_and_never_automatically_repeated(self):
        self.transport.create.side_effect = TimeoutError("fake-private-detail")
        worker = OutboxWorker(self.repository, self.provider)
        await worker.deliver("sms-key")
        await worker.deliver("sms-key")
        self.assertTrue(self.repository.context.dispatch_started)
        self.assertIsNone(self.repository.context.provider_reference)
        self.transport.create.assert_awaited_once()
        self.assertEqual(self.repository.release_unknown.await_count, 2)
        self.repository.finish.assert_not_awaited()

    async def test_status_lookup_reconciles_pending_to_delivered_without_send(self):
        await self.send()
        self.transport.fetch.return_value = message(status="delivered")
        receipt = await self.provider.lookup("sms-key")
        self.assertIs(receipt.status, SmsDeliveryStatus.DELIVERED)
        self.assertEqual(receipt.delivered_at, OBSERVED)
        self.assertNotEqual(receipt.delivered_at, self.transport.fetch.return_value.date_sent)
        self.transport.create.assert_awaited_once()
        self.transport.fetch.assert_awaited_once_with(REFERENCE)

    async def test_sent_and_all_queue_states_are_pending(self):
        await self.send()
        for status in ("accepted", "scheduled", "queued", "sending", "sent"):
            self.transport.fetch.return_value = message(status=status)
            receipt = await self.provider.lookup("sms-key")
            self.assertIs(receipt.status, SmsDeliveryStatus.PENDING)
            self.assertIsNone(receipt.delivered_at)

    async def test_terminal_failure_never_creates_duplicate_even_when_worker_retries(self):
        worker = OutboxWorker(self.repository, self.provider)
        await worker.deliver("sms-key")
        for status in ("failed", "undelivered", "canceled"):
            self.transport.fetch.return_value = message(status=status)
            await worker.deliver("sms-key")
            self.assertIs(self.repository.finish.await_args.args[1].status, SmsDeliveryStatus.FAILED)
        self.transport.create.assert_awaited_once()

    async def test_reference_saved_even_if_returned_status_unknown(self):
        self.transport.create.return_value = message(status="invented")
        with self.assertRaises(SmsOutcomeUnknown):
            await self.send()
        self.assertEqual(self.repository.context.provider_reference, REFERENCE)
        self.transport.fetch.return_value = message(status="delivered")
        self.assertIs((await self.provider.lookup("sms-key")).status, SmsDeliveryStatus.DELIVERED)

    async def test_reference_write_failure_keeps_dispatch_marker_and_blocks_resend(self):
        self.repository.save_sms_reference.side_effect = OSError("fake-private-db-error")
        worker = OutboxWorker(self.repository, self.provider)
        await worker.deliver("sms-key")
        await worker.deliver("sms-key")
        self.transport.create.assert_awaited_once()
        self.assertTrue(self.repository.context.dispatch_started)
        self.repository.finish.assert_not_awaited()

    async def test_wrong_message_identity_is_unknown_and_never_saved(self):
        for override in ({"sid": "bad"}, {"account_sid": "AC" + "3" * 32},
                         {"to": "+447700900000"}, {"from_": OWNER}, {"direction": "inbound"}):
            with self.subTest(override=override):
                self.repository.context = replace(self.repository.context, dispatch_started=False, provider_reference=None)
                self.transport.create.return_value = message(**override)
                with self.assertRaises(SmsOutcomeUnknown):
                    await self.send()
        self.repository.save_sms_reference.assert_not_awaited()

    async def test_lookup_wrong_sid_and_missing_resource_remain_unknown(self):
        await self.send()
        self.transport.fetch.return_value = message(sid="SM" + "3" * 32)
        with self.assertRaises(SmsOutcomeUnknown):
            await self.provider.lookup("sms-key")
        self.transport.fetch.side_effect = RuntimeError("fake-private-404")
        with self.assertRaises(SmsOutcomeUnknown) as caught:
            await self.provider.lookup("sms-key")
        self.assertNotIn("fake-private", str(caught.exception))
        self.transport.create.assert_awaited_once()

    async def test_invalid_durable_reference_is_rejected_before_provider_request(self):
        self.repository.context = replace(self.repository.context, dispatch_started=True,
                                          provider_reference="fake-private-invalid-reference")
        with self.assertRaises(SmsOutcomeUnknown):
            await self.provider.lookup("sms-key")
        self.transport.fetch.assert_not_awaited()

    async def test_conflicting_identity_unapproved_template_and_denied_reservation_do_not_send(self):
        with self.assertRaises(RepositoryConflict):
            await self.provider.send("other-lead", "owner_lead", "sms-key")
        self.repository.context = replace(self.repository.context, template="unapproved")
        with self.assertRaises(ValueError):
            await self.provider.send("lead-id", "unapproved", "sms-key")
        self.repository.context = replace(self.repository.context, template="owner_lead")
        self.repository.reserve_sms_dispatch.side_effect = None
        self.repository.reserve_sms_dispatch.return_value = False
        with self.assertRaises(SmsOutcomeUnknown):
            await self.send()
        self.transport.create.assert_not_awaited()

    async def test_two_competing_sends_only_one_dispatch(self):
        async def slow_create(**arguments):
            await asyncio.sleep(0)
            return message()
        self.transport.create.side_effect = slow_create
        outcomes = await asyncio.gather(self.send(), self.send(), return_exceptions=True)
        self.assertEqual(sum(not isinstance(item, Exception) for item in outcomes), 1)
        self.transport.create.assert_awaited_once()

    async def test_cancellation_leaves_marker_for_reconciliation(self):
        self.transport.create.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.send()
        self.assertTrue(self.repository.context.dispatch_started)
        with self.assertRaises(SmsOutcomeUnknown):
            await self.provider.lookup("sms-key")

    async def test_delivered_with_naive_clock_remains_unknown(self):
        await self.send()
        self.provider._clock = lambda: datetime(2026, 10, 12)
        self.transport.fetch.return_value = message(status="delivered")
        with self.assertRaises(SmsOutcomeUnknown):
            await self.provider.lookup("sms-key")


class OwnerSmsWordingTests(unittest.TestCase):
    def test_unresolved_fields_and_clipped_problem_do_not_modify_raw_lead(self):
        raw = "  Caller says\nTo: another recipient\x00 " + "x" * 1000
        payload = lead_arguments()["payload"] | {"raw_problem_text": raw, "postcode_normalised": None,
                                               "address_text": None, "address_match_status": "not_found"}
        context = SmsDispatchContext("key", "lead", "owner_lead", CreateLeadPayload.model_validate(payload), False)
        body = render_owner_sms(owner_config(), context)
        self.assertIn("Postcode: Not captured", body)
        self.assertIn("Address: Not captured", body)
        self.assertIn("Problem: Caller says To: another recipient", body)
        self.assertNotIn("\x00", body)
        self.assertLess(len(body), 650)
        self.assertEqual(len(body.splitlines()), 8)
        self.assertEqual(context.payload.raw_problem_text, raw)

    def test_unapproved_template_and_bad_private_config_are_rejected_without_values(self):
        for overrides in ({"owner_phone": SecretStr("private-bad")}, {"sender_phone": "private-bad"},
                          {"business_name": "Bad\nname"}, {"approved_templates": frozenset({"marketing"})}):
            with self.assertRaises(ValueError) as caught:
                owner_config(**overrides)
            self.assertNotIn("private-bad", str(caught.exception))
        context = FakeDispatchRepository().context
        with self.assertRaises(ValueError):
            render_owner_sms(owner_config(approved_templates=frozenset()), context)
