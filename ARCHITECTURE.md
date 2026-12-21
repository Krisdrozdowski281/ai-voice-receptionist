# UK Trades AI Receptionist — Architectural Contract

**Version:** 1.5
**Status:** Binding for all code generation and review  
**Owner:** [your name]  
**Applies to:** All AI coding agents, all human contributors

---

## Preamble

This document is the binding constraint file for the project. Where any agent's generated code, any prompt, or any design suggestion conflicts with this document, **this document wins**. Where this document is silent, stop and ask rather than assume.

Clause numbers (6, 7, 8, 9, 10) are retained from the original handover for cross-reference stability. They are not sequential within this file. Do not renumber.

For business context, pricing, build plan, and compliance, see `HANDOVER.md`.

---

## 6. Responsibility matrix

The voice layer is a skilled receptionist with no authority to commit the business to anything. It asks. The backend decides.

| Concern | Voice layer | Backend | Rule |
|---|---|---|---|
| Conversational flow | Owns | — | Voice decides pacing, phrasing, repair |
| Interruption handling | Owns | — | Native to GPT-Live-1.2 |
| Extracting caller intent | Proposes | Confirms | Voice extracts; backend validates |
| Postcode validity | Never | Owns | Backend syntax/normalisation gate; address lookup is separate |
| Address resolution | Never | Owns | Voice reads back what backend returns |
| Problem classification | Never | Owns | Voice captures raw text; backend classifies |
| Safety triage | Never | Owns | Backend decides; voice reads fixed script |
| Pricing | Never decides | Owns | Voice may only read backend strings |
| Availability | Never decides | Owns | Voice may only offer backend slots |
| Booking creation | Never writes | Owns | Voice requests; backend commits |
| Slot locking | Never | Owns | Redis hold with TTL; PostgreSQL enforces the final unique active booking |
| Lead persistence | Never | Owns | PostgreSQL write |
| Owner notification | Never | Owns | Backend sends SMS |
| Escalation decision | May request | Owns outcome | Backend decides transfer vs callback |
| Compliance disclosure | Owns | — | Must occur within 5 seconds |

**Reading of this table:** anything in the "Backend owns" column is a decision the voice layer may *request* but never *make*.

### 6.1 Voice layer obligations

**MUST:**

1. Disclose automation within the first 5 seconds of every call. Example: *"This is an automated assistant for [Business]. I can take your details and get someone to you."*
2. Ask, never assert, on any commercial fact. Permitted: *"Let me check that for you."* Forbidden: *"That'll be £120."*
3. Read back postcodes using the NATO phonetic alphabet, character by character, after backend validation.
4. Offer only slots returned by `check_availability`, verbatim as returned.
5. Accept correction immediately when a caller corrects any captured field. No re-litigating.
6. Hand off to the backend on any tool call and wait for the result before speaking the next substantive sentence.
7. Escalate on ambiguity rather than guessing. *"I'll get someone to call you back"* is always an acceptable outcome.
8. Present the address candidate returned by the backend and obtain caller confirmation before treating the address as confirmed. If there is no clear candidate or the caller corrects it, retry lookup or use the approved fallback; never infer a property.

**MUST NOT:**

1. Invent, interpolate, or approximate prices, times, availability, guarantees, or policy.
2. Store business rules in the prompt. The prompt contains tone and phrasing only. If a rule matters, it lives in the backend.
3. Accept a postcode as confirmed until the backend returns a validated normalised form.
4. Create, modify, or cancel a booking directly.
5. Hold an API key or make authenticated third-party calls. All third-party calls originate server-side.
6. Promise a specific arrival time unless the backend returned a confirmed booking with that time.
7. Continue a call where the caller is distressed, angry, or reporting an emergency requiring immediate human response.

### 6.2 Backend obligations

**MUST:**

1. Validate every structured field before treating it as truth. Postcode syntax and normalisation are the first gate; external address lookup is a separate operation.
2. Own all writes. Every PostgreSQL row is written by the backend, never on behalf of a model.
3. Enforce slot lifecycle via `query -> hold -> confirm -> write` (clause 8.3), with PostgreSQL as the final booking authority.
4. Return machine-readable failures: `{ ok: false, reason: "..." }`. Never raise into the voice layer. Every tool has an explicit timeout budget.
5. Log every tool call with session ID, arguments, result, and latency.
6. Reject unvalidated input. A booking request with an invalid postcode does not write.
7. Time out deterministically. Any tool exceeding its budget returns a failure the voice layer can speak to, rather than hanging the conversation.
8. Treat timeouts as unknown outcome for external actions. Reconcile status before retrying, using an idempotency key for every retryable action.
9. Commit `create_lead` before treating the call as safely captured. Queue owner SMS delivery durably and monitor it against the 30-second target.

