# UK Trades AI Receptionist — Build Plan

**Status:** Stage 1 documented complete; Stage 2 local backend implementation/tests and A9/A10 fixes accepted. Stage 3 has mock-only voice, browser-media, fail-closed browser SDP endpoint, GPT-Live sideband bridge, and Twilio Agent Connect GPT-Live runtime compatibility checkpoints. Selected SDK 2.5.0 surface passed with fakes; no telephony or provider call is wired.
**Authority:** `ARCHITECTURE.md` is binding. `HANDOVER.md` contains the business and phase requirements.

## Five approved build stages

### Stage 1 — Verify providers and select transport

- **Status:** Complete — 2026-09-26.
- Verify the live GPT-Live endpoint, session/sideband behaviour, and current pricing.
- Verify Ideal Postcodes, Twilio UK inbound, and the scheduling provider API shapes.
- Run a short technical spike comparing Twilio Agent Connect and LiveKit.
- **Decision:** select Twilio Agent Connect’s direct GPT-Live integration. Do not use the generic ConversationRelay voice path as the GPT-Live transport without proof that it preserves direct GPT-Live audio interaction.
- Record the official evidence, comparison, unresolved risks, and pre-bridge acceptance gates in `STAGE_1_PROVIDER_RESEARCH.md`.
- Do not invent API calls or begin the phone bridge before this stage is accepted.

### Stage 2 — Build the backend contract and tests

**Progress:** all 14 normative clause-7 tool names, enums and response envelopes are preserved; A9 deliberately permits required-nullable unresolved lead address fields. The health-only FastAPI shell still exposes only `/health`. Pure postcode, safety and address-confirmation helpers, backend capture/reassessment, audited bounded dispatch, injected classification, Redis problem-state and PostgreSQL lead/outbox adapters are implemented. The final suite passes 117 tests, including nine tests against an isolated PostgreSQL engine. The unapplied schema proposal covers lead payloads, action-key uniqueness, outbox leases/delivery state, audit and retention metadata. Pricing/booking/provider tools remain unavailable. No live migration or provider integration is enabled.

**Qwen read order:** begin with `CURRENT_TASK.md` for the exact active assignment, then use this `BUILD_PLAN.md` for its place and boundaries in the staged work. Consult `ARCHITECTURE.md` as the binding technical constraint and `HANDOVER.md` for supporting business/project context; those documents do not replace the current task and build plan.

**Owner safety-script review:** complete. On 2026-10-01, the owner approved the five existing fixed scripts as written; no script code was changed. The `lockout_vulnerability` trigger still lacks a fixed spoken escalation script.

**Previous checkpoint complete:** a mock-tested per-call Realtime transcription sidecar mirrors Twilio PCMU media on a bounded queue, uses `gpt-transcribe` with Realtime server VAD, and exposes only completed items matched to the call. Full local acceptance passed: 215 tests (206 passed, 9 PostgreSQL integration skips), compileall, and diff check. No provider request, server, or real call was started. The isolated app factory remains unmounted from `app.main`.

**Latest checkpoint complete:** the owner-approved receptionist copy builder supplies disclosure, session instructions, and all seven pilot tool descriptions from an explicit business name. The isolated TAC factory tests use varied fictional names and leave `app.main` unchanged. Full local acceptance ran 218 tests (9 PostgreSQL integration tests skipped), plus compileall and diff check. No provider request, server, backend action, or live call was started.

**Owner-approved receptionist wording:** approved on 2026-10-01. A pure copy builder now supplies the approved disclosure, session instructions, and seven pilot tool descriptions when given an explicit business name. Tests use fictional names only; the assembled factory remains unmounted from `app.main`, and no provider or call is started.

**Next gate:** the `lockout_vulnerability` trigger still has no fixed spoken escalation phrase; that safety wording remains unresolved. Provider-runtime validation, authentication/configuration review, and real-line disclosure/playback/barge-in checks remain separate Stage 4 work. Do not enable live calls or backend actions from this copy-only checkpoint.

**Next Qwen task:** none assigned; resolve the outstanding lockout escalation script through owner review before any related live-call handling. Stage 4 provider and real-line checks remain separately gated.

**Automated handoff:** each assigned task must include exact `## Files in scope` and `## Acceptance checks` bullet lists in `CURRENT_TASK.md`. Cline runs `tools\stage-runner\begin-stage.ps1` before editing and `tools\stage-runner\complete-stage.ps1` once after implementation. The latter runs the allow-listed checks, asks Codex CLI for a read-only review, then records task closeout and commits/pushes only if Codex accepts. See `tools/stage-runner/README.md`.

