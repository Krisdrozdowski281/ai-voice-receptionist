# Handover: Stage 4 Checkpoint History

Moved verbatim from `HANDOVER.md` Section 0 and Section 11 on 2026-10-12 to keep the handover readable. These are dated acceptance records, not current instructions. `HANDOVER.md` holds the current state; `CURRENT_TASK.md` holds the active task; `STAGE_4_ACCEPTANCE.md` holds the gate matrix.

## Preflight acceptance record

Acceptance on 2026-10-12: 14 fake-only preflight tests passed; the full suite ran 281 tests (272 passed, 9 PostgreSQL integration tests skipped); compileall, help and diff checks passed. It was not run against actual credentials or the real `.env`. Stage 4 remains open; Stage 5 is not started.

### Runtime and notification integration batch

`app.pilot_runtime.build_pilot_backend_runtime` now accepts explicit database connection factory, async Redis client, business ID, template/script allow-lists and optional assessor. It shares the existing PostgreSQL repository/audit and Redis problem store within that business, while `backend_for_call` creates independent triage, locks and acknowledged-lead state for each call. Missing classification remains unknown and blocks normal flow. `compose_pilot_application` uses explicitly supplied matching protected TAC credentials, the existing approved copy and signed voice factory, and the existing host composition. It revalidates mutable config, requires a normalized TLS domain and keeps Orchestrator/Knowledge/transfer disabled. The module-level app remains closed. No constructor reads environment/files or starts database/provider requests.

`runtime.notification_service(provider)` creates an explicit `OwnerNotificationService`. Its `run_once(limit=25)` method selects due keys for the same business and invokes the existing lease/reconciliation worker; limits are 1-100, iteration is bounded and duplicates are removed. Selection excludes delivered messages, future retry times and active leases, while claim remains the concurrency authority. Individual failures do not starve later work. The result reports worker attempts and escaped processing errors, not delivery. Overdue monitoring is queue age; a failed monitor returns unknown rather than zero. No scheduler or live SMS provider starts automatically, and invoking a real provider still requires explicit approval.

Acceptance on 2026-10-12: runtime tests (11), notification tests (10), repository tests (14) and real PostgreSQL integration tests (10) passed; the final full suite passed **305 tests with zero skips**, plus compileall/diff checks. SQL ran on cached PostgreSQL 17.11 in a new network-isolated, tmpfs-only container with no ports/volumes; the task-created container was removed afterward. DB-API, Redis and provider boundaries still use fakes; actual project PostgreSQL/Redis drivers are absent. No drivers were installed, real credentials read, provider requested, SMS/call made or production schema applied.

See `STAGE_4_ACCEPTANCE.md` for the current gate matrix, remaining setup work and the proposed three-call acceptance package. That proposal grants no live approval. Stage 4 remains open; Stage 5 is not started. The owner requested larger work batches on 2026-10-12; continue coherent offline integration batches and commit/push after their combined acceptance, without routine approval stalls.

### Classification and owner SMS provider-adapter batch

`OpenAIProblemAssessor(explicit_async_client, model=approved_backend_model)` implements the existing assessor boundary with Responses structured output and the existing `Classification` contract. The model is required and has no default. Raw caller text remains the user input; configured categories/subcategories live in backend instructions, and deterministic safety still runs first in `BackendTools`. The adapter disables SDK retries and stored Responses, uses a three-second timeout, and fails to unknown on refused/incomplete/malformed output or unavailable providers. It does not start a request at construction.

`OwnerSmsConfig` contains a business name, secret E.164 owner/sender numbers and an explicit `owner_lead` template allow-list. The proposed wording is:

```text
[Business]: callback lead
Urgency: routine; safety: safe
Caller: Not supplied
Callback: [stored caller phone]
Postcode: [stored postcode, or Not captured]
Address: [stored address, or Not captured]
Problem: [stored raw problem, whitespace normalized and cropped for SMS]
Lead: [durable lead ID]
```

