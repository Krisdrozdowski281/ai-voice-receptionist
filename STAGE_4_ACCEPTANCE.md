# Stage 4 acceptance and pilot handoff

**Updated:** 2026-10-12. **Status:** offline runtime, provider-adapter and operational-control batches accepted; Stage 4 live acceptance remains open. Stage 5 has not started. `ARCHITECTURE.md` and `BUILD_PLAN.md` remain authoritative.

**Owner checkpoint acceptance (2026-10-12):** Kris accepted the completed offline operational-control checkpoint `b123d96` and requested that its task record be kept. The detailed scope, 401-test evidence and Git handoff remain in `CURRENT_TASK.md`. Remaining setup/live gates below are unchanged; this is not Stage 4 closure or pilot authorization.

## Completed local evidence

- Explicit local configuration validation and protected TAC config; no implicit credential loading or provider setup.
- Signed inbound/WebSocket handling, disclosure before streaming, one stream owner per CallSid, trusted completed transcript binding, backend tool delegation and cleanup against fake wire sockets.
- Manual-callback lead flow, duplicate suppression, idempotent reconciliation, sanitized failures and pending owner notification against fakes.
- `build_pilot_backend_runtime` now connects the existing PostgreSQL repository/audit and Redis problem store to fresh call-scoped backends. Business scope and explicit script/template allow-lists are preserved.
- `compose_pilot_application` connects that runtime to the existing approved copy/TAC factory/host, using an explicitly supplied TAC and matching protected credentials. Composition revalidates potentially modified settings, requires normalized domain configuration, and keeps Orchestrator/Knowledge/transfer disabled. The default `app.main.app` remains closed to telephony. Assembly starts no client connection, listener or worker.
- `OwnerNotificationService.run_once(limit=25)` selects a bounded batch (allowed limits 1-100) for one business, retains lease/reconciliation authority in the existing worker, handles per-key failures without starving later work, and monitors overdue queue age. No scheduler starts automatically.
- `OpenAIProblemAssessor` uses an explicit injected async client/model, existing classification schema and bounded Responses parsing with retries/storage disabled. Unknown/refused/malformed results stop normal flow. `OwnerSmsConfig` and `TwilioOwnerSmsProvider` bind owner-only routing and draft rendering to durable lead data, commit a one-use marker before submitting, persist/fetch a verified SID and preserve unknown outcomes. Real installed-SDK requests were tested against fake/in-memory HTTP only; no live client was configured.
- `app/stage4_sms_dispatch.sql` proposes version 002 after version 001, preserving prior attempted/unknown actions and known SIDs with dispatch markers during upgrade. It was applied only on the isolated test engine. No production/staging schema was migrated and no application performs auto-migration.
- Protected PostgreSQL/Redis settings and explicit lazy client factories are implemented. PostgreSQL uses a selected IP/hostname, transactional connections, finite server waits and no automatic retry; libpq environment override names are rejected without reading their values. Redis uses finite socket waits, a capped pool and zero retries/background health pings. Remote hosts require verified TLS and an explicit CA file. The optional `storage` dependency group is declared but not installed. Mock-driver evidence is not actual driver compatibility.
- `PilotOperations` provides business-scoped aggregate monitoring, bounded expired-record purge and selected lead/session-audit deletion. Lead deletion cascades its outbox. Transactions roll back both purge tables on failure. No endpoint, scheduler or production erasure is enabled; PostgreSQL controls do not cover provider records, backups or Redis erasure on request.
- Operator-only unknown-SMS recovery verifies the exact rendered lead body and account/SID/recipient/sender/direction through one bounded fetch. The reference and minimal operator audit commit atomically; an active lease, existing reference or expired lead blocks attachment. Concurrent recoveries have one winner. The send marker is never reset. Installed SDK tests use fake HTTP; no recovery request was sent.
- Latest acceptance: **401 tests passed, zero skipped**, including **22 real PostgreSQL SQL/schema tests** and **10 installed-SDK boundary tests**. Compileall and diff checks passed. SQL ran on cached PostgreSQL 17.11 in a disposable container with no network, no ports/volumes and tmpfs storage; the container was removed afterward. Python DB-API/Redis/provider boundaries remain fakes.

## Remaining Stage 4 gates

