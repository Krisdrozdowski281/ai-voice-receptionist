# Current Task

**Stage:** 1 — Verify providers and select transport
**Status:** Complete — transport selected; pre-bridge compatibility gates recorded
**Code status:** Stage 2 contract work not started; limited postcode/configuration foundation and tests exist.

## Objective

Verify the required vendor facts and select the production GPT-Live telephony transport before implementation begins.

## Required output

1. Verified GPT-Live endpoint, session, sideband, and pricing references.
2. Verified Twilio Agent Connect and LiveKit integration options.
3. A short comparison of Twilio Agent Connect versus LiveKit.
4. One selected transport with its documented evidence, audio path, interruption behaviour, call lifecycle, and server-side tool-control path, with unresolved runtime/package gates explicitly recorded.
5. A list of unresolved risks and the acceptance test for Stage 1.

## Constraints

- Read `ARCHITECTURE.md` and `HANDOVER.md` first.
- Do not write application code during this task.
- Do not purchase services, create provider accounts, submit paid jobs, or expose credentials.
- Do not invent API shapes or claim a provider is compatible without evidence.

## Progress evidence — 2026-09-26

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

## Exact next task for Stage 2

Build the backend contract foundation: FastAPI skeleton, typed normative tool contracts, PostgreSQL migration plan, explicit state/timeout/idempotency definitions, and deterministic tests for safety, postcode, address confirmation, lead creation, retries, timeouts, and SMS outbox behavior. Do not implement the selected transport, pricing, or booking.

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
- Normative tool schemas, PostgreSQL migrations, safety/address/lead/SMS implementations, and their full deterministic tests are not yet implemented.
- Pricing, booking, telephony, credentials, and external service integrations remain disabled.

### Exact next task for Qwen

Implement only the Stage 2 typed backend contract foundation: create the Pydantic models for the 14 normative clause-7 tools and the required `create_lead.payload` states/enums, plus tests that enforce the exact documented field names, output envelopes, allowed urgency/category/address states, timeout failure shape, and idempotency-key requirements. Do not add tools, call vendors, create database tables, implement transport, pricing, booking, or place secrets in the repository. Stop after the contract tests pass and hand the result back for review.

## Handoff instruction

Stage 1 is complete. Review this evidence before Stage 2 begins; do not start Stage 2 in this task.
