# UK Trades AI Receptionist — Build Plan

**Status:** Stage 1 is documented complete, Stage 2 local backend implementation/tests are accepted, and the Stage 3 offline voice-loop implementation and opt-in application composition are complete with fake-only evidence. The module-level `app.main` app remains fail-closed and unmounted by default. Stage 4 provider-runtime, authentication/configuration, and real-line validation remain open. The owner-approved lockout phrase is behind the explicit per-call script allow-list; no live transfer or call path is configured.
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

**Stage 2 progress:** all 14 normative clause-7 tool names, enums and response envelopes are preserved; A9 deliberately permits required-nullable unresolved lead address fields. The FastAPI app exposes `/health` and a `/browser/session` route that fails closed without configured authentication and provider integrations. Pure postcode, safety and address-confirmation helpers, backend capture/reassessment, audited bounded dispatch, injected classification, Redis problem-state and PostgreSQL lead/outbox adapters are implemented. The latest full suite ran 263 tests with 9 PostgreSQL integration tests skipped; compileall and diff checks passed.

**Current Stage 3 status:** offline/fake-tested voice/session adapters, signed inbound call context, disclosure-first TwiML, per-call transcript handling, backend delegation, and explicit opt-in composition through `app.main.create_application(tac_voice_app=...)` are implemented. The module-level `app.main.app` remains unmounted and fail-closed. No live provider session or telephony connection has been verified; these are Stage 4 acceptance gates. The five existing safety scripts and the lockout phrase are owner-approved; script delivery still requires the explicit per-call allow-list. No live transfer is configured. Production database integration, pricing, and booking remain disabled or unaccepted.

**Stage 4 documentation check (2026-10-02):** current official Twilio documentation identifies TAC `GPTLiveProvider` as a direct GPT-Live Media Streams path and specifies package extras and the default inbound TwiML route; the checkout pins 2.5.0. This resolves the documentation-level transport ambiguity recorded in `STAGE_1_PROVIDER_RESEARCH.md`. It does not validate a provider session, real-line behavior, or the app's authentication/configuration, and it does not authorize live use.

**Stage 4 offline configuration hardening (2026-10-02):** the per-call TAC configuration keeps its OpenAI key available to the provider but excludes it from Pydantic repr and serialization. Regression coverage verifies both properties. Acceptance: 230 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. This is local secret-output hardening only; it does not validate provider or deployment configuration.

**Stage 4 offline webhook-auth regression (2026-10-02):** the composed TAC app rejects a forged inbound Twilio signature with HTTP 403 before it registers call context; the valid fake signature path still succeeds. Acceptance: 230 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. This does not test public proxy configuration or live Twilio delivery.

**Stage 4 proxy/WebSocket auth check (2026-10-02):** fake requests now validate the configured public HTTPS webhook URL through forwarded proxy headers, and a forged WebSocket signature is rejected before the voice handler starts. Acceptance: 230 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. Deployment must overwrite untrusted forwarded headers; that ingress behavior is not verified locally.

**Stage 4 explicit local configuration (2026-10-12):** `app.voice_credentials.load_voice_credentials` accepts an explicit environment mapping and optional file path; it does not discover `.env`, expand variables, mutate the process environment, or construct/mount providers. The three OpenAI/Twilio credentials are excluded from repr and serialization, and local validation errors contain names rather than values. `.env.example` contains blank entries only. Acceptance: 11 targeted configuration tests passed; the full suite ran 241 tests (9 PostgreSQL integration tests skipped); compileall and diff check passed. Tests use fake credentials/files; actual credential provisioning and runtime/real-line configuration remain unverified.

**Stage 4 protected TAC configuration (2026-10-12):** the explicit adapter produces SDK-compatible `ReceptionistTACConfig` while excluding account/auth/API credentials and the phone number from output. It requires the installed SDK's additional API key/secret, phone number and TLS public hostname inputs; these are documented in `.env.example` and the handover. Fake signed inbound composition preserves disclosure and pilot tool scope while rejecting forged signatures. Orchestrator/Knowledge/transfer remain unset and Memory is disabled. Acceptance: 8 targeted tests passed; the full suite ran 249 tests (9 PostgreSQL integration tests skipped); compileall and diff check passed. Actual credential setup, public ingress, provider runtime and real-line tests remain unverified.

**Stage 4 offline failure recovery (2026-10-12):** six composed-app tests exercise transcription setup/end/failure, result-send failure, cleanup failure and tool events before stream start using fake signed requests, sockets and persistence. Regression fixes prevent queued completion from restoring trusted caller text after failure and ignore tool events for calls without a started registry entry. Other active calls continue, and backend work is not replayed after result-send failure. Acceptance: 6 targeted tests passed; the full suite ran 255 tests (246 passed, 9 PostgreSQL integration tests skipped); compileall and diff check passed. No provider request or live call occurred; real provider recovery and all Stage 4 live gates remain unverified.