**MUST NOT:**

1. Trust the voice layer's transcription of any alphanumeric string.
2. Expose internal error detail to the caller through the voice layer.
3. Allow an unconfirmed hold to become a booking. Holds expire.
4. Retain call recordings or transcripts beyond the retention window defined in `HANDOVER.md` Section 11.

### 6.3 State ownership

| State | Lives in | TTL | Rationale |
|---|---|---|---|
| Conversation turns | Redis (session) | Call duration + 24h | Ephemeral, not a business record |
| Active holds | Redis | 120s | Must expire without intervention |
| Validated postcode | Redis (session) | Call duration | Prevents re-asking |
| Raw problem text | PostgreSQL | Per retention policy | Business record |
| Leads | PostgreSQL | Per retention policy | Business record |
| Bookings | PostgreSQL | Per retention policy | Business record |
| Active booking exclusion | PostgreSQL unique constraint/transaction | Booking lifetime | Final authority against double-booking |
| Pricing rules | PostgreSQL | Indefinite | Business configuration |
| Transcripts | PostgreSQL JSONB, then MongoDB at scale | 6 months | Compliance + QA |

**Rule:** if losing the data would lose money or breach an obligation, it belongs in PostgreSQL. If losing it would only inconvenience the current call, Redis is correct.

---

## 7. Tool interface contract

These are the **only** operations the voice layer may invoke. Signatures are normative. Adding a tool requires a human amendment to this document.

| Tool | Input | Output | Notes |
|---|---|---|---|
| `capture_problem` | `raw_text, session_id` | `{ ok, problem_id, raw_text, category, subcategory, safety_flag, safety_script_id }` | Backend classifies. Raw text preserved verbatim. |
| `reassess_safety` | `problem_id, new_utterance` | `{ ok, safety_flag, safety_script_id }` | Keyword matcher first; model for ambiguous |
| `get_safety_script` | `safety_script_id` | `{ ok, script_text }` | Fixed scripts. Voice reads verbatim. |
| `validate_postcode` | `postcode_raw` | `{ ok, postcode_normalised }` | Syntax/normalisation only. No external call. |
| `lookup_addresses` | `postcode` | `{ ok, addresses: [{uprn, line_1, line_2, post_town, postcode}] }` | Ideal Postcodes |
| `cleanse_address` | `freeform` | `{ ok, match, confidence }` | Fallback when lookup returns empty |
| `get_pricing` | `issue_category, urgency, postcode_area` | `{ ok, ranges: [...], disclaimers: [...] }` | Returns strings the voice layer reads verbatim |
| `check_availability` | `job_type, date_range` | `{ ok, slots: [{slot_id, start, end}] }` | Read-only. No commitment. |
| `hold_slot` | `slot_id, ttl_seconds` | `{ ok, hold_id, expires_at }` | Redis TTL hold. Default 120s. |
| `confirm_booking` | `hold_id, lead_id` | `{ ok, booking_id, confirmed_at }` | Only path to a committed booking |
| `release_hold` | `hold_id` | `{ ok }` | Called on abandonment or expiry |
| `create_lead` | `payload, idempotency_key` | `{ ok, lead_id }` | PostgreSQL write; must commit before safe capture |
| `send_owner_sms` | `lead_id, template, idempotency_key` | `{ ok, delivery_status, delivered_at }` | Durable outbox/queue; target: within 30s of call end |
| `escalate_to_human` | `reason, lead_id` | `{ ok, method }` | Backend decides transfer vs callback |

**Interface rules:**

- All tools are idempotent where possible. `hold_slot` with the same `slot_id` and session returns the same `hold_id`.
- Every tool has a documented, per-operation timeout budget. On timeout it returns `{ ok: false, reason: "timeout" }`; an external action is not assumed to have failed.
- No tool returns a raw third-party payload to the voice layer. Responses are shaped by the backend.

### 7.1 Required payload schemas and time budgets

Before implementation, these schemas and budgets must be recorded in the backend contract and tested. The following minimum fields are normative:

