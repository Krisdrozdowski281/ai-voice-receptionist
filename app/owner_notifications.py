# Layer: backend notification processing. Implements ARCHITECTURE.md clauses
# 6.2, 7.1 and 8.8: durable queue ownership and reconciliation before retries.
"""Explicit bounded worker passes; no background scheduling or provider setup."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import islice
from typing import Protocol

from app.backend_tools import OutboxRepository, OutboxWorker, SmsProvider
from app.postgres_repository import validate_notification_batch_limit


class NotificationQueue(OutboxRepository, Protocol):
    async def due_sms_keys(self, limit: int = 25) -> tuple[str, ...]: ...
    async def overdue_sms(self) -> int: ...


@dataclass(frozen=True)
class NotificationBatch:
    """Attempted counts worker invocations, never messages sent or delivered."""

    queue_available: bool
    attempted: int = 0
    processing_errors: int = 0
    overdue: int | None = None


class OwnerNotificationService:
    def __init__(self, repository: NotificationQueue, provider: SmsProvider) -> None:
        self.repository = repository
        self.worker = OutboxWorker(repository, provider)

    async def run_once(self, *, limit: int = 25) -> NotificationBatch:
        """Host-triggered pass; the host must separately authorize any live provider.

        Selection is advisory: competing workers still acquire leases in claim.
        Failed selection sends nothing. An individual processing failure does
        not starve later keys. Unknown provider outcomes retain existing worker
        reconciliation semantics. Overdue measures queue age, not call-end SLA.
        """
        validate_notification_batch_limit(limit)
        try:
            keys = await self.repository.due_sms_keys(limit)
            # Defensive bounds/deduplication even for an injected queue adapter.
            keys = tuple(dict.fromkeys(islice(keys, limit)))
        except Exception:
            return NotificationBatch(queue_available=False)
        attempted = errors = 0
        for key in keys:
            attempted += 1
            try:
                await self.worker.deliver(key)
            except Exception:
                errors += 1
        try:
            overdue = await self.repository.overdue_sms()
        except Exception:
            overdue = None
        return NotificationBatch(True, attempted, errors, overdue)