Urgency/safety labels use the validated stored values; unresolved fields remain explicit. Caller fields are single-line/bounded, and the full raw text remains unchanged in PostgreSQL. This is a concrete wording proposal awaiting owner review before live sends; it does not grant permission to use an actual recipient or number. SMS segmentation/cost and actual delivery are unverified.

`TwilioSmsTransport` requires an explicitly constructed installed SDK client with `AsyncTwilioHttpClient(pool_connections=False, timeout=3)` and no retry wrapper. It checks the client again before each send/fetch and enforces that deadline itself: the installed SDK forwards timeout=None on these operations. A hanging-request regression verifies cancellation. `TwilioOwnerSmsProvider(runtime.repository, transport, config=approved_owner_sms_config, account_sid=approved_account_sid)` implements the existing SMS provider boundary. Construct it explicitly, then use the existing `runtime.notification_service(provider)`; construction starts nothing. A real `run_once` remains a separately approved provider action.

Apply schema version 001 then the unapplied `app/stage4_sms_dispatch.sql` version-002 proposal only on an approved staging database. The application never applies either file. The dispatch adapter requires an active lease and unexpired business-scoped lead, commits a one-use marker before submitting, validates message SID/account/owner/sender/direction and saves the SID for status reconciliation. Known SIDs are fetched before any subsequent action; even known failed/undelivered messages are not automatically recreated. A marker without SID is unknown, not absent, and needs verified manual reconciliation. A lost response/SID-write failure can therefore leave an unresolved notification; no recovery UI or signed SMS status callback is implemented. Do not clear markers to retry unknown sends.

Queued/accepted/sending/sent results map to pending. Only delivered maps to delivered, with the UTC time the backend observed confirmation; the API's date_sent is not used as delivery time. Unknown/new status, failed fetch, malformed SID or changed message identity cannot produce an absent/delivered claim. Reference persistence accepts late responses after lease expiry and refuses replacement with another SID; normal worker completion preserves an already saved SID. Explicit passes are bounded; live scheduling/polling limits remain to be reviewed.

