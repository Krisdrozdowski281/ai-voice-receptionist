# Current Task

## Fixes after the first real browser calls (Claude, 2026-12-27)

**Scope (owner-approved, including the safety classifier change):** phone number handling, saved confirmation, classifier instructions, a classifier check, and saved results. Safety script wording and fixed emergency rules unchanged.

**Evidence:** the owner supplied one result ("water", 2026-12-21, 86 billed seconds). The radiator fault was classified `unknown`, the lead was saved without name or postcode, and the voice asked for a phone number three times. The emergency line was not said, so escalation was not tested. Results for the other two scenarios were not kept.

**Changed:** `app/openai_problem_assessor.py`, `app/backend_tools.py`, `app/pilot_tools.py`, `app/browser_test.py`, `app/browser_test_page.{html,css,mjs}`, new `app/classifier_check.py` and `check-safety-classifier.cmd`, tests, `.gitignore`, `HANDOVER.md`.

**Checks:** full suite 459 tests, OK, 22 skipped (PostgreSQL); `compileall` and `git diff --check` passed; page driven in Chrome against a fake OpenAI side. The new classifier instructions have **not** been run against the real model.

**Open:** owner runs the classifier check, then repeats all three calls; phone provider choice.

---

## Browser voice test (Claude, 2026-12-21)

**Scope (owner-approved plan):** A loopback page to talk to the receptionist through the microphone, reusing the existing voice, triage and lead code with in-memory storage. Limits: 3 minutes per call, $2 total. The owner adds the key and makes the calls. No phone provider, database, text message, deployment or pilot authority.

**Changed:** new `app/browser_test.py`, `app/browser_test_page.{html,css,mjs}`, `app/pilot_tools.py` (tool dispatch moved out of the Twilio module), `start-browser-test.cmd`, `tests/test_browser_test.py`; fixes in `app/live_sideband.py`, `app/openai_live_provider.py`, `app/openai_problem_assessor.py`, `app/voice_credentials.py`, `app/twilio_backend_tools.py`, `app/twilio_receptionist_copy.py`; three existing test files, `.gitignore`, `HANDOVER.md`. Defects fixed are listed in `HANDOVER.md` Section 0.

**Checks:** full suite 448 tests, OK, 22 skipped (PostgreSQL); `compileall`, `git diff --check` and the 6 browser-audio tests passed. The page was also driven in Chrome against a fake OpenAI side: start, tool results, end call, rejected key, desktop and phone widths. No provider request was made.

**Open:** owner's three real calls; `start-browser-test.cmd` not yet run on Windows; phone provider choice.

---

## Voice model change and handover refresh (Claude, 2026-12-21)

**Scope (owner request):** Move the voice model from `gpt-live-1` to `gpt-live-1.2` and rewrite `HANDOVER.md` Section 0 as done / to do. No provider request, credential access, install in this checkout, or phase advancement.

**Changed:** `app/config.py` (new `GPT_LIVE_MODEL`), `app/openai_live_provider.py`, `app/twilio_app.py`, seven test files, `HANDOVER.md`, this record.

**Checks:** `python -m unittest discover -s tests` with TAC 2.5.0, OpenAI SDK 3.74.1 and Python 3.13, run on a copy outside this checkout because `.venv` is missing here: 430 tests, OK, 22 skipped (same as before the change). `compileall` and the 6 browser-audio tests passed. Fake-only; no real `gpt-live-1.2` session was opened.

**Owner decisions (2026-12-21):** drop Twilio; test the voice in a browser first; accept offline checkpoint `d30e789`; amend `ARCHITECTURE.md` to GPT-Live-1.2 (A12); commit and push this work to `main`. No paid session, provider setup or pilot is authorized.

**Open:** `.venv` rebuild; browser-test plan and spend limit; replacement phone provider.

---

## Continuation review (Codex, 2026-11-20)

**Record-only scope:** Review the existing Stage 4 host-assembly checkpoint and rerun its documented fake-only checks. Preserve the pending owner acceptance and setup/live gates. Update this task record only; check the actual documentation diff and `git diff --check`, then commit/push that file to the verified existing branch/upstream. No new implementation scope is selected.

**Result:** Reviewed checkpoint `d30e789b831e147a7c5acfad5cf56e8a1e5ef8b5`. With `TAC_ANALYTICS_DISABLED=true` set for the test process, `.venv\Scripts\python.exe -m unittest tests.test_pilot_host_config tests.test_pilot_worker tests.test_pilot_host -v` passed **29 tests**, zero skips, in 4.863 seconds. These use fake storage/provider boundaries and do not establish live readiness. The installed Token Optimizer 5.13.73 `codex_doctor.py --project "D:\Dev Files\AI Voice receptionist"` reported **18 OK, 4 WARN, 0 FAIL**; no hook/settings changes. Module-presence checks confirm `psycopg` and `redis` are still absent; no credential values or `.env` were read.

**Outstanding work and boundary:** The host checkpoint below still awaits owner review; this technical check does not manufacture acceptance. Kris's latest requested email wording is complete. Kris has stated the intention to discontinue Twilio over its onboarding information requests; this run therefore does not restart Twilio setup or enable its host. A browser-microphone prototype was recommended in the conversation, but its implementation was not subsequently requested. No transport/provider replacement is inferred. Driver installation and local test-host setup remain pending approval; live provider tests, calls/SMS, serving/deployment and Stage 5 entry remain unapproved. Continue after the owner selects the next setup/test path. Existing unrelated stage-runner changes, `.cline/`, `.codex-remote-attachments/` and `grep_arch.py` are preserved.

---

## Selected Stage 4 batch: explicit pilot host assembly and bounded worker (Claude, 2026-11-14)

**Pre-edit scope:** Add `app/pilot_host_config.py` (explicit mapping/file loader and names-only preflight for the full host settings: voice, business, models, owner SMS routing, script allow-list, PostgreSQL and Redis), `app/pilot_worker.py` (explicitly started, bounded notification/snapshot/purge loops using the already proposed 30-second snapshot and five-minute/ten-pass purge schedule; aggregate sanitized records only) and `app/pilot_host.py` (one explicit assembly of the existing lazy storage factories, runtime, assessor, SMS provider and composed app, with lifespan-owned worker/client shutdown and an opt-in serve command). Extend `app/main.py` and `app/pilot_runtime.py` only to pass an optional lifespan. Add unit/failure-path tests with fakes. Update `.env.example`, `STAGE_4_ACCEPTANCE.md`, `BUILD_PLAN.md` and `HANDOVER.md`.

**Checks:** targeted new tests; full `.venv\Scripts\python.exe -m unittest discover -s tests`; `.venv\Scripts\python.exe -m compileall -q app tests`; `git diff --check`; diff review; scoped commit/push to verified `origin/main`.

**Boundaries:** Credentials are intentionally absent (the owner adds them later); none are read. No install/download, provider request, server start, real call/SMS, staging/production write or phase advancement. Workers and notifications default to off; the module-level `app.main.app` stays closed. Safety scripts, wording and triage are unchanged. The 14 tool contracts are unchanged.

**Status:** Implemented and checked offline; awaiting owner review. Stage 4 remains open.

### Completion record (2026-11-14)

- `app/pilot_host_config.py`: `load_pilot_host_settings` validates an explicit mapping/file into protected settings (voice, business, models, owner SMS routing, script allow-list, PostgreSQL, Redis). Errors and the `python -m app.pilot_host_config` report contain setting names/statuses only. Optional settings default closed: no classification model, empty script allow-list, no CA file.
- `app/pilot_worker.py`: `PilotWorker` repeats the existing bounded notification, snapshot and purge passes on an explicit schedule; it adds no retry/resend/deletion rule. Failures become `unavailable` with `attention`, never zero/healthy. Records are aggregate counts only; a failing record sink does not stop passes.
- `app/pilot_host.py`: `build_pilot_host` assembles existing factories/adapters with no I/O; notifications and operations are opt-in; the lifespan starts an enabled worker and closes clients. `python -m app.pilot_host` is a dry run unless `--serve` is given, binds loopback by default and prints fixed statuses.
- Finding: TAC 2.5.0 sends usage telemetry (account SID) to a third-party analytics service unless `TAC_ANALYTICS_DISABLED=true`. Assembly now fails closed while telemetry is active unless explicitly allowed; recorded as a new gate.
- `app/main.py` and `app/pilot_runtime.py` gained only an optional `lifespan` argument.
- Checks: `tests.test_pilot_host_config` (10), `tests.test_pilot_worker` (8), `tests.test_pilot_host` (11) passed. Full `.venv\Scripts\python.exe -m unittest discover -s tests`: **430 tests, OK, 22 skipped** (the PostgreSQL integration tests; no disposable container was started because no SQL changed). `compileall` and `git diff --check` passed. Real dry runs without settings returned `invalid_configuration` / `incomplete` as expected.
- Not verified: real settings, storage drivers (still not installed), connections, uvicorn serving, ingress/proxy headers, worker behaviour on a real host, any provider request, call or SMS. The worker cadence and notification interval are proposals awaiting owner approval.
- Changed files: the three new modules and their three test files, `app/main.py`, `app/pilot_runtime.py`, `.env.example`, `CURRENT_TASK.md`, `STAGE_4_ACCEPTANCE.md`, `BUILD_PLAN.md`, `HANDOVER.md`. Unrelated stage-runner edits, `.cline/`, `.codex-remote-attachments/` and `grep_arch.py` preserved.

---

## Selected Stage 4 batch: operational controls and manual SMS recovery

**Pre-edit scope:** Add `app/pilot_operations.py` with explicitly invoked, business-scoped PostgreSQL retention previews, bounded expired-record purge, lead/session deletion and aggregate notification/retention monitoring. Add a manual lost-SID recovery path to the existing SMS provider/repository, verifying provider identity and exact rendered lead body before an atomic audited reference attachment. Add unit/failure-path and isolated SQL regression tests. Update acceptance/build/handover records and supply concrete storage/host setup and operator instructions. Preserve all 14 voice tools and closed defaults.

**Checks:** Targeted operation/recovery tests; exact SQL on the cached network-isolated tmpfs PostgreSQL test container; full unittest suite, compileall, diff check and actual diff review; existing codex-doctor; scoped commit/push to verified existing branch/upstream. Remove only the verified task-created container.

**Boundaries:** No secrets read, provider request, install/download, staging/production write, scheduler, deployed endpoint, public ingress or phase advancement. Destructive operational methods are implemented/tested only against fakes and the disposable engine; a host must authorize each production deletion and retention schedule. Manual recovery is operator-only and requires separate approval before an actual provider fetch. Redis image/driver is unavailable locally, so actual Redis checks and storage-driver installation remain setup gates.

**Status:** Accepted as an offline operational-control checkpoint. Stage 4 remains open until actual storage/host/live acceptance and owner pilot approval.

**Owner acceptance recorded (2026-10-12):** Kris said, "I accept and keep task record." Acceptance is recorded for the completed offline checkpoint `b123d962d783fd450ea1f92ff471a3c89a32a41d`, pushed and verified on `origin/main`, with the 401-test result and remaining gates retained below. This acceptance does not close Stage 4 or approve driver installation, storage-host setup, staging migration, provider requests, real calls or pilot entry. No new implementation or external business action is part of this record update. Check: review this documentation diff and run `git diff --check`; scoped documentation commit/push to the verified existing branch/upstream.

**Scope extension before editing:** Add explicit protected PostgreSQL/Redis settings and lazy storage-client factories in `app/storage_clients.py`, with mock-driver configuration/failure tests. Fixed timeout/retry/TLS/pool parameters cannot be overridden through connection URLs. Declare an optional `storage` dependency group without installing it. Constructor/client creation must not connect or start background work; production connectivity, DNS timing, actual drivers and Redis Lua remain unverified until approved setup.

### Completion record (2026-10-12)