**Stage 4 offline WebSocket rehearsal (2026-10-12):** five composed-app tests retain the real signature checks, WebSocket adapter and installed TAC handler while using fake model/transcription wire sockets, telemetry and persistence. They verify signed stream start, synthetic PCMU delivery to both sockets, outbound audio routing, completed-transcript backend capture with duplicate suppression, stop/caller-disconnect/model-EOF cleanup, forged-signature rejection and rejection of an unregistered CallSid. No application code changed. Acceptance: 5 targeted tests passed; the full suite ran 260 tests (251 passed, 9 PostgreSQL integration tests skipped); compileall and diff check passed. Scripted transcript/acknowledgments do not verify actual speech recognition, audio quality, disclosure playback, latency or interruption; all Stage 4 live gates remain open.

**Stage 4 offline stream ownership (2026-10-12):** early guards reject already-active CallSids before SDK state mutation and repeated starts before the audio fork can switch CallSid. Three signed WebSocket regressions verify the original call survives a second-socket takeover attempt, repeated starts clean up the original connections, and another pending signed call remains unstarted and isolated. The existing first-start unit fixture now verifies pending-to-active registration. Acceptance: 8 WebSocket tests and 20 combined adapter tests passed; the full suite ran 263 tests (254 passed, 9 PostgreSQL integration tests skipped); compileall and diff check passed. This is local process/fake evidence only; all Stage 4 live gates remain open and Stage 5 is not started.

**Stage 4 offline lead-flow rehearsal (2026-10-12):** four additional signed WebSocket tests exercise problem capture, two invalid postcode attempts, nullable-address manual-callback lead creation, pending owner notification and backend-selected callback. Server-derived caller context and backend classification override forged model fields; duplicate events and fresh retries with the same keys produce one fake lead/queue entry. Failed lead persistence, failed audit after commit and a lost enqueue response return sanitized failures without false acknowledgment or automatic replay; explicit idempotent reconciliation restores permitted follow-up. No application code changed. Acceptance: 12 WebSocket tests passed; the full suite ran 267 tests (258 passed, 9 PostgreSQL integration tests skipped); compileall and diff check passed. Storage/classification/transports/telemetry were fakes; actual speech extraction, production durability, notification delivery and all Stage 4 live gates remain unverified. Stage 5 is not started.

**Stage 4 local configuration preflight (2026-10-12):** `python -m app.voice_preflight` reports only the seven known setting names/statuses and local configuration validity. File/process sources each require explicit flags; defaults read neither. Complete inputs use the existing validators; file failures and internal errors remain sanitized, and CLI argument errors cannot echo private values. All reports state `live_verification=not_performed`; no provider/app/server is constructed. Acceptance: 14 fake-only targeted tests passed; the full suite ran 281 tests (272 passed, 9 PostgreSQL integration tests skipped); compileall, CLI help and diff checks passed. Actual credentials were not read/checked. All Stage 4 live gates remain open and Stage 5 is not started; the owner-facing command is documented in `HANDOVER.md`.

**Stage 4 larger runtime/integration batch (2026-10-12):** `app.pilot_runtime` wires business-scoped PostgreSQL repository/audit and Redis state into fresh call backends and explicit approved-copy/TAC host composition. Composition revalidates modified config and keeps unselected Memory/transfer configuration disabled. Due-notification selection and `OwnerNotificationService.run_once` provide bounded host-triggered processing through the existing lease/reconciliation worker, with queue-age monitoring and no scheduler/provider auto-start. Twenty-four new tests cover runtime isolation/failures, notification reconciliation/bounds/cancellation, DB-API selection and real SQL filtering. All 10 SQL integration tests ran on a cached, network-isolated, tmpfs-only PostgreSQL 17.11 test container that was removed afterward. Final full acceptance: **305 tests passed, zero skipped**; compileall and diff checks passed. Redis/DB-API/provider boundaries remain fakes, project PostgreSQL/Redis drivers are absent, and live acceptance is still open. `STAGE_4_ACCEPTANCE.md` records the remaining gates and proposed owner-reviewed call package. Stage 5 is not started.

