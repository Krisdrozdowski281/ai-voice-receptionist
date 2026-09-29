# Current Task

**Stage:** 2 — Backend contracts and deterministic tools
**Status:** Stage 2 local backend implementation and A9/A10 fixes reviewed and accepted; production integration gates remain open
**Code status:** All 14 clause-7 contracts are preserved. Address confirmation, bounded backend handlers, injected Redis/PostgreSQL adapters, and SMS outbox/reconciliation are implemented. No live provider or production database is configured.

## Current objective

The approved continuation completes Stage 2's local backend contract, deterministic handlers and acceptance tests. No active Qwen task is assigned. The next stage is the minimal voice loop, subject to the integration gates below; the provider bridge is not implemented or accepted.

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

## Handoff instruction

Stage 1 research and the Stage 2 milestones (contracts, health-only shell, postcode handler, fail-safe safety gate) are complete. Stage 2 as a whole remains in progress; wait for Codex to define the next bounded task before resuming Qwen work.

## Latest automated handoff result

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
