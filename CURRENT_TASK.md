# Current Task

**Stage:** 1 — Verify providers and select transport
**Status:** Complete — transport selected; pre-bridge compatibility gates recorded
**Code status:** No application code exists yet.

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
- Verified from official Ideal Postcodes and Cal.com documentation: current published pricing/credit model and API-documentation entry points for Ideal Postcodes; Cal.com API v2 authentication, HTTPS, rate-limit, bookings, schedules, and slots documentation entry points.
- Created `STAGE_1_PROVIDER_RESEARCH.md` with source URLs, facts, unknowns, risks, comparison, recommendation, and acceptance criteria.

## Transport decision status — complete

- **Selected transport:** Twilio Agent Connect direct GPT-Live integration.
- **Evidence:** OpenAI lists Twilio Agent Connect as a GPT-Live partner; Twilio documents direct GPT-Live-1 audio over its voice network and native interruption handling.
- **Binding boundary:** the generic TAC ConversationRelay voice path is not selected. `ARCHITECTURE.md` requires proof that any alternative preserves direct GPT-Live audio interaction.
- **Unresolved risks carried forward:** exact GPT-Live-compatible package/version, runtime direct-audio proof, call lifecycle, sideband/tool-control behavior, timeout handling, duplicate-event handling, and current provider-specific pricing/availability.
- **Pre-bridge gate:** verify those items before implementing the phone bridge; do not invent API shapes or substitute an unverified Realtime integration.

## Stage 1 evidence file

See `STAGE_1_PROVIDER_RESEARCH.md`.

## Exact next task for Stage 2

Build the backend contract foundation: FastAPI skeleton, typed normative tool contracts, PostgreSQL migration plan, explicit state/timeout/idempotency definitions, and deterministic tests for safety, postcode, address confirmation, lead creation, retries, timeouts, and SMS outbox behavior. Do not implement the selected transport, pricing, or booking.

## Handoff instruction

Stage 1 is complete. Review this evidence before Stage 2 begins; do not start Stage 2 in this task.
