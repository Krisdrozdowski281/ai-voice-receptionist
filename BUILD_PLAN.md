# UK Trades AI Receptionist — Build Plan

**Status:** Stage 1 complete; Stage 2 contracts, health-only shell, postcode handler, and fail-safe safety gate complete. Stage 2 continues under separately scoped Codex tasks.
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

**Progress:** the contract milestone is complete locally: all 14 normative clause-7 tools have typed request/response contracts; `create_lead.payload`, status enums, timeout and failure envelopes, idempotency validation, and the PostgreSQL boundary plan are recorded. The health-only FastAPI shell exposes only `/health`, with docs/OpenAPI routes disabled. The pure `validate_postcode` handler uses the existing postcode gate and typed envelopes, without adding an HTTP route. The deterministic safety triage and fixed-script lookup boundary is now implemented and tested. The full suite passes 42 tests. No live migration or provider integration has been implemented.

**Qwen read order:** begin with `CURRENT_TASK.md` for the exact active assignment, then use this `BUILD_PLAN.md` for its place and boundaries in the staged work. Consult `ARCHITECTURE.md` as the binding technical constraint and `HANDOVER.md` for supporting business/project context; those documents do not replace the current task and build plan.

**Next Qwen task:** none is assigned yet. Codex will define and record the next bounded task in `CURRENT_TASK.md`; Qwen must stop after the active task and not choose work independently.

**Automated handoff:** each assigned task must include exact `## Files in scope` and `## Acceptance checks` bullet lists in `CURRENT_TASK.md`. Cline runs `tools\stage-runner\begin-stage.ps1` before editing and `tools\stage-runner\complete-stage.ps1` once after implementation. The latter runs the allow-listed checks, asks Codex CLI for a read-only review, then records task closeout and commits/pushes only if Codex accepts. See `tools/stage-runner/README.md`.

**Next acceptance checks:** `.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.venv\Scripts\python.exe -m compileall -q app tests`, and `git diff --check`. Leave the work uncommitted for Codex review.

Stage 2 acceptance checks for the safety gate passed (30 tests, compileall, and diff check); Codex reviewed and accepted the implementation, then committed and pushed it. The deterministic safety-trigger matcher and fixed-script lookup task is also complete (42 tests, compileall, and diff check). Continue Stage 2 through separately scoped tasks for address confirmation, lead creation, retry/timeout handling, and SMS outbox before advancing to the voice loop. Safety scripts require Codex review against current authoritative guidance before use. The PostgreSQL atomic active-booking constraint remains a later, booking-gated migration. Codex must publish each exact task and acceptance checks before Qwen starts it.

## Latest automated handoff result

- Completed: 2026-09-29
- Task: Stage 2 — deterministic safety triage and fixed-script lookup
- Acceptance checks: 42 tests passed; compileall passed; diff check passed with existing LF/CRLF warnings.
- Review: accepted by read-only Codex review; guarded CLI review was unavailable because the installed CLI model cache is incompatible with the current version.

### Stage 3 — Build the minimal voice loop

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
