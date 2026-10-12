"""Opt-in SQL integration checks against a disposable project test container.

Set VOICE_STAGE2_TEST_CONTAINER=voice-receptionist-stage2-test only after
starting the documented isolated tmpfs container. No live database is used.
"""

import json
import os
from pathlib import Path
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

from test_backend_tools import lead_arguments


CONTAINER = os.environ.get("VOICE_STAGE2_TEST_CONTAINER")


@unittest.skipUnless(CONTAINER, "disposable PostgreSQL test container not selected")
class PostgresIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if CONTAINER != "voice-receptionist-stage2-test":
            raise RuntimeError("unexpected test container; refusing database writes")
        info = json.loads(subprocess.check_output(["docker", "inspect", CONTAINER], text=True))[0]
        if info["HostConfig"]["NetworkMode"] != "none" or "/tmp" not in info["HostConfig"].get("Tmpfs", {}):
            raise RuntimeError("test instance must have no network and temporary storage")
        cls.query("DROP TABLE IF EXISTS tool_audit, sms_outbox, leads;")
        cls.query(Path(__file__).resolve().parents[1].joinpath("app/stage2_schema.sql").read_text(encoding="utf-8"))

    @classmethod
    def query(cls, sql):
        completed = subprocess.run([
            "docker", "exec", "-i", CONTAINER, "psql", "-h", "/tmp", "-U", "postgres",
            "-d", "postgres", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1",
        ], input=sql, text=True, capture_output=True)
        if completed.returncode:
            raise AssertionError(completed.stderr)
        return completed.stdout.strip()

    def lead_sql(self, payload=None):
        payload = json.dumps(payload if payload is not None else lead_arguments()["payload"]).replace("'", "''")
        return (
            "INSERT INTO leads (lead_id,business_id,idempotency_key,payload) VALUES "
            "('00000000-0000-0000-0000-000000000001','business','key','" + payload + "'::jsonb);"
        )

    def test_required_payload_fields_are_enforced(self):
        result = self.query("""
            BEGIN;
            DO $$ BEGIN
              BEGIN
                INSERT INTO leads VALUES ('00000000-0000-0000-0000-000000000001','business','key','{}');
                RAISE EXCEPTION 'incomplete payload was accepted';
              EXCEPTION WHEN check_violation THEN NULL; END;
            END $$;
            SELECT 'validated';
            ROLLBACK;
        """)
        self.assertEqual(result, "validated")

    def test_emergency_lead_can_persist_explicitly_unresolved_address(self):
        payload = lead_arguments()["payload"]
        payload.update(postcode_normalised=None, address_text=None, address_uprn=None,
                       address_match_status="not_found", address_confirmation_status="pending",
                       safety_status="emergency")
        result = self.query("BEGIN;" + self.lead_sql(payload) + """
            SELECT payload->'postcode_normalised',payload->'address_text' FROM leads;
            ROLLBACK;
        """)
        self.assertEqual(result, "null|null")

    def test_unique_action_key_and_raw_text(self):
        result = self.query("BEGIN;" + self.lead_sql() + """
            INSERT INTO leads (lead_id,business_id,idempotency_key,payload)
            SELECT '00000000-0000-0000-0000-000000000002','business','key',payload FROM leads
            ON CONFLICT (business_id,idempotency_key) DO NOTHING;
            SELECT count(*),min(encode(convert_to(payload->>'raw_problem_text','UTF8'),'hex')) FROM leads;
            ROLLBACK;
        """)
        self.assertEqual(result, "1|" + "  Tap dripping  ".encode().hex())

    def test_committed_records_survive_new_connection(self):
        self.query(self.lead_sql() + """
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
            VALUES ('business','sms','00000000-0000-0000-0000-000000000001','owner');
        """)
        try:
            self.assertEqual(self.query("SELECT count(*) FROM sms_outbox"), "1")
        finally:
            self.query("DELETE FROM leads WHERE business_id='business';")

    def test_concurrent_claims_only_increment_once(self):
        self.query(self.lead_sql() + """
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
            VALUES ('business','sms','00000000-0000-0000-0000-000000000001','owner');
        """)
        sql = """
            BEGIN;
            UPDATE sms_outbox SET attempts=attempts+1,
              lease_owner='00000000-0000-0000-0000-000000000003',
              lease_until=CURRENT_TIMESTAMP + INTERVAL '10 seconds', outcome_unknown=true
              WHERE business_id='business' AND idempotency_key='sms'
              AND (lease_until IS NULL OR lease_until <= CURRENT_TIMESTAMP);
            SELECT pg_sleep(0.1);
            COMMIT;
        """
        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = [executor.submit(self.query, sql) for _ in range(2)]
                for future in futures:
                    future.result()
            self.assertEqual(self.query("SELECT attempts FROM sms_outbox"), "1")
        finally:
            self.query("DELETE FROM leads WHERE business_id='business';")

    def test_outbox_requires_committed_lead_identity(self):
        result = self.query("""
            BEGIN;
            DO $$ BEGIN
              BEGIN
                INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
                VALUES ('business','sms','00000000-0000-0000-0000-000000000001','owner');
                RAISE EXCEPTION 'orphan outbox row was accepted';
              EXCEPTION WHEN foreign_key_violation THEN NULL; END;
            END $$;
            SELECT 'validated';
            ROLLBACK;
        """)
        self.assertEqual(result, "validated")

    def test_lease_claim_is_exclusive_and_unknown(self):
        result = self.query("BEGIN;" + self.lead_sql() + """
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
            VALUES ('business','sms','00000000-0000-0000-0000-000000000001','owner');
            UPDATE sms_outbox SET attempts=attempts+1,
              lease_owner='00000000-0000-0000-0000-000000000003',
              lease_until=CURRENT_TIMESTAMP + INTERVAL '10 seconds', outcome_unknown=true
              WHERE business_id='business' AND idempotency_key='sms'
              AND delivery_status <> 'delivered' AND next_attempt_at <= CURRENT_TIMESTAMP
              AND (lease_until IS NULL OR lease_until <= CURRENT_TIMESTAMP);
            UPDATE sms_outbox SET attempts=attempts+1 WHERE business_id='business'
              AND idempotency_key='sms' AND (lease_until IS NULL OR lease_until <= CURRENT_TIMESTAMP);
            SELECT attempts,outcome_unknown,delivery_status FROM sms_outbox;
            ROLLBACK;
        """)
        self.assertEqual(result, "1|t|pending")

    def test_delivered_timestamp_constraint(self):
        result = self.query("BEGIN;" + self.lead_sql() + """
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
            VALUES ('business','sms','00000000-0000-0000-0000-000000000001','owner');
            DO $$ BEGIN
              BEGIN
                UPDATE sms_outbox SET delivery_status='delivered';
                RAISE EXCEPTION 'unconfirmed delivery was accepted';
              EXCEPTION WHEN check_violation THEN NULL; END;
            END $$;
            SELECT delivery_status FROM sms_outbox;
            ROLLBACK;
        """)
        self.assertEqual(result, "pending")

    def test_due_selection_excludes_other_businesses_future_work_leases_and_delivered(self):
        # Extract the exact production SELECT using a DB-API spy, then execute
        # that same statement on the disposable engine with fixed test values.
        import asyncio
        from unittest.mock import MagicMock
        from app.postgres_repository import PostgresRepository

        connection = MagicMock()
        connection.autocommit = False
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = []
        asyncio.run(PostgresRepository(lambda: connection, "business",
                    approved_templates=frozenset()).due_sms_keys(10))
        sql, parameters = cursor.execute.call_args.args
        self.assertEqual(parameters, ("business", 10))
        sql = sql.replace("%s", "'business'", 1).replace("%s", "10", 1)
        result = self.query("BEGIN;" + self.lead_sql() + """
            INSERT INTO leads (lead_id,business_id,idempotency_key,payload)
              SELECT '00000000-0000-0000-0000-000000000002','other','key',payload FROM leads;
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
              SELECT 'business',key,'00000000-0000-0000-0000-000000000001','owner'
              FROM unnest(ARRAY['due-a','due-b','due-expired','future','leased','delivered']) AS key;
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
              VALUES ('other','other-due','00000000-0000-0000-0000-000000000002','owner');
            UPDATE sms_outbox SET next_attempt_at=CURRENT_TIMESTAMP + INTERVAL '1 hour'
              WHERE idempotency_key='future';
            UPDATE sms_outbox SET lease_owner='00000000-0000-0000-0000-000000000003',
              lease_until=CURRENT_TIMESTAMP + INTERVAL '1 hour' WHERE idempotency_key='leased';
            UPDATE sms_outbox SET lease_owner='00000000-0000-0000-0000-000000000003',
              lease_until=CURRENT_TIMESTAMP - INTERVAL '1 hour' WHERE idempotency_key='due-expired';
            UPDATE sms_outbox SET delivery_status='delivered',delivered_at=CURRENT_TIMESTAMP
              WHERE idempotency_key='delivered';
        """ + sql + ";" + sql.replace("LIMIT 10", "LIMIT 1") + "; ROLLBACK;")
        self.assertEqual(result, "due-a\ndue-b\ndue-expired\ndue-a")

    def test_deletion_cascades_outbox(self):
        result = self.query("BEGIN;" + self.lead_sql() + """
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
            VALUES ('business','sms','00000000-0000-0000-0000-000000000001','owner');
            DELETE FROM leads WHERE business_id='business';
            SELECT count(*) FROM sms_outbox;
            ROLLBACK;
        """)
        self.assertEqual(result, "0")