**Stage 4 provider-adapter batch (2026-10-12):** Explicit OpenAI Responses classification, owner-only draft rendering and the installed async Twilio SMS transport/status adapter are implemented. An unapplied version-002 schema proposal adds a one-use dispatch marker committed before any send; known SIDs are persisted and reconciled, while unknown sends and terminal failures are never automatically recreated. Fifty-three new tests include real installed-SDK requests intercepted in memory, runtime assembly and exact PostgreSQL dispatch SQL with a concurrent one-winner check. Final acceptance: **358 tests passed, zero skipped**, including 15 real SQL tests; compileall and diff checks passed. The disposable PostgreSQL engine was removed. No real credentials, provider request, install, deployment or production migration. Storage drivers/host configuration, selected live model/owner wording, ingress, operational controls and real-line acceptance remain open; Stage 5 is not started. See `STAGE_4_ACCEPTANCE.md`.

**Offline backend classification checkpoint (2026-10-02):** `create_lead` now persists the category/subcategory held by the per-call backend from its latest successful classification, even when the voice payload supplies a different valid trade category. Emergency reassessment stores the backend's `other/unknown` fallback. Acceptance: 223 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. This does not validate the provider or a live line.

**Offline safety-script selection checkpoint (2026-10-02):** backend script lookup now requires both explicit per-call allow-listing and an exact match to the script selected by current backend triage. Tests deny lookup with no selection or a different approved script. Acceptance: 224 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. No provider or live-line behavior is claimed.

**Offline lead follow-up authorization checkpoint (2026-10-02):** the per-call backend now accepts SMS queueing and callback escalation only for a lead ID acknowledged by that call after a successful audited `create_lead`. Shared-repository tests deny another call's lead ID; timeout and audit-failure tests deny follow-up until idempotent reconciliation succeeds. Acceptance: 225 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. Provider-runtime and real-line authorization remain unverified.

**Offline emergency lead urgency checkpoint (2026-10-02):** when backend triage has marked a call `emergency`, `create_lead` now stores `urgency=emergency` despite a lower urgency in the voice payload. The safe priority and unknown-assessment cases retain their existing behavior. Acceptance: 225 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. No provider or live-line behavior is claimed.

**Offline latched-emergency continuation checkpoint (2026-10-02):** later capture and reassessment turns now append caller text without calling the classifier once the per-call backend has latched an emergency. Tests use an assessor that raises if called and verify the fixed emergency script remains selected. Acceptance: 225 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. This does not verify provider or real-line timing.

**Offline lockout-negation checkpoint (2026-10-02):** lockout matching now retains a later positive vulnerable-person match after a negated mention earlier in the utterance, while fully negated cases remain safe. Acceptance: 226 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. No provider or real-line safety behavior is claimed.

**Offline in-match lockout-negation checkpoint (2026-10-02):** trigger matching now recognizes negation after a vulnerable-person phrase (for example, “A child is not locked inside”) while retaining a later positive lockout match in the same utterance. Acceptance: 226 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. No provider or real-line safety behavior is claimed.

**Offline address-candidate validation checkpoint (2026-10-02):** required UPRN, first address line, post town, and postcode values now reject whitespace-only input while preserving valid provider strings verbatim. Acceptance: 227 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. No address provider or live-call behavior is claimed.

**Stage 3 offline implementation closeout (2026-10-02):** `app.main.create_application` can explicitly mount the isolated TAC ASGI app at the root without changing the default module-level app. Signed fake TwiML composition succeeds, unsigned requests fail, and browser sessions remain closed without injected adapters. Acceptance: see `CURRENT_TASK.md` top task record; fake-only, with no server, provider request, or live call. Stage 4 runtime gates remain open.

**Codex read order:** begin with the top of `CURRENT_TASK.md` and current Git state, then use this `BUILD_PLAN.md` for stage scope. Consult relevant `ARCHITECTURE.md` clauses as binding constraints and `HANDOVER.md` for business context. Historical task records do not override the active top section.

**Owner safety-script review:** complete. The owner approved the five existing fixed scripts as written on 2026-10-01 and the exact `lockout_vulnerability` phrase and urgent transfer/callback route on 2026-10-02. The phrase is returned only when backend triage selects `lockout_vulnerability` and that ID is included in the per-call allow-list. This approval does not satisfy provider-runtime or real-line gates.

**Previous checkpoint complete:** a mock-tested per-call Realtime transcription sidecar mirrors Twilio PCMU media on a bounded queue, uses `gpt-transcribe` with Realtime server VAD, and exposes only completed items matched to the call. Full local acceptance passed: 215 tests (206 passed, 9 PostgreSQL integration skips), compileall, and diff check. No provider request, server, or real call was started. The isolated app factory remains unmounted from `app.main`.

