"""Backend PostgreSQL adapter for clauses 6.2, 7.1 and 8.8.

The host injects a DB-API connection factory (e.g. psycopg); no driver, DSN,
connection or migration is selected at import time. Schema SQL is supplied
separately and is never automatically applied. All queries are parameterised.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Callable
from uuid import uuid4

from app.backend_tools import (
    DeliveryReceipt, OutboxClaim, RecordNotFound, RepositoryConflict,
)
from app.schemas import CreateLeadRequest, SendOwnerSmsRequest, SendOwnerSmsResult, SmsDeliveryStatus
from app.schemas import CreateLeadPayload
from app.owner_sms import SmsDispatchContext


def validate_notification_batch_limit(limit: int) -> None:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("notification batch limit must be an integer from 1 to 100")


class PostgresRepository:
    def __init__(self, connect: Callable[[], Any], business_id: str, *, approved_templates: frozenset[str]) -> None:
        if not business_id.strip():
            raise ValueError("business_id must not be blank")
        self.connect = connect
        self.business_id = business_id
        self.approved_templates = approved_templates

    def _transaction(self, operation: Callable[[Any], Any]) -> Any:
        connection = self.connect()
        try:
            if connection.autocommit:
                raise ValueError("transactional connection required")
            with connection.cursor() as cursor:
                value = operation(cursor)
            connection.commit()
            return value
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    async def create_lead(self, request: CreateLeadRequest) -> str:
        payload = request.payload.model_dump(mode="json")

        def write(cursor: Any) -> str:
            candidate_id = str(uuid4())
            cursor.execute(
                "INSERT INTO leads (lead_id, business_id, idempotency_key, payload) "
                "VALUES (%s, %s, %s, %s::jsonb) "
                "ON CONFLICT (business_id, idempotency_key) DO NOTHING RETURNING lead_id",
                (candidate_id, self.business_id, request.idempotency_key, json.dumps(payload)),
            )
            inserted = cursor.fetchone()
            if inserted:
                return str(inserted[0])
            cursor.execute(
                "SELECT lead_id, payload FROM leads WHERE business_id=%s AND idempotency_key=%s",
                (self.business_id, request.idempotency_key),
            )
            row = cursor.fetchone()
            if row is None:
                raise RecordNotFound()
            stored_payload = json.loads(row[1]) if isinstance(row[1], str) else row[1]
            if stored_payload != payload:
                raise RepositoryConflict()
            return str(row[0])

        # Timeout/cancellation may leave this transaction running. The next
        # invocation reconciles against its durable unique key before writing.
        return await asyncio.to_thread(self._transaction, write)

    async def has_lead(self, lead_id: str) -> bool:
        def read(cursor: Any) -> bool:
            cursor.execute("SELECT 1 FROM leads WHERE business_id=%s AND lead_id::text=%s", (self.business_id, lead_id))
            return cursor.fetchone() is not None
        return await asyncio.to_thread(self._transaction, read)

    async def enqueue_sms(self, request: SendOwnerSmsRequest) -> SendOwnerSmsResult:
        if request.template not in self.approved_templates:
            raise ValueError("unapproved SMS template")

        def write(cursor: Any) -> SendOwnerSmsResult:
            cursor.execute(
                "SELECT lead_id FROM leads WHERE business_id=%s AND lead_id::text=%s FOR KEY SHARE",
                (self.business_id, request.lead_id),
            )
            if cursor.fetchone() is None:
                raise RecordNotFound()
            cursor.execute(
                "INSERT INTO sms_outbox (business_id, lead_id, idempotency_key, template) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT (business_id, idempotency_key) DO NOTHING",
                (self.business_id, request.lead_id, request.idempotency_key, request.template),
            )
            cursor.execute(
                "SELECT lead_id, template, delivery_status, delivered_at FROM sms_outbox "
                "WHERE business_id=%s AND idempotency_key=%s",
                (self.business_id, request.idempotency_key),
            )
            row = cursor.fetchone()
            if row is None:
                raise RecordNotFound()
            if str(row[0]) != request.lead_id or row[1] != request.template:
                raise RepositoryConflict()
            return SendOwnerSmsResult(delivery_status=row[2], delivered_at=row[3])
        return await asyncio.to_thread(self._transaction, write)

    async def due_sms_keys(self, limit: int = 25) -> tuple[str, ...]:
        """Select a bounded business-scoped batch; claim remains the lease authority."""
        validate_notification_batch_limit(limit)

        def read(cursor: Any) -> tuple[str, ...]:
            cursor.execute(
                "SELECT idempotency_key FROM sms_outbox WHERE business_id=%s "
                "AND delivery_status <> 'delivered' AND next_attempt_at <= CURRENT_TIMESTAMP "
                "AND (lease_until IS NULL OR lease_until <= CURRENT_TIMESTAMP) "
                "ORDER BY next_attempt_at, created_at, idempotency_key LIMIT %s",
                (self.business_id, limit),
            )
            return tuple(row[0] for row in cursor.fetchall())
        return await asyncio.to_thread(self._transaction, read)

    async def sms_dispatch_context(self, key: str) -> SmsDispatchContext:
        def read(cursor: Any) -> SmsDispatchContext:
            cursor.execute(
                "SELECT o.lead_id, o.template, l.payload, o.dispatch_started_at, o.provider_message_reference "
                "FROM sms_outbox o JOIN leads l ON l.business_id=o.business_id AND l.lead_id=o.lead_id "
                "WHERE o.business_id=%s AND o.idempotency_key=%s AND l.expires_at > CURRENT_TIMESTAMP",
                (self.business_id, key),
            )
            row = cursor.fetchone()
            if row is None:
                raise RecordNotFound()
            payload = json.loads(row[2]) if isinstance(row[2], str) else row[2]
            return SmsDispatchContext(key, str(row[0]), row[1], CreateLeadPayload.model_validate(payload),
                                      row[3] is not None, row[4])
        return await asyncio.to_thread(self._transaction, read)

    async def reserve_sms_dispatch(self, key: str, lead_id: str, template: str) -> bool:
        if template not in self.approved_templates:
            raise ValueError("unapproved SMS template")

        def write(cursor: Any) -> bool:
            cursor.execute(
                "UPDATE sms_outbox o SET dispatch_started_at=CURRENT_TIMESTAMP "
                "WHERE o.business_id=%s AND o.idempotency_key=%s AND o.lead_id::text=%s AND o.template=%s "
                "AND o.dispatch_started_at IS NULL AND o.provider_message_reference IS NULL "
                "AND o.delivery_status='pending' AND o.lease_until > CURRENT_TIMESTAMP "
                "AND EXISTS (SELECT 1 FROM leads l WHERE l.business_id=o.business_id "
                "AND l.lead_id=o.lead_id AND l.expires_at > CURRENT_TIMESTAMP) RETURNING o.idempotency_key",
                (self.business_id, key, lead_id, template),
            )
            return cursor.fetchone() is not None
        return await asyncio.to_thread(self._transaction, write)

    async def save_sms_reference(self, key: str, reference: str) -> None:
        if not isinstance(reference, str) or not re.fullmatch(r"SM[0-9a-fA-F]{32}", reference):
            raise ValueError("valid Twilio SMS reference required")

        def write(cursor: Any) -> None:
            # Identity can arrive after lease expiry. Preserve it for the same
            # one-use action, but never replace a different provider reference.
            cursor.execute(
                "UPDATE sms_outbox SET provider_message_reference=%s "
                "WHERE business_id=%s AND idempotency_key=%s AND dispatch_started_at IS NOT NULL "
                "AND (provider_message_reference IS NULL OR provider_message_reference=%s) "
                "RETURNING idempotency_key",
                (reference, self.business_id, key, reference),
            )
            if cursor.fetchone() is None:
                raise RepositoryConflict()
        await asyncio.to_thread(self._transaction, write)

    async def claim(self, key: str) -> OutboxClaim | None:
        def write(cursor: Any) -> OutboxClaim | None:
            token = str(uuid4())
            cursor.execute(
                "UPDATE sms_outbox SET attempts=attempts+1, lease_owner=%s, "
                "lease_until=CURRENT_TIMESTAMP + INTERVAL '10 seconds', "
                "outcome_unknown=true WHERE business_id=%s AND idempotency_key=%s "
                "AND delivery_status <> 'delivered' AND next_attempt_at <= CURRENT_TIMESTAMP "
                "AND (lease_until IS NULL OR lease_until <= CURRENT_TIMESTAMP) "
                "RETURNING lead_id, template, attempts",
                (token, self.business_id, key),
            )
            row = cursor.fetchone()
            return OutboxClaim(key, str(row[0]), row[1], row[2], token) if row else None
        return await asyncio.to_thread(self._transaction, write)

    async def finish(self, claim: OutboxClaim, receipt: DeliveryReceipt) -> None:
        def write(cursor: Any) -> None:
            cursor.execute(
                "UPDATE sms_outbox SET delivery_status=%s, delivered_at=%s, "
                "provider_message_reference=COALESCE(%s, provider_message_reference), failure_code=%s, "
                "outcome_unknown=false, lease_until=NULL, lease_owner=NULL, "
                "next_attempt_at=CURRENT_TIMESTAMP + INTERVAL '5 seconds' "
                "WHERE business_id=%s AND idempotency_key=%s AND lease_owner=%s",
                (receipt.status.value, receipt.delivered_at, receipt.provider_reference,
                 "delivery_failed" if receipt.status is SmsDeliveryStatus.FAILED else None,
                 self.business_id, claim.key, claim.token),
            )
        await asyncio.to_thread(self._transaction, write)

    async def release_unknown(self, claim: OutboxClaim) -> None:
        def write(cursor: Any) -> None:
            cursor.execute(
                "UPDATE sms_outbox SET delivery_status='pending', outcome_unknown=true, "
                "failure_code='unknown_outcome', "
                "lease_until=NULL, lease_owner=NULL, "
                "next_attempt_at=CURRENT_TIMESTAMP + INTERVAL '5 seconds' "
                "WHERE business_id=%s AND idempotency_key=%s AND lease_owner=%s",
                (self.business_id, claim.key, claim.token),
            )
        await asyncio.to_thread(self._transaction, write)

    async def overdue_sms(self) -> int:
        """Queue-age monitor; call-end-to-delivery timing needs a live session clock."""
        def read(cursor: Any) -> int:
            cursor.execute(
                "SELECT count(*) FROM sms_outbox WHERE business_id=%s "
                "AND delivery_status <> 'delivered' "
                "AND created_at < CURRENT_TIMESTAMP - INTERVAL '30 seconds'",
                (self.business_id,),
            )
            return int(cursor.fetchone()[0])
        return await asyncio.to_thread(self._transaction, read)

    async def recover_sms_reference(self, key: str, reference: str, operator_id: str) -> None:
        """Attach an independently verified SID without clearing the send marker.

        Host-only: caller must first verify account/routing/body through the
        provider adapter. The attachment and minimal operator audit commit
        atomically. A live lease, existing SID or expired lead blocks recovery.
        """
        if not isinstance(reference, str) or not re.fullmatch(r"SM[0-9a-fA-F]{32}", reference):
            raise ValueError("a provider message SID is required")
        if (not isinstance(operator_id, str) or not operator_id.strip()
                or len(operator_id) > 100 or any(ord(c) < 32 for c in operator_id)):
            raise ValueError("a nonblank operator identifier of at most 100 characters is required")
        def write(cursor: Any) -> None:
            cursor.execute(
                "WITH attached AS (UPDATE sms_outbox o SET provider_message_reference=%s "
                "FROM leads l WHERE o.business_id=%s AND o.idempotency_key=%s "
                "AND o.dispatch_started_at IS NOT NULL AND o.provider_message_reference IS NULL "
                "AND o.delivery_status='pending' "
                "AND (o.lease_until IS NULL OR o.lease_until<=CURRENT_TIMESTAMP) "
                "AND l.business_id=o.business_id AND l.lead_id=o.lead_id "
                "AND l.expires_at>CURRENT_TIMESTAMP RETURNING l.payload->>'session_id' AS session_id) "
                "INSERT INTO tool_audit (business_id,session_id,tool_name,arguments,result,latency_seconds) "
                "SELECT %s,session_id,'operator_sms_recovery',%s::jsonb,%s::jsonb,0 FROM attached RETURNING audit_id",
                (reference, self.business_id, key, self.business_id,
                 json.dumps({"operator_id": operator_id, "idempotency_key": key}),
                 json.dumps({"provider_reference": reference})),
            )
            if cursor.fetchone() is None:
                raise RepositoryConflict()
        await asyncio.to_thread(self._transaction, write)

    async def record(self, session_id: str, tool: str, arguments: dict, result: dict, latency_seconds: float) -> None:
        def write(cursor: Any) -> None:
            cursor.execute(
                "INSERT INTO tool_audit (business_id, session_id, tool_name, arguments, result, latency_seconds) "
                "VALUES (%s, %s, %s, %s::jsonb, %s::jsonb, %s)",
                (self.business_id, session_id, tool, json.dumps(arguments), json.dumps(result), latency_seconds),
            )
        await asyncio.to_thread(self._transaction, write)
