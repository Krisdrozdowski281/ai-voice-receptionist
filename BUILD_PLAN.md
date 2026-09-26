# UK Trades AI Receptionist — Build Plan

**Status:** Planning only. No application code has been created yet.
**Authority:** `ARCHITECTURE.md` is binding. `HANDOVER.md` contains the business and phase requirements.

## Five approved build stages

### Stage 1 — Verify providers and select transport

- Verify the live GPT-Live endpoint, session/sideband behaviour, and current pricing.
- Verify Ideal Postcodes, Twilio UK inbound, and the scheduling provider API shapes.
- Run a short technical spike comparing Twilio Agent Connect and LiveKit.
- Select one production transport and record its package/version, audio path, interruption behaviour, call lifecycle, and server-side tool-control path.
- Do not invent API calls or begin the phone bridge before this stage is accepted.

### Stage 2 — Build the backend contract and tests

- Create the FastAPI project skeleton.
- Define PostgreSQL schemas and the typed tool contracts.
- Add urgency, problem-category, address-state, safety-state, timeout, and idempotency definitions.
- Add deterministic tests for safety triage, postcode validation, address confirmation, lead creation, retries, timeouts, and SMS outbox behaviour.
- Add the PostgreSQL atomic active-booking constraint, but keep booking disabled in the first pilot.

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
- Never place secrets in the repository or in prompts.
