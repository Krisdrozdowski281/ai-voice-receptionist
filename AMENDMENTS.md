# UK Trades AI Receptionist — Proposed Amendments

**Purpose:** Record proposed changes arising from the architecture review.  
**Status:** Historical A1–A8 proposals are adopted in the architectural log. A9–A10 are applied for the user-requested Stage 2 fix.
**Date:** 2026-09-26

This file records the historical proposals and subsequent fixes. `ARCHITECTURE.md` and its amendment log are the binding adopted contract; unapplied proposals do not override it.

---

## A1. Define a smaller first pilot

**Target:** `HANDOVER.md`, Sections 4, 10 and 12; `ARCHITECTURE.md`, new clause 8.9.

**Proposed amendment:**

> The first live pilot handles unanswered or after-hours calls. It discloses that it is automated, captures the caller's raw problem description and callback details, applies backend safety triage, and creates a lead for owner notification. It does not provide pricing or create automated bookings. Add pricing and booking only after the lead-capture pilot passes its acceptance criteria and the owner approves the next phase.

**Reason:** Validate call quality, lead usefulness, safety handling, reliability and customer willingness to pay before adding price maintenance and scheduling concurrency.

---

## A2. Resolve the phone transport before implementation

**Target:** `HANDOVER.md`, Sections 5, 7 and Build Plan; `ARCHITECTURE.md`, Sections 6 and 9 as needed.

**Proposed amendment:**

> Use GPT-Live's supported telephony integration path for the production phone call. Evaluate Twilio Agent Connect and LiveKit in a short technical spike; select one and record its exact package/version, audio path, interruption behavior, call lifecycle, and server-side tool-control path before implementing the bridge. Do not use Twilio ConversationRelay as the GPT-Live audio transport unless a compatibility test proves that it preserves GPT-Live's direct audio interaction; ConversationRelay performs its own speech recognition and speech synthesis. Keep all private tools and business decisions on the backend.

OpenAI's current partner guide lists Twilio Agent Connect and LiveKit for GPT-Live and warns that a Realtime integration is not automatically compatible. Twilio describes ConversationRelay as handling speech recognition and speech synthesis. References: [OpenAI GPT-Live partner integrations](https://developers.openai.com/api/docs/guides/live-partner-integrations), [Twilio ConversationRelay](https://www.twilio.com/docs/voice/conversationrelay).

---

## A3. Make booking exclusion atomic

**Target:** `ARCHITECTURE.md`, clause 6.3 and clause 8.3; `HANDOVER.md`, Sections 5, 6 and 9.

**Proposed amendment:**

> Redis holds may reduce contention and expire automatically, but they are not the final double-booking guarantee. PostgreSQL must enforce a unique active booking for each business and slot, using a transaction or equivalent atomic constraint. Before confirmation, recheck the authoritative calendar. Commit the booking only after the final conflict check succeeds; retries must be idempotent. Calendar polling is advisory and must not be described as an exclusive reservation.

**Reason:** A 500 ms polling interval cannot prevent another receptionist or calendar client from taking a slot between checks.

---

## A4. Clarify postcode and address confirmation

**Target:** `ARCHITECTURE.md`, clauses 6.1, 7 and 8.2.

**Proposed amendment:**

> `validate_postcode` performs syntax/normalisation checks only and makes no external lookup. `lookup_addresses` is a separate backend operation. A syntactically valid postcode is not proof that the caller's intended property was heard correctly. The voice layer must present an address candidate returned by the backend and obtain caller confirmation before the address is treated as confirmed. If there is no clear candidate or the caller corrects it, retry lookup or use the approved fallback; do not infer a property.

Also replace the inconsistent phrase “postcode regex + API only” in the responsibility matrix with **“Backend owns postcode validation; local syntax/normalisation gate, followed by address lookup as a separate operation.”**

---

## A5. Define failure and notification behaviour

**Target:** `ARCHITECTURE.md`, clauses 6.2, 7 and 8.8.

**Proposed amendment:**

> Each tool has an explicit server-side timeout and returns a shaped `{ ok: false, reason: "..." }` result when it cannot complete within that budget. A timeout does not imply that an external action failed; retries must use idempotency keys and reconcile the action's status before repeating it. `create_lead` must commit before the call is treated as safely captured. Owner SMS delivery is asynchronous, retried from a durable queue/outbox, and monitored against the 30-second target. The caller must not be told that an SMS was sent until delivery is confirmed.

