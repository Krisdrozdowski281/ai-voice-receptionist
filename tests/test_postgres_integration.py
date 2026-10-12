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
        cls.query(Path(__file__).resolve().parents[1].joinpath("app/stage4_sms_dispatch.sql").read_text(encoding="utf-8"))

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

    def production_statement(self, method, *arguments):
        """Capture the exact adapter SQL; substitute fixed test literals only."""
        import asyncio
        from unittest.mock import MagicMock
        from app.postgres_repository import PostgresRepository
        connection = MagicMock()
        connection.autocommit = False
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = ("sms",)
        repository = PostgresRepository(lambda: connection, "business", approved_templates=frozenset({"owner_lead"}))
        # Context decoding needs a complete fake row, though only its SQL is used.
        if method == "sms_dispatch_context":
            cursor.fetchone.return_value = ("00000000-0000-0000-0000-000000000001", "owner_lead",
                                           lead_arguments()["payload"], None, None)
        asyncio.run(getattr(repository, method)(*arguments))
        sql, parameters = cursor.execute.call_args.args
        for value in parameters:
            literal = "NULL" if value is None else "'" + str(value).replace("'", "''") + "'"
            sql = sql.replace("%s", literal, 1)
        return sql

    def leased_sms_sql(self, key="dispatch-key"):
        return (
            "INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template,lease_owner,lease_until) "
            "VALUES ('business','" + key + "','00000000-0000-0000-0000-000000000001','owner_lead',"
            "'00000000-0000-0000-0000-000000000003',CURRENT_TIMESTAMP + INTERVAL '10 seconds');"
        )

    def operation_statements(self, method, *arguments, **kwargs):
        import asyncio
        from unittest.mock import MagicMock
        from app.pilot_operations import PilotOperations
        from app.postgres_repository import PostgresRepository
        connection = MagicMock()
        connection.autocommit = False
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (0,) * 8 if method == "snapshot" else (1,)
        repo = PostgresRepository(lambda: connection, "business", approved_templates=frozenset({"owner_lead"}))
        target = repo if method == "recover_sms_reference" else PilotOperations(repo)
        asyncio.run(getattr(target, method)(*arguments, **kwargs))
        statements = []
        for call in cursor.execute.call_args_list:
            sql, parameters = call.args
            for value in parameters:
                literal = "NULL" if value is None else "'" + str(value).replace("'", "''") + "'"
                sql = sql.replace("%s", literal, 1)
            statements.append(sql)
        return statements

    def test_operations_purge_boundaries_cascade_and_business_isolation(self):
        purge = self.operation_statements("purge_expired", limit=1)
        result = self.query("BEGIN;" + self.lead_sql() + self.leased_sms_sql() + """
            UPDATE leads SET expires_at=CURRENT_TIMESTAMP-INTERVAL '1 day';
            INSERT INTO leads (lead_id,business_id,idempotency_key,payload,expires_at)
            SELECT '00000000-0000-0000-0000-000000000002','business','second',payload,expires_at FROM leads;
            INSERT INTO leads (lead_id,business_id,idempotency_key,payload,expires_at)
            SELECT '00000000-0000-0000-0000-000000000004','foreign','foreign',payload,expires_at FROM leads LIMIT 1;
            INSERT INTO leads (lead_id,business_id,idempotency_key,payload)
            SELECT '00000000-0000-0000-0000-000000000005','business','unexpired',payload FROM leads LIMIT 1;
            INSERT INTO tool_audit (business_id,session_id,tool_name,arguments,result,latency_seconds,expires_at)
            VALUES ('business','s','tool','{}','{}',0,CURRENT_TIMESTAMP-INTERVAL '1 day'),
                   ('business','s2','tool','{}','{}',0,CURRENT_TIMESTAMP-INTERVAL '1 day'),
                   ('foreign','s','tool','{}','{}',0,CURRENT_TIMESTAMP-INTERVAL '1 day');
        """ + ";".join(purge) + ";" + """
            SELECT count(*) FROM sms_outbox;
            SELECT count(*) FROM leads WHERE business_id='business';
            SELECT count(*) FROM leads WHERE business_id='foreign';
            SELECT count(*) FROM tool_audit WHERE business_id='business';
            SELECT count(*) FROM tool_audit WHERE business_id='foreign'; ROLLBACK;
        """)
        self.assertEqual(result.splitlines(), ["1", "1", "0", "2", "1", "1", "1"])

    def test_operations_delete_selected_lead_and_session_only(self):
        delete = self.operation_statements("delete_lead", "00000000-0000-0000-0000-000000000001")[0]
        missing = self.operation_statements("delete_lead", "00000000-0000-0000-0000-000000000099")[0]
        result = self.query("BEGIN;" + self.lead_sql() + self.leased_sms_sql() + """
            INSERT INTO tool_audit (business_id,session_id,tool_name,arguments,result,latency_seconds)
            SELECT 'business',payload->>'session_id','tool','{}','{}',0 FROM leads;
            INSERT INTO tool_audit (business_id,session_id,tool_name,arguments,result,latency_seconds)
            SELECT 'foreign',payload->>'session_id','tool','{}','{}',0 FROM leads;
            INSERT INTO tool_audit (business_id,session_id,tool_name,arguments,result,latency_seconds)
            VALUES ('business','different','tool','{}','{}',0);
        """ + missing + ";" + delete + ";" + """
            SELECT count(*) FROM leads; SELECT count(*) FROM sms_outbox;
            SELECT count(*) FROM tool_audit; ROLLBACK;
        """)
        self.assertEqual(result.splitlines(), ["0", "1", "0", "0", "2"])

    def test_operations_snapshot_identifies_unknown_and_lost_sid_without_pii(self):
        snapshot = self.operation_statements("snapshot")[0]
        result = self.query("BEGIN;" + self.lead_sql() + self.leased_sms_sql() + """
            UPDATE leads SET expires_at=CURRENT_TIMESTAMP-INTERVAL '1 second';
            UPDATE sms_outbox SET dispatch_started_at=CURRENT_TIMESTAMP, outcome_unknown=true,
                created_at=CURRENT_TIMESTAMP-INTERVAL '40 seconds';
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template,delivery_status)
            SELECT 'business','failed',lead_id,'owner_lead','failed' FROM leads;
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template,delivery_status,delivered_at)
            SELECT 'business','delivered',lead_id,'owner_lead','delivered',CURRENT_TIMESTAMP FROM leads;
        """ + snapshot + ";ROLLBACK;")
        columns = result.split("|")
        self.assertEqual(columns[:7], ["1", "0", "1", "1", "1", "1", "1"])
        self.assertEqual(float(columns[7]), 40)

    def test_manual_recovery_requires_expired_lease_and_audits_exactly_once(self):
        recovery = self.operation_statements("recover_sms_reference", "dispatch-key", "SM" + "a" * 32, "operator")[0]
        result = self.query("BEGIN;" + self.lead_sql() + self.leased_sms_sql() + """
            UPDATE sms_outbox SET dispatch_started_at=CURRENT_TIMESTAMP;
        """ + recovery + ";SELECT count(*) FROM tool_audit;" + """
            UPDATE sms_outbox SET lease_until=CURRENT_TIMESTAMP-INTERVAL '1 second';
        """ + recovery + ";" + recovery + ";" + """
            SELECT count(*) FROM tool_audit;
            SELECT provider_message_reference,dispatch_started_at IS NOT NULL,outcome_unknown FROM sms_outbox;
            ROLLBACK;
        """)
        lines = result.splitlines()
        self.assertEqual(lines[0], "0")
        self.assertEqual(lines[-2], "1")
        self.assertEqual(lines[-1], "SM" + "a" * 32 + "|t|f")

    def test_manual_recovery_audit_failure_rolls_back_reference_attachment(self):
        recovery = self.operation_statements("recover_sms_reference", "dispatch-key", "SM" + "a" * 32, "operator")[0]
        result = self.query("BEGIN;" + self.lead_sql() + self.leased_sms_sql() + """
            UPDATE sms_outbox SET dispatch_started_at=CURRENT_TIMESTAMP,lease_until=CURRENT_TIMESTAMP-INTERVAL '1 second';
            ALTER TABLE tool_audit ADD CHECK (tool_name <> 'operator_sms_recovery');
            DO $$ BEGIN
              BEGIN
        """ + recovery + ";" + """
                RAISE EXCEPTION 'audit failure was not enforced';
              EXCEPTION WHEN check_violation THEN NULL; END;
            END $$;
            SELECT provider_message_reference IS NULL FROM sms_outbox;
            SELECT count(*) FROM tool_audit; ROLLBACK;
        """)
        self.assertEqual(result.splitlines(), ["t", "0"])

    def test_operations_second_delete_failure_restores_lead_and_outbox(self):
        purge = self.operation_statements("purge_expired", limit=1)
        result = self.query("BEGIN;" + self.lead_sql() + self.leased_sms_sql() + """
            UPDATE leads SET expires_at=CURRENT_TIMESTAMP-INTERVAL '1 day';
            INSERT INTO tool_audit (business_id,session_id,tool_name,arguments,result,latency_seconds,expires_at)
            VALUES ('business','s','tool','{}','{}',0,CURRENT_TIMESTAMP-INTERVAL '1 day');
            CREATE FUNCTION pg_temp.refuse_purge() RETURNS trigger LANGUAGE plpgsql AS $$
              BEGIN RAISE EXCEPTION 'blocked audit delete' USING ERRCODE='23514'; END $$;
            CREATE TRIGGER refuse_purge BEFORE DELETE ON tool_audit FOR EACH ROW EXECUTE FUNCTION pg_temp.refuse_purge();
            DO $$ DECLARE ignored integer; BEGIN
              BEGIN
        """ + purge[0].replace("SELECT count(*) FROM deleted", "SELECT count(*) INTO ignored FROM deleted") + ";"
            + purge[1].replace("SELECT count(*) FROM deleted", "SELECT count(*) INTO ignored FROM deleted") + ";" + """
                RAISE EXCEPTION 'audit delete was not blocked';
              EXCEPTION WHEN check_violation THEN NULL; END;
            END $$;
            SELECT count(*) FROM leads; SELECT count(*) FROM sms_outbox; SELECT count(*) FROM tool_audit;
            ROLLBACK;
        """)
        self.assertEqual(result.splitlines(), ["1", "1", "1"])

    def test_manual_recovery_concurrent_transactions_attach_only_one_sid(self):
        key = "recovery-race"
        first = self.operation_statements("recover_sms_reference", key, "SM" + "a" * 32, "first")[0]
        second = self.operation_statements("recover_sms_reference", key, "SM" + "b" * 32, "second")[0]
        self.query(self.lead_sql() + self.leased_sms_sql(key) + """
            UPDATE sms_outbox SET dispatch_started_at=CURRENT_TIMESTAMP,lease_until=CURRENT_TIMESTAMP-INTERVAL '1 second';
        """)
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(self.query, ("BEGIN;" + first + ";COMMIT;", "BEGIN;" + second + ";COMMIT;")))
            self.assertEqual(sum(bool(result) for result in results), 1)
            self.assertEqual(self.query("SELECT count(*) FROM tool_audit WHERE tool_name='operator_sms_recovery'"), "1")
            self.assertIn(self.query("SELECT provider_message_reference FROM sms_outbox"), ("SM" + "a" * 32, "SM" + "b" * 32))
        finally:
            self.query("DELETE FROM tool_audit; DELETE FROM leads;")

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

    def test_exact_dispatch_reservation_requires_active_lease_and_is_one_use(self):
        sql = self.production_statement("reserve_sms_dispatch", "dispatch-key",
                                        "00000000-0000-0000-0000-000000000001", "owner_lead")
        result = self.query("BEGIN;" + self.lead_sql() + self.leased_sms_sql() + """
            UPDATE sms_outbox SET lease_until=CURRENT_TIMESTAMP - INTERVAL '1 second';
        """ + sql + ";" + """
            UPDATE sms_outbox SET lease_until=CURRENT_TIMESTAMP + INTERVAL '10 seconds';
        """ + sql + ";" + sql + "; ROLLBACK;")
        self.assertEqual(result, "dispatch-key")

    def test_exact_dispatch_reservation_has_one_winner_across_transactions(self):
        sql = self.production_statement("reserve_sms_dispatch", "race-key",
                                        "00000000-0000-0000-0000-000000000001", "owner_lead")
        try:
            self.query(self.lead_sql() + self.leased_sms_sql("race-key"))
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: self.query(sql + ";"), range(2)))
            self.assertEqual(sorted(results), ["", "race-key"])
        finally:
            self.query("DELETE FROM leads WHERE business_id='business' AND lead_id='00000000-0000-0000-0000-000000000001';")

    def test_exact_reference_write_survives_lease_expiry_and_refuses_replacement(self):
        reserve = self.production_statement("reserve_sms_dispatch", "dispatch-key",
                                            "00000000-0000-0000-0000-000000000001", "owner_lead")
        reference = "SM" + "2" * 32
        save = self.production_statement("save_sms_reference", "dispatch-key", reference)
        conflicting = self.production_statement("save_sms_reference", "dispatch-key", "SM" + "3" * 32)
        from app.backend_tools import OutboxClaim, DeliveryReceipt
        from app.schemas import SmsDeliveryStatus
        finish = self.production_statement("finish", OutboxClaim("dispatch-key", "lead", "owner_lead", 1,
                                            "00000000-0000-0000-0000-000000000003"),
                                           DeliveryReceipt(SmsDeliveryStatus.PENDING))
        result = self.query("BEGIN;" + self.lead_sql() + self.leased_sms_sql() + reserve + ";" + """
            UPDATE sms_outbox SET lease_until=CURRENT_TIMESTAMP - INTERVAL '1 second';
        """ + save + ";" + save + ";" + conflicting + ";" + finish + ";" +
            "SELECT provider_message_reference FROM sms_outbox; ROLLBACK;")
        self.assertEqual(result, "dispatch-key\ndispatch-key\ndispatch-key\n" + reference)

    def test_exact_dispatch_context_and_reservation_exclude_expired_leads(self):
        context = self.production_statement("sms_dispatch_context", "dispatch-key")
        reserve = self.production_statement("reserve_sms_dispatch", "dispatch-key",
                                            "00000000-0000-0000-0000-000000000001", "owner_lead")
        result = self.query("BEGIN;" + self.lead_sql() + self.leased_sms_sql() +
            "SELECT count(*) FROM (" + context + ") q;" + """
            UPDATE leads SET expires_at=CURRENT_TIMESTAMP - INTERVAL '1 second';
        """ + "SELECT count(*) FROM (" + context + ") q;" + reserve + "; ROLLBACK;")
        self.assertEqual(result, "1\n0")

    def test_dispatch_migration_preserves_prior_uncertain_actions(self):
        migration = Path(__file__).resolve().parents[1].joinpath("app/stage4_sms_dispatch.sql").read_text(encoding="utf-8")
        migration = migration.replace("BEGIN;", "").replace("COMMIT;", "")
        result = self.query("BEGIN; ALTER TABLE sms_outbox DROP COLUMN dispatch_started_at;" + self.lead_sql() + """
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
              SELECT 'business',key,'00000000-0000-0000-0000-000000000001','owner_lead'
              FROM unnest(ARRAY['attempted','known','never','unknown']) AS key;
            UPDATE sms_outbox SET attempts=2 WHERE idempotency_key='attempted';
            UPDATE sms_outbox SET outcome_unknown=true WHERE idempotency_key='unknown';
            UPDATE sms_outbox SET provider_message_reference='SM22222222222222222222222222222222'
              WHERE idempotency_key='known';
        """ + migration + """
            SELECT idempotency_key,dispatch_started_at IS NOT NULL FROM sms_outbox ORDER BY idempotency_key;
            ROLLBACK;
        """)
        self.assertEqual(result, "attempted|t\nknown|t\nnever|f\nunknown|t")

    def test_deletion_cascades_outbox(self):
        result = self.query("BEGIN;" + self.lead_sql() + """
            INSERT INTO sms_outbox (business_id,idempotency_key,lead_id,template)
            VALUES ('business','sms','00000000-0000-0000-0000-000000000001','owner');
            DELETE FROM leads WHERE business_id='business';
            SELECT count(*) FROM sms_outbox;
            ROLLBACK;
        """)
        self.assertEqual(result, "0")