- `PilotOperations` implements aggregate health snapshots, bounded expired-record purge and selected lead/session-audit deletion under the injected business scope. Purge uses existing six-month expiry metadata, fixed identifiers, parameterized limits and row locks; both table deletes share one transaction. Lead deletion cascades outbox rows. Failed snapshots propagate unavailable rather than reporting zero. No endpoint, scheduler or production deletion is enabled; Redis/provider/backups and broader subject erasure remain host-policy work.
- Operator-only `recover_unknown` verifies candidate SID/account/route/direction and exact stored-lead notification body through one bounded provider fetch. Attachment and minimal operator audit commit atomically; active leases, existing SIDs and expired leads block attachment. Actual SQL verifies one winner across competing transactions and rollback of the SID attachment if auditing fails. Send markers are preserved and no replacement SMS is created. A returned receipt is not persisted delivery; the separately authorized normal worker reconciles the known SID. SDK tests intercepted HTTP in memory; no real fetch occurred.
- Protected `PostgresSettings`/`RedisSettings` and explicit lazy factories provide selected endpoints, remote verified TLS/CA, fixed timeouts, zero retries and bounded Redis pooling. PostgreSQL has an explicit address, transactional connections and rejects libpq override names without reading values. Failure messages are sanitized. Constructors start no connection; creating Redis starts no ping/worker. Optional `storage` dependencies are declared only. Drivers are still absent; actual Python-driver/server compatibility and end-to-end timing remain unverified. Driver-install approval was requested as required by the project; no approval was inferred from the general continuation request.
- Added 43 tests: operations 11, storage factories 12, SMS recovery 7, repository recovery 4, exact SQL integration 7, installed SDK recovery 2. Targeted commands `.venv\Scripts\python.exe -m unittest discover -s tests -p test_pilot_operations.py -v` (11), `test_storage_clients.py` (12), `test_twilio_owner_sms.py` (25), `test_postgres_repository.py` (25), `test_provider_adapter_sdk.py` (10), and `test_postgres_integration.py` (22 with the selected disposable container) passed. Final full command with `$env:VOICE_STAGE2_TEST_CONTAINER='voice-receptionist-stage2-test'`: `.venv\Scripts\python.exe -m unittest discover -s tests -v` — **401 tests passed, zero skipped**, 14.612 seconds. `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. Existing codex-doctor: 11 OK, 3 WARN, 0 FAIL; no hook/settings changes.
- Real SQL used cached PostgreSQL 17.11 in task-created container `9b4b3f8ba2f424ac07c5191eeefcd7727105fcf0f2ba88e6202591c429ac7b1b`, with `--pull=never`, `--network none`, tmpfs data/socket storage, no ports/volumes. Isolation was inspected before writes; the verified container was stopped/removed and absence confirmed. No other container/service was touched. Redis image and project drivers are unavailable; no download/install occurred.
- Prepared concrete storage acceptance, monitoring/retention schedule, private operator deletion and lost-SID recovery proposals in `STAGE_4_ACCEPTANCE.md`. Required next approval is project driver installation, followed by approved disposable Redis/local test-host setup and actual storage acceptance. Credentials, owner wording/recipient/model, staging migration/host/ingress and real calls remain separate gates. Stage 5 is not started. No secrets read, provider/telemetry request, call/SMS, deployment, paid action, RAG or production migration.
- Final review tightened PostgreSQL address typing to reject integer/bool values accepted by Python's IP parser. The strengthened 12 factory checks passed; the complete final suite was rerun on a fresh equally isolated container `e49909b9001d89fb8583cb43d147b4d78882e255702ec0601a389c58cfac90a3`: **401 passed, zero skipped**, 19.436 seconds. Compileall/diff checks passed. Its identity/isolation was verified, then it was stopped/removed and absence confirmed. Both task-created engines are gone.
- Changed files: `app/pilot_operations.py`, `app/storage_clients.py`, `app/postgres_repository.py`, `app/owner_sms.py`, `app/twilio_owner_sms.py`, `pyproject.toml`; operations/storage/repository/SMS/SDK/SQL tests; `CURRENT_TASK.md`, `STAGE_4_ACCEPTANCE.md`, `BUILD_PLAN.md`, `HANDOVER.md`. Actual implementation/diff reviewed; scoped Git handoff follows. Preserve unrelated stage-runner edits, `.cline/` and `grep_arch.py`.

---

## Selected Stage 4 batch: classification and owner SMS provider adapters

**Outcome:** Implement explicitly injected OpenAI Responses classification and Twilio owner-SMS adapters; bind recipient/template rendering to backend configuration and durable lead data. Commit a dispatch marker before SMS submission, persist the provider SID, and reconcile only known SIDs. Unknown sends must never be treated as absent or automatically repeated. Keep all default routes and live gates closed.

**Pre-edit scope:** New `app/openai_problem_assessor.py`, `app/owner_sms.py`, `app/twilio_owner_sms.py`, `app/stage4_sms_dispatch.sql` and corresponding assessor/owner-SMS/SDK transport tests. Extend `app/postgres_repository.py`, its unit and SQL integration tests, and `app/pilot_runtime.py`/its tests only as needed for explicit adapter assembly. Update this record, `BUILD_PLAN.md`, `HANDOVER.md` and `STAGE_4_ACCEPTANCE.md`. Preserve existing contracts, configured categories, deterministic safety priority and first-pilot prohibitions. No default model or new provider selection.

**Required checks:** Targeted adapter/repository/runtime tests; installed SDK requests through in-memory/fake HTTP transports; exact new SQL on the cached isolated disposable PostgreSQL engine; full `.venv\Scripts\python.exe -m unittest discover -s tests -v` with the selected disposable container; `.venv\Scripts\python.exe -m compileall -q app tests`; `git diff --check`; actual diff review and scoped commit/push. Run existing Token Optimizer doctor without changes. Inspect/remove only the task-created PostgreSQL container; use `--pull=never`, `--network none`, tmpfs data/socket storage, no ports/volumes.

**Boundaries:** Approved offline Stage 4 integration. Public documentation reads are permitted; no real credentials/`.env` reading, authenticated provider/telemetry request, actual call/SMS, deployment, production migration, installation, RAG, pricing/booking, scheduler or phase advancement. Migration is an unapplied proposal except on the disposable test engine. Owner wording and recipient remain explicit live approval items. Preserve unrelated work and stage-runner history.

### Completion record (2026-10-12)

- Accepted as one offline Stage 4 provider-adapter batch. `OpenAIProblemAssessor` uses the explicitly supplied model and installed Responses structured-output parser with the existing `Classification` schema. It keeps raw caller text separate from backend instructions, disables SDK retries and provider response storage, reserves a three-second classification budget and returns unknown on refusal, malformed/cross-category output, incomplete response, timeout or provider error. Cancellation propagates. Deterministic emergencies continue to bypass the model; no model was selected or changed for live use.
- `OwnerSmsConfig`/`render_owner_sms` provide one concrete `owner_lead` wording proposal with explicit secret owner/sender numbers, existing durable lead validation, unresolved-field labels and bounded single-line caller fields. Notification cropping does not modify the stored raw problem. No caller/model field chooses the recipient. Wording/recipient approval is still required before a real send.
- `TwilioSmsTransport` wraps an explicit installed async SDK client with a non-pooling, non-retrying HTTP session and a timeout at most three seconds; it rechecks mutable configuration before each request. `TwilioOwnerSmsProvider` verifies returned SID/account/owner/sender/direction, commits a one-use dispatch marker before submitting, stores the SID before interpreting status, and reconciles the recorded SID on later passes. Sent/queued states remain pending; delivered records the UTC observation time rather than misusing date_sent. Terminal failed messages are not automatically recreated. Missing SID after a committed marker stays unknown for manual reconciliation; no fabricated provider idempotency API or authoritative absence from a failed fetch.
- Added unapplied migration proposal `app/stage4_sms_dispatch.sql` (version 002 after version 001). Repository methods use parameterized business-scoped context/reservation/reference queries, require an unexpired lead and active lease for reservation, accept only one reservation, preserve late saved SIDs during worker completion and refuse a different saved reference. It was applied only to the disposable test engine.
- Added 53 tests: assessor 13, SMS policy/provider 18, installed SDK 8, repository 7, SQL integration 5 and runtime assembly 2. Actual SDK requests were intercepted by in-memory OpenAI HTTP and fake Twilio HTTP transports. Review found that a corrupted stored SID reached the fetch boundary; a failing regression now passes after validation before provider lookup. Runtime tests verify backend category/raw-text persistence and marker commit before the fake SMS request. Real SQL tests execute the exact adapter statements, including one winner across concurrent transactions, lease expiry, immutable/late SID persistence and expired-lead rejection.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -p test_openai_problem_assessor.py -v` (13 passed); corresponding commands for `test_twilio_owner_sms.py` (18), `test_provider_adapter_sdk.py` (8), `test_postgres_repository.py` (21), `test_pilot_runtime.py` (13) and `test_postgres_integration.py` (15). With `$env:VOICE_STAGE2_TEST_CONTAINER='voice-receptionist-stage2-test'`, full `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed **358 tests, zero skips**. `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. Token Optimizer doctor: 11 OK, 3 WARN, 0 FAIL, no changes.
- SQL used cached PostgreSQL 17.11, `--pull=never`, `--network none`, tmpfs-only storage, no TCP listener/ports/volumes; isolation was inspected before writes. The verified task-created container was stopped/removed and no matching container remains. Python PostgreSQL/Redis drivers remain absent; DB-API, Redis and providers were fake boundaries. No install, credential reading, real provider/telemetry request, call/SMS, public server, deployment or production migration occurred.
- Changed files: `app/openai_problem_assessor.py`, `app/owner_sms.py`, `app/twilio_owner_sms.py`, `app/stage4_sms_dispatch.sql`, `app/postgres_repository.py`, `tests/test_openai_problem_assessor.py`, `tests/test_twilio_owner_sms.py`, `tests/test_provider_adapter_sdk.py`, `tests/test_postgres_repository.py`, `tests/test_postgres_integration.py`, `tests/test_pilot_runtime.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, `HANDOVER.md` and `STAGE_4_ACCEPTANCE.md`. Existing contracts/dependencies/default routes and unrelated files are preserved.
- Stage 4 remains open and Stage 5 is not started. Remaining work is actual storage/host configuration and validation, approved backend model/owner SMS configuration, retention/monitoring, public ingress and owner-authorized real-line acceptance. `STAGE_4_ACCEPTANCE.md` records the next batch and the unresolved lost-SID recovery limitation. No phase acceptance or live approval is inferred from offline results.
- Final review also established that the installed Twilio SDK forwards timeout=None on these operations. A failing hanging-request regression was fixed by enforcing the configured deadline in the transport itself. Targeted SDK acceptance then passed eight tests; the final full suite passed 358. A fresh equally isolated test engine was used for this final rerun and removed after acceptance.
- A further failing configuration regression proved that a sync OpenAI parser could be supplied at the async boundary and block its budget. Constructor and invocation guards now require an async parser before requesting; the targeted assessor suite passed 13 tests and the final full acceptance passed 358. All task-created test containers were removed.
- The final schema-upgrade regression initially failed because legacy attempted/unknown rows acquired no dispatch marker. Version 002 now backfills markers for prior attempts, unknown outcomes or known SIDs, so an upgrade cannot authorize repeating an earlier uncertain action. All 15 real SQL tests and the final full suite (358 tests, zero skips) passed afterward.

---

## Selected Stage 4 batch: backend runtime, notification processing and acceptance handoff

**Outcome:** Wire existing PostgreSQL repository/audit and Redis problem-store adapters into fresh per-call backends and the existing explicitly composed TAC host. Add bounded selection/processing of due owner notifications using the existing lease/reconciliation worker, with queue-age monitoring and no automatic scheduler. Prepare one Stage 4 acceptance record distinguishing local evidence from required live checks.

**Pre-edit scope:** New `app/pilot_runtime.py`, `app/owner_notifications.py`, `tests/test_pilot_runtime.py`, `tests/test_owner_notifications.py`, and `STAGE_4_ACCEPTANCE.md`; extend `app/postgres_repository.py`, `tests/test_postgres_repository.py`, and `tests/test_postgres_integration.py`; update `CURRENT_TASK.md`, `BUILD_PLAN.md`, and relevant runtime/acceptance sections of `HANDOVER.md`. Preserve the 14 tool contracts, existing validator behavior, script/template allow-lists, first-pilot scope, default closed app and all live approval gates. No provider protocol/model invention or driver installation.

**Required checks:** Targeted runtime/notification/repository tests; full `.venv\Scripts\python.exe -m unittest discover -s tests -v`; `.venv\Scripts\python.exe -m compileall -q app tests`; `git diff --check`. Docker is already running and cached `postgres:17-bookworm` is available. Use only a new disposable `voice-receptionist-stage2-test` container with `--pull=never`, `--network none`, tmpfs-only database/socket storage and no published ports to run existing/new SQL tests via `VOICE_STAGE2_TEST_CONTAINER`. Inspect isolation before writes; remove only this task-created container after checks. No download/install or existing service/database is used. Record unavailable checks accurately rather than substitute provider services.

**Boundaries:** Larger approved offline Stage 4 batch. Explicit injected connections/clients/providers only; runtime construction performs no I/O, notification processing runs only when its host explicitly invokes it, and only fakes are invoked here. No actual credentials or `.env` reading, OpenAI/Twilio/telemetry request, public listener, real call/SMS/transfer, deployment, production migration, pricing/booking, RAG, installs or phase-gate advancement. SQL writes are confined to the disposable network-isolated test engine. Owner credentials and explicit live acceptance remain required before Stage 5. Preserve unrelated local changes and historical stage-runner files.

### Completion record (2026-10-12)

- Accepted as one larger offline Stage 4 runtime/integration batch. `app.pilot_runtime` wires the existing PostgreSQL repository/audit and Redis problem store into fresh per-call backends, preserving one business scope, independent triage/locks/acknowledged leads and explicit script/template allow-lists. An absent assessor remains unknown and blocks normal flow. Explicit composition uses matching protected credentials and the existing approved copy/TAC factory/host; the default app remains closed. No constructor initiates database/provider work or starts a worker.
- `PostgresRepository.due_sms_keys` selects a deterministic bounded batch for its business, excluding delivered rows, future retries and active leases. `OwnerNotificationService.run_once` processes only an explicitly requested pass through the existing lease/reconciliation worker, continues after individual processing errors and records queue-age overdue/unknown monitoring. Limit is 1-100 (default 25); injected iterators are bounded and keys deduplicated. Counts are worker attempts, not delivery claims. No scheduler or live SMS implementation is enabled.
- Eleven new runtime tests and ten new notification tests cover fresh call state, actual adapter wiring with fake connections, signed/forged inbound composition, closed default routes, explicit allow-lists and credentials, storage failure, fail-safe missing classification, no auto-start, retry reconciliation, competing claims, unavailable queues, partial failures, monitor failure, bounded iteration and cancellation. Review found that a modified protected TAC config bypassed initial local validation; a failing regression now passes after composition revalidates all voice settings, requires a normalized domain, and rejects unselected Orchestrator/Knowledge/transfer settings. Two additional DB-API tests verify scoped selection and rejected limits; a new integration test executes the exact production SELECT on real PostgreSQL, verifies the full eligible set (including expired leases) and then separately verifies LIMIT ordering.
- Restored all previously skipped SQL acceptance checks using cached `postgres:17-bookworm`, observed PostgreSQL 17.11. Initial stock-entrypoint setup failed because its internal psql expected a different Unix socket path; both stopped task-created containers were removed. Successful disposable engines used the postgres OS user, direct initdb/postgres startup, `--pull=never`, `--network none`, tmpfs data/socket directories, no TCP listener, ports or volumes. Isolation was inspected before writes. All 10 SQL tests and the initial full suite passed. After review strengthened config/SQL checks, a fresh equally isolated engine passed the final full suite. Both successful containers were stopped/removed by their verified task-created IDs; no matching container remains. No download/install or existing database/service was used.
- Added `STAGE_4_ACCEPTANCE.md` with observed evidence, unresolved integration/live gates, the next offline adapter batch and a proposed three-call acceptance package requiring separate approval. Actual `psycopg` and `redis` project drivers are absent; classification/SMS adapters, approved host setup, actual Redis/DB-API operation, live ingress/phone behavior, retention operation and delivery timing remain open. No phase acceptance is manufactured.
- Changed files: `app/pilot_runtime.py`, `app/owner_notifications.py`, `app/postgres_repository.py`, `tests/test_pilot_runtime.py`, `tests/test_owner_notifications.py`, `tests/test_postgres_repository.py`, `tests/test_postgres_integration.py`, `STAGE_4_ACCEPTANCE.md`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and `HANDOVER.md`. No existing contracts, vendor files or dependencies changed; unrelated working-tree files are preserved.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -p test_pilot_runtime.py -v` (11 passed), the same command with `test_owner_notifications.py` (10 passed), and with `test_postgres_repository.py` (14 passed). With `$env:VOICE_STAGE2_TEST_CONTAINER='voice-receptionist-stage2-test'`, the same command with `test_postgres_integration.py` passed (10 tests), and `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (**305 tests, zero skips**, including the final strengthened SQL check). `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. Token Optimizer doctor reported 11 OK, 3 WARN, 0 FAIL; no hook/settings changes.
- Stage 4 remains open; Stage 5 is not started. Credentials remain private and unchecked. No OpenAI/Twilio/telemetry request, real call/SMS, deployment, production migration, paid action or install occurred. Continue the next offline adapter batch without routine permission stalls; driver installs, credentials, live actions and pilot entry retain explicit approval requirements.

---

## Selected Stage 4 offline configuration preflight task

**Outcome:** Add a backend-owned local command that reports the seven required OpenAI/Twilio configuration names as missing/present/invalid without displaying values. Validate complete input using the existing credential loader and protected TAC config adapter. Read only an explicitly requested file or process environment; default invocation reads neither. Successful syntax validation must not claim live readiness or enable providers/routes.

**Pre-edit scope:** New `app/voice_preflight.py` and `tests/test_voice_preflight.py`, plus `CURRENT_TASK.md`, `BUILD_PLAN.md`, and the local credential/checkpoint sections of `HANDOVER.md`. Keep existing validator behavior, dependency versions, application composition and approval gates intact. No deployment/bootstrap/provider client construction.

**Required checks:** `.venv\Scripts\python.exe -m unittest tests.test_voice_preflight -v`, `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, `.venv\Scripts\python.exe -m app.voice_preflight --help`, and `git diff --check`. Exercise CLI paths only with explicit fake mappings/temporary files in tests; do not run it against actual credentials or the real `.env`. Review/commit/push only scoped files after acceptance.

**Boundaries:** Approved Stage 4 offline configuration work only. No actual credential/`.env` reading, provider or telemetry request, server listener, real call, live storage/SMS/transfer, paid action, deployment, production migration, pricing/booking, RAG, installs or phase-gate change. Report local syntax separately from unperformed live verification. Preserve unrelated local changes.

### Completion record (2026-10-12)

- Accepted as an offline configuration checkpoint within Stage 4. New `app.voice_preflight.check_voice_configuration` reads only an explicit mapping and optional file path, selects the seven known configuration fields, and validates complete inputs through the existing credential loader/protected TAC adapter. No providers, application routes, clients or listeners are constructed.
- `python -m app.voice_preflight` reads neither process variables nor a discovered `.env`. `--env-file PATH` explicitly selects a file; `--use-environment` explicitly selects process variables, which override file entries including blanks. File parsing disables interpolation and does not mutate the process environment. The command was exercised only with fake mappings/files in tests; the separate help invocation loads no configuration.
- Reports contain names/statuses only, with `configuration_status` of `incomplete`, `invalid`, `valid` or `unavailable` and `live_verification=not_performed`. Missing fields are reported together; complete input reports the first invalid field. `present` is not a per-field validation assertion. File failures mark fields `unchecked` and never fall back to another source. Exit 0 means local syntax passed; exit 1 means incomplete/invalid/unavailable input; malformed CLI arguments exit 2.
- Fourteen tests cover all seven validators, absent/blank/wrong-type inputs, first-error semantics, secret-free repr/JSON/CLI output, explicit sources and precedence, disabled interpolation, unchanged default app routes, blocked network/file I/O on mapping-only checks, failed files, generic internal failures, and help without configuration loading. An additional failing regression demonstrated that standard argparse echoed an unknown fake private argument; a private parser now returns a fixed message and usage without echoing arguments. The regression passes.
- Changed files: `app/voice_preflight.py`, `tests/test_voice_preflight.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and `HANDOVER.md`. Existing validators, application composition, vendor files, dependencies and approval gates are unchanged.
- Checks: `.venv\Scripts\python.exe -m unittest tests.test_voice_preflight -v` passed (14 tests); `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (281 tests ran: 272 passed, 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests`, `.venv\Scripts\python.exe -m app.voice_preflight --help`, and `git diff --check` passed. The installed Token Optimizer `codex_doctor.py --project "D:\Dev Files\AI Voice receptionist"` reported 11 OK, 3 WARN, 0 FAIL; no hook/settings changes.
- Actual credential provisioning/ownership, phone capabilities, public ingress, provider runtime/recovery, real-line disclosure/audio/latency/interruption, production persistence and SMS delivery remain unverified. Stage 4 remains open; Stage 5 is not started. No actual credentials were checked, and no provider request, real call, paid action or deployment occurred. Unrelated local work remains outside the checkpoint.

---

## Selected Stage 4 offline lead-flow task: capture, commit and owner notification

**Outcome:** Rehearse the first-pilot manual-callback path through signed inbound HTTP/WebSocket requests and the installed TAC stream handler. Capture trusted completed caller text, reject two invalid postcode attempts, save a nullable-address callback lead, queue owner notification and return the backend-selected callback route. Verify duplicate events and idempotent retries, failed lead persistence, a committed lead whose audit fails, and unknown notification-enqueue outcomes without false success or automatic replay.

**Pre-edit scope:** `tests/test_stage4_websocket_rehearsal.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and the current checkpoint section of `HANDOVER.md`. Reuse real local signature/adapter/tool/lifecycle code with fake wire sockets, telemetry and in-memory storage. Expand application scope only after a regression demonstrates a defect, and record the expansion before application edits.

**Required checks:** `.venv\Scripts\python.exe -m unittest tests.test_stage4_websocket_rehearsal -v`, `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`. Review/commit/push only scoped files after acceptance.

**Boundaries:** Stage 4 offline work only. Fake credentials, fictional business/call/phone/stream IDs, synthetic audio, scripted completed transcription, fake model/transcription sockets and memory repositories. No actual credentials or `.env` reading, provider/telemetry request, listener, real call, deployment, production migration, live SMS/transfer, pricing/booking, RAG, installs or phase-gate change. Pending notification is not sent/delivered; memory persistence is not production durability. Preserve unrelated local changes.

### Completion record (2026-10-12)

- Accepted as an offline checkpoint within Stage 4. Four new tests dispatch completed provider tool events through the real signed ASGI WebSocket, installed TAC handler, per-call session/context and backend tools. External sockets/telemetry, classification and persistence use fakes. No application change was required by these checks.
- The manual-callback rehearsal captures scripted completed problem text, rejects two invalid postcode attempts, creates a lead with explicit null postcode/address/UPRN, queues one pending owner notification and obtains the backend-selected callback route. Signed inbound CallSid/phone and backend problem text/classification override forged model fields. Caller name, urgency, source and consent are scripted tool inputs; this does not establish real speech extraction or caller confirmation.
- Duplicate event copies execute once and produce one result. Fresh delegations retrying the same lead/notification keys reconcile to one fake stored lead and queue entry. Queueing returns `pending` with no delivered timestamp. Normal stream stop retires transport/session state while fake stored business data remains.
- A failed lead write returns a sanitized failure and permits neither notification nor callback. A lead committed before audit failure also returns failure and permits no follow-up until a fresh audited retry acknowledges the same lead. An enqueue that commits but loses its response returns failure without automatic replay; an explicit retry with the same key returns the existing pending entry. Private failure details do not reach model results.
- Changed files: `tests/test_stage4_websocket_rehearsal.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and `HANDOVER.md`. No application/vendor files or dependencies changed.
- Checks: `.venv\Scripts\python.exe -m unittest tests.test_stage4_websocket_rehearsal -v` passed (12 tests); `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (267 tests ran: 258 passed, 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. The installed Token Optimizer `codex_doctor.py --project "D:\Dev Files\AI Voice receptionist"` reported 11 OK, 3 WARN, 0 FAIL; no hooks/settings changes.
- Actual credential provisioning, public ingress, real provider sessions/recovery, disclosure playback, real-line audio/latency/interruption, production persistence and actual SMS delivery remain unverified. Stage 4 remains open; Stage 5 is not started. No provider/telemetry request, listener, real call, paid action or deployment occurred. Unrelated working-tree files remain outside this checkpoint.

---

## Selected Stage 4 offline ownership task: reject duplicate and switched streams

**Outcome:** Verify an active signed inbound CallSid has one stream owner. Rehearse a second authenticated socket claiming that CallSid, a repeated start on the same socket, and a start switching the socket to another pending CallSid. Rejected attempts must not replace provider state or start another model/transcription connection; unrelated pending context must remain isolated.

**Pre-edit scope:** `tests/test_stage4_websocket_rehearsal.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and the current checkpoint section of `HANDOVER.md`. Reuse the signed in-process ASGI/fake-wire rehearsal. Expand implementation scope only after a regression demonstrates a defect, and record the expansion before application edits.

