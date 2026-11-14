# Layer: backend host scheduling tests. Verifies ARCHITECTURE.md clauses 6.2 and 8.8.
"""Worker loops against fake services and a fake clock; no storage or provider I/O."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock

from app.owner_notifications import NotificationBatch
from app.pilot_operations import PilotHealth, PurgeResult
from app.pilot_worker import PilotWorker, WorkerSchedule

HEALTHY = PilotHealth(0, 0, 1, 0, 0, 0, 0, 2.5)
ALLOWED_KEYS = {
    "task", "status", "attention", "attempted", "processing_errors", "overdue", "leads", "audits",
    "passes", "ceiling_reached", *PilotHealth.__dataclass_fields__,
}


class PilotWorkerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.notifications, self.operations, self.records = AsyncMock(), AsyncMock(), []
        self.notifications.run_once.return_value = NotificationBatch(True, 2, 0, 0)
        self.operations.snapshot.return_value = HEALTHY
        self.operations.purge_expired.return_value = PurgeResult(0, 0)

    def worker(self, **overrides):
        arguments = {"notifications": self.notifications, "operations": self.operations,
                     "record": self.records.append}
        return PilotWorker(**(arguments | overrides))

    def test_schedule_defaults_match_the_proposal_and_bounds_are_enforced(self):
        schedule = WorkerSchedule()
        self.assertEqual((schedule.snapshot_seconds, schedule.purge_seconds, schedule.purge_limit,
                          schedule.purge_max_passes, schedule.notification_limit), (30.0, 300.0, 100, 10, 25))
        for bad in ({"notification_seconds": 0.5}, {"snapshot_seconds": 3601}, {"purge_seconds": "300"},
                    {"notification_limit": 101}, {"notification_limit": 0}, {"purge_limit": 1001},
                    {"purge_max_passes": 11}, {"purge_max_passes": True}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                WorkerSchedule(**bad)
        with self.assertRaises(ValueError):
            PilotWorker(schedule=object())

    async def test_notification_pass_reports_counts_and_never_treats_unknown_as_healthy(self):
        worker = self.worker()
        self.assertEqual(await worker.notification_pass(), {
            "task": "notifications", "status": "ok", "attempted": 2, "processing_errors": 0,
            "overdue": 0, "attention": False,
        })
        self.notifications.run_once.assert_awaited_once_with(limit=25)
        for batch, status in ((NotificationBatch(True, 1, 1, 0), "ok"), (NotificationBatch(True, 1, 0, 3), "ok"),
                              (NotificationBatch(True, 0, 0, None), "ok"), (NotificationBatch(False), "unavailable")):
            self.notifications.run_once.return_value = batch
            record = await worker.notification_pass()
            self.assertEqual((record["status"], record["attention"]), (status, True))
        self.notifications.run_once.side_effect = RuntimeError("fake-private-provider-detail")
        record = await worker.notification_pass()
        self.assertEqual(record, {"task": "notifications", "status": "unavailable", "attention": True})
        self.assertNotIn("fake-private-provider-detail", repr(self.records))

    async def test_snapshot_pass_alerts_on_failed_unknown_lost_or_overdue(self):
        worker = self.worker()
        record = await worker.snapshot_pass()
        self.assertEqual((record["status"], record["attention"], record["pending_sms"]), ("ok", False, 1))
        for field in ("failed_sms", "unknown_sms", "lost_reference_sms", "overdue_sms"):
            values = HEALTHY.__dict__ | {field: 1}
            self.operations.snapshot.return_value = PilotHealth(**values)
            self.assertTrue((await worker.snapshot_pass())["attention"], field)
        self.operations.snapshot.side_effect = OSError("fake-private-storage-detail")
        self.assertEqual(await worker.snapshot_pass(),
                         {"task": "snapshot", "status": "unavailable", "attention": True})
        self.assertNotIn("fake-private-storage-detail", repr(self.records))

    async def test_purge_repeats_only_full_passes_and_stops_at_the_ceiling(self):
        worker = self.worker()
        self.operations.purge_expired.side_effect = [PurgeResult(100, 3), PurgeResult(7, 100), PurgeResult(4, 0)]
        self.assertEqual(await worker.purge_pass(), {
            "task": "purge", "status": "ok", "leads": 111, "audits": 103, "passes": 3,
            "ceiling_reached": False, "attention": False,
        })
        self.operations.purge_expired.assert_awaited_with(limit=100)
        self.operations.purge_expired.reset_mock(side_effect=True)
        self.operations.purge_expired.return_value = PurgeResult(100, 100)
        record = await worker.purge_pass()
        self.assertEqual((record["passes"], record["leads"], record["ceiling_reached"], record["attention"]),
                         (10, 1000, True, True))
        self.assertEqual(self.operations.purge_expired.await_count, 10)

    async def test_purge_failure_keeps_partial_counts_and_alerts(self):
        self.operations.purge_expired.side_effect = [PurgeResult(100, 0), OSError("fake-private-storage-detail")]
        record = await self.worker().purge_pass()
        self.assertEqual(record, {"task": "purge", "status": "unavailable", "leads": 100, "audits": 0,
                                  "passes": 1, "attention": True})

    async def test_disabled_worker_returns_without_work(self):
        worker = PilotWorker(record=self.records.append)
        self.assertFalse(worker.enabled)
        await asyncio.wait_for(worker.run(), 1)
        self.assertEqual(self.records, [])

    async def test_run_repeats_enabled_loops_until_cancelled_with_aggregate_records_only(self):
        sleeps = []

        async def sleep(seconds):
            sleeps.append(seconds)
            await asyncio.sleep(0)

        def failing_sink(record):
            self.records.append(record)
            raise RuntimeError("sink failure must not stop the worker")

        task = asyncio.create_task(self.worker(sleep=sleep, record=failing_sink).run())
        while len(self.records) < 9:
            await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual({record["task"] for record in self.records}, {"notifications", "snapshot", "purge"})
        self.assertEqual(set(sleeps), {5.0, 30.0, 300.0})
        for record in self.records:
            self.assertLessEqual(set(record), ALLOWED_KEYS)
        settled = self.notifications.run_once.await_count
        await asyncio.sleep(0.01)
        self.assertEqual(self.notifications.run_once.await_count, settled)

    async def test_only_the_selected_services_run(self):
        task = asyncio.create_task(self.worker(operations=None, sleep=lambda _s: asyncio.sleep(0)).run())
        while len(self.records) < 3:
            await asyncio.sleep(0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        self.assertEqual({record["task"] for record in self.records}, {"notifications"})
        self.operations.snapshot.assert_not_awaited()
        self.operations.purge_expired.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