- `create_lead.payload`: `session_id`, `raw_problem_text`, `problem_category`, `problem_subcategory`, `urgency`, `safety_status`, `postcode_normalised` (required, nullable), `address_match_status`, `address_confirmation_status`, `address_uprn` (nullable), `address_text` (required, nullable), `caller_name` (nullable), `caller_phone`, `consent_status`, and `source`. `urgency` is one of `emergency`, `urgent`, `routine`, or `unknown`. `problem_category` is one of the configured trade categories or `other`; `problem_subcategory` is a configured value or `unknown`.
- An emergency, unknown safety assessment, or manual-callback fallback may create a lead before postcode/address capture. Unknown fields are explicit nulls, never invented placeholders. A missing postcode/address requires an unresolved match state (`not_found`, `ambiguous` or `fallback`), a `pending` or `declined` confirmation state, and null UPRN. A matched or confirmed/corrected address requires a validated normalised postcode and nonblank address text. This permits lead/owner notification only; it does not authorise pricing, booking, or normal conversation after a safety flag.
- Address state is explicit: `address_match_status` is `matched`, `ambiguous`, `not_found`, or `fallback`; `address_confirmation_status` is `confirmed`, `corrected`, `declined`, or `pending`.
- Every retryable operation carries an `idempotency_key`; keys are unique per intended business action and retained long enough to reconcile late results.
- Each tool records a server-side budget before implementation. The budget must cover normal work without assuming that database, model, address, calendar, or SMS operations all complete within two seconds.

---

## 8. Critical flows

### 8.1 Conversation order

| # | Step | Owner |
|---|---|---|
| 1 | Automation disclosure (<=5s) | Voice |
| 2 | Problem description (open question) | Voice captures, backend classifies |
| 3 | Safety triage | Backend |
| 4 | Postcode | Voice asks, backend validates |
| 5 | Address resolution and confirmation | Backend |
| 6 | Urgency | Voice asks, backend stores |
| 7 | Pricing (verbatim read-back) | Backend |
| 8 | Availability and booking | Backend |
| 9 | Owner notification | Backend |

Steps 2 and 3 may loop. The caller often reveals safety-relevant detail mid-description. The backend re-runs triage on every new utterance, not only on the first.

### 8.2 Postcode capture

Voice: "What's the postcode?"  
Caller: natural speech  
Voice:-> `validate_postcode(raw)`  
Backend: regex gate  
- fail -> `{ ok: false }` -> Voice re-asks, spelling prompt  
- pass -> `{ ok: true, postcode_normalised: "SW1A 1AA" }` -> Voice calls `lookup_addresses("SW1A 1AA")`  
Backend: returns up to 50 addresses  
- empty -> Voice triggers `cleanse_address` with freeform description  
- populated -> Voice reads back the matching property for confirmation  
Voice reads the BACKEND's address string, not its own transcription.  
Caller confirms or corrects.

**Hard rule:** the voice layer never treats a postcode as captured until `validate_postcode` returns `ok: true`. It never reads back its own hearing.

**Note:** do not ask for city or county separately. PAF-based lookup returns post town and county. Extra voice turns add transcription risk for zero gain.

### 8.3 Booking: query -> hold -> confirm -> write

1. QUERY — `check_availability(job_type, date_range)`
2. OFFER — Voice reads returned slots verbatim
3. SELECT — Caller picks one
4. HOLD — `hold_slot(slot_id, ttl=120)` -> `hold_id`
5. CONFIRM — Voice reads back date, time, address, price range
6. WRITE — `confirm_booking(hold_id, lead_id)` -> `booking_id`
7. NOTIFY — `send_owner_sms(lead_id)`

**Concurrency rule:** Redis holds reduce contention and expire automatically, but they are not the final double-booking guarantee. PostgreSQL must enforce one unique active booking for each business and slot using a transaction or equivalent atomic constraint. Before confirmation, recheck the authoritative calendar. Commit only after the final conflict check succeeds. Calendar polling is advisory and must not be described as an exclusive reservation. Retries are idempotent.

**Expiry rule:** if `confirm_booking` is not called before `expires_at`, the hold releases automatically. No exceptions.

### 8.4 Pricing

1. Voice captures `issue_category`, `urgency`, and the validated postcode area.
2. Voice calls `get_pricing`.
3. Backend looks up the business's configured ranges in PostgreSQL.
4. Backend returns ranges as strings, plus disclaimers.
5. Voice reads the strings **verbatim**. No paraphrase, no rounding, no interpolation.

If `get_pricing` returns `ok: false`, the voice layer must say: *"I can't give you a firm range for that. I'll have someone call you back with a quote."*

### 8.5 Problem capture and safety triage

**Why this comes before everything:** if the caller says "I can smell gas," the agent must not proceed to capture a postcode and quote a price. It delivers a fixed script and escalates.