**Completed task acceptance checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`. Commit and push each accepted task in a scoped commit; preserve unrelated work.

Stage 2's local implementation now includes address confirmation, backend capture/reassessment and script handlers, injected classification, audit, PostgreSQL lead/idempotency/outbox operations, timeout reconciliation, delivery monitoring and atomic Redis problem-state append. Real PostgreSQL schema/SQL tests use a disposable network-isolated instance; DB-API and Redis clients use test doubles. See `CURRENT_TASK.md` for the closeout scope and precise integration gates. Production drivers, providers, migrations and pilot performance remain unverified. Safety scripts require human review against current authoritative guidance before use. The PostgreSQL active-booking constraint remains a later booking-gated migration.

## Previous automated handoff result (Stage 2 safety triage)

Latest local continuation: Stage 2 local backend implementation and acceptance checks are complete. Address confirmation, lead/idempotency handling, timeout reconciliation and the SMS outbox are implemented and locally tested. A9/A10 resolve early-emergency nullable-address capture and separate priority from a safety flag. DB-API driver, Redis execution, actual classification/SMS providers and script approval remain integration gates listed in `CURRENT_TASK.md`. Existing runner edits remain preserved. No bridge completion is claimed.

- Completed: 2026-09-29
- Task: Stage 2 — deterministic safety triage and fixed-script lookup
- Acceptance checks: 42 tests passed; compileall passed; diff check passed with existing LF/CRLF warnings.
- Review: accepted by read-only Codex review; guarded CLI review was unavailable because the installed CLI model cache is incompatible with the current version.

### Stage 3 — Build the minimal voice loop

- **Local mock checkpoint accepted:** `app/voice_session.py` normalizes session lifecycle and backend-owned tool delegation through injected interfaces. `app/voice_runtime.py` tracks disclosure playback evidence and verbatim transcript fragments, with deterministic fake-transport tests. It suppresses duplicate actions and stale results after interruptions/close. Acceptance: 134 tests passed, 9 unchanged PostgreSQL integration tests skipped without the isolated container; compile and diff checks passed. No media or provider connection is wired; this does not complete Stage 3.
- Twilio's 2026-09-10 official GPT-Live tutorial documents a direct `GPTLiveProvider` in Agent Connect 2.4.0+ with `server,gpt-live` extras. SDK 2.5.0 import/config/provider selection and fake `TACTool` dispatch now pass locally; credentials, approved prompt/tool schemas, backend wrapper ownership, disclosure timing and real-call behavior remain unverified. See `STAGE_1_PROVIDER_RESEARCH.md`.
- Build the smallest GPT-Live voice connection supported by the selected API path.
- Implement automation disclosure, raw problem capture, callback details, backend safety triage, postcode handling, and address confirmation.
- Keep all business decisions and third-party calls in the backend.
- Verify interruptions, call completion, noisy speech, corrections, and safe escalation.

### Stage 4 — Add the production telephony bridge

- Implement only the transport selected in Stage 1.
- Verify real-line audio quality, latency, interruption handling, call lifecycle, tool control, and recovery from failures.
- Do not use Twilio ConversationRelay as the GPT-Live audio transport unless compatibility testing proves that direct GPT-Live audio interaction is preserved.

### Stage 5 — Run the lead-capture pilot

- Pilot unanswered and after-hours calls only.
- Capture raw problem text and callback details, run backend safety triage, create a lead, and notify the owner.
- Do not provide pricing or create automated bookings.
- Measure call quality, lead usefulness, safety outcomes, reliability, customer willingness to pay, and actual operating costs.
- Enable pricing only after the pilot gate passes. Enable booking only after conflict tests pass and the owner approves the next phase.

## Working rules

- One agent edits at a time.
- Qwen investigates and debugs.
- DeepSeek Coder performs small focused edits and tests.
- Codex owns architecture, vendor verification, final review, and acceptance.
- Every completed stage must have recorded test evidence before the next stage begins.
- Qwen leaves completed work uncommitted. After Codex review and acceptance checks pass, Codex creates a separate Git commit for that completed stage and pushes it to the verified GitHub remote before starting the next stage.
- Before pushing, verify the repository root, branch/upstream, remote URL, and target; keep unrelated work out of the stage commit. Do not force-push or rewrite history.
- At each handoff, read `CURRENT_TASK.md` first and `BUILD_PLAN.md` second; stop after the active task rather than choosing the next one.
- Never place secrets in the repository or in prompts.

## Latest automated handoff result

- Completed: 2026-10-01
- Task: Stage 3 — owner-approved receptionist wording (test-only configuration)
- Codex review: accepted after the guarded Codex CLI review could not start because its installed model cache reported `missing field base_instructions`.
- Acceptance checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (218 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed.
- Changed files: `app/twilio_receptionist_copy.py`, `tests/test_twilio_receptionist_copy.py`, `tests/test_twilio_app.py`, `BUILD_PLAN.md`, `CURRENT_TASK.md`.
- Next task: none assigned; owner review is required for the unresolved `lockout_vulnerability` spoken script and escalation phrase before related live-call work.