| Gate | Observed state | Evidence needed before acceptance |
|---|---|---|
| Credentials and number | Actual values/ownership were not checked | Owner privately configures credentials and runs local preflight; approved provider validation confirms account/number access |
| PostgreSQL host/driver | Real isolated SQL passed; protected lazy factory implemented; project `psycopg` driver is absent | Explicit driver installation approval, approved host/schema setup and actual Python adapter transaction/reconciliation checks |
| Redis host/driver | Explicit injected adapter tested; project `redis` driver is absent | Explicit driver installation approval and actual atomic Lua/TTL tests on an isolated Redis instance before staging |
| Classification | Responses adapter and actual SDK parsing pass against fake HTTP; no live backend model selected | Explicitly configure/approve the backend model and measure classification/ambiguous-safety behavior, latency and usage in authorized provider tests |
| Owner SMS | Owner draft/routing, durable dispatch barrier, SDK send/fetch and status mapping pass offline | Owner reviews wording/recipient; approved staging migration and real account/number/status tests; verify manual lost-SID reconciliation before pilot; pending must never be called delivered |
| Public ingress | Signed in-process HTTP/WebSocket checks pass | Approved host/tunnel/deployment choice, TLS URL and proxy configuration; forwarded headers overwritten at ingress; live forged requests rejected before transports start |
| Phone behavior | Synthetic PCMU/scripted transcript tests pass | Actual disclosure playback within five seconds, audio quality, latency, interruption, caller corrections, isolation, call completion and failed-provider cleanup recorded over a real line |
| Operational data controls | Scoped purge/deletion/monitoring implemented and SQL-tested; no live job or authenticated operator endpoint | Approve/configure host schedule, alerts, operator authorization and complete data-source deletion coverage; verify actual driver failures/recovery |
| Pilot entry | No production integration or customer onboarding accepted | Owner explicitly accepts the recorded Stage 4 results and authorizes the after-hours/unanswered lead-capture pilot |

The notification batch's `attempted` count means worker invocations, including keys another worker already claimed. It is not a sent/delivered count. `processing_errors` counts exceptions escaping worker processing; unknown provider outcomes remain represented by the durable outbox. `overdue=None` means the monitor failed, not zero overdue messages. The existing 30-second monitor measures time since queue insertion; call-end-to-delivery timing still needs live instrumentation.

Twilio `sent` is pending here. Only an identified `delivered` result is delivery confirmation; `delivered_at` records the UTC time the backend observed it, not Twilio's `date_sent` or an asserted carrier timestamp. A committed dispatch marker without a saved SID is unknown and cannot be resent automatically. This deliberately prioritizes avoiding duplicates over automatic recovery: a verified provider SID/manual outcome review is needed after a lost submit response or SID-write failure. No signed SMS callback or operator recovery UI is implemented. Known terminal failures remain failed and are not automatically resubmitted; repeated explicit worker passes may refetch status, so the host must bound polling/spend before any live scheduler.

## Next offline implementation batch

Approve the prepared driver/local-test-host setup and run actual Python DB-API and Redis Lua/TTL acceptance. The driver installation request is pending; no install was inferred from general continuation. No Redis image is cached, so its download/local instance needs explicit setup approval. Review the operational proposal below, then select/configure approved staging storage, ingress and runtime. Actual storage, host and real-line results remain required before Stage 4 acceptance.

## Prepared storage and operator proposal — not enabled

### Local storage acceptance setup

- Install only the optional storage packages into this checkout's existing `.venv`: `.venv\Scripts\python.exe -m pip install "psycopg[binary]>=3.2,<4" "redis>=5,<7"`. This is an approval item, not an executed command. Record the resolved versions and inspect their actual constructor/retry parameters before accepting runtime compatibility.
- Proposed next test host: short-lived disposable cached PostgreSQL plus a separately approved Redis image download; tmpfs-only data, no host volumes, TCP bound exclusively to loopback on explicitly selected unused test ports. Approve the image and ports before starting. Use synthetic credentials/data only, inspect isolation before writes, and remove the exact task-created container IDs afterward. This does not select staging/production hosting or apply their schemas.
- Verify real Python parameter binding, commit/rollback/closure, idempotence, audit/outbox atomicity, lease fencing, timeout and failed-connect behavior. Verify Redis SET NX collisions, business-key isolation, atomic emergency/priority preservation, concurrent appends, TTL refresh/expiry, timeout/cancellation and client `aclose()` lifecycle. Record actual evidence separately from the existing fake/SQL evidence.
- For remote staging, supply protected username/password settings, approved CA file, selected endpoint and PostgreSQL address; no URL or process-environment credential loader is added. Inject `PostgresConnectionFactory(settings)` and `build_redis_client(settings)` into the existing runtime. Host owns Redis closure and secrets. Server/socket limits do not guarantee a hard end-to-end blocking-thread deadline; verify it under actual failure conditions. No schema or provider work occurs automatically.