**Required checks:** `.venv\Scripts\python.exe -m unittest tests.test_stage4_websocket_rehearsal -v`, `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`. Review/commit/push only scoped files after acceptance.

**Boundaries:** Existing Stage 4 offline work only. Fake credentials, fictional business/call/phone/stream IDs, synthetic audio, fake model/transcription sockets and in-memory persistence. No real credential or `.env` reading, provider/telemetry request, listener, real call, deployment, production migration, live SMS/transfer, pricing/booking, RAG, installs or phase-gate change. Preserve unrelated local changes. Real provider recovery, public ingress and real-line behavior remain unverified.

**Recorded implementation expansion:** The pre-fix module run executed 8 tests: 5 passed and 3 failed. A second socket overwrote the original provider `_CallState` before the sidecar rejected its repeated start; a repeated start on one socket left the original model socket unclosed; switching to another pending CallSid created a second model connection. Expand scope to `app/twilio_call_context.py` only: reject already-active CallSids before invoking the SDK registrar, and reject a second socket start before changing the audio fork's CallSid. Keep registry contracts, provider selection and first-pilot scope intact.

**Recorded test-fixture expansion:** The first full-suite run after the guards ran 263 tests with one error: `test_registered_stream_start_uses_the_base_provider_after_context_check` marked its CallSid active before testing the first provider start. Expand test scope to `tests/test_twilio_call_context.py` to leave that fixture pending, verify one SDK registration call, and assert it becomes active only after registration. This preserves the test's first-start purpose under exclusive stream ownership.

### Completion record (2026-10-12)

