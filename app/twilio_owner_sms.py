# Layer: backend Twilio SMS provider adapter. Implements ARCHITECTURE.md
# clauses 6.2, 7.1, 8.8 and 9: bounded sends, durable identity, reconciliation.
"""Explicit SDK transport and one-use dispatch; no provider is selected on import."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from typing import Any, Callable

from twilio.http.async_http_client import AsyncTwilioHttpClient

from app.backend_tools import DeliveryReceipt, RepositoryConflict
from app.owner_sms import OwnerSmsConfig, SmsDispatchRepository, render_owner_sms
from app.schemas import SmsDeliveryStatus


class SmsOutcomeUnknown(Exception):
    """No authoritative absent/delivered outcome; never an instruction to resend."""


class TwilioSmsTransport:
    def __init__(self, client: Any) -> None:
        self._validate(client)
        self._client = client

    @staticmethod
    def _validate(client: Any) -> None:
        # With no pooled/retrying session, this installed SDK submits exactly one
        # HTTP request. The host owns this explicit client and its credentials.
        http = getattr(client, "http_client", None)
        if (type(http) is not AsyncTwilioHttpClient or http.session is not None
                or http.timeout is None or not 0 < http.timeout <= 3):
            raise ValueError("explicit non-pooling async Twilio transport with timeout <= 3s required")

    async def create(self, *, to: str, from_: str, body: str) -> Any:
        self._validate(self._client)
        # The installed SDK forwards timeout=None on this operation. Enforce
        # the configured deadline here as well as the enclosing worker budget.
        async with asyncio.timeout(self._client.http_client.timeout):
            return await self._client.messages.create_async(to=to, from_=from_, body=body)

    async def fetch(self, reference: str) -> Any:
        self._validate(self._client)
        async with asyncio.timeout(self._client.http_client.timeout):
            return await self._client.messages(reference).fetch_async()


class TwilioOwnerSmsProvider:
    def __init__(self, repository: SmsDispatchRepository, transport: TwilioSmsTransport, *,
                 config: OwnerSmsConfig, account_sid: str,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        if not isinstance(account_sid, str) or not re.fullmatch(r"AC[0-9a-fA-F]{32}", account_sid):
            raise ValueError("explicit Twilio account SID required")
        self._repository, self._transport = repository, transport
        self._config, self._account_sid, self._clock = config, account_sid, clock

    def _identity(self, message: Any, *, reference: str | None = None) -> str:
        sid = getattr(message, "sid", None)
        if (not isinstance(sid, str) or not re.fullmatch(r"SM[0-9a-fA-F]{32}", sid)
                or (reference is not None and sid != reference)
                or getattr(message, "account_sid", None) != self._account_sid
                or getattr(message, "to", None) != self._config.owner_phone.get_secret_value()
                or getattr(message, "from_", None) != self._config.sender_phone.get_secret_value()
                or getattr(message, "direction", None) != "outbound-api"):
            raise SmsOutcomeUnknown() from None
        return sid

    def _receipt(self, message: Any, reference: str) -> DeliveryReceipt:
        status = getattr(message, "status", None)
        if status == "delivered":
            # The REST resource exposes date_sent/date_updated, not an exact
            # delivery timestamp. Record when delivery was observed, not sent.
            observed = self._clock()
            if not isinstance(observed, datetime) or observed.tzinfo is None or observed.utcoffset() is None:
                raise SmsOutcomeUnknown() from None
            return DeliveryReceipt(SmsDeliveryStatus.DELIVERED, observed, reference)
        if status in {"failed", "undelivered", "canceled"}:
            return DeliveryReceipt(SmsDeliveryStatus.FAILED, provider_reference=reference)
        if status in {"accepted", "scheduled", "queued", "sending", "sent"}:
            return DeliveryReceipt(SmsDeliveryStatus.PENDING, provider_reference=reference)
        raise SmsOutcomeUnknown() from None

    async def lookup(self, idempotency_key: str) -> DeliveryReceipt | None:
        context = await self._repository.sms_dispatch_context(idempotency_key)
        if context.key != idempotency_key:
            raise RepositoryConflict()
        if context.provider_reference is None:
            if context.dispatch_started:
                raise SmsOutcomeUnknown() from None
            # The committed marker is mandatory before any request through this
            # adapter, so no marker/reference is authoritative local absence.
            return None
        if not isinstance(context.provider_reference, str) or not re.fullmatch(r"SM[0-9a-fA-F]{32}", context.provider_reference):
            raise SmsOutcomeUnknown() from None
        try:
            async with asyncio.timeout(3):
                message = await self._transport.fetch(context.provider_reference)
        except Exception:
            raise SmsOutcomeUnknown() from None
        reference = self._identity(message, reference=context.provider_reference)
        return self._receipt(message, reference)

    async def send(self, lead_id: str, template: str, idempotency_key: str) -> DeliveryReceipt:
        context = await self._repository.sms_dispatch_context(idempotency_key)
        if context.key != idempotency_key or context.lead_id != lead_id or context.template != template:
            raise RepositoryConflict()
        body = render_owner_sms(self._config, context)
        if context.provider_reference is not None:
            # Even a definite failed receipt is never automatically resubmitted.
            # A separately approved new business action would need a new key.
            receipt = await self.lookup(idempotency_key)
            if receipt is None:
                raise SmsOutcomeUnknown() from None
            return receipt
        if context.dispatch_started or not await self._repository.reserve_sms_dispatch(idempotency_key, lead_id, template):
            raise SmsOutcomeUnknown() from None
        try:
            async with asyncio.timeout(3):
                message = await self._transport.create(
                    to=self._config.owner_phone.get_secret_value(),
                    from_=self._config.sender_phone.get_secret_value(), body=body,
                )
        except Exception:
            raise SmsOutcomeUnknown() from None
        reference = self._identity(message)
        # Persist identity even for an unknown status, so later lookup can recover.
        await self._repository.save_sms_reference(idempotency_key, reference)
        return self._receipt(message, reference)

    async def recover_unknown(self, idempotency_key: str, reference: str, *, operator_id: str) -> DeliveryReceipt:
        """Operator-only, explicitly approved provider GET; never sends an SMS.

        A lost-SID candidate must match account, route, direction and the exact
        current approved body including the durable lead UUID. Do not expose
        this method to the model/caller. An uncertain match leaves state intact.
        """
        if (not isinstance(reference, str) or not re.fullmatch(r"SM[0-9a-fA-F]{32}", reference)
                or not isinstance(operator_id, str) or not operator_id.strip()
                or len(operator_id) > 100 or any(ord(c) < 32 for c in operator_id)):
            raise ValueError("valid explicit reference and operator identifier required")
        context = await self._repository.sms_dispatch_context(idempotency_key)
        if (context.key != idempotency_key or not context.dispatch_started
                or context.provider_reference is not None):
            raise RepositoryConflict()
        expected_body = render_owner_sms(self._config, context)
        try:
            async with asyncio.timeout(3):
                message = await self._transport.fetch(reference)
        except Exception:
            raise SmsOutcomeUnknown() from None
        self._identity(message, reference=reference)
        if getattr(message, "body", None) != expected_body:
            raise SmsOutcomeUnknown() from None
        receipt = self._receipt(message, reference)
        await self._repository.recover_sms_reference(idempotency_key, reference, operator_id)
        # Normal fenced worker processing will persist the delivery receipt.
        # This return value alone does not mark the outbox delivered.
        return receipt
