"""DB-API transaction tests; these do NOT prove PostgreSQL runtime compatibility."""

import unittest
from unittest.mock import MagicMock

from app.backend_tools import DeliveryReceipt, OutboxClaim, RecordNotFound, RepositoryConflict
from app.postgres_repository import PostgresRepository
from app.schemas import CreateLeadRequest, SendOwnerSmsRequest, SmsDeliveryStatus
from test_backend_tools import lead_arguments


class PostgresRepositoryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.connection.autocommit = False
        self.cursor = self.connection.cursor.return_value.__enter__.return_value
        self.repo = PostgresRepository(lambda: self.connection, "business-1",
                                       approved_templates=frozenset({"owner_lead"}))

    async def test_success_only_after_commit_and_close(self):
        self.cursor.fetchone.return_value = ("lead-id",)
        result = await self.repo.create_lead(CreateLeadRequest.model_validate(lead_arguments()))
        self.assertEqual(result, "lead-id")
        self.connection.commit.assert_called_once()
        self.connection.close.assert_called_once()
        self.connection.rollback.assert_not_called()
        sql, arguments = self.cursor.execute.call_args.args
        self.assertIn("ON CONFLICT (business_id, idempotency_key)", sql)
        self.assertNotIn("Tap dripping", sql)
        self.assertIn("Tap dripping", arguments[-1])

    async def test_recovery_attachment_and_operator_audit_share_transaction(self):
        self.cursor.fetchone.return_value = (1,)
        reference = "SM" + "a" * 32
        await self.repo.recover_sms_reference("key", reference, "operator")
        sql, args = self.cursor.execute.call_args.args
        self.assertIn("INSERT INTO tool_audit", sql)
        self.assertIn("o.provider_message_reference IS NULL", sql)
        self.assertIn("o.lease_until<=CURRENT_TIMESTAMP", sql)
        self.assertIn("l.expires_at>CURRENT_TIMESTAMP", sql)
        self.assertEqual(args[:4], (reference, "business-1", "key", "business-1"))
        self.connection.commit.assert_called_once()

    async def test_recovery_conflict_rolls_back_without_audit_success(self):
        self.cursor.fetchone.return_value = None
        with self.assertRaises(RepositoryConflict):
            await self.repo.recover_sms_reference("key", "SM" + "a" * 32, "operator")
        self.connection.rollback.assert_called_once()
        self.connection.commit.assert_not_called()

    async def test_recovery_bad_inputs_do_not_open_connection(self):
        for reference, operator in (("bad", "operator"), ("SM" + "a" * 32, ""), ("SM" + "a" * 32, "x\n")):
            with self.assertRaises(ValueError):
                await self.repo.recover_sms_reference("key", reference, operator)
        self.connection.cursor.assert_not_called()

    async def test_recovery_commit_failure_never_reports_attachment_success(self):
        self.cursor.fetchone.return_value = (1,)
        self.connection.commit.side_effect = RuntimeError("commit failed")
        with self.assertRaises(RuntimeError):
            await self.repo.recover_sms_reference("key", "SM" + "a" * 32, "operator")
        self.connection.rollback.assert_called_once()

    async def test_duplicate_key_returns_previous_committed_identity(self):
        request = CreateLeadRequest.model_validate(lead_arguments())
        self.cursor.fetchone.side_effect = [None, ("existing", request.payload.model_dump(mode="json"))]
        self.assertEqual(await self.repo.create_lead(request), "existing")
        self.connection.commit.assert_called_once()

    async def test_duplicate_key_conflict_rolls_back(self):
        self.cursor.fetchone.side_effect = [None, ("existing", {})]
        with self.assertRaises(RepositoryConflict):
            await self.repo.create_lead(CreateLeadRequest.model_validate(lead_arguments()))
        self.connection.rollback.assert_called_once()
        self.connection.commit.assert_not_called()

    async def test_commit_failure_never_reports_success(self):
        self.cursor.fetchone.return_value = ("lead-id",)
        self.connection.commit.side_effect = RuntimeError("commit failure")
        with self.assertRaises(RuntimeError):
            await self.repo.create_lead(CreateLeadRequest.model_validate(lead_arguments()))
        self.connection.rollback.assert_called_once()
        self.connection.close.assert_called_once()

    async def test_autocommit_is_rejected(self):
        self.connection.autocommit = True
        with self.assertRaises(ValueError):
            await self.repo.has_lead("lead")
        self.connection.close.assert_called_once()

    async def test_missing_lead_does_not_enqueue(self):
        self.cursor.fetchone.return_value = None
        with self.assertRaises(RecordNotFound):
            await self.repo.enqueue_sms(SendOwnerSmsRequest(lead_id="missing", template="owner_lead", idempotency_key="sms"))
        self.assertEqual(self.cursor.execute.call_count, 1)
        self.connection.rollback.assert_called_once()

    async def test_pending_is_returned_after_durable_enqueue(self):
        self.cursor.fetchone.side_effect = [("lead",), ("lead", "owner_lead", "pending", None)]
        result = await self.repo.enqueue_sms(SendOwnerSmsRequest(lead_id="lead", template="owner_lead", idempotency_key="sms"))
        self.assertIs(result.delivery_status, SmsDeliveryStatus.PENDING)
        self.assertIsNone(result.delivered_at)
        self.connection.commit.assert_called_once()

    async def test_unapproved_template_never_touches_database(self):
        with self.assertRaises(ValueError):
            await self.repo.enqueue_sms(SendOwnerSmsRequest(lead_id="lead", template="unknown", idempotency_key="sms"))
        self.connection.cursor.assert_not_called()

    async def test_sms_key_conflict_rolls_back(self):
        self.cursor.fetchone.side_effect = [("lead",), ("different", "owner_lead", "pending", None)]
        with self.assertRaises(RepositoryConflict):
            await self.repo.enqueue_sms(SendOwnerSmsRequest(lead_id="lead", template="owner_lead", idempotency_key="sms"))
        self.connection.rollback.assert_called_once()

    async def test_claim_commits_unknown_outcome_before_provider_action(self):
        self.cursor.fetchone.return_value = ("lead", "owner_lead", 2)
        claim = await self.repo.claim("sms")
        self.assertEqual(claim.attempts, 2)
        sql, parameters = self.cursor.execute.call_args.args
        self.assertIn("outcome_unknown=true", sql)
        self.assertIn("lease_until <= CURRENT_TIMESTAMP", sql)
        self.assertEqual(parameters[1:], ("business-1", "sms"))
        self.connection.commit.assert_called_once()

    async def test_stale_worker_cannot_change_new_worker_claim(self):
        claim = OutboxClaim("sms", "lead", "owner_lead", 1, "old-token")
        await self.repo.finish(claim, DeliveryReceipt(SmsDeliveryStatus.PENDING))
        sql, parameters = self.cursor.execute.call_args.args
        self.assertIn("lease_owner=%s", sql)
        self.assertEqual(parameters[-1], "old-token")

    async def test_overdue_monitor_uses_business_scope_and_pending_age(self):
        self.cursor.fetchone.return_value = (2,)
        self.assertEqual(await self.repo.overdue_sms(), 2)
        sql, parameters = self.cursor.execute.call_args.args
        self.assertIn("30 seconds", sql)
        self.assertEqual(parameters, ("business-1",))

    async def test_due_selection_is_scoped_bounded_and_respects_retries_and_leases(self):
        self.cursor.fetchall.return_value = [("due-one",), ("due-two",)]
        self.assertEqual(await self.repo.due_sms_keys(2), ("due-one", "due-two"))
        sql, parameters = self.cursor.execute.call_args.args
        self.assertIn("business_id=%s", sql)
        self.assertIn("delivery_status <> 'delivered'", sql)
        self.assertIn("next_attempt_at <= CURRENT_TIMESTAMP", sql)
        self.assertIn("lease_until <= CURRENT_TIMESTAMP", sql)
        self.assertIn("ORDER BY next_attempt_at, created_at, idempotency_key LIMIT %s", sql)
        self.assertEqual(parameters, ("business-1", 2))
        self.connection.commit.assert_called_once()
        self.connection.close.assert_called_once()

    async def test_invalid_notification_limits_fail_before_database_connection(self):
        for limit in (0, -1, 101, True, 2.5, "25", None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                await self.repo.due_sms_keys(limit)
        self.connection.cursor.assert_not_called()

    async def test_sms_context_reads_scoped_unexpired_lead_and_validates_payload(self):
        from datetime import datetime, timezone
        payload = lead_arguments()["payload"]
        self.cursor.fetchone.return_value = ("lead", "owner_lead", payload, datetime.now(timezone.utc), "SM" + "2" * 32)
        context = await self.repo.sms_dispatch_context("sms")
        self.assertEqual(context.payload.raw_problem_text, payload["raw_problem_text"])
        self.assertTrue(context.dispatch_started)
        sql, parameters = self.cursor.execute.call_args.args
        self.assertIn("l.business_id=o.business_id", sql)
        self.assertIn("l.expires_at > CURRENT_TIMESTAMP", sql)
        self.assertEqual(parameters, ("business-1", "sms"))
        self.connection.commit.assert_called_once()

    async def test_missing_sms_context_rolls_back(self):
        self.cursor.fetchone.return_value = None
        with self.assertRaises(RecordNotFound):
            await self.repo.sms_dispatch_context("other-key")
        self.connection.rollback.assert_called_once()

    async def test_sms_dispatch_reservation_commits_one_use_marker_under_active_lease(self):
        self.cursor.fetchone.return_value = ("sms",)
        self.assertTrue(await self.repo.reserve_sms_dispatch("sms", "lead", "owner_lead"))
        sql, parameters = self.cursor.execute.call_args.args
        self.assertIn("dispatch_started_at IS NULL", sql)
        self.assertIn("provider_message_reference IS NULL", sql)
        self.assertIn("o.lease_until > CURRENT_TIMESTAMP", sql)
        self.assertIn("l.expires_at > CURRENT_TIMESTAMP", sql)
        self.assertEqual(parameters, ("business-1", "sms", "lead", "owner_lead"))
        self.connection.commit.assert_called_once()

    async def test_denied_reservation_and_unapproved_template_never_grant_send(self):
        self.cursor.fetchone.return_value = None
        self.assertFalse(await self.repo.reserve_sms_dispatch("sms", "lead", "owner_lead"))
        with self.assertRaises(ValueError):
            await self.repo.reserve_sms_dispatch("sms", "lead", "unapproved")
        self.cursor.execute.assert_called_once()

    async def test_sms_reference_can_arrive_late_but_cannot_replace_different_sid(self):
        reference = "SM" + "2" * 32
        self.cursor.fetchone.return_value = ("sms",)
        await self.repo.save_sms_reference("sms", reference)
        sql, parameters = self.cursor.execute.call_args.args
        self.assertIn("dispatch_started_at IS NOT NULL", sql)
        self.assertIn("provider_message_reference=%s", sql)
        self.assertNotIn("lease_owner", sql)
        self.assertEqual(parameters, (reference, "business-1", "sms", reference))
        self.cursor.fetchone.return_value = None
        with self.assertRaises(RepositoryConflict):
            await self.repo.save_sms_reference("sms", reference)

    async def test_bad_reference_fails_before_io(self):
        with self.assertRaises(ValueError):
            await self.repo.save_sms_reference("sms", "fake-private-bad")
        self.connection.cursor.assert_not_called()

    async def test_worker_completion_without_reference_preserves_late_saved_sid(self):
        await self.repo.finish(OutboxClaim("sms", "lead", "owner_lead", 2, "token"),
                               DeliveryReceipt(SmsDeliveryStatus.PENDING))
        self.assertIn("provider_message_reference=COALESCE(%s, provider_message_reference)",
                      self.cursor.execute.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