- Accepted as an offline checkpoint within Stage 4. The provider rejects an already-active CallSid before the SDK can overwrite its call state, and the audio-fork wrapper rejects a second start before its CallSid can change. This enforces stream ownership in the existing local registry; it does not establish distributed or live ingress behavior.
- Three new signed WebSocket regressions reproduce the old defects and now pass. A rejected second socket leaves the original provider state/socket usable for caller audio and normal stop cleanup. Repeated starts on the same socket retire the original call and close both fake connections; switching to another pending signed CallSid does not activate or alter that pending call. No second model/transcription connection starts on rejected attempts.
- Updated the existing first-start unit fixture to remain pending until provider registration, assert exactly one SDK registration, and verify the call becomes active afterward. All five earlier WebSocket rehearsal tests remain passing.
- Changed files: `app/twilio_call_context.py`, `tests/test_stage4_websocket_rehearsal.py`, `tests/test_twilio_call_context.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and `HANDOVER.md`. No vendor files or dependencies changed.
- Checks: `.venv\Scripts\python.exe -m unittest tests.test_stage4_websocket_rehearsal -v` passed (8 tests); `.venv\Scripts\python.exe -m unittest tests.test_stage4_websocket_rehearsal tests.test_twilio_call_context -v` passed (20 tests); `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (263 tests ran: 254 passed, 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. The installed Token Optimizer `codex_doctor.py --project "D:\Dev Files\AI Voice receptionist"` reported 11 OK, 3 WARN, 0 FAIL; no hook/settings changes.
- Stage 4 remains open: actual credentials, public ingress authentication/configuration, real provider sessions/recovery, disclosure playback, real-line audio/latency/interruption and production database integration remain unverified. Stage 5 pilot is not started. No provider/telemetry request, listener, real call, live business action or paid action occurred; unrelated local edits remain outside this checkpoint.

---

## Selected Stage 4 offline WebSocket task: signed stream lifecycle and audio routing

**Outcome:** Exercise a successful authenticated WebSocket through the composed FastAPI/TAC app and installed provider handler. Rehearse signed inbound context, stream start, inbound audio fork to GPT-Live and transcription, outbound audio, tool dispatch from completed fake transcription, stop/disconnect and cleanup with fake sockets and in-memory storage.

**Pre-edit scope:** `tests/test_stage4_websocket_rehearsal.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and the current checkpoint section of `HANDOVER.md`. Preserve the actual signature dependencies, WebSocket adapter, registry, provider handler and cleanup code. Replace only external transport/telemetry boundaries with fakes. Expand application scope only if a regression demonstrates a defect, and record the expansion before implementation edits.

**Required checks:** `.venv\Scripts\python.exe -m unittest tests.test_stage4_websocket_rehearsal -v`, `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`. Review/commit/push only the scoped accepted checkpoint.

**Boundaries:** Fake credentials, fictional phone/call/stream IDs, synthetic PCMU payloads and `voice.example.test` only. No real credentials or `.env` reading, provider/telemetry request, listener, phone call, live storage/SMS/transfer, deployment, pricing/booking, RAG, installs or phase-gate change. Fake stream/audio evidence does not verify actual disclosure playback, public ingress, audio quality, latency or full-duplex interruption. Preserve unrelated local edits.

### Completion record (2026-10-12)

- Accepted as an offline checkpoint. Five new tests exercise the real signature dependencies, FastAPI WebSocket adapter, per-call registry, installed TAC 2.5.0 provider handler/model reader and cleanup through the explicitly composed app. External model/transcription wire connections and telemetry use fakes; backend persistence is in memory. The transcription connection manager and acknowledgment checks run normally against JSON fake sockets.
- Signed inbound TwiML places the automation disclosure before the stream. A valid signed WebSocket starts the call, routes a synthetic 160-byte PCMU frame unchanged to GPT-Live and the transcription sidecar, forwards synthetic model output audio using the registered StreamSid, and dispatches a completed provider tool event using only the sidecar's scripted completed caller text. A duplicate tool event produces one backend capture/result. The scripted transcript does not prove speech recognition accuracy.
- Stop, explicit caller disconnect and model EOF each retire provider/registry/conversation state and close both fake sockets; the sidecar task finishes. Cleanup uses the installed handler's normal behavior with synthetic model acknowledgments; the tests do not establish live recovery latency. Forged WebSocket signatures are rejected before transport creation, and a signed socket with no signed inbound CallSid context creates no provider/transcription/conversation state.
- Changed files: `tests/test_stage4_websocket_rehearsal.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and `HANDOVER.md`. No application/vendor code or dependencies changed; no regression requiring an implementation expansion was found.
- Checks: `.venv\Scripts\python.exe -m unittest tests.test_stage4_websocket_rehearsal -v` passed (5 tests); `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (260 tests ran: 251 passed, 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. The installed Token Optimizer `codex_doctor.py --project "D:\Dev Files\AI Voice receptionist"` reported 11 OK, 3 WARN, 0 FAIL; no hook/settings changes.
- Actual credential provisioning, public ingress authentication/configuration, real provider sessions/recovery, disclosure playback/timing, real-line audio/latency/full-duplex interruption and production database integration remain unverified. These tests do not accept Stage 4 or advance the pilot. No real credentials, provider/telemetry request, listener, phone call or paid action was used; unrelated local edits remain outside the checkpoint.

---

## Selected Stage 4 offline recovery task: transcription/provider failures through composed app

**Outcome:** Rehearse transcription setup failure, unexpected transcription end, failure followed by queued transcript completion, GPT-Live result-send failure and provider cleanup failure using fake sockets/storage through explicit signed app composition. Verify fail-closed transcript/tool behavior, call isolation, cleanup and absence of automatic replay.

**Pre-edit scope:** `tests/test_stage4_failure_recovery.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and the current recovery section of `HANDOVER.md`. Use the protected TAC configuration and existing app factories with fake dependencies. Expand implementation scope only after a regression demonstrates a defect, and record that expansion before editing implementation.

**Required checks:** `.venv\Scripts\python.exe -m unittest tests.test_stage4_failure_recovery -v`, `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`. Review/commit/push only the scoped checkpoint after acceptance.

**Boundaries:** Continue without real credentials per owner instruction. Fake keys, fictional business/phone/call IDs, fake completed transcription and `voice.example.test` only. No real `.env` or credential reading, provider request/session, listener, phone call, live database/SMS/transfer, deployment, pricing/booking, RAG, installs or phase-gate change. The tests prove local adapter behavior, not production recovery. Preserve unrelated work.

**Recorded implementation expansion:** The initial targeted run executed 5 tests: 3 passed, 1 failed and 1 errored. Queued transcript completion repopulated the trusted cache after transcription failure, and a late provider tool event attempted to create a session after cleanup removed the call. Expand scope to `app/twilio_transcript.py` and `app/twilio_call_context.py`: stop accepting completions after failure/closure, read transcript authority through the existing failure-aware getter, and ignore tool events without a started registered call. Keep provider retry and cleanup behavior unchanged.

### Completion record (2026-10-12)

- Accepted as an offline checkpoint. The regression tests reproduced both defects before the implementation changes. Transcription completion is now ignored after failure/closure, and trusted tool context reads the failure-aware transcript getter. Provider function calls without a started registered call are ignored, so retired or pending calls cannot create a voice session from late/early events.
- Added six composed-app failure tests using signed fake inbound requests, fake sockets/transcription and in-memory backend dependencies: transcription setup failure, unexpected transcription end with stale text, completion queued after failure, model-result send failure without backend replay, cleanup failure followed by a late tool event, and a tool event before stream start. Healthy parallel calls continue; failed transcript capture rejects model-forged text and prevents normal postcode flow; no fallback transcript or automatic provider retry is used.
- Changed files: `app/twilio_call_context.py`, `app/twilio_transcript.py`, `tests/test_stage4_failure_recovery.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and `HANDOVER.md`. No vendor files or dependencies changed.
- Checks: `.venv\Scripts\python.exe -m unittest tests.test_stage4_failure_recovery -v` passed (6 tests); `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (255 tests ran: 246 passed, 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. The installed Token Optimizer `codex_doctor.py --project "D:\Dev Files\AI Voice receptionist"` reported 11 OK, 3 WARN, 0 FAIL; no hooks/settings changes.
- Actual credential provisioning, public ingress, live provider disconnect/cleanup behavior, real-line audio/latency/interruption, and production database integration remain unverified. These fake-only results do not accept Stage 4 or advance the pilot. No provider request, server listener, real call, paid action or deployment occurred. Unrelated working-tree files remain outside this checkpoint.

---

## Selected Stage 4 offline configuration task: adapt credentials to protected TAC config

**Outcome:** Build the selected TAC SDK's voice configuration from an explicitly supplied `VoiceCredentials` object plus Twilio API key/secret, phone number and public domain. Keep SDK-compatible string fields available internally while excluding credentials and the phone number from repr/serialization. Verify the result through the existing signed fake inbound app path.

**Finding:** Installed TAC 2.5.0 requires `api_key`, `api_secret` and `phone_number` in addition to account SID/auth token; `TACConfig.from_env` reads ambient variables and also permits unrelated service configuration. The project adapter must use explicit inputs and leave Conversation Orchestrator, Knowledge and transfer configuration unset so Memory stays disabled.

**Pre-edit scope:** `app/twilio_voice_config.py`, `tests/test_twilio_voice_config.py`, `.env.example`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and the local setup section of `HANDOVER.md`. Keep the existing three-field credential loader and application factories intact. No vendor edits or new dependencies.

**Required checks:** `.venv\Scripts\python.exe -m unittest tests.test_twilio_voice_config -v`, `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`. Review, commit and push the scoped checkpoint after acceptance.

**Boundaries:** Owner requested continued offline work while Twilio credentials are unavailable (2026-10-12). Fake credentials, fictional business/phone values and `voice.example.test` only. Do not read actual credentials or `.env`, construct external-service clients, contact a provider, start a listener, make a call, enable transfer/pricing/booking, deploy, install packages, perform RAG or change a phase gate. Preserve the default app and unrelated working-tree changes.

### Completion record (2026-10-12)

- Added the explicit `build_tac_voice_config` adapter and protected `ReceptionistTACConfig`. SDK fields remain strings usable by TAC, while account SID, auth token, API key/secret and phone number are excluded from repr and serialization. The adapter revalidates supplied core credentials, requires explicit additional SDK inputs and rejects malformed SIDs/phones, placeholders, insecure URL schemes, embedded URL credentials and paths/queries.
- A fake-only integration test uses the returned config with existing factories: forged signatures fail before call registration, signed TwiML contains the automation disclosure and configured stream URL, credentials do not appear in the response, and exactly the seven pilot tools remain exposed. No external-service client or provider session was started; Memory/Knowledge/Orchestrator and transfer remain disabled/unset.
- Updated `.env.example` and the local setup handover to include the installed SDK's required API key/secret, phone and public domain. Actual credential/file setup remains unverified and was not read or changed.
- Checks: `.venv\Scripts\python.exe -m unittest tests.test_twilio_voice_config -v` passed (8 tests); `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (249 tests ran, 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. Token Optimizer's installed `codex_doctor.py --project "D:\Dev Files\AI Voice receptionist"` again reported 11 OK, 3 WARN, 0 FAIL; no hook/settings changes.
- Further bounded offline work can exercise provider/transcription failure recovery through the composed app with fakes. Public ingress, actual credentials, provider runtime and real-line behavior remain open Stage 4 gates. This checkpoint does not accept Stage 4 or advance the pilot.

---

## Selected Stage 4 offline configuration task: explicit local credential loader

**Outcome:** Add a server-side credential loader for the three previously documented OpenAI/Twilio environment names. Read an optional `.env` only when the caller supplies its path; require an explicit environment mapping, validate locally, and keep credentials out of repr, serialization, and error messages.

**Pre-edit scope:** `app/voice_credentials.py`, `tests/test_voice_credentials.py`, `.env.example`, `pyproject.toml`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and the current setup section of `HANDOVER.md`. Declare the already installed `python-dotenv` library as a direct dependency. Keep application/provider composition separate from loading credentials.

**Required checks:** `.venv\Scripts\python.exe -m unittest tests.test_voice_credentials -v`, `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`. Review and commit/push only the scoped checkpoint after acceptance.

**Boundaries:** Fake credentials and temporary fake files only. Do not read or modify the actual root `.env` or credential values, mutate process environment, auto-discover files, install packages, construct providers, start a listener, or make a provider request/call. Preserve the default fail-closed app, first-pilot restrictions, live-action/phase gates, and unrelated working-tree changes. Credential provisioning remains unverified.

### Completion record (2026-10-12)

- Added `load_voice_credentials(environment, env_file=...)` with explicit file loading and environment precedence. It rejects missing/blank values, embedded whitespace, the earlier setup placeholders, unresolved variable references and malformed account SIDs. `SecretStr` fields are excluded from repr and serialization; file/validation failures do not echo supplied values.
- Added the blank root `.env.example` and declared the already installed `python-dotenv` 1.2.3 library through a compatible direct dependency. No package was installed. The actual `.env` and credential values were not read or changed.
- Checks: `.venv\Scripts\python.exe -m unittest tests.test_voice_credentials -v` passed (11 tests); `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (241 tests ran, 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. Git continues to ignore `.env` and `.env.local` while allowing `.env.example`.
- Token Optimizer setup check: `codex-doctor` was unavailable on PATH, so the installed 5.13.37 `scripts/codex_doctor.py --project "D:\Dev Files\AI Voice receptionist"` was run with the project Python. Result: 11 OK, 3 WARN, 0 FAIL. Warnings cover the custom compact prompt, absent CLI status line and optional project hooks; global hooks are present. No hooks/settings were changed or trust gate bypassed.
- Next bounded offline work may connect these explicit settings to dependency-injected TAC configuration using fakes. Actual credential provisioning, public ingress authentication/configuration, provider runtime and real-line tests remain unverified and require their existing approvals. Default app behavior and first-pilot restrictions are unchanged.

---

## Selected Stage 4 offline auth task: verify proxy URL signatures and WebSocket rejection

**Outcome:** Exercise TAC's documented forwarded-host URL reconstruction using a correctly signed fake public webhook URL, and verify a forged WebSocket signature is rejected before the voice handler starts.

**Pre-edit scope:** `tests/test_twilio_app.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Update the existing composed HTTP test to sign the configured public URL and send forwarded HTTPS/host headers; add a forged-signature WebSocket case. No app/vendor implementation changes unless a regression demonstrates a defect; record any required expansion before editing.

**Required checks:** `.venv\\Scripts\\python.exe -m unittest discover -s tests -v`, `.venv\\Scripts\\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** Fake signature values and `voice.example.test` only. No credentials, provider request/session, server listener, phone call, transfer, deployment, pricing, booking, or phase-gate change. Preserve unrelated working-tree changes. Deployment must strip/replace untrusted forwarded headers at its trusted ingress; tests cannot verify that external configuration.

### Completion record (2026-10-02)

- The composed HTTP test now validates a Twilio signature computed over `https://voice.example.test/twiml` with matching forwarded HTTPS/host headers; unsigned and forged requests remain rejected before call registration. A forged WebSocket signature is rejected at the handshake before the voice handler starts.
- Checks: `.venv\\Scripts\\python.exe -m unittest tests.test_twilio_app -v` passed (7 tests); `.venv\\Scripts\\python.exe -m unittest discover -s tests -v` passed (230 tests ran; 9 PostgreSQL integration tests skipped); compileall and diff check passed.
- Twilio's official webhook security documentation requires validating against the exact configured URL. Public ingress behavior remains unverified; it must replace client-supplied `X-Forwarded-Proto` and `X-Forwarded-Host` values with trusted proxy metadata. No provider session or call was used.

---

## Selected Stage 4 offline auth task: reject forged Twilio webhook signatures

**Outcome:** Verify the explicitly composed TAC app rejects a supplied invalid `X-Twilio-Signature` on inbound `/twiml` before registering call context, while a correctly signed fake request still succeeds.

**Pre-edit scope:** `tests/test_twilio_app.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Extend the existing fake-only composition test with the invalid-signature case and assert no registry entry was created. No app/vendor implementation changes unless the regression demonstrates a defect; any necessary expansion must be recorded before editing.

**Required checks:** `.venv\\Scripts\\python.exe -m unittest discover -s tests -v`, `.venv\\Scripts\\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** Fake signature material only. No credentials, provider request/session, server listener, phone call, transfer, deployment, pricing, booking, or phase-gate change. Preserve unrelated working-tree changes.

### Completion record (2026-10-02)

- The composed-app regression now submits a forged `X-Twilio-Signature`, expects HTTP 403, and verifies the call registry remains empty before the correctly signed fake request succeeds.
- Checks: `.venv\\Scripts\\python.exe -m unittest discover -s tests -v` passed (230 tests ran; 9 PostgreSQL integration tests skipped); `.venv\\Scripts\\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF notices.
- Fake signature values only. No Twilio credentials, provider runtime, server listener, or phone call used; live auth/proxy configuration remains unverified.

---

## Selected Stage 4 offline security task: keep GPT-Live credentials out of config output

**Outcome:** Prevent the app-owned TAC provider configuration from exposing its OpenAI API key through Pydantic `repr()` or `model_dump()`, while retaining the key for the provider adapter.

**Finding:** In the locally installed TAC 2.5.0, `GPTLiveProviderConfig` inherits `openai_api_key` with default repr and serialization behavior. Inspecting the assembled project config confirmed the supplied key appeared in both outputs.

**Pre-edit scope:** `app/twilio_call_context.py`, `tests/test_twilio_app.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Override only the inherited API-key field metadata in `PerCallGPTLiveProviderConfig`; add a fake-key regression for repr, model serialization, and continued provider access. Do not edit vendor code or other credentials/config paths.

**Required checks:** `.venv\\Scripts\\python.exe -m unittest discover -s tests -v`, `.venv\\Scripts\\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** Offline configuration hardening only. No credential reading, provider request/session, server, phone call, transfer, deployment, pricing, booking, or gate change. Preserve unrelated working-tree changes.

### Completion record (2026-10-02)

- `PerCallGPTLiveProviderConfig` now overrides the inherited `openai_api_key` metadata to exclude it from repr and model serialization while leaving the value available to the provider.
- Added regression coverage confirming provider access remains intact and the fake key is absent from `repr(config)` and `config.model_dump()`.
- Checks: `.venv\\Scripts\\python.exe -m unittest discover -s tests -v` passed (230 tests ran; 9 PostgreSQL integration tests skipped); `.venv\\Scripts\\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF notices.
- No credential was read, and no provider session, server, or call was started. Runtime and real-line gates remain open.

---

## Selected Stage 4 documentation task: refresh the Twilio GPT-Live compatibility evidence

**Outcome:** Recheck the selected Twilio Agent Connect direct GPT-Live path against current official Twilio and OpenAI documentation. Record whether the specific GPT-Live provider path is now documented and keep runtime, real-line, and live-action checks explicitly open.

**Pre-edit scope:** `STAGE_1_PROVIDER_RESEARCH.md`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Add dated official source URLs and only the verified claims; revise stale ambiguity summaries and record current package-pin evidence. No application code, configuration, credentials, or runtime integration changes.

**Required checks:** `.venv\\Scripts\\python.exe -m compileall -q app tests` is unnecessary for docs-only work; run `git diff --check` and review the complete scoped diff.

**Boundaries:** Documentation and read-only source verification only. No provider request, API session, server, phone call, credentials, transfer, deployment, pricing, booking, or phase-gate completion claim. Preserve unrelated working-tree changes.

### Completion record (2026-10-02)

- Rechecked Twilio's official GPT-Live/TAC tutorial (published 2026-09-10) and OpenAI's current Live WebRTC API reference. Twilio documents `GPTLiveProvider`, package extras `server,gpt-live` (v2.4.0+), 8 kHz μ-law Media Streams, Responses delegation, signed inbound TwiML setup, and the default `/twiml` route. The checkout pins and locally has `twilio-agent-connect` 2.5.0.
- This resolves the prior documentation-level ambiguity about whether TAC supports the selected direct GPT-Live phone path. Provider-runtime behavior, real-line audio and interruption handling, authentication/configuration review, failure recovery, and all live-call gates remain unverified.
- No provider request, session, server, or call was made. Acceptance: `git diff --check`.

---

## Approved Stage 3 task: add explicit TAC application composition

**Outcome:** Add a dependency-injected `app.main` application factory that can explicitly mount the isolated TAC voice ASGI app at the root path. Keep the module-level default app unmounted and fail-closed. Record Stage 3 offline implementation status accurately and retain Stage 4 runtime/real-line gates.

**Approval:** Owner approved the opt-in TAC mount on 2026-10-02. Approval covers code composition only; no provider request, credential use, server, phone call, transfer, deployment, or public release.

**Pre-edit scope:** `app/main.py`, `tests/test_app.py`, `tests/test_twilio_app.py`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and `HANDOVER.md`. Test signed HTTP route composition with existing fakes, preserve the default app's route/security behavior, and update current status summaries. Do not auto-read configuration or secrets or enable business actions by default.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** Offline fake-only verification. No provider request, credentials, server listener, real phone call, transfer, deployment, pricing, booking, or phase-gate change. Preserve unrelated working-tree changes.

### Completion record (2026-10-02)

- Added `create_application(tac_voice_app=...)` as the explicit root composition path. The global module-level app still calls `create_application()` without a voice app and exposes no TAC routes.
- Verified with fakes that signed TwiML succeeds through the host app, unsigned TwiML is rejected, `/health` remains available, and `/browser/session` remains unavailable without injected authentication/provider adapters.
- Full checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (229 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF notices.
- This closes Stage 3 offline implementation/composition only. Provider-runtime, authentication/configuration review, and real-line behavior remain Stage 4 gates; no server, provider request, or live call was run.

---

## Selected offline Stage 3 task: reject blank address candidates

**Outcome:** Reject address candidates whose required UPRN, first address line, post town, or postcode contains only whitespace. Preserve nonblank provider values exactly.

**Pre-edit scope:** `app/schemas.py`, `tests/test_schemas.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Add candidate-local validation and regression tests for each required field and for exact preservation of a nonblank value. Do not alter address lookup policy, schemas' field names/nullability, or provider integrations.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** Offline contract validation only. No provider request, credentials, server, phone call, transfer, deployment, pricing, booking, or phase-gate change. Preserve all unrelated working-tree changes.

### Completion record (2026-10-02)

- `AddressCandidate` now rejects whitespace-only UPRN, first address line, post town, and postcode values without trimming or rewriting valid provider strings.
- Added tests for all four required values and exact preservation of a nonblank address line.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (227 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.
- Offline schema validation only; no provider integration or live call is claimed.

---

## Selected offline Stage 3 task: recognize negation inside lockout trigger

**Outcome:** Do not escalate a lockout phrase explicitly negated after the vulnerable-person phrase (for example, “A child is not locked inside”). Keep later positive lockout clauses active.

**Pre-edit scope:** `app/safety_triage.py`, `tests/test_safety_triage.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Extend deterministic match negation handling to the matched span and add fully negated and mixed-clause regressions. Preserve scripts, trigger wording, backend routing, and other negation behavior.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** Offline deterministic triage only. No provider request, credentials, server, phone call, transfer, deployment, pricing, booking, or phase-gate change. Preserve all unrelated working-tree changes.

### Completion record (2026-10-02)

- Trigger matching now recognizes local negation inside a multiword match, including “child ... not locked inside”, without treating the priority rule’s intentional “no heating” phrase as a negation.
- Added regressions for fully negated lockout phrases and a later positive lockout clause after an internally negated one.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (226 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.
- Offline deterministic evidence only; provider-runtime and real-line behavior remain unverified.

---

## Selected offline Stage 3 task: retain positive lockout match after negation

**Outcome:** Ensure a negated lockout mention does not suppress a later positive vulnerable-person lockout in the same utterance. Confirm a fully negated lockout remains non-emergency. Preserve the approved script and emergency routing.

**Pre-edit scope:** `app/safety_triage.py`, `tests/test_safety_triage.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Narrow the lockout matching behavior and add regression coverage for both mixed negated/positive clauses and a fully negated trigger. No change to script text or other trigger families unless required by the demonstrated failure.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** Offline deterministic triage only. No provider request, credentials, server, phone call, transfer, deployment, pricing, booking, new trigger wording, or phase-gate change. Preserve all unrelated working-tree changes.

### Completion record (2026-10-02)

- Changed the two lockout trigger expressions to take the nearest qualifying lockout phrase, so an earlier negated child mention cannot consume a later positive vulnerable-adult match.
- Added coverage for a mixed negated/positive utterance and for fully negated lockout statements. Approved wording and all other trigger families remain unchanged.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (226 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.
- This is deterministic offline evidence; provider-runtime and real-line safety behavior remain unverified.

---

## Selected offline Stage 3 task: bypass classification after emergency latch

**Outcome:** Once the per-call backend has latched `emergency`, later `capture_problem` and `reassess_safety` turns append the caller's raw text and retain the selected emergency script without calling the assessor. This keeps follow-up emergency handling immediate and independent of classifier availability.

**Pre-edit scope:** `app/backend_tools.py`, `tests/test_backend_tools.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Short-circuit assessor calls only after an emergency has already been selected; preserve the existing emergency status, script, category, utterance journal, audit, and tool response behavior. Add failure-path tests with a forbidden assessor for later capture and reassessment.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** No new triage wording or trigger, provider request, credentials, server, phone call, transfer, deployment, pricing, booking, or phase-gate change. Preserve all unrelated working-tree changes.

### Completion record (2026-10-02)

- Once emergency status is latched, later `capture_problem` and `reassess_safety` calls now append the new caller text while retaining the emergency classification and script without invoking the assessor.
- Added failure-path regressions that replace the assessor with one that raises after the emergency is established; both later capture and reassessment still succeed and preserve the selected emergency script.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (225 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.
- Offline behavior only. Provider-runtime and real-line gates remain open.

---

## Selected offline Stage 3 task: preserve emergency urgency on leads

**Outcome:** When backend safety triage has reached `emergency`, persist `urgency=emergency` on the lead even if the voice payload proposes `routine`, `urgent`, or `unknown`. Keep the existing priority-only rule and the clause-7 payload shape.

**Pre-edit scope:** `app/backend_tools.py`, `tests/test_backend_tools.py`, `tests/test_stage3_offline_rehearsal.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Add the emergency override to the existing backend lead normalization, test a forged routine urgency and the priority/emergency interaction, and assert the integrated offline emergency lead is stored at emergency urgency.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** No new urgency policy for safe, unknown, or safety-concern cases; no schema-field changes, provider request, credentials, server, phone call, transfer, deployment, pricing, booking, or phase-gate change. Preserve unrelated working-tree changes.

### Completion record (2026-10-02)

- `BackendTools.create_lead` now stores `urgency=emergency` whenever its own safety state is `emergency`, regardless of a lower urgency in the voice payload. The existing safe priority override to `urgent` is retained.
- Extended backend tests to cover a routine emergency payload, an urgent priority-then-emergency payload, and the unchanged unknown-assessment case. The integrated offline rehearsal now checks that its forged routine urgency persists as emergency.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (225 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.
- This is offline lead-state evidence. Provider-runtime and real-line gates remain open; no live call, transfer, pricing, or booking was enabled.

---

## Selected offline Stage 3 task: bind lead follow-up actions to the call

**Outcome:** Permit `send_owner_sms` and `escalate_to_human` only for a lead successfully created and acknowledged by this per-call backend. A lead ID from another call, even within the same business, must not authorize notification or callback. A timed-out write remains an unknown outcome until its idempotent retry succeeds.

**Pre-edit scope:** `app/backend_tools.py`, `tests/test_backend_tools.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Track acknowledged lead IDs in existing per-call backend state, gate the two follow-up tools, and add cross-call and timeout/retry failure-path tests. Keep the repository's durable existence check and the existing clause-7 schemas.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** No database schema change, new tool, provider request, credentials, server, phone call, transfer, deployment, pricing, booking, or phase-gate change. Preserve all unrelated working-tree changes.

### Completion record (2026-10-02)

- `BackendTools` now records a lead ID for follow-up only after `create_lead` returns success and its audit completes. `send_owner_sms` and `escalate_to_human` reject lead IDs not acknowledged by that per-call backend; escalation still checks durable repository existence.
- Added a shared-repository two-call regression: a call cannot queue SMS or request callback for the other call's lead, but can do both for its own lead. Extended timeout and audit-failure tests so a committed but unacknowledged lead cannot authorize SMS until an idempotent retry succeeds.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (225 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.
- This is offline, per-call authorization evidence. Provider-runtime, authentication/configuration, and real-line gates remain open; no transfer is configured.

---

## Selected offline Stage 3 task: bind safety-script lookup to current triage

**Outcome:** Return fixed safety wording only when its ID is both explicitly allow-listed for the call and the script currently selected by backend safety triage. This keeps the clause-8.5 script decision backend-owned across direct tool calls as well as the existing Twilio adapter.

**Pre-edit scope:** `app/backend_tools.py`, `tests/test_backend_tools.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Add the selected-script guard and regression/failure-path coverage for no selected script, a different approved script, and a matching approved script. Preserve the existing fixed wording and emergency latch.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** No schema-field changes, new tools, script wording, provider requests, credentials, server, phone call, transfer, deployment, pricing, booking, or phase-gate changes. Preserve all unrelated working-tree changes.

### Completion record (2026-10-02)

- `BackendTools.get_safety_script` now requires the requested ID to equal the backend's current selected script and to appear in the per-call allow-list. Calls with no selected script or a different approved script return `unavailable`.
- Added regression coverage for both denial paths and the matching approved script. Existing fixed wording and the Twilio adapter's backend-selected ID behavior are unchanged.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (224 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.
- Offline evidence only. The provider-runtime, authentication/configuration, and real-line gates remain open.

---

## Selected offline Stage 3 task: keep lead category backend-owned

**Outcome:** Persist the category and subcategory most recently determined by backend problem classification when creating a lead. A later voice-tool payload must not replace them with a different, otherwise valid trade category. This implements the problem-classification ownership in `ARCHITECTURE.md` clauses 6 and 8.6 without changing the clause-7 tool shape.

**Pre-edit scope:** `app/backend_tools.py`, `tests/test_backend_tools.py`, `tests/test_stage3_offline_rehearsal.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Keep classification in the existing per-call backend state, use it for `create_lead`, and verify a forged model category is overwritten. Preserve the existing emergency latch and unknown fallback.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** No schema-field changes, new tools, provider requests, credentials, server, phone call, transfer, deployment, pricing, booking, or phase-gate changes. Preserve all unrelated working-tree changes.

### Completion record (2026-10-02)

- `BackendTools` now retains the latest successful backend category/subcategory within its per-call state and uses those values for `create_lead`; a voice-supplied trade category cannot replace them. Existing emergency state and script latching remain in place.
- Added a regression with a valid but forged `locksmith/lockout` lead payload, a classifier-failure path that retains the last successful category, and assertions for emergency `other/unknown` storage and the integrated offline rehearsal.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (223 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.
- This is an offline backend fix. Provider-runtime, authentication/configuration, and real-line acceptance gates remain open. No live transfer is configured.

---

## Selected documentation task: reconcile lockout approval status

**Outcome:** Make current Stage 3 summaries agree with the 2026-10-02 owner approval and implementation of `lockout_vulnerability`, while retaining the per-call allow-list and all Stage 3/4 live-runtime gates.

**Pre-edit scope:** `CURRENT_TASK.md`, `BUILD_PLAN.md`, and `SAFETY_SCRIPT_REVIEW.md`. Update the current status summary, the current remaining-gates wording, and the review document's heading/status so they no longer describe the approved script as pending review. Preserve dated historical records. Documentation only.

**Required check:** `git diff --check`.

**Boundaries:** No application code, tests, provider configuration, live call, transfer activation, or Stage 3/4 gate change. Preserve all pre-existing unrelated working-tree changes.

### Completion record (2026-10-02)

- Updated the current Stage 3 handoff summary and remaining-gates wording to reflect the approved `lockout_vulnerability` phrase, explicit per-call allow-list requirement, and unconfigured live transfer. Marked the older wording objective as historical and updated the safety-script review heading and decision column.
- `git diff --check` passed. Documentation only; no tests or application code changed. Stage 3/4 runtime and real-line gates remain open.

---

## Owner-approved lockout safety wording — offline implementation task

On 2026-10-02, the owner approved the following exact fixed spoken text for `lockout_vulnerability`:

> "If a child, vulnerable adult, or someone needing medical help is locked inside and may be in immediate danger, call 999 now. Please do not wait for a locksmith or for this service."

Approved backend-owned route: stop the normal capture/booking flow immediately. If a configured human is available, request an urgent transfer; otherwise create a safety-escalated lead and queue urgent owner notification for a callback. Current code has no live transfer configured and returns `callback` only after a durable lead exists. Never claim a transfer, callback, SMS delivery, or emergency-service contact before its own outcome is confirmed. The 999 instruction must not wait for those operations. This approval authorizes adding the exact wording to the fixed-script table behind the existing explicit per-call script allow-list. It does not authorize a live call, activate a live transfer, or satisfy Stage 3/4 gates.

Evidence: [GOV.UK police emergency guidance](https://www.gov.uk/contact-police) says call 999 when someone is in immediate danger; [GOV.UK child-risk guidance](https://www.gov.uk/report-child-abuse) says to call 999 if a child is at immediate risk. The approved transfer/callback fallback is a project workflow choice under `ARCHITECTURE.md` clause 8.7, not a claim made by those sources.

---

## Selected offline Stage 3 task: add owner-approved lockout script behind per-call allow-list

**Outcome:** Add the owner's approved fixed phrase to deterministic script lookup and verify it is selected for vulnerable-person lockouts, delivered only when the per-call allow-list includes its ID, and leaves normal postcode flow blocked. This is an offline regression only.

**Pre-edit scope:** `app/safety_triage.py`, `tests/test_safety_triage.py`, `tests/test_backend_tools.py`, `tests/test_stage3_offline_rehearsal.py`, `SAFETY_SCRIPT_REVIEW.md`, `CURRENT_TASK.md`, `BUILD_PLAN.md`, and `HANDOVER.md`. Add the exact approved fixed text, deterministic selection and per-call allow-list regression coverage, and update current safety-review/status wording. No live integration is in scope.

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** No provider, credentials, API session, server, phone call, deployment, pricing, booking, transfer activation, or additional safety-script wording. Preserve all pre-existing unrelated changes. Keep Stage 3/4 acceptance and live-call gates unchanged.

### Completion record (2026-10-02)

- Recorded the owner's approval of the exact `lockout_vulnerability` phrase and backend-owned urgent transfer/callback route after checking current GOV.UK police emergency and child-risk guidance.
- Added the exact phrase to deterministic safety-script lookup. Vulnerable-person lockouts now return the fixed script ID; backend delivery still requires explicit inclusion in that individual call's `approved_scripts` allow-list.
- Added/updated regression coverage for deterministic selection, per-call allow-list denial and approval, and emergency blocking of postcode flow. Corrected the offline rehearsal's script request to match the water/electrical case it exercises.
- Updated `SAFETY_SCRIPT_REVIEW.md`, `BUILD_PLAN.md`, and `HANDOVER.md` with the approval and current boundaries. `app.main` remains fail-closed; no provider, server, call, or transfer was started, and Stage 3/4 gates remain open.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (221 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.

### Historical baseline completion record (2026-10-01)

- Added `test_pending_lockout_script_stays_unavailable_and_emergency_flow_stops` in `tests/test_backend_tools.py`. With the five owner-approved scripts configured, a vulnerable-person lockout is still classified as an emergency, has no script ID, returns `unavailable` for the pending lockout script, and blocks postcode validation.
- No application code or safety wording changed. The lockout proposal remains owner-review-only and cannot be selected for live calls; no provider, server, or phone call was started.
- Acceptance checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (220 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with the existing LF/CRLF normalization notices.
- This is offline backend evidence only. It does not satisfy Stage 3 or Stage 4 provider-runtime and real-line gates.

---

## Selected offline Stage 3 task: verify acknowledged transcript VAD settings

**Outcome:** Make the transcript sidecar trust turns only when the resolved Realtime transcription session matches the exact PCMU, transcription-model, and server-VAD settings it requested. The OpenAI VAD guide documents `threshold`, `prefix_padding_ms`, and `silence_duration_ms`; the WebSocket guide states a successful update returns the resolved session configuration.

**Pre-edit scope:** `app/twilio_transcript.py`, `tests/test_twilio_transcript.py`, `tests/test_twilio_call_context.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Add exact matching for the three configured VAD values, fake-only mismatch tests, and update the affected existing fake acknowledgment fixture. Record these source URLs: [Realtime VAD](https://developers.openai.com/api/docs/guides/realtime-vad), [Realtime WebSockets](https://developers.openai.com/api/docs/guides/voice-websockets).

**Required checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** No provider request, credentials, API session, server, phone call, deployment, pricing, booking, or safety-script activation. Preserve unrelated work. This change cannot establish provider-runtime or real-line acceptance.

### Completion record (2026-10-01)

- `CallerTranscriptSidecar` now requires the resolved session acknowledgment to match the requested PCMU format, `gpt-transcribe` model, server VAD type, and all three configured VAD parameters before accepting transcript turns.
- Added fake-only rejection tests for mismatched threshold, prefix padding, and silence duration. Updated the affected call-context fixture to use the canonical requested session configuration.
- Acceptance checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (221 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices.
- No provider request, server listener, live call, or safety-script activation occurred. The stricter acknowledgment is offline fail-closed behavior, not evidence of provider-runtime or real-line acceptance.

---

## Selected documentation task: refresh current handoff summaries

**Outcome:** Make the top-level status in `HANDOVER.md` and `BUILD_PLAN.md` agree with the current Stage 3 mock-only checkout and its remaining owner/live-runtime gates, while retaining historical completion records.

**Pre-edit scope:** `HANDOVER.md`, `BUILD_PLAN.md`, and `CURRENT_TASK.md`. Update only the handoff status, last-updated date, current implementation/progress summaries, outdated `Latest automated handoff` labels, historical task labels that conflict with later completion records, and the superseded Qwen Stage 2 handoff instruction. Acceptance check: `git diff --check`.

**Boundary:** Documentation only. No code, tests, runner state, integrations, safety wording, or production readiness claims change.

### Completion record (2026-10-01)

- Refreshed `HANDOVER.md` to identify Stage 3 as mock-only/in progress, record the current update date, and state the live provider, real-line, and lockout-review gates.
- Corrected `BUILD_PLAN.md`'s top-level summary: its app route description and old 117-test count were stale. The current summary now records the fail-closed browser endpoint, latest 221-test result with 9 integration tests skipped, and the current Stage 3/4 boundaries. Relabeled the old receptionist-copy handoff as historical.
- Corrected three old `Active task` headings and five stale `Next task` labels in `CURRENT_TASK.md`; each points to work with a later completion record.
- Marked the former Qwen Stage 2 handoff instruction as superseded by `AGENTS.md` and relabeled its completion record as historical.
- `git diff --check` passed with existing LF/CRLF normalization notices. Documentation only; no tests or application code changed.

---

## Completed Codex-direct task: offline Stage 3 pilot rehearsal

**Outcome:** Provide a single deterministic, local acceptance path that exercises the existing isolated voice assembly and backend lead-capture flow through fakes. This is an offline rehearsal, not a live phone bridge or pilot launch.

**Scope:** In the current checkout, build the smallest integration test/harness needed to cover a routine caller, a safety detail revealed later, duplicate provider events, a tool timeout/unknown outcome, and call close. Verify signed inbound context, disclosure-first response, trusted completed caller text, backend-owned safety decisions, and that no pricing or booking runs. Reuse existing implementations; fix only defects demonstrated by these tests. Keep `app.main` fail-closed and the `lockout_vulnerability` wording branch unconfigured.

**Workflow:** Codex implements this task directly; do not invoke the retired stage runner. Before editing, identify exact in-scope files from the current code and preserve pre-existing user changes. Afterward run `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`; run other relevant checks if the changed files require them. Review the diff and commit/push only accepted in-scope files. Record precise results here, then continue another independent offline Stage 3 task if safe.

**Codex execution scope (recorded before implementation):**

- `tests/test_stage3_offline_rehearsal.py` — add one deterministic end-to-end offline rehearsal using signed inbound TwiML and fakes for provider/transcription I/O and storage; cover the scenarios and invariants above.
- `CURRENT_TASK.md` — record this bounded scope and the final verification/commit evidence.
- `BUILD_PLAN.md` — record the accepted mock-only checkpoint and its limits after verification.
- Existing application code is not in scope unless a rehearsal failure proves a defect; any such expansion must be recorded here before fixing it.
- Required checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** No real credentials, API session, phone call, paid run, production database, migration, deployment, pricing, booking, or newly active safety script. The proposed `lockout_vulnerability` wording and route above require owner approval before that branch or any related live-call handling can be enabled. Do not call Stage 3 or the provider bridge complete from fake-only evidence.

### Completion record (2026-10-01)

- Added `tests/test_stage3_offline_rehearsal.py`, an end-to-end local rehearsal through the isolated TAC factory, signed `/twiml` callback, per-call provider dispatch, completed caller-transcript sidecar, `VoiceSession`, and `BackendTools`, with fake provider sockets and in-memory problem/lead/audit stores.
- Covered disclosure-first TwiML, signed CallSid/phone context, routine capture followed by a later water/electrical emergency, duplicate provider event delivery, backend-selected fixed script despite a forged script argument, excluded pricing/booking tools, and a lead write that persists before returning a tool timeout. The call closes while that result is unknown; the backend may finish, but the closed session does not replay a result.
- `app.main` remains without the isolated `/twiml` route. The rehearsal configures only the already reviewed `water_electrical` script for its fake backend; `lockout_vulnerability` remains unconfigured and no live provider/API session or phone call was started.
- Acceptance checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (219 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed, with Git reporting LF/CRLF normalization notices for modified text files.
- This is mock-only evidence. It does not complete Stage 3 or validate provider runtime, authentication/configuration, real-line playback, or interruption behavior. The owner review of the drafted lockout proposal remains a gate before related call handling can be enabled.

## Completed Codex-direct follow-up: advisory transcript-delta isolation

**Outcome:** Extend the offline rehearsal to prove that a GPT-Live caller transcript delta remains advisory when it disagrees with the completed caller transcript from the transcription sidecar. Backend capture must continue to use only the completed, call-bound sidecar text.

**Scope:** Add this check to the existing integration rehearsal using a fake provider event and fake dispatch only. Make no application behavior changes unless the check demonstrates a defect; record and review any scope expansion first. Keep all provider connections fake and `app.main` fail-closed.

**Files and checks recorded before editing:** `tests/test_stage3_offline_rehearsal.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`; `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundaries:** No real credentials, API session, phone call, production database, migration, deployment, pricing, booking, or safety-script activation. Do not claim provider-runtime or Stage 3 completion from fakes.

### Completion record (2026-10-01)

- Extended `tests/test_stage3_offline_rehearsal.py` with a fake GPT-Live input-transcript delta that conflicts with the completed sidecar transcript. The journal retains the delta as advisory/incomplete, while the following `capture_problem` still receives only the sidecar's exact completed sentence.
- No application code changed. The fake SDK dispatch is patched locally and no provider connection or live call is opened.
- Acceptance checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (219 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed, with Git reporting LF/CRLF normalization notices for modified text files.
- This adds offline confidence only. Provider-runtime, Stage 4 real-line checks, and owner review of the drafted lockout branch remain gates.

## Completed Codex-direct task: generic provider-error boundary

**Outcome:** Extend the in-flight tool regression test to prove that a generic TAC `error` event, like an advisory transcript delta, is not misclassified as a user interruption and does not suppress an otherwise current tool result.

**Pre-edit scope:** `tests/test_twilio_call_events.py`, `CURRENT_TASK.md`, and `BUILD_PLAN.md`. Existing provider-neutral interruption behavior remains unchanged; no provider-level interruption mapper will be invented. Required checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

**Boundary:** Fake events and the pinned local TAC implementation only. This does not verify real audio interruption, provider runtime, or Stage 4 readiness. Keep live calls and the lockout branch disabled.

### Completion record (2026-10-01)

- Extended `test_transcript_delta_and_generic_error_are_not_interruption` in `tests/test_twilio_call_events.py`. With backend work pending, the test dispatches both a caller transcript delta and a generic TAC `error`; the per-call session remains active and the pending result is delivered once.
- Local `twilio-agent-connect==2.5.0` source inspection confirmed its base dispatcher logs generic errors without treating them as interruption. No application code or interruption mapper changed.
- Acceptance checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (219 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed, with Git reporting LF/CRLF normalization notices for modified text files.
- This protects against false interruption inference only. Actual full-duplex interruption and audio behavior remain unverified runtime/real-line gates; Stage 3 and Stage 4 are not declared complete.

## Completed Codex-direct task: reconcile current Stage 3 gate summary

**Outcome:** Make the current `Remaining Stage 3 gates` summary agree with the accepted owner-approved receptionist wording checkpoint recorded above and in `BUILD_PLAN.md`, while retaining all unresolved lockout and live-runtime gates.

**Pre-edit scope:** `CURRENT_TASK.md` only. This is a documentation-only correction; acceptance check: `git diff --check`.

### Completion record (2026-10-01)

- Updated the remaining-gates summary to record that receptionist, disclosure, and tool wording is already owner-approved, while keeping the lockout proposal, provider-runtime, and real-line checks pending.
- Documentation-only. `git diff --check` passed; no code or tests changed.

---

**Stage:** Stage 3 — owner-approved receptionist wording (test-only configuration)
**Status:** Completed and accepted by Codex; awaiting owner decision on the remaining lockout escalation wording.

## Historical objective (superseded)

The owner-approved wording checkpoint and the offline Stage 3 pilot rehearsal are complete. At the time of this handoff, the `lockout_vulnerability` script and escalation phrase still required owner review. The owner approved the exact phrase and backend-owned urgent transfer/callback route on 2026-10-02; see the current task at the top of this file. Provider-runtime and real-line validation remain separate Stage 4 gates.

## Completed files in scope

- `app/twilio_receptionist_copy.py`
- `tests/test_twilio_receptionist_copy.py`
- `tests/test_twilio_app.py`
- `BUILD_PLAN.md`

## Completed acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

## Guardrails

- Use the exact owner-approved wording from this conversation, substituting only the supplied fictional or explicitly configured business name.
- Keep configuration generation deterministic and side-effect free. Add no provider configuration or business behavior.
- Keep the isolated factory unmounted from `app.main`; use fakes and test-only names only.
- Leave the unresolved `lockout_vulnerability` script, live provider/telephony work, authentication, and real-call checks outside this task.
- Preserve all pre-existing unrelated working-tree changes.

### Completion record (2026-10-01)

- Added `app/twilio_receptionist_copy.py`, a pure builder for the owner-approved disclosure, session instructions, and all seven pilot tool descriptions. It requires an explicit, nonblank, single-line business name and performs no provider setup or external action.
- Updated mock-only TAC assembly tests to pass varied fictional business names through the isolated factory. They verify TwiML escaping, the session instructions and tool descriptions, and that `app.main` remains unchanged.
- Acceptance checks: 218 unittest tests ran (9 PostgreSQL integration tests skipped); `compileall` passed; `git diff --check` passed.
- The guarded closeout repeated and passed all acceptance checks. Its Codex CLI review could not start because the installed CLI model cache reported `missing field base_instructions`; Codex completed the required read-only review in this session and accepted the scoped changes.
- No server, provider, backend action, or live call was started.

---

## Stage 3 continuation: per-call caller-transcript boundary

### Completion record (2026-10-01)

- Added `app/twilio_transcript.py`: a lazy per-call Realtime transcription WebSocket using `intent=transcription`, `gpt-transcribe`, Twilio-compatible `audio/pcmu`, and server VAD. The API-key header and session setup are sent only after the call sidecar starts.
- Forked inbound Twilio media into a bounded queue without awaiting OpenAI from TAC's forwarding path. Invalid or oversized media, queue overflow, invalid session events, missing or mismatched item IDs, duplicate completions, stale completions, unexpected session closure, setup/send failures, oversized text, and excess tracked turns do not produce trusted raw text.
- Bound only a completed transcript item to its signed CallSid context; a new caller turn or sidecar failure clears it. Critical details still require the existing caller confirmation flow.
- Current OpenAI references distinguish GPT-Live deltas from Realtime transcription events. The Realtime transcription guide documents completed items matched by `item_id`; the VAD guide describes turn detection support for transcription models, with `gpt-live-transcribe` and `gpt-realtime-whisper` as exceptions. The Realtime API reference documents `audio/pcmu` for transcription sessions. Sources: [Realtime transcription](https://developers.openai.com/api/docs/guides/realtime-transcription), [Realtime VAD](https://developers.openai.com/api/docs/guides/realtime-vad), [Realtime client events](https://platform.openai.com/docs/api-reference/realtime-client-events), [Realtime WebSockets](https://developers.openai.com/api/docs/guides/voice-websockets).
- Mock-only acceptance: `.venv\Scripts\python.exe -m unittest discover -s tests -v` ran 215 tests (206 passed, 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing LF/CRLF normalization notices. No provider request, server listener, or live phone call was started.

### Stage 3 offline closeout and remaining Stage 4 gates

- **Safety-script review:** the five existing fixed scripts were approved on 2026-10-01, and the exact `lockout_vulnerability` phrase and backend-owned urgent transfer/callback route were approved on 2026-10-02; see `SAFETY_SCRIPT_REVIEW.md`. The phrase remains available only through explicit per-call allow-listing. No live transfer is configured.
- Owner-approved receptionist, disclosure, and tool wording are complete. `app.main.create_application(tac_voice_app=...)` now composes a supplied TAC app explicitly; the module-level `app.main.app` remains unmounted and fail-closed by default.
- Signed fake TwiML succeeds through explicit composition and unsigned requests fail. No server, provider request, or live call was started. The sidecar API/event path remains mock-tested, not provider-runtime validated.
- GPT-Live transcript deltas remain advisory only; do not infer a turn boundary from them, their timing, event gaps, or delegation offsets. Real-line playback and interruption behavior remain Stage 4 checks.

### Completed scope

- `app/twilio_call_context.py`
- `app/twilio_app.py`
- `app/twilio_transcript.py`
- `tests/test_twilio_transcript.py`
- `tests/test_twilio_call_context.py`
- `tests/test_twilio_app.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

## Completed task: strict GPT-Live tool parameter schemas from clause 7

Generate provider-facing parameter schemas from the existing 14 clause-7 Pydantic request contracts. Mark every object closed, require every property, preserve nullable fields, and translate the sole defaulted argument (`hold_slot.ttl_seconds`) to explicit nullable input so the later backend adapter can map null to the existing backend default. Do not publish schemas, invent business descriptions, implement tool execution, write prompts, or wire providers.

### Files in scope

- `app/live_tool_schemas.py`
- `tests/test_live_tool_schemas.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- `ARCHITECTURE.md` clauses 7, 7.1, 10 and the provider-boundary warning govern this task.
- Derive schemas only from `TOOL_MODELS`; do not add/remove tools or fields.
- Strict-mode schemas must close every object and make every property required; optional semantics must remain explicit nullable values.
- Keep the translator pure and deterministic. It must not construct a provider client, publish schemas, execute tools, or access credentials.
- Push only these scoped files after acceptance checks; preserve unrelated work.

**Status:** Completed.

### Completion record (2026-09-30)

- Added a pure schema translator derived from `TOOL_MODELS` for all 14 normative tools. It inlines local model references, closes each object, requires all properties, keeps explicit nullable fields, and normalizes Pydantic's `const` representation to `enum`.
- OpenAI strict tool-schema requirements and supported JSON Schema subset were checked against the official [function calling](https://developers.openai.com/api/docs/guides/function-calling) and [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) documentation. Unsupported validation metadata remains enforced by the backend Pydantic contracts.
- `hold_slot.ttl_seconds` is required and nullable provider-side; the existing backend's default of 120 remains authoritative. The future adapter must omit this field when it receives null.
- Acceptance: 172 tests passed, 9 PostgreSQL integration tests skipped; compileall passed; `git diff --check` passed. No provider request or runtime schema publication occurred.
- No live tool integration or descriptions are approved by this task.

---

## Completed task: thin Twilio Agent Connect tool adapters into BackendTools

Create TAC `TACTool` wrappers only for already-implemented, pilot-allowed `BackendTools` operations. Each wrapper must bind the server-owned session identity, replace model-supplied raw transcript/session/caller-number values with trusted call context, validate untrusted provider arguments, and delegate only through `BackendTools`. Use existing names and contract-derived schemas; do not invent business descriptions, implement tool behavior, expose pricing/booking or unimplemented address tools, configure prompts, connect providers, or enable production wiring. Document excluded tools and any unresolved source for trusted context rather than bypassing it.

### Files in scope

- `app/twilio_backend_tools.py`
- `tests/test_twilio_backend_tools.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- `BackendTools` remains the sole authority for business operations, state, safety, audit, budgets, and persistence (Architecture clauses 6.2, 7, 7.1, 10).
- Bind session IDs from the server-created authenticated provider session; never accept a model-supplied session ID as authority.
- Preserve raw transcript evidence; do not treat model-generated summaries as caller quotations.
- Do not add or expose pricing/booking actions beyond the existing backend pilot gates.
- No Twilio server, credentials, prompt, webhook, phone number, provider calls, or live-call test.
- Push only this task's scoped files after checks pass; preserve unrelated work.

**Status:** Completed locally; strict-schema checkpoint `b1b2d2d` was already pushed.

### Completion record (2026-09-30)

- Added a TAC factory with seven pilot-allowed wrappers. Each uses its matching clause-7 request schema and calls only `BackendTools.invoke`. Pricing, booking, address lookup, and address cleansing are not exposed because they are either pilot-gated or still unavailable in `BackendTools`.
- Bound call session ID, latest raw caller utterance, and caller phone through an injected server context. `capture_problem` ignores model-provided session/raw text; `create_lead` replaces session ID, raw text (from backend utterances), and phone with server/backend values. A mismatched session fails closed.
- TAC wrappers contain no tool logic. Business descriptions remain blank pending approved wording. No call server/provider configuration was created.
- Acceptance: 177 tests passed, 9 PostgreSQL integration tests skipped; compileall and `git diff --check` passed.
- Integration gap remains: the application has no authenticated TAC call lifecycle or trusted context source wired to this factory. Installed `TACTool.to_realtime_format()` omits a `strict` flag, so strict-mode enforcement by the live provider remains unverified; backend validation remains authoritative. No live or simulated provider session was started.

---

## Completed task: verify Twilio call context and disclosure event sources

Inspected the installed Twilio Agent Connect 2.5.0 SDK and official docs. Added mock-only compatibility tests for public context/model types and the provider's current event behavior. Do not wire `app.main`, invent a caller transcript from model text, write receptionist wording, start a server, call providers, or test a live call.

### Files in scope

- `tests/test_twilio_call_context_compat.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- Use only installed SDK inspection, official sources, and local fakes.
- Do not treat an LLM-generated transcript as authoritative caller words.
- Disclosure success requires observed playback evidence, not a queued response.
- Keep authentication, production wiring, wording, and live calls as separate gates.
- Push only scoped files after acceptance checks; preserve unrelated work.

**Status:** Ready to start after adapter checkpoint is pushed.

### Completion record (2026-09-30)

- Confirmed through installed TAC source that its FastAPI TwiML POST and Media Stream WebSocket routes install Twilio signature dependencies from `TACConfig.auth_token`. TwiML form contains `From` and `CallSid`; Media Stream `start.callSid` becomes the provider conversation ID, but the `start` event does not contain `From`.
- Confirmed `GPTLiveProvider.get_transcript(conversation_id)` reads `ConversationSession.metadata["transcript"]`, accumulated from `session.input_transcript.delta` as role/text. TAC discards event IDs and timings; this does not provide the event provenance needed to claim a verbatim transcript guarantee.
- Confirmed `welcome_instruction` is sent to GPT-Live as a model instruction after `session.started`. Audio deltas are sent to Twilio as `media`; TAC does not send or process `mark` messages. Twilio documents matching `mark` acknowledgements after queued audio playback. The current TAC event hooks therefore cannot confirm disclosure playback.
- OpenAI Realtime documentation and TAC serialization did not establish strict function-schema enforcement through this path. Keep backend validation authoritative.
- Added 3 mock-only compatibility checks. Acceptance: 180 tests passed, 9 PostgreSQL integration tests skipped; compileall and diff check passed. No server, credential, provider request, call, or production wiring was used.
- Source links: [TAC Agent Connect SDK](https://github.com/twilio/twilio-agent-connect-python), [Twilio Media Streams messages](https://www.twilio.com/docs/voice/media-streams/websocket-messages), [Twilio webhook security](https://www.twilio.com/docs/usage/webhooks/webhooks-security), and [OpenAI Realtime conversations](https://developers.openai.com/api/docs/guides/realtime-conversations).

---

## Completed task: deterministic TwiML disclosure preamble for GPT-Live calls

Twilio documents `<Say>` as executing in TwiML order before `<Connect><Stream>`. Build a pure helper that produces this sequence with externally supplied disclosure text and the selected TAC WebSocket URL, so stream startup occurs only after the configured disclosure verb has run. Add tests for ordering, escaping, and invalid input. Do not hard-code a business identity or wording, wire app startup, configure webhooks, start a server, call providers, or run live calls. Record that the production path still needs to measure from the signed TwiML request time to stream start and fail closed if the five-second limit is exceeded.

### Files in scope

- `app/twilio_disclosure.py`
- `tests/test_twilio_disclosure.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- Use sequential `<Say>` then `<Connect><Stream>`; placing `<Say>` after `<Connect>` would run only after the stream closes.
- Accept disclosure text only as an explicit runtime argument; do not author live business wording.
- The helper does not prove elapsed time. The future signed-call integration must measure the exact five-second deadline and block normal flow if missed.
- No production callback overrides, secrets, server, or call during this task.
- Push only scoped files after checks pass; preserve unrelated work.

**Status:** Completed locally after checking official Twilio/OpenAI docs.

### Completion record (2026-09-30)

- Added `build_disclosure_then_stream_twiml`, which accepts explicit disclosure text and an absolute `wss` URL, then generates `<Say>` followed by `<Connect><Stream>`. It rejects blank text, insecure/ambiguous URLs, credentials, query strings, and fragments; Twilio requires custom stream parameters rather than a query string.
- OpenAI documents that GPT-Live has no output-audio-done event, and primary WebSocket output-audio deltas do not provide timing fields. Transcript deltas have times but lack a completed-turn event. Thus a Twilio `mark` cannot be safely correlated to the exact last frame of model-spoken disclosure through the current TAC output loop. A pre-stream `<Say>` gives deterministic ordering instead.
- This helper does not prove the five-second duration. A future signed inbound-call integration must measure from webhook receipt to stream start, and only confirm the disclosure if it completed before the deadline.
- Acceptance: 182 tests passed, 9 PostgreSQL integration tests skipped; compileall and diff check passed. No provider request, server, business wording, or live call was used.
- Sources: Twilio [Say](https://www.twilio.com/docs/voice/twiml/say) and [Stream](https://www.twilio.com/docs/voice/twiml/stream) references; OpenAI [GPT-Live migration](https://developers.openai.com/api/docs/guides/live-migration) and [session management](https://developers.openai.com/api/docs/guides/live-conversations).

---

## Completed historical task: isolate TAC backend tools and trusted context per call

Use the verified `CallSid` correlation to build a mock-only per-call registry/factory for `BackendTools`, `TrustedCallContext`, and TAC tools. Verify how the selected provider dispatch can select the correct per-call tools by `conv_id`; test two concurrent calls with different session IDs, transcripts and phone numbers to prove no cross-call state or data leakage, and confirm registry cleanup on close. If TAC's global `TACTool` registry requires a narrow provider subclass/private seam, isolate and test that seam explicitly; do not mount the server or wire `app.main`.

### Files in scope

- `app/twilio_call_context.py`
- `tests/test_twilio_call_events.py`
- `app/twilio_backend_tools.py`
- `pyproject.toml`
- `tests/test_twilio_call_context.py`
- `tests/test_twilio_backend_tools.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- Key call state by the signed TwiML `CallSid` and require Media Stream `start.callSid` to match it.
- Bind each backend, tool list and trusted context to one call. Never use a process-global current-call variable.
- Use only server-sourced phone number and transcript context; model args remain untrusted.
- Retire state on stream close and fail closed for unknown or mismatched call IDs.
- No app startup, production webhook, credentials, prompt wording, server, provider calls, or live calls.
- Push scoped files after checks; preserve unrelated work.

**Status:** Completed locally; disclosure preamble checkpoint `932a9b0` is pushed.

### Completion record (2026-09-30)

- Added `TwilioCallRegistry`, `PerCallGPTLiveProviderConfig`, and a narrow `PerCallGPTLiveProvider` subclass. The provider rejects Media Stream starts without a prior registered TwiML CallSid, routes function calls to only that call's tool map, and removes its context during cleanup.
- A pending signed-call context expires after 60 seconds if no Media Stream starts. Active contexts remain until provider cleanup. Tests cover concurrent calls, distinct caller transcripts/numbers, duplicate/mismatched registrations, pending expiry, unknown call IDs, and close cleanup.
- The provider adapter replaces model-supplied `reassess_safety` utterance/problem ID and safety script ID with trusted transcript/backend state. The SDK's executable process-global TACTool config is rejected in this provider mode.
- The implementation overrides TAC 2.5.0 internal `_register_call`, `_run_tool_call`, and `_cleanup_call` seams, so `pyproject.toml` now pins the reviewed `twilio-agent-connect[server,gpt-live]==2.5.0`. Revalidate before changing that dependency.
- Acceptance: 192 tests passed, 9 PostgreSQL integration tests skipped; compileall and diff check passed. No server, provider request, live call, credentials, or production wiring was used.
- The registry factory is not wired to the server's signed callback yet; the transcript source remains injected. Duplicate function-event processing is not yet routed through `VoiceSession` on this TAC path.

---

## Completed historical task: route TAC tool calls through per-call VoiceSession lifecycle

Bind the existing provider-neutral `VoiceSession` to the per-call TAC dispatch path so tool execution uses its event/delegation deduplication, timeout, interruption, stale-result, and close policies. Override the narrow TAC function-call event seam only as needed. Add fake tests for duplicate function-call IDs, active/closed call state, late results, one result delivery, and sanitized failures. Keep one VoiceSession and port per registered CallSid. Do not wire `app.main`, start the server, configure prompts/webhooks, call providers, or run live calls.

### Files in scope

- `app/twilio_call_context.py`
- `app/twilio_voice_session.py`
- `tests/test_twilio_call_context.py`
- `tests/test_twilio_call_events.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- BackendTools remains the only business-operation executor; VoiceSession owns duplicate/lifecycle handling only.
- Use the provider's stable completed function-call item and call ID; do not infer IDs from payload text.
- Duplicate calls must not cause duplicate backend work or multiple result sends.
- No global session state, app startup, credentials, webhook/server, provider request, or live call.
- Push scoped files after checks; preserve unrelated work.

**Status:** Completed; VoiceSession is now part of mock-only per-call TAC dispatch.

### Completion record (2026-09-30)

- Added a `VoiceSession` and `TACSessionPort` per registered CallSid. TAC's completed `response.output_item.done` function item is accepted only with its stable item ID and call ID; the existing call-scoped registry remains the only route to backend tools and trusted context.
- Duplicate event/delegation IDs do not repeat backend execution or send duplicate results. `session.closed` and stream cleanup close that call's VoiceSession; in-flight results are suppressed after close. Result-send exceptions fail the local session without exposing socket details.
- GPT-Live's current guide describes interruption behavior but does not define a generic interruption event for this TAC adapter to map. TAC 2.5.0 forwards completed function items, `session.closed`, and errors; the current bridge deliberately does not infer interruption from an error. `VoiceSession` interruption policy remains covered at its provider-neutral boundary, and provider-level interruption mapping remains a Stage 3 gate.
- Acceptance: 196 tests passed, 9 PostgreSQL integration tests skipped; compileall passed. Tests use local fakes only. No server, credentials, provider request, or live call was used.
- Official event references: [GPT-Live session management](https://developers.openai.com/api/docs/guides/live-conversations) and [GPT-Live migration](https://developers.openai.com/api/docs/guides/live-migration).

**Historical next task (later completed):** prepare a mock-only Stage 3 application assembly design for the existing fail-closed `app.main` shell: identify exact signed TwiML callback, registry creation/retirement, disclosure deadline timing, and transcript-context source seams without wiring routes or opening providers. Keep the server and live-call gate closed until the Architecture's disclosure, trusted context, safety-script review, and interruption acceptance criteria can be met. See BUILD_PLAN.md.

## Completed task: map guarded TAC application assembly seams

Document how the existing TAC provider could be assembled around the fail-closed application shell. Verify signed callback and WebSocket paths in the pinned SDK, establish when call context can be registered/retired, and define evidence required for disclosure and trusted transcript state. Do not add routes, instantiate production credentials, start the server, or connect to providers.

### Files in scope

- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- Review the pinned TAC 2.5.0 FastAPI server and provider source.
- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- Architecture.md remains binding; `app.main` stays health/browser only until each integration gate is met.
- Keep Twilio's signature dependencies on both HTTP and WebSocket routes.
- Keep caller identity from signed TwiML and require matching `start.callSid` before starting GPT-Live.
- Do not treat accumulated role/text transcript or model tool arguments as exact caller utterance evidence.
- No routes, credentials, server, provider request, or call.

**Status:** Completed by source review and documentation. See the completion record below.

### Completion record (2026-09-30)

- Pinned TAC `TACFastAPIServer` validates TwiML POST and Media Stream WebSocket signatures before calling `VoiceChannel.handle_incoming_call` and `handle_websocket`. The call registry belongs in the signed inbound path before TwiML is returned; Media Stream start must match that CallSid; active binding cleanup follows WebSocket cleanup, while unused pending bindings expire.
- To preserve the deterministic disclosure boundary, a future `VoiceChannel` subclass must build `<Say>` then `<Connect><Stream>`, timestamp signed callback receipt, and compare the timestamp at the matching stream start. If the five-second limit is missed, normal GPT-Live flow must stay unavailable. This still needs a real playback/timing acceptance path.
- TAC stores input transcript deltas as role/text only and does not expose event identity or completed-utterance boundaries through `get_transcript`. It cannot yet safely supply an exact latest caller utterance to `TrustedCallContext`; do not substitute model arguments or assistant transcript. A dedicated, provenance-bearing transcript seam remains a prerequisite for safe capture.
- No application routes or runtime integration were changed. Acceptance review used TAC 2.5.0 source; 196 tests passed, 9 PostgreSQL tests skipped; compileall and diff check passed.

**Historical next task (later completed):** implement an isolated, dependency-injected TAC app factory and fake-only route tests that keep `app.main` unchanged and fail closed when business wording, backend factory, trusted transcript source, interruption mapper, or timing policy is missing. This must not open real provider sockets or start a listening server. Provider-level interruption remains unverified and must be an explicit disabled feature.

## Completed historical task: isolated TAC voice application factory

Build a separate, dependency-injected TAC/FastAPI application factory. Its signed TwiML handler must register one backend/context per CallSid before returning disclosure-first TwiML; the provider must reject stream starts past the configured disclosure deadline. Require explicit runtime instructions, allowed-tool descriptions/schemas, backend factory, trusted transcript callback, Twilio-authenticated TAC config, and deadline policy. Keep `app.main` health/browser routes unchanged. Test route authentication and assembly with local fakes only; never start a listener or connect to Twilio/OpenAI.

### Files in scope

- `app/twilio_app.py`
- `app/twilio_call_context.py`
- `tests/test_twilio_call_context.py`
- `tests/test_twilio_call_events.py`
- `tests/test_twilio_app.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- Do not modify `app.main`; the TAC app is returned separately and is not started.
- Require explicit nonblank disclosure, instruction text, seven pilot tool descriptions, backend/transcript dependencies, and a maximum five-second deadline. Never invent receptionist or safety wording.
- Preserve TAC HTTP/WebSocket signature dependencies and per-call CallSid matching.
- Use fake credentials and local TestClient only; no environment secret reads or provider calls.
- Require an injected interruption event mapper; do not ship a guessed event taxonomy. Exact caller-utterance provenance remains externally injected and gated.
- Push only scoped files after checks; preserve unrelated work.

**Status:** Completed as a separate, unstarted app factory.

### Completion record (2026-09-30)

- Added `create_tac_voice_application`, returning a separate `TACFastAPIServer`/FastAPI app, provider channel and call registry. `app.main` was not changed. The factory requires explicit API key, backend model, session instructions, disclosure text, exactly the seven pilot-tool descriptions, backend/transcript callbacks, deadline policy, and an interruption-event mapper; it does not read environment secrets or start Uvicorn.
- The channel registers call-scoped backend/context from TAC's signed TwiML route before returning `<Say>` then `<Connect><Stream>`. HTTP middleware timestamps the TwiML request before signature validation/form parsing; the provider rejects stream start after the configured deadline (maximum five seconds) before allocating TAC call state.
- Local TestClient tests verify unsigned HTTP and WebSocket requests are rejected, configured routes remain outside `app.main`, callback registration/disclosure order, and a late stream fails closed. A fake mapper test confirms an injected supported interruption event suppresses a stale tool result while backend work remains outstanding.
- Acceptance: 202 tests passed, 9 PostgreSQL integration tests skipped; compileall and diff checks passed. No real credentials, server listener, provider request, or call was used.
- The factory does not provide an approved mapper or exact transcript source. Those remain explicit required dependencies; the official event survey did not identify a generic TAC interruption event or completed caller-turn boundary. Factory construction with test dependencies is not evidence of a production-ready call path.

**Historical next task (later completed):** implement a call-scoped caller-transcript journal fed only by GPT-Live input-transcript deltas, preserving provider event IDs and deduplicating repeats. Reject missing IDs and keep assistant transcript out. Document/test that these deltas do not mark utterance completion, so captured text remains advisory until an approved exact-utterance boundary exists. No prompt, server startup, provider call, or live call.

**Status:** Completed with mock-only route and lifecycle tests.

### Completion record (2026-09-30)

- Added `app.twilio_app.create_tac_voice_application`, which assembles a separate TAC FastAPI app and returns its server, channel and call registry. `app.main` remains unchanged and the factory does not call `start()`.
- Required explicit API/model config, caller transcript and backend factories, nonblank disclosure/instructions, descriptions for exactly the seven pilot tools, and an injected interruption-event mapper. Configured OpenAI function schemas are derived from the clause-7 contracts. The actual callback uses TAC's signed route to create per-call backend context before emitting disclosure-first TwiML.
- Added HTTP middleware timestamping at request entry. The provider rejects a matching Media Stream whose start is later than the configured deadline (at most five seconds) before allocating provider call state. Local fake-clock tests include backend-factory delay in the deadline.
- TestClient confirmed unsigned TwiML POST and WebSocket requests are rejected; other fakes cover missing settings, registry binding, TwiML order, unchanged `app.main`, late start, and mapper-driven stale-result suppression.
- Acceptance: 202 tests passed, 9 PostgreSQL tests skipped; compileall and diff check passed. No external network, real credentials, Uvicorn listener, or provider session was used.
- Production use remains gated: no approved prompt/tool wording or real exact-transcript provider is present, and there is no currently verified interruption mapper. Tests used explicit test-only dependencies.

**Historical next task (later completed):** build the per-call caller-transcript journal. Capture only GPT-Live input transcript delta text with its stable provider event ID, deduplicate IDs, reject malformed/missing IDs, and never include assistant transcript. Keep the journal advisory because current deltas provide no caller-utterance completion event. No prompt, server startup, provider call, or live call.

## Completed task: per-call GPT-Live caller transcript journal

Capture only `session.input_transcript.delta` fragments in the matching call binding. Preserve stable event IDs and provider timeline intervals, deduplicate repeated events, bound memory, and mark the journal unusable after malformed events or overflow. Exclude assistant transcript and keep the result advisory because GPT-Live emits no completed-utterance event.

### Files in scope

- `app/twilio_voice_session.py`
- `app/twilio_call_context.py`
- `tests/test_twilio_call_events.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- Record only provider input-transcript events with valid event IDs and timeline intervals.
- Never include assistant transcript or model arguments in caller evidence.
- Missing IDs, malformed intervals, or journal limits invalidate the snapshot; never claim a complete caller utterance.
- No prompt, server startup, provider call, or live call.
- Push only scoped files after checks; preserve unrelated work.

**Status:** Completed locally; fake-only.

### Completion record (2026-09-30)

- Added a bounded `CallerTranscriptJournal` per CallSid and feed it from the provider's input-transcript event seam before TAC's role/text accumulator. Each accepted fragment retains event ID, exact delta text, and `start_ms`/`end_ms`.
- Duplicate event IDs are ignored. Missing/invalid IDs, text or intervals permanently invalidate that call's snapshot. Storage is bounded to 256 KiB and 8,192 events; overflow invalidates the journal. Assistant transcript events are not accepted. Closing the call removes its journal with the registry binding.
- The snapshot explicitly reports `utterance_complete=False`; no consumer uses its concatenated text as `TrustedCallContext`. OpenAI documents that transcript delta delivery can be uneven and deltas have no completed-turn event. Source: [GPT-Live session management](https://developers.openai.com/api/docs/guides/live-conversations).
- Acceptance: 204 tests passed, 9 PostgreSQL tests skipped; compileall and diff check passed. No external API, server listener, or live call was used.

**Historical next task (later completed):** review whether `session.delegation.created.offset_ms` can safely associate caller transcript spans with a tool delegation. Use only official event documentation and local fixtures; reject any transcript fragment that straddles or follows the offset. If the source does not establish a safe association, record the gap and keep journal content advisory. No provider calls or live calls.

## Completed review: GPT-Live delegation offsets and caller transcript

Assess whether the documented `session.delegation.created.offset_ms` provides a safe caller-utterance boundary for backend tools. Compare official event descriptions with the per-call synthetic journal fixtures. Do not turn a timing correlation into a caller quotation or change the provider path based on an undocumented assumption.

### Files in scope

- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- Review official GPT-Live delegation and session-management event documentation.
- Compare its fields and limits with the local journal fixture in `tests/test_twilio_call_events.py`.
- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- Only select a fragment as preceding the offset if `end_ms <= offset_ms`; exclude straddling and later fragments.
- Treat delegation offset as timing metadata, not transcript text or caller-turn completion.
- Keep the journal advisory if the docs do not guarantee complete delivery and single-utterance association.
- No provider calls, server, prompts, or live calls.

**Status:** Completed; offset is insufficient to establish exact utterance association.

### Completion record (2026-09-30)

- OpenAI documents an `offset_ms` on `session.delegation.created` and separately documents transcript `start_ms`/`end_ms`. For purely temporal filtering, only fragments ending at/before an offset could be included; a fragment crossing or after it must be excluded.
- This does not establish an exact problem utterance: delegation metadata contains no task text; the offset is a session point rather than a user-turn boundary; prior caller turns may also precede it; and transcript fragments may arrive unevenly with no event that confirms all intervals before the offset have arrived. The documented offset example is in the client-delegation section, while the selected TAC app config uses Responses delegation.
- The local fixture preserves intervals and event IDs, but cannot prove completeness or intent association. No code now returns transcript text as `TrustedCallContext`.
- Sources: [GPT-Live delegation](https://developers.openai.com/api/docs/guides/live-delegation) and [GPT-Live session management](https://developers.openai.com/api/docs/guides/live-conversations).
- Acceptance: 204 tests passed, 9 PostgreSQL tests skipped; compileall and diff check passed.

**Next gate:** do not enable backend actions or live calls until the project supplies (1) an approved caller-turn/transcript source that meets Architecture raw-text requirements and (2) owner-approved receptionist/disclosure/tool wording. GPT-Live/TAC handle interruption internally; do not fabricate an application mapper from transcript or error events. Verify real audio/barge-in behavior during Stage 4. The code path remains unmounted from `app.main`.

## Completed task: prepare human review packet for fixed UK safety scripts

Compare each local fixed safety script against current authoritative UK guidance and present the exact script, evidence, and open owner decisions. This packet is preparatory only: do not edit or approve script wording, and do not enable live calls.

### Files in scope

- `app/safety_triage.py` (read-only)
- `SAFETY_SCRIPT_REVIEW.md`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- Compare all fixed-script IDs and the lockout emergency case against current primary guidance.
- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- Do not alter or approve safety wording; only the owner can close Architecture 8.5's human-review gate.
- Prefer current UK government, HSE, NHS, emergency-service, or relevant safety-body sources.
- Distinguish factual alignment from questions that need an owner decision.
- No provider call, live call, prompt, or production wiring.
- Push only scoped files after checks; preserve unrelated work.

**Status:** Review packet prepared; owner approval remains outstanding.

### Completion record (2026-09-30)

- Compared all five fixed script IDs and the lockout-with-vulnerability escalation case with National Gas, Cadent, HSE, NHS, Electrical Safety First, the Met Office, and GOV.UK fire guidance.
- Recorded exact current text, source-supported coverage, and specific owner decisions in [SAFETY_SCRIPT_REVIEW.md](SAFETY_SCRIPT_REVIEW.md). No safety script or test was changed and no script is marked approved.
- Acceptance: 204 tests passed, 9 PostgreSQL tests skipped; compileall and diff check passed. Source research only; no live system was used.

**Next gate:** project owner must review/approve or revise the scripts in `SAFETY_SCRIPT_REVIEW.md`. The transcript boundary and business/disclosure wording gates also remain unresolved before any live call. GPT-Live/TAC interruption is handled internally; verify the selected provider's actual audio behavior during Stage 4.

---

## Completed task: Twilio Agent Connect GPT-Live runtime compatibility (mock-only)

Verified the Stage 1 selected telephony path against the official Twilio Agent Connect Python SDK. Confirmed its GPT-Live provider/configuration API and exercised the public integration surface with fakes only. Added the dependency after it resolved compatibly. No Twilio server was started; no Twilio/OpenAI API call, phone number, real credential, receptionist prompt/schema, or production wiring was added.

### Files in scope

- `pyproject.toml`
- `tests/test_twilio_agent_connect_compat.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- Followed the Stage 1 decision: Twilio Agent Connect `GPTLiveProvider` direct GPT-Live path; ConversationRelay is not a substitute.
- Use current official SDK documentation/source. Use fakes for app integration surfaces; do not load secrets or call providers.
- Keep `app.main` fail-closed and preserve browser WebRTC work as a separate test path.
- Push the scoped completed task after checks pass; preserve unrelated work.

### Completion record (2026-09-30)

- Installed `twilio-agent-connect[server,gpt-live]>=2.4.0,<3` into the project `.venv`; pip resolved version `2.5.0` and its dependencies on Python 3.14. Added the selected SDK extras to project dependencies.
- Added two tests using a placeholder API-key value and fake TAC objects only. Confirmed public `GPTLiveProviderConfig` selects `GPTLiveProvider` through `VoiceChannel`, the SDK's Twilio audio format is 8 kHz PCMU, and configured `TACTool` functions dispatch without any provider connection.
- SDK inspection confirms the provider executes registered `TACTool` wrappers itself. Production tools must remain thin adapters into the existing backend authority; direct business logic in TAC tools is not approved by this check.
- No Twilio/OpenAI HTTP or WebSocket calls, Twilio server, phone number, real credentials, business prompt/schema, or production wiring were used. Live call behavior remains unverified. No next task is assigned.

---

**Stage:** 3 — Minimal voice loop
**Status:** Completed locally — Twilio Agent Connect 2.5.0 GPT-Live runtime surface verified with fakes. `app.main` remains unconfigured; live provider and telephony gates remain open.

## Completed task: OpenAI SDK runtime compatibility (mock-only)

Verified the declared asynchronous SDK session-creation and sideband interfaces against the installed OpenAI Python SDK using only mocked HTTP/WebSocket transports. No network connection, provider session, credential, app wiring, business prompt, or tool config was used.

### Files in scope

- `tests/test_openai_sdk_runtime.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Completion record (2026-09-30)

- Installed the already-declared `openai[realtime]>=3.20.0,<4` into the project `.venv`; resolution selected OpenAI Python SDK `3.22.1`.
- Added three runtime checks using `httpx2.MockTransport` and an in-memory websocket fake. Verified `POST /v1/live/sessions`, typed session/SDP response, sideband context manager yield, `response.item.create`, `response.create`, `session.close`, and decoded `session.closed` event.
- No real HTTP or WebSocket request was made. Live handshake, provider billing/lifecycle, configured prompt/tools, application wiring, authentication, and the selected Twilio integration remain unverified.
- No next task is assigned.

## Previous completed task: OpenAI SDK session provider adapter (mock-only)

Implemented the documented asynchronous OpenAI SDK boundary: create one GPT-Live WebRTC session from a browser SDP offer, immediately attach a server sideband, and run the accepted `GPTLiveSidebandEventBridge`. The adapter requires server-supplied GPT-Live Responses session configuration and a `VoiceSession` factory. `app.main` remains unconfigured. Added the official SDK realtime extra as a dependency. Fake SDK objects only; no package install, credentials, live request/session, UI, or deployment.

### Files in scope

- `pyproject.toml`
- `app/openai_live_provider.py`
- `tests/test_openai_live_provider.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Guardrails

- The provider is injectable only; no OpenAI client is constructed by app startup.
- Never retry session creation after a timeout or uncertain result. Do not log or return SDP/provider diagnostics.
- Attach sideband before returning SDP to the browser. Keep it open through `session.closed`; connection loss is incomplete finalization and fails the `VoiceSession` closed.
- The official guide reports a billed initialization duration. This task is mock-only and performs no provider request.

### Completion record (2026-09-30)

- Added `app/openai_live_provider.py`: injected SDK client/config/factory, bounded single-attempt session creation, server sideband attach before returning SDP, event pump, and fail-closed handling when the sideband ends before `session.closed`.
- Added six deterministic fake-only provider adapter tests. Added `openai[realtime]>=3.20.0,<4`; package was not installed and no client was constructed at app startup.
- Official SDK `v3.20.0` method shape and current WebRTC/sideband API documentation were reviewed; exact installed-runtime compatibility remains unverified.
- No live OpenAI request/session, credentials, UI, deployment, or business prompt/tool config was added. No next task is assigned.

## Completed task: GPT-Live sideband event bridge (mock-only)

Implement a provider event adapter for GPT-Live Responses delegation. Parse completed tool calls only from the documented nested `response.event` → `response.output_item.done` event, validate the completed item, and route the call through the existing `VoiceSession`/`BackendTools` boundary. Return sanitized tool results to the sideband using the original function `call_id`, then request `response.create`. Map confirmed close and cancellation events to the existing lifecycle. Malformed events, unknown tools, duplicate IDs, and send errors must fail safely. No OpenAI SDK dependency, live network/session, credentials, session configuration, tool schema publication, UI, or production wiring in this task.

### Files in scope

- `app/live_sideband.py`
- `tests/test_live_sideband.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`
- `STAGE_1_PROVIDER_RESEARCH.md`

### Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

### Completion record (2026-09-30)

- Implemented `app/live_sideband.py`: validates and batches completed nested function-call items, then routes each through `VoiceSession` and its injected backend tool executor. Duplicate calls are deduplicated; malformed function calls fail closed; unknown tools receive the existing typed invalid-input result.
- Added the sideband port adapter for `response.item.create`, a single `response.create` after a batch, and session close. Canceled/failed response batches are discarded; session close and transport failure update the provider-neutral lifecycle.
- Added 8 deterministic fake-based sideband tests. No SDK dependency, provider network call, secret, live session, or application wiring was added.
- Acceptance: `.venv\Scripts\python.exe -m unittest discover -s tests -q` (157 tests passed, 9 isolated PostgreSQL tests skipped); compileall passed; `git diff --check` passed with existing line-ending notices.
- Official GPT-Live request/event facts and URLs are recorded in `STAGE_1_PROVIDER_RESEARCH.md`. Sideband event delivery and SDK compatibility remain unverified at runtime.
- Commit `4371f8f` pushed to `origin/main`. No next task was assigned at that checkpoint.

## Previous completed checkpoint: browser SDP endpoint

### Verified provider boundary

- Official docs: session creation returns `session.id` and `transport.sdp`; session starts from HTTP creation and the browser waits for `session.started` before commands.
- Official docs: server sideband attaches to the existing session; Responses function calls are carried in `response.event`, completed at nested `response.output_item.done`, and results use the original `call_id`, followed by `response.create`.
- The provider docs state session creation incurs a billed initialization duration. This task uses fakes only and does not authorize or perform a live session.
- These checks validate only event adaptation and backend routing. They do not constitute an OpenAI SDK/runtime compatibility test or enable session creation.

## Previous completed checkpoint: browser SDP endpoint

## Current objective

Add a fail-closed `POST /browser/session` endpoint matching the browser adapter's `{session, transport}` response shape. Require injected authentication and explicit authorization, apply per-principal throttling, bound SDP input, and sanitize negotiation errors. Default application configuration must deny session creation. Use only a fake provider in tests. Do not add credentials, live OpenAI calls, a UI, public deployment, a real auth provider, a distributed limiter, or sideband/provider integration in this task.

## Files in scope

- `app/browser_sessions.py`
- `app/main.py`
- `tests/test_browser_sessions.py`
- `tests/test_app.py`
- `CURRENT_TASK.md`
- `BUILD_PLAN.md`

## Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

## Stage 3 session-endpoint guardrails

- No active provider or authentication adapter is configured by default; default requests must fail closed.
- The local fixed-window limiter is for tests/single-process development only. Production requires a shared atomic limiter and a real identity/authorization adapter.
- A mock SDP response proves only request validation, authorization/throttling boundaries, response shape, and sanitized errors. It does not prove provider compatibility, server-side sideband tool control, or live readiness.

## Session endpoint checkpoint (2026-09-30)

- Added `POST /browser/session` with an injectable authenticator, explicit permission check, per-principal rate limiter and provider boundary. The global app has no configured service and returns 401 by default.
- Added strict request shape, a 128 KiB UTF-8 SDP bound, response shape compatible with `BrowserAudio`, and sanitized provider failures.
- Used fake authentication/provider implementations only. `FixedWindowLimiter` is a development/test helper, not multi-worker production control.
- Acceptance: `.venv\Scripts\python.exe -m unittest discover -s tests -v` (149 passed, 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed with existing line-ending notices.
- Production authentication, shared rate limiting, provider session creation and server-side sideband tool control remain unimplemented. Do not treat this checkpoint as live readiness.
- No commit, push, live provider call, credential use, or migration was performed.
- No next task is assigned.

# Historical task and acceptance records

**Stage:** 3 — Minimal voice loop
**Status:** Mock-only voice-loop and browser-media checkpoints. Stage 3 remains open; live GPT-Live and telephony integration are not verified.
**Code status:** All 14 clause-7 contracts are preserved. Address confirmation, bounded backend handlers, injected Redis/PostgreSQL adapters, and SMS outbox/reconciliation are implemented. No live provider or production database is configured.

## Current objective

Implement Stage 3 incrementally. The earlier checkpoint provides a provider-neutral session/delegation boundary and mock-tested voice runtime for disclosure evidence and transcript fragments. The newer browser-media adapter is still offline and not connected to a backend session endpoint. Backend tools remain the only business-action path. A live GPT-Live/Twilio adapter, actual disclosure playback, and the production phone bridge are not implemented or accepted by either checkpoint.

## Stage 3 browser-media slice (2026-09-30)

- Owner approved direct browser-to-OpenAI WebRTC **media only**; project API key, session creation, sideband and tools remain backend-owned. `ARCHITECTURE.md` clause 9/A11 records the exception before code.
- `app/browser_audio.mjs` implements browser media negotiation through an injected backend SDP exchange and requires a matching `session.started` before activation. It suppresses browser delegation payloads and cleans up on disconnect, timeout or `session.closed`.
- `tests/test_browser_audio.mjs` uses deterministic Node fakes; no microphone, network, credential or billed provider session is used. This adapter is not yet connected to a server endpoint or UI. The authenticated, authorised, rate-limited backend session creation and sideband control path remain required before a live browser test.
- Check: `node --test tests/test_browser_audio.mjs`. The existing Python test, compile and diff checks remain required.

## Files in scope

- `ARCHITECTURE.md`
- `AMENDMENTS.md`
- `HANDOVER.md`
- `app/browser_audio.mjs`
- `tests/test_browser_audio.mjs`
- `app/voice_session.py`
- `tests/test_voice_session.py`
- `app/voice_runtime.py`
- `tests/test_voice_runtime.py`
- `CURRENT_TASK.md`
- `STAGE_1_PROVIDER_RESEARCH.md`
- `BUILD_PLAN.md`

## Acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

## Stage 3 first-slice evidence

- Normalized local session events are accepted only after start. Tool calls route to the existing backend tool executor and use existing clause-7 names and budgets.
- Duplicate event/delegation IDs cannot execute an action twice. Interruption/close suppress stale speech results without claiming a pending backend action failed. Timeout is returned as unknown outcome; the voice boundary does not retry a durable action.
- The local voice runtime requests the configured automation disclosure once and marks it delivered only after an explicit trusted playback confirmation within five seconds of call start. A transcript or instruction request is not proof of playback. Late/missing playback and transport failure are not reported as successful disclosure.
- Caller and assistant transcript deltas retain exact text and timing, deduplicate event IDs seen on multiple connections, and remain display-only. No fragment is automatically promoted to a validated postcode, address, lead, or completed turn.
- Provider send failures fail closed. No network, credentials, media transport, Twilio package installation, API call, live phone call, or production migration is involved.
- Twilio's 2026-09-10 official tutorial now identifies a direct `GPTLiveProvider` and `twilio-agent-connect[server,gpt-live]` v2.4.0+ path. This is documentation evidence, not runtime acceptance. See `STAGE_1_PROVIDER_RESEARCH.md`.
- Codex is implementing this slice directly; the guarded Cline runner was not invoked. Existing runner edits and unrelated untracked files remain outside scope.
- Acceptance: `.venv\Scripts\python.exe -m unittest discover -s tests -q` ran 143 tests with 9 PostgreSQL integration skips; `.venv\Scripts\python.exe -m pytest -q` passed 134 with the same 9 skips and 3 dependency warnings; `.venv\Scripts\python.exe -m compileall -q app tests` and `git diff --check` passed. The skipped SQL tests require a disposable test container and are unchanged by this voice-only checkpoint.

## Stage 2 closeout scope

- `app/address_confirmation.py`, `tests/test_address_confirmation.py`: pending candidates, explicit confirmation, correction and invalidation of old UPRNs.
- `app/backend_tools.py`, `tests/test_backend_tools.py`: schema-validated dispatch, configured budgets, sanitised failures, per-session audit, injected classification, deterministic emergency precedence, raw utterance preservation, backend-owned safety status, lead/SMS actions and outbox worker.
- `app/postgres_repository.py`, `tests/test_postgres_repository.py`: explicit commit/rollback, business-scoped unique action keys, durable enqueue, exclusive lease claims, reconciliation state, delivery references and queue-age monitoring. Python DB-API driver execution is tested with fakes.
- `app/stage2_schema.sql`, `tests/test_postgres_integration.py`: version-001 schema proposal and isolated real PostgreSQL SQL checks, including concurrent claims, persistence across connections and deletion cascade. Schema remains unapplied to any real project database.
- `app/redis_problem_store.py`, `tests/test_redis_problem_store.py`: injected Redis client, atomic append script, emergency preservation, business-scoped keys and activity-refreshed 24-hour TTL. Redis/Lua execution is not live-tested.
- `app/safety_triage.py`, `tests/test_safety_triage.py`: fixes for repeated triggers following negation and the architecture's water-through-ceiling-light example.
- `BUILD_PLAN.md`, `HANDOVER.md`, `CURRENT_TASK.md`: stage records only. Existing runner edits and unrelated files are preserved.

## Stage 3 integration gates

- Resolve and verify the selected GPT-Live/Twilio package/version, direct-audio path, session lifecycle, sideband delegation, barge-in, timeouts and duplicate events before provider wiring. LiveKit remains the documented fallback, not an automatically selected replacement.
- Supply and test the production PostgreSQL connection factory and Redis client. Run reviewed migrations only with explicit database authority; no live migration, purge job or cloud provisioning occurred here.
- Supply and verify classification and SMS provider adapters. A missing classifier fails safely. SMS lookup must distinguish confirmed absence from unknown outcomes; idempotency and delivery reconciliation must be verified against the actual provider.
- Human approval of fixed scripts is required before enabling script delivery. The constructor defaults to no approved scripts/templates.
- A9 resolves early-emergency/missing-postcode capture: required-nullable fields retain an explicitly unresolved identity, with no placeholder property or UPRN. Model, runtime and SQL constraints are covered by regression tests.
- A10 resolves the no-heating priority distinction: a separate internal marker persists urgent leads while actual safety concerns, emergencies and unknown assessment still stop normal flow. The existing SafetyStatus values and response fields remain unchanged.
- The 30-second monitor currently measures outbox queue age. Live call-end-to-delivery timing and retry scheduling remain integration checks, not proven pilot performance.
- Local implementation is complete; live pilot readiness and provider bridge completion are not claimed.

## Earlier address-confirmation checkpoint

- Previous stop: commit `88528aa`, deterministic safety triage; baseline 42 tests passed.
- Scope: `app/address_confirmation.py`, `tests/test_address_confirmation.py`, and this task/build-plan record.
- Implemented: pending backend candidate, explicit caller confirmation, decline, verbatim correction, UPRN invalidation and re-resolution; internal pure helpers only, no new voice tool.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` (51 passed); `.venv\Scripts\python.exe -m compileall -q app tests` (passed); `git diff --check` (passed).
- Additional available check: `.venv\Scripts\python.exe -m pytest -q` (51 passed, 43 subtests, three existing deprecation warnings). No separate type checker is configured in `pyproject.toml`.
- Existing runner edits, `.cline/`, and `grep_arch.py` preserved. No stage-runner reset or baseline manipulation performed.
- Automated closeout not invoked: this continuation leaves local changes for review and does not trigger commit/push or external actions.
- Bridge gates still outstanding: exact provider package/version, direct audio, session lifecycle, sideband/delegation, interruption/barge-in, timeouts and duplicate-event handling. No live compatibility claim is made.

## Stage 2 final acceptance evidence

- `.venv\Scripts\python.exe -m unittest discover -s tests -q`: 117 passed, no skips, with the disposable PostgreSQL test instance selected.
- `.venv\Scripts\python.exe -m pytest -q`: 117 passed, 50 subtests, three existing dependency deprecation warnings, no skips.
- `.venv\Scripts\python.exe -m compileall -q app tests`: passed.
- `git diff --check`: passed; existing line-ending normalization notices only.
- Set `VOICE_STAGE2_TEST_CONTAINER=voice-receptionist-stage2-test` in the test shell to include the nine PostgreSQL integration tests; ordinary runs skip those nine if no disposable instance is selected.
- Disposable instance uses cached PostgreSQL 17 image `public.ecr.aws/supabase/postgres:17.6.1.143`, `--network none`, `--tmpfs /tmp:rw,size=256m`, postgres OS user and `/tmp/stage2-pg` data. No project service or existing database is used.
- Redis/client and Python DB-API behaviour are tested with doubles; actual PostgreSQL SQL/schema, durable commit across connections and competing lease claims are tested on the isolated engine.
- User requested review/fix and push of this checkpoint. Codex reviewed the implementation and A9/A10 contract changes, ran acceptance checks and uses a direct scoped Git checkpoint. The older Cline baseline is preserved; no automated closeout success is claimed. No paid call, deployment or real migration occurred.

## A9/A10 fix scope and review

- `ARCHITECTURE.md`, `AMENDMENTS.md`, `HANDOVER.md`: document required-nullable unresolved lead addresses and the distinction between priority and a safety flag.
- `app/schemas.py`, `tests/test_schemas.py`: required keys may hold null; unresolved fields cannot claim matched/confirmed identity or UPRN.
- `app/backend_tools.py`, `app/safety_triage.py`, `app/redis_problem_store.py` and their tests: priority remains internal; otherwise-safe priority leads are stored urgent, with emergency/unknown gates preserved.
- `app/stage2_schema.sql`, `tests/test_postgres_integration.py`: PostgreSQL enforces unresolved-address identity constraints and stores emergency leads with explicit nulls.
- Review includes all Stage 2 checkpoint files listed above; pre-existing runner edits, `.cline/` and `grep_arch.py` are excluded from the commit.

## Completed files in scope

- `app/safety_triage.py`
- `tests/test_safety_triage.py`

## Task requirements

- Add a pure deterministic matcher for the clause 8.5 safety triggers: gas smell/leak, carbon monoxide alarm, electrical burning/sparking/smoke, water near electrics or through a light fitting, uncontrollable water/flooding, lockout with a child/vulnerable adult/medical need, and vulnerable-occupant no-heating priority.
- Apply deterministic triggers before any future model-based ambiguity path. This task must not call a model and must not add a model fallback.
- Preserve safety-relevant raw input and return typed, machine-readable results using the existing `SafetyStatus` values and safety-script identifiers. The result must distinguish emergency escalation, safety concern/priority, and safe/no-trigger outcomes.
- Add fixed-script lookup for the approved script identifiers. Scripts must be returned verbatim and must not be paraphrased or generated.
- Cover negations, partial/noisy phrases, caller corrections, and safety details revealed in a later utterance with deterministic tests. Include every listed clause 8.5 trigger and a safe ordinary-flow case.
- Do not change the existing `requires_safety_escalation` policy, schemas, handover, architecture, configuration, or routing.

## Completed acceptance checks

- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`

Task completed. Do not select or begin the next task independently.

## Completed prerequisite: Stage 2 contract foundation

- Added typed Pydantic request and response models mapped to the 14 normative clause-7 tool names.
- Added the full clause-7.1 `create_lead.payload`, including required nullable `address_uprn` and `caller_name`, preserved raw problem text, and required caller phone.
- Added bounded status enums, common success/failure response models, canonical timeout response, and required non-blank idempotency keys for lead creation and SMS enqueue.
- Added deterministic schema tests and recorded the PostgreSQL migration boundary in `HANDOVER.md` section 10.2. No live database, migration, external provider, pricing engine, booking engine, or transport bridge was created.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` (17 passed), `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.

## Completed prerequisite: FastAPI shell

- `app/main.py` exposes only `GET /health` with static `{"status": "ok"}`. FastAPI docs and OpenAPI routes are disabled.
- `tests/test_app.py` verifies the status, response body, and only-route boundary.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` (19 passed), `.venv\Scripts\python.exe -m compileall -q app tests`, `git diff --check`.

## Completed prerequisite: validate_postcode handler

- `app/postcode_tool.py` wraps the existing deterministic validator and returns the normative typed success or invalid-input failure envelope without exposing an HTTP route.
- `tests/test_postcode_tool.py` covers normalization, numeric outward codes, invalid input, and exact envelopes.
- Full checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` (24 passed), `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`.
- Codex reviewed the bounded implementation. Qwen stopped without committing or pushing.

## Completed Qwen milestone: fail-safe safety gate

- `app/safety_policy.py` provides the pure `requires_safety_escalation(SafetyStatus) -> bool` policy: only `SAFE` returns false; `SAFETY_CONCERN`, `EMERGENCY`, and `UNKNOWN` return true.
- `tests/test_safety_policy.py` covers every enum value, confirms exactly one status is safe, and checks boolean return values.
- Review confirmed there is no speech classification, script content, I/O, model, database, FastAPI dependency, or route.
- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` (30 passed), `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check` (only existing LF/CRLF normalization warnings).
- Codex reviewed and accepted the implementation. The stage milestone is committed and pushed separately.

## Stage 1 progress evidence — 2026-09-26

- Read `ARCHITECTURE.md`, `HANDOVER.md`, `BUILD_PLAN.md`, and `AMENDMENTS.md`. `ARCHITECTURE.md` remains binding. `AGENTS.md` is absent from the project root.
- Verified from official OpenAI documentation: `gpt-live-1`; full-duplex voice; function calling/backend delegation; `v1/live/sessions` endpoint family; $0.05/minute billed per second; WebRTC/WebSocket/telephony connection categories; server-side sideband concept; and the official partner listing for Twilio Agent Connect and LiveKit.
- Verified from official Twilio documentation: Agent Connect’s role as middleware; the direct GPT-Live-1 integration claim; UK inbound voice capability; usage/country-dependent pricing; and the generic TAC SDK’s ConversationRelay-based voice path.
- Verified from official LiveKit documentation: Agents framework; OpenAI plugin/Realtime API coverage as documented; SIP telephony, Twilio as a tested SIP provider, trunks, dispatch, and participants.
- Follow-up verification: LiveKit now has an official GPT-Live-specific plugin guide documenting `livekit-agents[openai]~=1.8`, `GPTLiveModel`, backend Responses delegation, server-driven turns, and model-controlled barge-in. This strengthens LiveKit as the documented fallback without changing the selected Twilio target.
- Verified from official Ideal Postcodes and Cal.com documentation: current published pricing/credit model and API-documentation entry points for Ideal Postcodes; Cal.com API v2 authentication, HTTPS, rate-limit, bookings, schedules, and slots documentation entry points.
- Created `STAGE_1_PROVIDER_RESEARCH.md` with source URLs, facts, unknowns, risks, comparison, recommendation, and acceptance criteria.

## Transport decision status — complete

- **Selected transport:** Twilio Agent Connect direct GPT-Live integration.
- **Evidence:** OpenAI lists Twilio Agent Connect as a GPT-Live partner; Twilio documents direct GPT-Live-1 audio over its voice network and native interruption handling.
- **Binding boundary:** the generic TAC ConversationRelay voice path is not selected. `ARCHITECTURE.md` requires proof that any alternative preserves direct GPT-Live audio interaction.
- **Unresolved risks carried forward:** exact GPT-Live-compatible package/version, runtime direct-audio proof, call lifecycle, sideband/tool-control behavior, timeout handling, duplicate-event handling, and current provider-specific pricing/availability.
- **Pre-bridge gate:** verify those items before implementing the phone bridge; do not invent API shapes or substitute an unverified Realtime integration.
- **Follow-up status:** LiveKit is now a documented GPT-Live fallback; its exact resolved package version, Twilio SIP configuration, and runtime lifecycle/tool-control behavior remain untested.

## Stage 1 evidence file

See `STAGE_1_PROVIDER_RESEARCH.md`.

## Completion record — 2026-09-26

### Completed

- Completed the Stage 1 provider research and transport comparison.
- Recorded Twilio Agent Connect direct GPT-Live integration as the selected transport.
- Recorded the ConversationRelay boundary and preserved LiveKit as the documented GPT-Live fallback.
- Added the follow-up LiveKit GPT-Live plugin evidence, package constraint, delegation behavior, and interruption semantics to `STAGE_1_PROVIDER_RESEARCH.md`.
- Reviewed the backend foundation for architecture, security, postcode rules, timeout coverage, and business-rule alignment.
- Fixed the postcode regex defect that rejected valid numeric outward codes such as `B33 8TH` and `DN55 1PT`.
- Tightened `.gitignore` so `.env.*` secret variants are ignored while `.env.example` remains allowed.

### Files changed

- `CURRENT_TASK.md`
- `STAGE_1_PROVIDER_RESEARCH.md`
- `.gitignore`
- `app/__init__.py`
- `app/config.py`
- `app/postcode.py`
- `pyproject.toml`
- `tests/test_postcode.py`

### Tests and checks run

- `python -m unittest discover -s tests -v`: 5 passed.
- `python -m compileall -q app tests`: passed.
- `git diff --check`: passed, with only the repository’s existing LF/CRLF normalization warning.
- Credential-pattern scan: no credential values found.
- `pytest` was attempted but is not installed in the environment.

### Remaining risks

- Twilio’s exact GPT-Live-compatible package/version and direct-audio runtime path remain unverified.
- Call lifecycle, sideband/tool-control, timeout, duplicate-event, and real-line interruption behavior remain pre-bridge gates.
- LiveKit’s exact resolved package version, Twilio SIP configuration, and runtime behavior remain untested.
- At this Stage 1 closeout, normative tool schemas and their tests were not yet implemented; see the Stage 2 completion record above for the later contract-only implementation. PostgreSQL migrations and runtime safety/address/lead/SMS implementations remain outstanding.
- Pricing, booking, telephony, credentials, and external service integrations remain disabled.

## Historical handoff instruction (superseded)

This instruction belonged to the earlier Qwen Stage 2 workflow. Current work follows `AGENTS.md`: Codex is the sole active implementer, and the top of this file plus current Git state define the task. Do not resume Qwen or the retired stage runner based on this historical record.

## Historical handoff result: Stage 2 safety triage

- Completed: 2026-09-29
- Task: Stage 2 — deterministic safety triage and fixed-script lookup
- Codex review: accepted by this read-only review; the guarded CLI review could not run because the installed CLI model cache is incompatible with the current version.
- Changed files:
  - `app/safety_triage.py`
  - `tests/test_safety_triage.py`
- Acceptance checks:
  - `.venv\Scripts\python.exe -m unittest discover -s tests -v`: passed — 42 tests
  - `.venv\Scripts\python.exe -m compileall -q app tests`: passed
  - `git diff --check`: passed with existing LF/CRLF warnings
- Next task: not assigned; Codex will define it separately.
