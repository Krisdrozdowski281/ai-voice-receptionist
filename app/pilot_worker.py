# Layer: backend host scheduling. Implements ARCHITECTURE.md clauses 6.2, 7.1
# and 8.8: bounded passes over the durable queue; unknown is never success.
"""Explicitly started pilot loops. Nothing here starts on import or assembly.

The worker repeats the existing bounded notification, snapshot and purge
passes. It adds no retry, resend or deletion rule of its own. Records hold
aggregate counts and fixed status words only: no lead, phone, text or error
detail. The host decides whether to run it and where its records go.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from typing import Any

from app.owner_notifications import OwnerNotificationService
from app.pilot_operations import PilotOperations
from app.postgres_repository import validate_notification_batch_limit

logger = logging.getLogger(__name__)
Record = Callable[[dict[str, Any]], None]


@dataclass(frozen=True)
class WorkerSchedule:
    """Proposed pilot cadence from STAGE_4_ACCEPTANCE.md; the owner approves live use."""

    notification_seconds: float = 5.0
    notification_limit: int = 25
    snapshot_seconds: float = 30.0
    purge_seconds: float = 300.0
    purge_limit: int = 100
    purge_max_passes: int = 10

    def __post_init__(self) -> None:
        for name in ("notification_seconds", "snapshot_seconds", "purge_seconds"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not 1 <= value <= 3600:
                raise ValueError(f"{name} must be from 1 to 3600 seconds")
        validate_notification_batch_limit(self.notification_limit)
        if type(self.purge_limit) is not int or not 1 <= self.purge_limit <= 1000:
            raise ValueError("purge_limit must be an integer from 1 to 1000")
        if type(self.purge_max_passes) is not int or not 1 <= self.purge_max_passes <= 10:
            raise ValueError("purge_max_passes must be an integer from 1 to 10")


def log_record(record: dict[str, Any]) -> None:
    (logger.warning if record.get("attention") else logger.info)("pilot worker pass", extra={"pilot": record})


class PilotWorker:
    def __init__(
        self, *, notifications: OwnerNotificationService | None = None,
        operations: PilotOperations | None = None, schedule: WorkerSchedule = WorkerSchedule(),
        record: Record = log_record, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if not isinstance(schedule, WorkerSchedule) or not callable(record) or not callable(sleep):
            raise ValueError("explicit schedule, record sink and sleep required")
        schedule.__post_init__()
        self._notifications, self._operations = notifications, operations
        self._schedule, self._record, self._sleep = schedule, record, sleep

    @property
    def enabled(self) -> bool:
        return self._notifications is not None or self._operations is not None

    def _emit(self, record: dict[str, Any]) -> dict[str, Any]:
        try:
            self._record(record)
        except Exception:
            # A failing sink must not stop notification or retention passes.
            pass
        return record

    async def notification_pass(self) -> dict[str, Any]:
        """One bounded pass. Attempted is worker invocations, never deliveries."""
        try:
            batch = await self._notifications.run_once(limit=self._schedule.notification_limit)
        except Exception:
            return self._emit({"task": "notifications", "status": "unavailable", "attention": True})
        return self._emit({
            "task": "notifications", "status": "ok" if batch.queue_available else "unavailable",
            "attempted": batch.attempted, "processing_errors": batch.processing_errors,
            "overdue": batch.overdue,
            # overdue None means the monitor failed, which is not zero overdue.
            "attention": not batch.queue_available or batch.processing_errors > 0 or batch.overdue != 0,
        })

    async def snapshot_pass(self) -> dict[str, Any]:
        try:
            health = asdict(await self._operations.snapshot())
        except Exception:
            return self._emit({"task": "snapshot", "status": "unavailable", "attention": True})
        attention = any(health[name] > 0 for name in (
            "failed_sms", "unknown_sms", "lost_reference_sms", "overdue_sms",
        ))
        return self._emit({"task": "snapshot", "status": "ok", **health, "attention": attention})

    async def purge_pass(self) -> dict[str, Any]:
        """Repeat full bounded passes up to the ceiling; never past it."""
        leads = audits = passes = 0
        more = True
        try:
            while more and passes < self._schedule.purge_max_passes:
                result = await self._operations.purge_expired(limit=self._schedule.purge_limit)
                passes += 1
                leads += result.leads
                audits += result.audits
                more = self._schedule.purge_limit in (result.leads, result.audits)
        except Exception:
            return self._emit({"task": "purge", "status": "unavailable", "leads": leads,
                               "audits": audits, "passes": passes, "attention": True})
        # A full final pass means expired rows may remain: an operator alert.
        return self._emit({"task": "purge", "status": "ok", "leads": leads, "audits": audits,
                           "passes": passes, "ceiling_reached": more, "attention": more})

    async def _loop(self, seconds: float, action: Callable[[], Awaitable[Any]]) -> None:
        while True:
            await action()
            await self._sleep(seconds)

    async def run(self) -> None:
        """Run the enabled loops until cancelled. Passes never overlap themselves."""
        loops = []
        if self._notifications is not None:
            loops.append(self._loop(self._schedule.notification_seconds, self.notification_pass))
        if self._operations is not None:
            loops.append(self._loop(self._schedule.snapshot_seconds, self.snapshot_pass))
            loops.append(self._loop(self._schedule.purge_seconds, self.purge_pass))
        if not loops:
            return
        tasks = [asyncio.create_task(loop) for loop in loops]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