**This list lives in the backend as a keyword matcher, backed by the model for ambiguous cases. It is not a prompt instruction.**

| Trigger | Script | Action |
|---|---|---|
| Gas smell, gas leak | National Gas Emergency: **0800 111 999**. Do not operate electrical switches. | Escalate immediately. End call after script. |
| Carbon monoxide alarm sounding | Same number. Evacuate. | Escalate immediately. |
| Burning smell, sparking, smoke from sockets | Do not touch. Isolate at consumer unit if safe. | Escalate immediately. |
| Water near electrics, water through light fitting | Do not touch. Isolate at consumer unit if safe. | Escalate immediately. |
| Uncontrollable water, flooding | Locate stopcock if known. | Escalate immediately. |
| Lockout with child, vulnerable adult, or medical need inside | — | Escalate immediately. |
| No heating, vulnerable occupant (elderly, infant, disabled, medical) | — | Flag as priority. Continue booking. |
| Everything else | — | Continue normal flow. |

**When a safety flag fires, the booking flow stops.** No postcode capture, no pricing, no slot. The lead is still written, because the plumber needs to know, but marked `safety_escalated` and the owner is SMS'd within 30 seconds.

Priority alone is distinct from a safety flag. A vulnerable-occupant no-heating match sets a separate internal priority marker; if safety assessment is otherwise `safe`, it does not set `safety_flag` and the backend stores `urgency=urgent` on the lead. Any simultaneous emergency, safety concern or failed/unknown assessment still stops normal flow. The first-pilot pricing/booking prohibition remains in force even for priority-only calls. The existing `SafetyStatus` enum and tool response fields are unchanged.

Safety triage fails safely. Deterministic backend triggers cannot be overridden by the model. If safety assessment fails or times out, stop pricing and booking and use the approved human-escalation path. Before real calls, a human reviews every fixed safety script against current authoritative UK guidance. Acceptance tests cover each listed trigger, negations, noisy or partial speech, caller corrections, and safety-relevant details revealed after initial classification.

**Voice layer MUST NOT:**

1. Classify the problem itself. It does not decide whether "smell near the boiler" is a gas emergency. The backend decides.
2. Continue the booking flow after a safety flag fires.
3. Soft-pedal a safety script. *"You might want to call the gas people"* is a contract violation. Read the script.
4. Substitute its own summary for the raw text in the lead record.

### 8.6 Raw text vs category: both are kept

The category does **not** replace the description.

- **Raw text** goes to the plumber's SMS and the lead record: *"water dripping through kitchen ceiling light fitting, started 2 hours ago, getting worse."*
- **Category** feeds pricing: `plumbing.leak.active`.

A plumber reading `plumbing.leak.active` learns nothing. A plumber reading the raw text knows to bring a bucket and a ladder. Both columns exist in PostgreSQL; neither is derived from the other at read time.

### 8.7 Escalation

The voice layer may request escalation. The backend decides the method:

- **Transfer** — if a human is available and the caller's need is urgent.
- **Callback** — if no human is available. Lead is written, SMS sent, owner notified.
- **Refusal** — if the request is outside the business's scope (legal advice, medical emergency). Voice delivers a fixed script.

The voice layer never decides which of these occurs.

### 8.8 Failure handling

| Failure | Voice says | Backend does |
|---|---|---|
| `validate_postcode` fails twice | "Let me take your details and have someone call you back." | `create_lead`, `send_owner_sms` |
| `lookup_addresses` returns empty | "Can you describe the building for me?" | `cleanse_address` fallback |
| `check_availability` fails | "I'll have someone call you with times." | `create_lead` flagged for manual scheduling |
| `hold_slot` fails | "That slot just went. Let me find another." | Re-query availability |
| `confirm_booking` fails | "I've got your details and someone will confirm shortly." | Lead written, owner alerted |
| Any tool timeout | "Bear with me one moment." then escalate | Log, alert |

**Principle:** the voice layer never claims success on a failed backend operation. It falls back to "someone will call you back," which is always true if `create_lead` succeeded.

For external actions, a timeout means the outcome is unknown. The backend reconciles status using the idempotency key before retrying. `create_lead` must commit before the call is treated as safely captured. Owner SMS is asynchronous, retried from a durable outbox, and the caller is not told that an SMS was sent until delivery is confirmed.

### 8.9 First pilot boundary

The first live pilot handles unanswered or after-hours calls only. It discloses that it is automated, captures the caller's raw problem description and callback details, applies backend safety triage, and creates a lead for owner notification. It does not provide pricing or create automated bookings. Pricing may be enabled only after the lead-capture pilot passes its recorded acceptance criteria. Booking may be enabled only after pricing is approved, booking conflict tests pass, and the owner approves the next phase.

