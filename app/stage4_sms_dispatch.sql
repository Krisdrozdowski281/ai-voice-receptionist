-- Version 002: one-use SMS dispatch marker (UNAPPLIED).
-- Apply after version 001 only with explicit staging/migration approval.
-- No startup auto-migration. Existing provider references remain authoritative.
BEGIN;
ALTER TABLE sms_outbox ADD COLUMN dispatch_started_at timestamptz;
-- Earlier workers had no marker. Prior attempts/unknown outcomes cannot be
-- declared absent after an upgrade, even when the provider SID was lost.
UPDATE sms_outbox SET dispatch_started_at=created_at
WHERE attempts > 0 OR outcome_unknown OR provider_message_reference IS NOT NULL;
COMMIT;
-- Never clear a marker to retry an unknown send. Recover a verified provider
-- SID or review the unresolved outcome manually. No live database is changed.