Official shapes checked on 2026-10-12: [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses) and [Twilio Message resource](https://www.twilio.com/docs/messaging/api/message-resource), plus the installed OpenAI 3.22.1/Twilio 9.11.2 signatures and behavior through fake HTTP transports. No authenticated provider request occurred. Acceptance: **358 tests passed, zero skips**, including 15 real SQL tests and eight installed-SDK tests; compileall/diff checks passed. SQL ran only on cached PostgreSQL 17.11 in the inspected isolated tmpfs test container, removed afterward. Actual Python database/Redis drivers are still absent.

The next coherent Stage 4 batch is explicit driver/host setup, actual storage validation, retention/monitoring and manual unknown-SMS recovery. Installation/staging schema setup requires explicit approval; real credentials, selected model/owner SMS wording, public ingress and phone acceptance remain open. Stage 5 is not started. No provider action, deployment or pilot launch is authorized by this checkpoint.

### Offline failure recovery checkpoint

The composed app's fake-only recovery checks now cover transcription setup failure, unexpected transcription end, queued completion after transcription failure, model-result send failure, provider cleanup failure and a tool event before stream start. Queued transcript completion cannot restore trusted text after failure/closure; the tool-context adapter uses the failure-aware transcript getter. Tool events for pending or retired calls are ignored. Tests verify other active calls continue, forged model text is rejected, normal postcode flow stops without trusted transcript evidence, and result-send failure does not replay backend work.

Acceptance on 2026-10-12: 6 targeted tests passed; the full suite ran 255 tests (246 passed, 9 PostgreSQL integration tests skipped), with compileall and diff checks passing. Transport, transcription and persistence dependencies were fakes. Live provider recovery, public ingress, real-line behavior and production database integration remain unverified; Stage 4 and pilot gates stay open. See the top completion record in `CURRENT_TASK.md` for scope and exact checks.

### Offline signed WebSocket checkpoint

Five additional tests now exercise successful WebSocket authentication and the installed TAC stream handler through the composed app. Synthetic PCMU frames reach both model and transcription fake sockets unchanged; model audio is routed back with the registered StreamSid; a completed provider tool event captures only scripted completed transcription, and duplicates execute once. Stop, caller disconnect and model EOF close both fake sockets and retire local call/conversation state. A forged signature or absent signed inbound CallSid context starts no transport. Application code was unchanged.

Acceptance on 2026-10-12: 5 targeted tests passed; the full suite ran 260 tests (251 passed, 9 PostgreSQL integration tests skipped), with compileall and diff checks passing. The real adapter/handler and transcription acknowledgment validation ran against JSON fake sockets; external connection/telemetry and persistence boundaries were faked. Scripted transcription/acknowledgments do not establish real speech recognition, disclosure playback, audio quality, latency or interruption. Actual credentials, ingress, provider runtime, real-line and production database gates remain open; see the top `CURRENT_TASK.md` record for exact scope/checks.

### Offline stream ownership checkpoint

The local call registry now admits one stream owner for an active signed CallSid. A second socket is rejected before it can overwrite SDK call state. A repeated start on the same socket is rejected before changing its audio-fork identity; the offending stream is cleaned up, and another pending signed call remains untouched. Three additional signed WebSocket tests reproduce the prior state-overwrite, connection-cleanup and CallSid-switch defects and verify the guards. The first-start unit test now begins with pending context and verifies the SDK registration activates it once.

Acceptance on 2026-10-12: 8 WebSocket tests and 20 combined adapter tests passed; the full suite ran 263 tests (254 passed, 9 PostgreSQL integration tests skipped), with compileall and diff checks passing. All external sockets/telemetry and persistence were fakes. This is local process evidence; actual ingress, provider runtime, real-line and production database behavior remain unverified. We remain in Stage 4, and Stage 5 requires live acceptance. See the top `CURRENT_TASK.md` record for changed files and exact commands.

### Offline lead-flow checkpoint

Four additional signed WebSocket rehearsals now cover the first-pilot manual-callback path through the existing provider/session/backend code. Completed scripted problem text is captured, two invalid postcode attempts lead to an explicit nullable-address lead, owner notification stays pending, and the backend returns callback routing. Signed inbound caller identity and backend classification replace forged model fields. Duplicate events execute once; fresh delegations with the same business keys reconcile to one fake lead and notification entry.

Failure checks prevent notification/callback after failed lead persistence or a committed lead whose audit failed, until an explicit audited lead retry succeeds. A committed notification enqueue with a lost response returns failure; an explicit retry reconciles the existing pending entry without automatic replay or duplicate queueing. No application code changed.

Acceptance on 2026-10-12: 12 WebSocket tests passed; the full suite ran 267 tests (258 passed, 9 PostgreSQL integration tests skipped), with compileall and diff checks passing. Classification, sockets, telemetry and persistence were fakes; caller-name/consent/source inputs were scripted. This verifies local orchestration, not real speech extraction, caller confirmation, production durability or SMS delivery. All Stage 4 live gates remain open and Stage 5 is not started. See the top `CURRENT_TASK.md` record for exact scope/checks.

## Stage 4 operations preparation record

**Stage 4 operations preparation (2026-10-12):** Backend-only `PilotOperations` now supports aggregate monitoring, bounded six-month-expiry purge and selected business/lead/session-audit deletion; lead removal cascades its outbox. No schedule or endpoint is deployed. Operator-only SMS recovery verifies the exact lead notification and provider identity before committing a lost SID plus minimal operator audit atomically; no automatic resend or marker reset. Protected lazy PostgreSQL/Redis factories are prepared with finite waits and no retries. Optional drivers remain absent and installation approval is pending. Final offline acceptance: 401 tests passed, zero skipped, including 22 real isolated SQL checks and 10 intercepted-SDK checks. No credentials or provider request were used. Before first customer, approve/verify actual storage, jobs/alerts/operator authorization, Redis/provider/backup deletion coverage, ingress and real calls. See the concrete proposal and remaining gates in `STAGE_4_ACCEPTANCE.md`; Stage 4 remains open.