**Owner-approved receptionist wording checkpoint complete:** the copy builder supplies disclosure, session instructions, and all seven pilot tool descriptions from an explicit business name. The isolated TAC factory tests use varied fictional names and leave `app.main` unchanged. Full local acceptance at that checkpoint ran 218 tests (9 PostgreSQL integration tests skipped), plus compileall and diff check. No provider request, server, backend action, or live call was started.

**Latest offline rehearsal checkpoint complete (2026-10-01):** `tests/test_stage3_offline_rehearsal.py` exercises signed inbound TwiML, disclosure-first XML, per-call trusted completed transcript, a later deterministic water/electrical emergency, duplicate provider tool events, backend-selected fixed safety wording, a persisted-but-unknown lead-write result, and cleanup while the write is unresolved. All provider/transcription sockets and storage are fakes. Acceptance: 219 tests ran (210 passed, 9 PostgreSQL integration tests skipped); compileall and diff check passed. No provider request, server listener, live call, pricing, or booking ran. `app.main` remains fail-closed; this is not Stage 3 or provider-bridge completion.

**Independent offline transcript-authority check complete (2026-10-01):** the rehearsal now injects a conflicting GPT-Live caller delta and verifies that it remains advisory/incomplete while backend capture uses only the completed transcript item bound by the transcription sidecar. Acceptance: 219 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. No application code changed and no provider request or live call was made.

**Offline Stage 3 error-boundary check complete (2026-10-01):** while backend work is pending, the fake adapter test dispatches both an advisory transcript delta and a generic TAC error event, then confirms the session remains active and delivers its current result once. Inspection of pinned TAC 2.5.0 confirms its base handler only logs generic errors. Acceptance: 219 tests ran (9 PostgreSQL integration tests skipped); compileall and diff check passed. Actual full-duplex interruption remains unverified; this is not Stage 3/4 acceptance.

**Latest offline hardening checkpoint complete (2026-10-02):** commit `6f21120` adds the owner-approved `lockout_vulnerability` fixed phrase behind per-call allow-listing and verifies emergency flow blocks postcode capture; prior commits `17c0384` and `9ceaffa` cover the pending-script and resolved server-VAD checks. Latest acceptance ran 221 tests (9 PostgreSQL integration tests skipped), compileall, and diff check. This remains offline evidence and does not validate a live provider/line or configure a transfer.

**Owner-approved receptionist wording:** approved on 2026-10-01. A pure copy builder now supplies the approved disclosure, session instructions, and seven pilot tool descriptions when given an explicit business name. Tests use fictional names only; the assembled factory remains unmounted from `app.main`, and no provider or call is started.

**Remaining gates:** the owner-approved `lockout_vulnerability` phrase is available only through explicit per-call allow-listing. The backend currently has no live transfer configured. Provider-runtime validation, authentication/configuration review, and real-line disclosure/playback/barge-in checks remain separate Stage 4 work. Do not enable live calls or backend actions based on fake-only rehearsal evidence.

**Historical automated handoff:** `tools/stage-runner` remains for reference but is not the active Codex workflow. Codex implements and reviews its own bounded tasks directly, runs the documented acceptance checks, and commits/pushes scoped accepted checkpoints without invoking that runner.