---

## 9. Security and secrets

- The OpenAI API key, Twilio credentials, Ideal Postcodes key, and database URLs exist **only** in backend environment variables.
- The browser client holds **no** secrets. For the approved GPT-Live WebRTC browser test, it sends its SDP offer to the backend, which creates the session using the private API key. After negotiation, microphone and assistant audio travel directly between the browser and OpenAI over WebRTC. This media exception does not grant the browser authority over tools or business actions.
- The sideband WebSocket connection to GPT-Live-1.2 is established **server-side only**.
- No tool call originates from client-side JavaScript.
- Browser session creation is disabled until an authenticated, authorised, rate-limited backend endpoint and server-side tool-control path are verified. A local mock connection is not evidence of live readiness.

Any agent-generated code placing a credential in client-side code is a contract violation and must be rejected at review.

---

## 10. Amendment and agent instructions

### To AI agents reading this document

1. This contract overrides your default patterns. Do not "improve" the architecture by moving logic into prompts.
2. If a task appears to require the voice layer to make a commercial decision, **stop and flag it**. The correct answer is almost always a new backend tool.
3. If you are uncertain about an API shape (OpenAI Live Sessions, Twilio ConversationRelay, Ideal Postcodes), **say so** rather than generating plausible-looking code. Hallucinated API calls are the single largest source of wasted time on this project.
4. Do not add tools to clause 7 without a human amendment.
5. Every generated module must state, in a header comment, which layer it belongs to and which clauses it implements.

### To the human owner

Amend this document before amending the code. When a real call reveals a gap, the fix is a new clause plus a new tool, not a prompt tweak. This document is the product's spine; the code is downstream of it.

### Provider-boundary warning

If you ever introduce a second model provider, read up on tool-schema translation first. Schemas designed for sequential tool calling break under parallel calling. Unused optional parameters get filled with plausible invented values that the backend cannot distinguish from real input. Keep optional parameters as `anyOf: [T, null]` so the model sends explicit nulls you can strip before execution.

Prompt caching is also provider-specific. If the orchestrator has a long static system prompt, verify caching behaviour before assuming a cost saving.

---

## Amendment log

| Date | Clause | Change | Reason |
|---|---|---|---|
| — | 8.5 | Problem capture and safety triage added | Original contract had no problem-capture step |
| — | 7 | `capture_problem`, `reassess_safety`, `get_safety_script` added | Required by 8.5 |
| — | — | Split from HANDOVER.md into standalone contract file | Agents read a short constraint file more reliably |
| 2026-09-26 | A2 | Production telephony transport must be selected through a GPT-Live compatibility spike; ConversationRelay is not assumed compatible | Prevent hidden STT/TTS transport substitution |
| 2026-09-26 | A3 | PostgreSQL atomic booking exclusion and authoritative final conflict check added | Redis holds and polling alone cannot prevent double-booking |
| 2026-09-26 | A4 | Postcode syntax validation separated from address lookup and caller confirmation | Prevent treating a valid postcode as a confirmed property |
| 2026-09-26 | A5 | Explicit failure, timeout, idempotency, lead-commit, SMS outbox, and payload requirements added | Make failure and notification behaviour testable |
| 2026-09-26 | A6 | Safety triage now fails safely and requires broader acceptance tests | Prevent unsafe continuation after ambiguous or failed assessment |
| 2026-09-26 | A1 | First pilot scope limited to after-hours/unanswered lead capture; pricing and booking deferred | Validate the core value before commercial automation |
| 2026-09-26 | A7 | Unit economics require measured pilot costs and representative/high-usage margin recalculation | Avoid pricing from unverified assumptions |
| 2026-09-26 | A8 | Phase gates require recorded acceptance results and block expansion on critical failures | Calendar elapsed time is not evidence of readiness |
| 2026-09-29 | A9 / 7.1, 8.5 | Allow required-nullable unresolved postcode/address fields on leads | Capture emergencies and manual callbacks without inventing address data |
| 2026-09-29 | A10 / 8.5 | Separate no-heating priority from the safety escalation flag; persist urgent lead priority | Resolve the priority-row/safety-stop contradiction while preserving fail-safe escalation |
| 2026-12-21 | A12 | Voice model named as GPT-Live-1.2 instead of GPT-Live-1; no responsibility or boundary changes | Owner approved; `gpt-live-1` shuts down on 2027-06-01 |

---

*End of architectural contract.*
