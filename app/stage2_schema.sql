-- Version 001: pilot leads and owner notification outbox (UNAPPLIED).
-- PostgreSQL only. Apply only after explicit database/migration approval.
-- One transaction creates both tables; no pricing or booking is enabled.
BEGIN;

CREATE TABLE leads (
    lead_id uuid PRIMARY KEY,
    business_id text NOT NULL CHECK (length(trim(business_id)) > 0),
    idempotency_key text NOT NULL CHECK (length(trim(idempotency_key)) > 0),
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at timestamptz NOT NULL DEFAULT (CURRENT_TIMESTAMP + INTERVAL '6 months'),
    UNIQUE (business_id, idempotency_key),
    UNIQUE (business_id, lead_id),
    CHECK (jsonb_typeof(payload) = 'object'),
    CHECK (payload ?& ARRAY[
        'session_id', 'raw_problem_text', 'problem_category', 'problem_subcategory',
        'urgency', 'safety_status', 'postcode_normalised', 'address_match_status',
        'address_confirmation_status', 'address_uprn', 'address_text',
        'caller_name', 'caller_phone', 'consent_status', 'source'
    ]),
    CHECK (
        (payload->'postcode_normalised' <> 'null'::jsonb AND payload->'address_text' <> 'null'::jsonb)
        OR (
            payload->>'address_match_status' IN ('not_found', 'ambiguous', 'fallback')
            AND payload->>'address_confirmation_status' IN ('pending', 'declined')
            AND payload->'address_uprn' = 'null'::jsonb
        )
    )
);
CREATE INDEX leads_retention ON leads (expires_at);

CREATE TABLE sms_outbox (
    business_id text NOT NULL,
    idempotency_key text NOT NULL CHECK (length(trim(idempotency_key)) > 0),
    lead_id uuid NOT NULL,
    template text NOT NULL CHECK (length(trim(template)) > 0),
    delivery_status text NOT NULL DEFAULT 'pending'
        CHECK (delivery_status IN ('pending', 'delivered', 'failed')),
    delivered_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    next_attempt_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    outcome_unknown boolean NOT NULL DEFAULT false,
    provider_message_reference text,
    failure_code text CHECK (failure_code IN ('delivery_failed', 'unknown_outcome')),
    lease_owner uuid,
    lease_until timestamptz,
    PRIMARY KEY (business_id, idempotency_key),
    FOREIGN KEY (business_id, lead_id) REFERENCES leads (business_id, lead_id) ON DELETE CASCADE,
    CHECK ((delivery_status = 'delivered') = (delivered_at IS NOT NULL)),
    CHECK ((lease_owner IS NULL) = (lease_until IS NULL))
);
CREATE INDEX sms_outbox_due ON sms_outbox (business_id, next_attempt_at)
    WHERE delivery_status <> 'delivered';

CREATE TABLE tool_audit (
    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    business_id text NOT NULL,
    session_id text NOT NULL,
    tool_name text NOT NULL,
    arguments jsonb NOT NULL,
    result jsonb NOT NULL,
    latency_seconds double precision NOT NULL CHECK (latency_seconds >= 0),
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at timestamptz NOT NULL DEFAULT (CURRENT_TIMESTAMP + INTERVAL '6 months')
);
CREATE INDEX tool_audit_retention ON tool_audit (expires_at);
COMMIT;

-- Rollback is NOT automatic: export/review retained business records first,
-- then explicitly approve dropping tool_audit and sms_outbox before leads. Never drop live
-- tables as part of application startup or a retry. Versions must be recorded
-- by the future migration runner; this file is a reviewed schema proposal only.
-- Retention: delete leads after expires_at (cascades outbox); deletion requests
-- delete the specified business/lead and corresponding session audit only.
-- Audit retention uses expires_at; no purge job is installed here.
-- Idempotency rows persist with their lead for six months (exceeds 24h minimum).
-- Confirmed address fields live in the validated lead payload in this slice;
-- separate address candidates, Redis sessions, booking and pricing migrations
-- remain integration/later-phase work.