**Completed task acceptance checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`. Commit and push each accepted task in a scoped commit; preserve unrelated work.

Stage 2's local implementation now includes address confirmation, backend capture/reassessment and script handlers, injected classification, audit, PostgreSQL lead/idempotency/outbox operations, timeout reconciliation, delivery monitoring and atomic Redis problem-state append. Real PostgreSQL schema/SQL tests use a disposable network-isolated instance; DB-API and Redis clients use test doubles. See `CURRENT_TASK.md` for the closeout scope and precise integration gates. Production drivers, providers, migrations and pilot performance remain unverified. The fixed safety scripts are owner-approved for their configured use; live call handling still requires the remaining provider and real-line gates. The PostgreSQL active-booking constraint remains a later booking-gated migration.

## Previous automated handoff result (Stage 2 safety triage)

Latest local continuation: Stage 2 local backend implementation and acceptance checks are complete. Address confirmation, lead/idempotency handling, timeout reconciliation and the SMS outbox are implemented and locally tested. A9/A10 resolve early-emergency nullable-address capture and separate priority from a safety flag. DB-API driver, Redis execution, actual classification/SMS providers and script approval remain integration gates listed in `CURRENT_TASK.md`. Existing runner edits remain preserved. No bridge completion is claimed.

- Completed: 2026-09-29
- Task: Stage 2 — deterministic safety triage and fixed-script lookup
- Acceptance checks: 42 tests passed; compileall passed; diff check passed with existing LF/CRLF warnings.
- Review: accepted by read-only Codex review; guarded CLI review was unavailable because the installed CLI model cache is incompatible with the current version.

### Stage 3 — Build the minimal voice loop

- **Local mock checkpoint accepted:** `app/voice_session.py` normalizes session lifecycle and backend-owned tool delegation through injected interfaces. `app/voice_runtime.py` tracks disclosure playback evidence and verbatim transcript fragments, with deterministic fake-transport tests. It suppresses duplicate actions and stale results after interruptions/close. Acceptance: 134 tests passed, 9 unchanged PostgreSQL integration tests skipped without the isolated container; compile and diff checks passed. No media or provider connection is wired; this does not complete Stage 3.
- **Offline lockout script regression accepted:** deterministic triage selects the owner-approved vulnerable-person lockout script; backend delivery requires the explicit per-call allow-list, and postcode flow remains blocked. This fake-only backend test does not complete Stage 3/4.
- **Offline transcript-session acknowledgment check accepted:** the sidecar now accepts transcript turns only when `session.updated` reports the requested PCMU format, `gpt-transcribe`, and exact server-VAD threshold/padding/silence settings. Mismatch cases fail closed in fake-only tests; provider-runtime behavior remains unverified.
- Twilio's 2026-09-10 official GPT-Live tutorial documents a direct `GPTLiveProvider` in Agent Connect 2.4.0+ with `server,gpt-live` extras. SDK 2.5.0 import/config/provider selection and fake `TACTool` dispatch now pass locally; credentials, approved prompt/tool schemas, backend wrapper ownership, disclosure timing and real-call behavior remain unverified. See `STAGE_1_PROVIDER_RESEARCH.md`.
- Build the smallest GPT-Live voice connection supported by the selected API path.
- Implement automation disclosure, raw problem capture, callback details, backend safety triage, postcode handling, and address confirmation.
- Keep all business decisions and third-party calls in the backend.
- Verify interruptions, call completion, noisy speech, corrections, and safe escalation.

### Stage 4 — Add the production telephony bridge

**Operational-control checkpoint (2026-10-12):** Protected lazy storage factories, business-scoped retention/deletion/aggregate monitoring and operator-only lost-SID recovery are implemented. Recovery verifies the exact lead body and provider identity; attachment and operator audit are atomic, with one concurrent winner and no resend. Optional storage dependencies are declared but not installed. Added 43 regressions; final full acceptance **401 passed, zero skipped**, including 22 actual isolated PostgreSQL SQL checks and 10 installed-SDK checks with intercepted HTTP. Compileall/diff checks passed and the isolated test engine was removed. Actual Python storage drivers/Redis, configured jobs/operator authorization, host/ingress and real-line acceptance remain open. Driver installation approval is pending; Stage 4 is not closed and Stage 5 has not started. The concrete setup/operations proposal is in `STAGE_4_ACCEPTANCE.md`.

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
- Codex implements, tests, verifies vendors, reviews, and orchestrates the current build. Older Qwen/DeepSeek handoff records are historical only.
- Every completed stage must have recorded test evidence before the next stage begins.
- After Codex's review and acceptance checks pass, Codex commits each significant completed checkpoint in scope and pushes it to the verified GitHub remote before continuing.
- Before pushing, verify the repository root, branch/upstream, remote URL, and target; keep unrelated work out of the stage commit. Do not force-push or rewrite history.
- Codex may choose the next bounded, offline task within the approved stage after acceptance, while preserving owner and phase gates. Do not run the guarded Cline closeout unless explicitly requested.
- Never place secrets in the repository or in prompts.

## Historical automated handoff record: receptionist wording

- Completed: 2026-10-01
- Task: Stage 3 — owner-approved receptionist wording (test-only configuration)
- Codex review: accepted after the guarded Codex CLI review could not start because its installed model cache reported `missing field base_instructions`.
- Acceptance checks: `.venv\Scripts\python.exe -m unittest discover -s tests -v` passed (218 tests ran; 9 PostgreSQL integration tests skipped); `.venv\Scripts\python.exe -m compileall -q app tests` passed; `git diff --check` passed.
- Changed files: `app/twilio_receptionist_copy.py`, `tests/test_twilio_receptionist_copy.py`, `tests/test_twilio_app.py`, `BUILD_PLAN.md`, `CURRENT_TASK.md`.
- At the time of this handoff, the next gate was the offline Stage 3 rehearsal. That rehearsal and later offline checks are recorded above and in `CURRENT_TASK.md`; the lockout proposal is still owner-review-only, and provider-runtime/real-line checks remain Stage 4 gates.