Add explicit schemas for `create_lead.payload`, allowed urgency values, problem categories, address match/confirmation status, and idempotency keys before generating implementation code. Specify per-tool time budgets instead of assuming every database, model, address, calendar and SMS operation can reliably finish within two seconds.

---

## A6. Tighten safety triage acceptance

**Target:** `ARCHITECTURE.md`, clause 8.5; `HANDOVER.md`, Sections 9 and 12.

**Proposed amendment:**

> Safety triage must fail safely. Deterministic backend triggers cover the explicitly listed emergencies; the model may assist with ambiguous cases but cannot override a deterministic emergency trigger. If safety assessment fails or times out, stop pricing and booking and use the approved human-escalation path. Before real calls, a human reviews every fixed safety script against current authoritative UK guidance. Acceptance tests include each listed trigger, negations, noisy/partial speech, corrections, and safety-relevant details revealed after the initial classification.

**Reason:** Three scripted examples are useful smoke tests but are not sufficient evidence that emergency handling is dependable.

---

## A7. Revalidate the unit economics with pilot measurements

**Target:** `HANDOVER.md`, Sections 2, 3 and 7.

**Proposed amendment:**

> Treat cost figures as estimates until measured. Before setting a customer minute allowance or overage rate, record actual GPT-Live session duration and delegated model/tool charges, telephony minutes, phone-number rental, SMS, address lookups, hosting, payment fees, currency conversion and support time. Recalculate gross margin using a representative pilot month and a high-usage scenario.

The current GPT-Live price is confirmed at $0.05 per minute billed per second, with backend model and tool usage charged separately. Record the verification date and source URL in the handover and in any pricing configuration. Reference: [OpenAI GPT-Live 1 model and pricing](https://developers.openai.com/api/docs/models/gpt-live-1).

---

## A8. Add phase gates

**Target:** `HANDOVER.md`, Sections 10–13.

**Proposed amendment:**

> Do not proceed to the next phase solely because the calendar week has elapsed. Each phase ends with recorded acceptance results: connection stability; call completion and interruption tests; postcode/address confirmation accuracy; safety test outcomes; lead/SMS delivery; booking conflict tests before booking is enabled; and measured per-customer operating cost. A failed critical safety, privacy, or booking test blocks expansion until fixed and retested.

---

## Adoption checklist

- [ ] Accept or revise each proposed amendment.
- [ ] Apply accepted architecture changes to `ARCHITECTURE.md` first.
- [ ] Apply corresponding business/build-plan changes to `HANDOVER.md`.
- [ ] Update amendment logs in both source documents.
- [ ] Preserve this file as the record; do not treat it as silently changing either source document.

## A9. Capture leads before address collection

Applied in architectural version 1.3 for the requested Stage 2 fix. `postcode_normalised` and `address_text` remain required keys but may be null for unresolved emergency or manual-callback leads. No placeholder property is inferred; unresolved fields cannot be marked matched or confirmed and cannot carry a UPRN. Existing tool names and response envelopes remain unchanged.

## A10. Separate priority from a safety flag

Applied in architectural version 1.3 for the requested Stage 2 fix. Vulnerable-occupant no-heating priority is an internal marker, not a `SAFETY_CONCERN` by itself. When the assessment is otherwise safe, the backend persists urgent lead priority. An emergency, actual safety concern or unknown assessment still invokes the existing fail-safe gate. Pilot pricing and booking remain disabled.

## A11. GPT-Live browser WebRTC media boundary

Applied in architectural version 1.4 after owner confirmation on 2026-09-30. The browser may carry direct WebRTC audio to OpenAI after backend-mediated SDP exchange; it never receives the project API key or owns tools. Session creation remains disabled until backend authentication, authorisation, rate limiting and sideband control are verified. This narrows the prior browser-to-backend-only rule for media only; no telephony or paid session is authorised by this amendment.

## A12. Voice model is GPT-Live-1.2

Applied in architectural version 1.5 after owner approval on 2026-12-21. The two GPT-Live-1 references in `ARCHITECTURE.md` now name GPT-Live-1.2. Layer responsibilities, server-only sideband control and all other clauses are unchanged. No live session is authorised by this amendment.

*End of amendment record.*
