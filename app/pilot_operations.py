"""Operator-only pilot data controls. No endpoint, scheduler or implicit I/O.

The host supplies the same transactional, business-scoped repository used by
the pilot. Methods must not be exposed as voice tools. Production deletion and
scheduling require explicit owner/host authorization. Counts contain no PII.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from uuid import UUID

from app.postgres_repository import PostgresRepository


@dataclass(frozen=True)
class PilotHealth:
    expired_leads: int
    expired_audits: int
    pending_sms: int
    failed_sms: int
    unknown_sms: int
    lost_reference_sms: int
    overdue_sms: int
    oldest_pending_seconds: float


@dataclass(frozen=True)
class PurgeResult:
    leads: int
    audits: int


def _limit(limit: int) -> None:
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("operation limit must be an integer from 1 to 1000")


class PilotOperations:
    def __init__(self, repository: PostgresRepository) -> None:
        self._repository = repository

    async def snapshot(self) -> PilotHealth:
        """Read one aggregate snapshot; exceptions mean unavailable, never healthy."""
        def read(cursor):
            cursor.execute(
                "SELECT "
                "(SELECT count(*) FROM leads WHERE business_id=%s AND expires_at<=CURRENT_TIMESTAMP), "
                "(SELECT count(*) FROM tool_audit WHERE business_id=%s AND expires_at<=CURRENT_TIMESTAMP), "
                "count(*) FILTER (WHERE delivery_status='pending'), "
                "count(*) FILTER (WHERE delivery_status='failed'), "
                "count(*) FILTER (WHERE outcome_unknown), "
                "count(*) FILTER (WHERE dispatch_started_at IS NOT NULL AND provider_message_reference IS NULL), "
                "count(*) FILTER (WHERE delivery_status<>'delivered' AND created_at<CURRENT_TIMESTAMP-INTERVAL '30 seconds'), "
                "COALESCE(max(GREATEST(0, EXTRACT(EPOCH FROM CURRENT_TIMESTAMP-created_at))) "
                "FILTER (WHERE delivery_status='pending'),0) "
                "FROM sms_outbox WHERE business_id=%s",
                (self._repository.business_id,) * 3,
            )
            row = cursor.fetchone()
            return PilotHealth(*(int(value) for value in row[:7]), float(row[7]))
        return await asyncio.to_thread(self._repository._transaction, read)

    async def purge_expired(self, *, limit: int = 100) -> PurgeResult:
        """One bounded pass per table; lead deletion cascades its outbox.

        Uses the existing six-month expires_at policy, not a caller cutoff.
        SKIP LOCKED avoids deleting a lead currently held by another transaction.
        A scheduler must explicitly repeat successful passes and monitor failures.
        """
        _limit(limit)
        def write(cursor):
            counts = []
            for table, identity in (("leads", "lead_id"), ("tool_audit", "audit_id")):
                # Identifiers are fixed program constants; all values parameterized.
                cursor.execute(
                    f"WITH candidates AS (SELECT {identity} FROM {table} "
                    "WHERE business_id=%s AND expires_at<=CURRENT_TIMESTAMP "
                    f"ORDER BY expires_at,{identity} LIMIT %s FOR UPDATE SKIP LOCKED), "
                    f"deleted AS (DELETE FROM {table} WHERE business_id=%s AND {identity} "
                    f"IN (SELECT {identity} FROM candidates) RETURNING {identity}) SELECT count(*) FROM deleted",
                    (self._repository.business_id, limit, self._repository.business_id),
                )
                counts.append(int(cursor.fetchone()[0]))
            return PurgeResult(*counts)
        return await asyncio.to_thread(self._repository._transaction, write)

    async def delete_lead(self, lead_id: str) -> bool:
        """Delete an explicitly selected lead and its session audits atomically.

        This is a server-side operator action, never a caller-accessible tool.
        Existing session audit rows are deleted only when the matching lead is
        found in this business; a foreign/missing ID cannot select any audit.
        """
        try:
            canonical = str(UUID(lead_id))
        except (ValueError, TypeError, AttributeError):
            raise ValueError("a lead UUID is required") from None
        def write(cursor):
            cursor.execute(
                "WITH deleted AS (DELETE FROM leads WHERE business_id=%s AND lead_id=%s "
                "RETURNING payload->>'session_id' AS session_id), "
                "audits AS (DELETE FROM tool_audit WHERE business_id=%s "
                "AND session_id IN (SELECT session_id FROM deleted) RETURNING audit_id) "
                "SELECT count(*) FROM deleted",
                (self._repository.business_id, canonical, self._repository.business_id),
            )
            return int(cursor.fetchone()[0]) == 1
        return await asyncio.to_thread(self._repository._transaction, write)
