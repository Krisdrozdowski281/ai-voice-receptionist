# Layer: backend notification tests. Verifies ARCHITECTURE.md clauses 6.2 and 8.8.
"""Injected queue/provider only; no actual notification is sent."""

import asyncio
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock

from app.backend_tools import DeliveryReceipt, OutboxClaim
from app.owner_notifications import OwnerNotificationService
from app.schemas import SmsDeliveryStatus


class OwnerNotificationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.queue = AsyncMock()
        self.queue.due_sms_keys.return_value = ("one", "two")
        self.queue.overdue_sms.return_value = 3
        self.queue.claim.side_effect = lambda key: OutboxClaim(key, "lead", "owner", 1, f"lease-{key}")
        self.provider = AsyncMock()
        self.provider.send.return_value = DeliveryReceipt(SmsDeliveryStatus.PENDING,
                                                          provider_reference="fake-message")
        self.service = OwnerNotificationService(self.queue, self.provider)

    async def test_constructor_starts_nothing_and_pass_uses_existing_worker(self):
        self.queue.due_sms_keys.assert_not_awaited()
        self.provider.send.assert_not_awaited()
        result = await self.service.run_once(limit=2)
        self.assertTrue(result.queue_available)
        self.assertEqual((result.attempted, result.processing_errors, result.overdue), (2, 0, 3))
        self.assertEqual(self.provider.send.await_count, 2)
        self.assertEqual(self.queue.finish.await_count, 2)
        self.provider.lookup.assert_not_awaited()
        self.assertTrue(all(call.args[1].status is SmsDeliveryStatus.PENDING
                            for call in self.queue.finish.await_args_list))

    async def test_retry_reconciles_delivered_receipt_without_resending(self):
        self.queue.due_sms_keys.return_value = ("one",)
        self.queue.claim.side_effect = lambda key: OutboxClaim(key, "lead", "owner", 2, "lease")
        receipt = DeliveryReceipt(SmsDeliveryStatus.DELIVERED, datetime.now(timezone.utc), "fake-message")
        self.provider.lookup.return_value = receipt
        result = await self.service.run_once()
        self.assertEqual(result.attempted, 1)
        self.provider.lookup.assert_awaited_once_with("one")
        self.provider.send.assert_not_awaited()
        self.assertIs(self.queue.finish.await_args.args[1], receipt)

    async def test_unknown_retry_does_not_send_and_later_key_continues(self):
        self.queue.claim.side_effect = lambda key: OutboxClaim(key, "lead", "owner", 2, f"lease-{key}")
        self.provider.lookup.side_effect = [TimeoutError("fake-private-error"), DeliveryReceipt(SmsDeliveryStatus.PENDING)]
        result = await self.service.run_once()
        self.assertEqual(result.attempted, 2)
        self.provider.send.assert_not_awaited()
        self.queue.release_unknown.assert_awaited_once()
        self.assertEqual(self.queue.release_unknown.await_args.args[0].key, "one")
        self.queue.finish.assert_awaited_once()
        self.assertNotIn("fake-private-error", repr(result))

    async def test_competing_worker_without_claim_cannot_send(self):
        self.queue.claim.side_effect = None
        self.queue.claim.return_value = None
        result = await self.service.run_once()
        self.assertEqual(result.attempted, 2)
        self.provider.send.assert_not_awaited()
        self.queue.finish.assert_not_awaited()

    async def test_failed_queue_selection_sends_nothing(self):
        self.queue.due_sms_keys.side_effect = OSError("fake-private-database-error")
        result = await self.service.run_once()
        self.assertFalse(result.queue_available)
        self.assertEqual(result.attempted, 0)
        self.queue.claim.assert_not_awaited()
        self.provider.send.assert_not_awaited()
        self.assertNotIn("fake-private-database-error", repr(result))

    async def test_claim_failure_is_counted_and_later_key_continues(self):
        self.queue.claim.side_effect = [OSError("fake-private-claim-error"), OutboxClaim("two", "lead", "owner", 1, "lease")]
        result = await self.service.run_once()
        self.assertEqual((result.attempted, result.processing_errors), (2, 1))
        self.provider.send.assert_awaited_once_with("lead", "owner", "two")
        self.assertNotIn("fake-private-claim-error", repr(result))

    async def test_overdue_monitor_failure_is_unknown_not_zero(self):
        self.queue.overdue_sms.side_effect = OSError("fake-private-monitor-error")
        result = await self.service.run_once()
        self.assertIsNone(result.overdue)
        self.assertTrue(result.queue_available)
        self.assertEqual(result.attempted, 2)

    async def test_batch_caps_iteration_and_deduplicates_keys(self):
        consumed = []
        def keys():
            for key in ("one", "one", "two", "three"):
                consumed.append(key)
                yield key
        self.queue.due_sms_keys.return_value = keys()
        result = await self.service.run_once(limit=3)
        self.assertEqual(consumed, ["one", "one", "two"])
        self.assertEqual(result.attempted, 2)
        self.assertEqual([call.args[0] for call in self.queue.claim.await_args_list], ["one", "two"])

    async def test_invalid_limits_perform_no_work(self):
        for limit in (0, -1, 101, True, "25", None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                await self.service.run_once(limit=limit)
        self.queue.due_sms_keys.assert_not_awaited()
        self.provider.send.assert_not_awaited()

    async def test_cancellation_propagates_and_does_not_release_claim(self):
        self.provider.send.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.service.run_once()
        self.queue.release_unknown.assert_not_awaited()
        self.queue.overdue_sms.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
