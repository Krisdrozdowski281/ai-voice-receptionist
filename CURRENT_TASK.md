# Current Task

**Stage:** 2 — Backend contracts and deterministic tools
**Status:** Completed and accepted by Codex; awaiting Codex to publish the next bounded task
**Code status:** All 14 clause-7 contracts, health-only FastAPI shell, pure postcode handler, and pure fail-safe safety policy are present. No provider/database integration is enabled.

## Current objective

No active Qwen task is assigned. Codex will define and record the next bounded Stage 2 task in this file.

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