### Retention, deletion and monitoring

- Proposed host schedule for owner review: one `PilotOperations(repository).snapshot()` every 30 seconds; one `purge_expired(limit=100)` pass every five minutes, at most ten immediate passes per run. No scheduler is installed. Record only business identifier, start/end time, aggregate counts and sanitized failure category. Retain operational records under the approved host policy.
- Raise an operator alert for unavailable storage/monitoring, overdue undelivered messages, failed delivery, unknown outcomes or lost references. Interpret lost-reference counts after active processing/leases settle. A failed monitor is unavailable, never zero. Queue age is not call-end-to-delivery latency. Pause intake when required storage is unavailable; do not substitute in-memory success or silently resend.
- Purge uses stored `expires_at` from the existing six-month schema policy and deletes at most the limit from each table in one transaction. Cascaded outbox rows can exceed the lead limit. Remaining expired rows after the pass ceiling require an operator alert; preview with `snapshot()` before and after. An empty pass can reflect locked rows, so it does not prove completion while the snapshot still reports expired data. Approve the schedule/retention lag and validate it on the selected host before first customer use.
- Deletion on request requires an authenticated, authorized operator and an explicitly selected business/lead UUID. Quiesce that session and notification processing before deleting; a DB deletion cannot cancel an already dispatched provider request. `delete_lead(uuid)` removes that business's lead/outbox and corresponding session audits atomically; missing/foreign IDs do not delete other audits. A true result confirms DB deletion only. Inventory other records for the subject, Redis state, provider-held data and backups under the approved deletion policy. No voice tool, public endpoint or automatic caller-triggered deletion is exposed.

### Lost-SID recovery

1. Pause processing for the affected business/key and let the active lease expire. Keep the dispatch marker intact. Review provider-console evidence only with explicit provider/account access approval; do not paste message bodies, phone numbers or credentials into chat/logs.
2. Select one candidate SID and named authorized operator. Obtain approval for one provider GET before calling `provider.recover_unknown(key, sid, operator_id=...)`. The adapter verifies identity and the exact current rendered body including lead identity; changed business wording or absent/changed body fails closed and requires further operator review.
3. A successful attachment records an operator audit but does not persist delivery status or confirm a new send. Run a separately approved bounded normal notification pass to reconcile the known SID and persist its receipt. Preserve unknown outcomes on fetch/identity/body/storage failure; never clear the marker or create a replacement key as an automatic retry.
4. Inspect aggregate monitoring and the authorized private record. Terminal failure requires a separately approved business action, not automatic recreation. There is no signed status-callback endpoint or operator UI, and no live recovery has been verified.

Factory API references: [Psycopg connection contract](https://www.psycopg.org/psycopg3/docs/api/connections.html), [Redis 6.4 async client source](https://github.com/redis/redis-py/blob/v6.4.0/redis/asyncio/client.py), [Redis async lifecycle](https://redis.io/docs/latest/develop/clients/redis-py/async/).

## Proposed first live acceptance package — not authorized

After the missing integration/setup gates are resolved, present one concrete approval request specifying the private business/number/recipient configuration, staging URL, selected backend model, current provider cost estimate, explicit spend ceiling and stop controls. Do not dispatch with unresolved fields or assume approval from credential setup.

Proposed initial scope is **three owner-operated test calls, at most 60 seconds each, no automatic call/provider retries, and at most one owner notification per captured test lead**:

1. Routine: dripping kitchen tap; automation disclosure, raw problem/callback details, backend triage, committed lead, one queued notification, confirmed delivery tracked separately.
2. Scripted gas-emergency scenario: fixed approved script, no postcode/pricing/booking, nullable-address emergency lead and owner escalation. This tests the script; it does not place an emergency-services call.
3. Mid-call reveal: ordinary heating issue followed by water through a ceiling light; backend re-triage immediately stops normal flow and selects the approved safety route.

Record timestamps, disclosure/audio/interruption observations, transcript authority, tool/audit outcomes, lead/outbox identities, delivery status, provider-session cleanup and actual usage. Stop on missing disclosure, failed safety routing, forged input being accepted, duplicate action, uncertain transport cleanup or exceeded approved limits. A failed critical check blocks pilot entry. Further noisy-speech/correction/disconnect/recovery tests must be separately bounded and approved; these three calls alone do not satisfy every Stage 4 gate.

No request, call, send, deployment, production migration, install or pilot launch is authorized by this document. First-pilot pricing and automated booking remain disabled.
