# UK Trades AI Receptionist — Build Plan

**Status:** Stage 1 complete; Stage 2 contract foundation not started.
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

**Exact next task:** create the FastAPI project skeleton and backend contract foundation only. Define the normative typed tool contracts, PostgreSQL migration plan, urgency/problem/address/safety states, per-tool timeout budgets, idempotency keys, and deterministic tests for safety triage, postcode validation, address confirmation, lead creation, retries, timeouts, and SMS outbox behavior. Do not implement Twilio Agent Connect, LiveKit, pricing, or booking.

**Qwen handoff:** implement the Pydantic contract module and its tests first. Cover all 14 normative clause-7 tools, the required `create_lead.payload` fields, allowed urgency/category/address states, timeout failure envelopes, and idempotency-key requirements. Do not add tools or perform database, vendor, telephony, pricing, booking, or credential work. Stop after the contract tests pass for Codex review.

- Create the FastAPI project skeleton.
- Define PostgreSQL schemas and the typed tool contracts.
- Add urgency, problem-category, address-state, safety-state, timeout, and idempotency definitions.
- Add deterministic tests for safety triage, postcode validation, address confirmation, lead creation, retries, timeouts, and SMS outbox behaviour.
- Add the PostgreSQL atomic active-booking constraint, but keep booking disabled in the first pilot.

The existing committed foundation (`app/postcode.py`, `app/config.py`, and `tests/test_postcode.py`) is partial support only; it does not count as completion of Stage 2.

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
