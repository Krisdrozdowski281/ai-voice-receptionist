"""Operator controls: fake DB-API tests; real SQL coverage is separate."""
import asyncio
import unittest
from unittest.mock import MagicMock

from app.pilot_operations import PilotOperations, PilotHealth, PurgeResult
from app.postgres_repository import PostgresRepository


class PilotOperationsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.connection.autocommit = False
        self.cursor = self.connection.cursor.return_value.__enter__.return_value
        self.repository = PostgresRepository(lambda: self.connection, "business", approved_templates=frozenset())
        self.operations = PilotOperations(self.repository)

    async def test_no_implicit_work(self):
        self.connection.cursor.assert_not_called()

    async def test_snapshot_contains_counts_only_and_scopes_every_table(self):
        self.cursor.fetchone.return_value = (1, 2, 3, 4, 5, 6, 7, 40.5)
        self.assertEqual(await self.operations.snapshot(), PilotHealth(1, 2, 3, 4, 5, 6, 7, 40.5))
        sql, args = self.cursor.execute.call_args.args
        self.assertEqual(args, ("business",) * 3)
        self.assertIn("dispatch_started_at IS NOT NULL AND provider_message_reference IS NULL", sql)
        self.connection.commit.assert_called_once()

    async def test_monitor_failure_is_not_reported_as_zero(self):
        self.cursor.execute.side_effect = RuntimeError("unavailable")
        with self.assertRaises(RuntimeError):
            await self.operations.snapshot()
        self.connection.rollback.assert_called_once()
        self.connection.close.assert_called_once()

    async def test_purge_is_bounded_scoped_and_atomic(self):
        self.cursor.fetchone.side_effect = [(2,), (3,)]
        self.assertEqual(await self.operations.purge_expired(limit=7), PurgeResult(2, 3))
        for call in self.cursor.execute.call_args_list:
            sql, args = call.args
            self.assertEqual(args, ("business", 7, "business"))
            self.assertIn("expires_at<=CURRENT_TIMESTAMP", sql)
            self.assertIn("FOR UPDATE SKIP LOCKED", sql)
        self.connection.commit.assert_called_once()

    async def test_invalid_limits_never_open_connection(self):
        for limit in (True, 0, -1, 1001, 2.5, "10", None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                await self.operations.purge_expired(limit=limit)
        self.connection.cursor.assert_not_called()

    async def test_second_purge_failure_rolls_back_both_tables(self):
        self.cursor.fetchone.return_value = (1,)
        self.cursor.execute.side_effect = [None, RuntimeError("audit delete failed")]
        with self.assertRaises(RuntimeError):
            await self.operations.purge_expired()
        self.connection.commit.assert_not_called()
        self.connection.rollback.assert_called_once()

    async def test_commit_failure_never_reports_purge_success(self):
        self.cursor.fetchone.return_value = (1,)
        self.connection.commit.side_effect = RuntimeError("commit failed")
        with self.assertRaises(RuntimeError):
            await self.operations.purge_expired()
        self.connection.rollback.assert_called_once()

    async def test_delete_lead_uses_only_selected_business_and_uuid(self):
        self.cursor.fetchone.return_value = (1,)
        lead = "00000000-0000-0000-0000-000000000001"
        self.assertTrue(await self.operations.delete_lead(lead))
        sql, args = self.cursor.execute.call_args.args
        self.assertEqual(args, ("business", lead, "business"))
        self.assertIn("session_id IN (SELECT session_id FROM deleted)", sql)

    async def test_missing_lead_does_not_claim_deletion(self):
        self.cursor.fetchone.return_value = (0,)
        self.assertFalse(await self.operations.delete_lead("00000000-0000-0000-0000-000000000001"))

    async def test_bad_lead_identifiers_never_open_connection(self):
        for value in ("", "' OR TRUE", None, 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                await self.operations.delete_lead(value)
        self.connection.cursor.assert_not_called()

    async def test_cancelled_transaction_rolls_back_and_closes(self):
        self.cursor.execute.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.operations.purge_expired()
        self.connection.rollback.assert_called_once()
        self.connection.close.assert_called_once()
