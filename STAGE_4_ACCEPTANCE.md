# Stage 4 acceptance and pilot handoff

**Updated:** 2026-10-12. **Status:** offline runtime and provider-adapter batches accepted; Stage 4 live acceptance remains open. Stage 5 has not started. `ARCHITECTURE.md` and `BUILD_PLAN.md` remain authoritative.

## Completed local evidence

- Explicit local configuration validation and protected TAC config; no implicit credential loading or provider setup.
- Signed inbound/WebSocket handling, disclosure before streaming, one stream owner per CallSid, trusted completed transcript binding, backend tool delegation and cleanup against fake wire sockets.
- Manual-callback lead flow, duplicate suppression, idempotent reconciliation, sanitized failures and pending owner notification against fakes.
- `build_pilot_backend_runtime` now connects the existing PostgreSQL repository/audit and Redis problem store to fresh call-scoped backends. Business scope and explicit script/template allow-lists are preserved.
- `compose_pilot_application` connects that runtime to the existing approved copy/TAC factory/host, using an explicitly supplied TAC and matching protected credentials. Composition revalidates potentially modified settings, requires normalized domain configuration, and keeps Orchestrator/Knowledge/transfer disabled. The default `app.main.app` remains closed to telephony. Assembly starts no client connection, listener or worker.
- `OwnerNotificationService.run_once(limit=25)` selects a bounded batch (allowed limits 1-100) for one business, retains lease/reconciliation authority in the existing worker, handles per-key failures without starving later work, and monitors overdue queue age. No scheduler starts automatically.
- `OpenAIProblemAssessor` uses an explicit injected async client/model, existing classification schema and bounded Responses parsing with retries/storage disabled. Unknown/refused/malformed results stop normal flow. `OwnerSmsConfig` and `TwilioOwnerSmsProvider` bind owner-only routing and draft rendering to durable lead data, commit a one-use marker before submitting, persist/fetch a verified SID and preserve unknown outcomes. Real installed-SDK requests were tested against fake/in-memory HTTP only; no live client was configured.
- `app/stage4_sms_dispatch.sql` proposes version 002 after version 001, preserving prior attempted/unknown actions and known SIDs with dispatch markers during upgrade. It was applied only on the isolated test engine. No production/staging schema was migrated and no application performs auto-migration.
- Full acceptance: **358 tests passed, zero skipped**, including **15 real PostgreSQL SQL/schema tests** and **8 installed-SDK boundary tests**. Compileall and diff checks passed. SQL ran on cached PostgreSQL 17.11 in a disposable container with no network, no ports/volumes and tmpfs storage; the container was removed afterward. Python DB-API/Redis/provider boundaries remain fakes.

## Remaining Stage 4 gates

| Gate | Observed state | Evidence needed before acceptance |
|---|---|---|
| Credentials and number | Actual values/ownership were not checked | Owner privately configures credentials and runs local preflight; approved provider validation confirms account/number access |
| PostgreSQL host/driver | Real isolated SQL passed; project `psycopg` driver is absent | Explicit driver installation approval, selected connection factory with timeouts, approved staging schema setup and actual adapter transaction/reconciliation checks |
| Redis host/driver | Explicit injected adapter tested; project `redis` driver is absent | Explicit driver installation approval and actual atomic Lua/TTL tests on an isolated Redis instance before staging |
| Classification | Responses adapter and actual SDK parsing pass against fake HTTP; no live backend model selected | Explicitly configure/approve the backend model and measure classification/ambiguous-safety behavior, latency and usage in authorized provider tests |
| Owner SMS | Owner draft/routing, durable dispatch barrier, SDK send/fetch and status mapping pass offline | Owner reviews wording/recipient; approved staging migration and real account/number/status tests; verify manual lost-SID reconciliation before pilot; pending must never be called delivered |
| Public ingress | Signed in-process HTTP/WebSocket checks pass | Approved host/tunnel/deployment choice, TLS URL and proxy configuration; forwarded headers overwritten at ingress; live forged requests rejected before transports start |
| Phone behavior | Synthetic PCMU/scripted transcript tests pass | Actual disclosure playback within five seconds, audio quality, latency, interruption, caller corrections, isolation, call completion and failed-provider cleanup recorded over a real line |
| Operational data controls | Retention fields exist; no purge job installed | Review/configure the existing retention/deletion policy and monitoring for the selected staging/pilot environment |
| Pilot entry | No production integration or customer onboarding accepted | Owner explicitly accepts the recorded Stage 4 results and authorizes the after-hours/unanswered lead-capture pilot |

The notification batch's `attempted` count means worker invocations, including keys another worker already claimed. It is not a sent/delivered count. `processing_errors` counts exceptions escaping worker processing; unknown provider outcomes remain represented by the durable outbox. `overdue=None` means the monitor failed, not zero overdue messages. The existing 30-second monitor measures time since queue insertion; call-end-to-delivery timing still needs live instrumentation.

Twilio `sent` is pending here. Only an identified `delivered` result is delivery confirmation; `delivered_at` records the UTC time the backend observed it, not Twilio's `date_sent` or an asserted carrier timestamp. A committed dispatch marker without a saved SID is unknown and cannot be resent automatically. This deliberately prioritizes avoiding duplicates over automatic recovery: a verified provider SID/manual outcome review is needed after a lost submit response or SID-write failure. No signed SMS callback or operator recovery UI is implemented. Known terminal failures remain failed and are not automatically resubmitted; repeated explicit worker passes may refetch status, so the host must bound polling/spend before any live scheduler.

## Next offline implementation batch

Prepare and review explicit PostgreSQL/Redis driver and local-host setup, bounded connection/client factories, actual isolated Redis Lua/TTL and Python DB-API acceptance, plus retention/monitoring and manual unknown-SMS recovery. Driver installation and staging schema application require their existing explicit setup approval. Provider-adapter coding is now locally accepted; actual storage, host and real-line results remain required before Stage 4 acceptance.

## Proposed first live acceptance package — not authorized

After the missing integration/setup gates are resolved, present one concrete approval request specifying the private business/number/recipient configuration, staging URL, selected backend model, current provider cost estimate, explicit spend ceiling and stop controls. Do not dispatch with unresolved fields or assume approval from credential setup.

Proposed initial scope is **three owner-operated test calls, at most 60 seconds each, no automatic call/provider retries, and at most one owner notification per captured test lead**:

1. Routine: dripping kitchen tap; automation disclosure, raw problem/callback details, backend triage, committed lead, one queued notification, confirmed delivery tracked separately.
2. Scripted gas-emergency scenario: fixed approved script, no postcode/pricing/booking, nullable-address emergency lead and owner escalation. This tests the script; it does not place an emergency-services call.
3. Mid-call reveal: ordinary heating issue followed by water through a ceiling light; backend re-triage immediately stops normal flow and selects the approved safety route.

Record timestamps, disclosure/audio/interruption observations, transcript authority, tool/audit outcomes, lead/outbox identities, delivery status, provider-session cleanup and actual usage. Stop on missing disclosure, failed safety routing, forged input being accepted, duplicate action, uncertain transport cleanup or exceeded approved limits. A failed critical check blocks pilot entry. Further noisy-speech/correction/disconnect/recovery tests must be separately bounded and approved; these three calls alone do not satisfy every Stage 4 gate.

No request, call, send, deployment, production migration, install or pilot launch is authorized by this document. First-pilot pricing and automated booking remain disabled.
