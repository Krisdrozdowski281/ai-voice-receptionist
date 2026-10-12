# UK Trades AI Receptionist

**Project:** AI phone receptionist for UK trades businesses, sold with a website  
**Status:** Stage 2 local backend work and the Stage 3 offline voice-loop implementation are accepted with fake-only evidence. `app.main.create_application(tac_voice_app=...)` supports explicit TAC app composition; the module-level app remains unmounted and fail-closed by default. Stage 4 provider-runtime, authentication/configuration, and real-line gates remain open. The `lockout_vulnerability` wording is owner-approved and available only behind the per-call script allow-list; no live transfer is configured. Pricing and booking remain disabled.
**Last updated:** 2026-10-12
**Owner:** [your name]

**Companion file:** `ARCHITECTURE.md` — the binding architectural contract. Read it before writing any code.

---

## 0. Read this first

Current implementation status: Stage 1 provider research selected Twilio Agent Connect's direct GPT-Live path. Stage 2 local backend code includes the 14 clause-7 contracts, fail-closed FastAPI endpoints, postcode/safety/address helpers, bounded tool dispatch, injected classification and Redis state, PostgreSQL lead/outbox adapters, audit and SMS reconciliation. Stage 3's offline voice/session adapters, signed inbound context, disclosure-first TwiML, per-call transcript handling, backend delegation, and explicit TAC-to-host composition are accepted with fake-only tests. The module-level `app.main` app remains fail-closed and unmounted unless an application factory caller explicitly supplies the isolated TAC app. The five existing safety scripts and exact lockout phrase are owner-approved; the lockout phrase requires explicit per-call allow-listing. No live transfer, provider-runtime, real-line, production database, pricing, or booking integration is accepted. See `CURRENT_TASK.md` for checkpoint evidence and remaining gates.

Three things before you touch anything:

1. **`ARCHITECTURE.md` is binding.** Where any agent's generated code conflicts with it, the contract wins. Where the contract is silent, stop and ask rather than assume.
2. **Everything in Section 2 marked VERIFY must be checked** against live vendor docs before it is hard-coded. Model names, prices, and API shapes in this document come from briefings and may be stale or wrong.
3. **This is a business, not a technical demo.** The unit economics in Section 3 are the reason it works. If a technical decision threatens the margin, the margin wins.

### Local credential preparation

The root `.env.example` lists `OPENAI_API_KEY`, `TWILIO_ACCOUNT_SID`, and `TWILIO_AUTH_TOKEN` with blank values. It also lists the additional installed TAC 2.5.0 inputs: `TWILIO_API_KEY`, `TWILIO_API_SECRET`, `TWILIO_PHONE_NUMBER`, and `TWILIO_VOICE_PUBLIC_DOMAIN`. Create/fill the ignored root `.env` privately; preserve any existing file and never paste values into chat or logs. The optional file is a local source for backend configuration, not a credential verified with either provider.

`app.voice_credentials.load_voice_credentials(environment, env_file=...)` validates these explicit inputs locally. Pass the server's environment mapping deliberately (for example, `os.environ`); supply a file path only when authorized to load that file. Environment entries override file entries, including blanks, which fail validation. No file discovery or variable expansion occurs. The returned credential fields are excluded from repr and serialization; a server-side caller must deliberately access each `SecretStr.get_secret_value()` when building an approved integration.

`app.twilio_voice_config.build_tac_voice_config(credentials, twilio_api_key=..., twilio_api_secret=..., phone_number=..., voice_public_domain=...)` adapts those explicit inputs to `ReceptionistTACConfig`. The installed SDK requires the API key/secret and phone fields even for this inbound voice configuration. The helper validates API key SID/phone formats and a TLS hostname, excludes credentials/phone from repr and serialization, and leaves Orchestrator, Knowledge and transfer unset; Memory remains disabled. It does not read ambient configuration or construct external-service clients. It validates syntax, not ownership, number capability or public reachability.

The protected config can be passed explicitly to `TAC(config)` and then the existing `create_tac_voice_application` and `app.main.create_application` factories. Fake-only tests verify that this path preserves signature rejection, disclosure-first TwiML, and the seven pilot tools. The public voice domain, backend model, explicit backend/transcript adapters and approved per-call script allow-list still belong to the authorized composition caller.

Loading/building configuration does not mount TAC routes, start a server, or authorize a session/call. The module-level `app.main.app` remains closed to telephony. Public ingress signature handling, live provider behavior and real-line tests remain Stage 4 gates. Actual credential setup has not been checked; the owner requested continued offline work while Twilio credentials are unavailable (2026-10-12).

### Local configuration preflight

When the ignored `.env` has been filled privately, the owner can check its seven required configuration fields from this checkout:

```powershell
.venv\Scripts\python.exe -m app.voice_preflight --env-file .env
```

For server process variables instead, use `--use-environment`. To combine both sources, use `--env-file .env --use-environment`; explicit process entries override the file, including blank entries. Without either flag, the command reads neither source and reports missing inputs. Only the named file is read, without interpolation or process-environment mutation.

The JSON report contains setting names/statuses only, never credentials, phone/domain values, paths or internal errors. It reports all missing fields together; once complete, it reports the first invalid field. `present` does not mean individually validated. Unreadable files return `unavailable` with fields `unchecked`; they do not fall back. Exit 0 means local syntax passed; exit 1 means incomplete/invalid/unavailable input; unsupported/malformed arguments return a fixed error and exit 2. Every report records `live_verification=not_performed`.

This command builds no provider clients, mounts no routes and starts no server/call. Valid syntax does not verify provider credential ownership, phone capabilities, public ingress, backend adapters or production readiness, and grants no live approval. Acceptance on 2026-10-12: 14 fake-only preflight tests passed; the full suite ran 281 tests (272 passed, 9 PostgreSQL integration tests skipped); compileall, help and diff checks passed. It was not run against actual credentials or the real `.env`. Stage 4 remains open; Stage 5 is not started.

### Runtime and notification integration batch

`app.pilot_runtime.build_pilot_backend_runtime` now accepts explicit database connection factory, async Redis client, business ID, template/script allow-lists and optional assessor. It shares the existing PostgreSQL repository/audit and Redis problem store within that business, while `backend_for_call` creates independent triage, locks and acknowledged-lead state for each call. Missing classification remains unknown and blocks normal flow. `compose_pilot_application` uses explicitly supplied matching protected TAC credentials, the existing approved copy and signed voice factory, and the existing host composition. It revalidates mutable config, requires a normalized TLS domain and keeps Orchestrator/Knowledge/transfer disabled. The module-level app remains closed. No constructor reads environment/files or starts database/provider requests.

`runtime.notification_service(provider)` creates an explicit `OwnerNotificationService`. Its `run_once(limit=25)` method selects due keys for the same business and invokes the existing lease/reconciliation worker; limits are 1-100, iteration is bounded and duplicates are removed. Selection excludes delivered messages, future retry times and active leases, while claim remains the concurrency authority. Individual failures do not starve later work. The result reports worker attempts and escaped processing errors, not delivery. Overdue monitoring is queue age; a failed monitor returns unknown rather than zero. No scheduler or live SMS provider starts automatically, and invoking a real provider still requires explicit approval.

Acceptance on 2026-10-12: runtime tests (11), notification tests (10), repository tests (14) and real PostgreSQL integration tests (10) passed; the final full suite passed **305 tests with zero skips**, plus compileall/diff checks. SQL ran on cached PostgreSQL 17.11 in a new network-isolated, tmpfs-only container with no ports/volumes; the task-created container was removed afterward. DB-API, Redis and provider boundaries still use fakes; actual project PostgreSQL/Redis drivers are absent. No drivers were installed, real credentials read, provider requested, SMS/call made or production schema applied.

See `STAGE_4_ACCEPTANCE.md` for the current gate matrix, remaining setup work and the proposed three-call acceptance package. That proposal grants no live approval. Stage 4 remains open; Stage 5 is not started. The owner requested larger work batches on 2026-10-12; continue coherent offline integration batches and commit/push after their combined acceptance, without routine approval stalls.

### Classification and owner SMS provider-adapter batch

`OpenAIProblemAssessor(explicit_async_client, model=approved_backend_model)` implements the existing assessor boundary with Responses structured output and the existing `Classification` contract. The model is required and has no default. Raw caller text remains the user input; configured categories/subcategories live in backend instructions, and deterministic safety still runs first in `BackendTools`. The adapter disables SDK retries and stored Responses, uses a three-second timeout, and fails to unknown on refused/incomplete/malformed output or unavailable providers. It does not start a request at construction.

`OwnerSmsConfig` contains a business name, secret E.164 owner/sender numbers and an explicit `owner_lead` template allow-list. The proposed wording is:

```text
[Business]: callback lead
Urgency: routine; safety: safe
Caller: Not supplied
Callback: [stored caller phone]
Postcode: [stored postcode, or Not captured]
Address: [stored address, or Not captured]
Problem: [stored raw problem, whitespace normalized and cropped for SMS]
Lead: [durable lead ID]
```

Urgency/safety labels use the validated stored values; unresolved fields remain explicit. Caller fields are single-line/bounded, and the full raw text remains unchanged in PostgreSQL. This is a concrete wording proposal awaiting owner review before live sends; it does not grant permission to use an actual recipient or number. SMS segmentation/cost and actual delivery are unverified.

`TwilioSmsTransport` requires an explicitly constructed installed SDK client with `AsyncTwilioHttpClient(pool_connections=False, timeout=3)` and no retry wrapper. It checks the client again before each send/fetch and enforces that deadline itself: the installed SDK forwards timeout=None on these operations. A hanging-request regression verifies cancellation. `TwilioOwnerSmsProvider(runtime.repository, transport, config=approved_owner_sms_config, account_sid=approved_account_sid)` implements the existing SMS provider boundary. Construct it explicitly, then use the existing `runtime.notification_service(provider)`; construction starts nothing. A real `run_once` remains a separately approved provider action.

Apply schema version 001 then the unapplied `app/stage4_sms_dispatch.sql` version-002 proposal only on an approved staging database. The application never applies either file. The dispatch adapter requires an active lease and unexpired business-scoped lead, commits a one-use marker before submitting, validates message SID/account/owner/sender/direction and saves the SID for status reconciliation. Known SIDs are fetched before any subsequent action; even known failed/undelivered messages are not automatically recreated. A marker without SID is unknown, not absent, and needs verified manual reconciliation. A lost response/SID-write failure can therefore leave an unresolved notification; no recovery UI or signed SMS status callback is implemented. Do not clear markers to retry unknown sends.

Queued/accepted/sending/sent results map to pending. Only delivered maps to delivered, with the UTC time the backend observed confirmation; the API's date_sent is not used as delivery time. Unknown/new status, failed fetch, malformed SID or changed message identity cannot produce an absent/delivered claim. Reference persistence accepts late responses after lease expiry and refuses replacement with another SID; normal worker completion preserves an already saved SID. Explicit passes are bounded; live scheduling/polling limits remain to be reviewed.

Official shapes checked on 2026-10-12: [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses) and [Twilio Message resource](https://www.twilio.com/docs/messaging/api/message-resource), plus the installed OpenAI 3.22.1/Twilio 9.11.2 signatures and behavior through fake HTTP transports. No authenticated provider request occurred. Acceptance: **358 tests passed, zero skips**, including 15 real SQL tests and eight installed-SDK tests; compileall/diff checks passed. SQL ran only on cached PostgreSQL 17.11 in the inspected isolated tmpfs test container, removed afterward. Actual Python database/Redis drivers are still absent.

The next coherent Stage 4 batch is explicit driver/host setup, actual storage validation, retention/monitoring and manual unknown-SMS recovery. Installation/staging schema setup requires explicit approval; real credentials, selected model/owner SMS wording, public ingress and phone acceptance remain open. Stage 5 is not started. No provider action, deployment or pilot launch is authorized by this checkpoint.

### Offline failure recovery checkpoint

The composed app's fake-only recovery checks now cover transcription setup failure, unexpected transcription end, queued completion after transcription failure, model-result send failure, provider cleanup failure and a tool event before stream start. Queued transcript completion cannot restore trusted text after failure/closure; the tool-context adapter uses the failure-aware transcript getter. Tool events for pending or retired calls are ignored. Tests verify other active calls continue, forged model text is rejected, normal postcode flow stops without trusted transcript evidence, and result-send failure does not replay backend work.

Acceptance on 2026-10-12: 6 targeted tests passed; the full suite ran 255 tests (246 passed, 9 PostgreSQL integration tests skipped), with compileall and diff checks passing. Transport, transcription and persistence dependencies were fakes. Live provider recovery, public ingress, real-line behavior and production database integration remain unverified; Stage 4 and pilot gates stay open. See the top completion record in `CURRENT_TASK.md` for scope and exact checks.

### Offline signed WebSocket checkpoint

Five additional tests now exercise successful WebSocket authentication and the installed TAC stream handler through the composed app. Synthetic PCMU frames reach both model and transcription fake sockets unchanged; model audio is routed back with the registered StreamSid; a completed provider tool event captures only scripted completed transcription, and duplicates execute once. Stop, caller disconnect and model EOF close both fake sockets and retire local call/conversation state. A forged signature or absent signed inbound CallSid context starts no transport. Application code was unchanged.

Acceptance on 2026-10-12: 5 targeted tests passed; the full suite ran 260 tests (251 passed, 9 PostgreSQL integration tests skipped), with compileall and diff checks passing. The real adapter/handler and transcription acknowledgment validation ran against JSON fake sockets; external connection/telemetry and persistence boundaries were faked. Scripted transcription/acknowledgments do not establish real speech recognition, disclosure playback, audio quality, latency or interruption. Actual credentials, ingress, provider runtime, real-line and production database gates remain open; see the top `CURRENT_TASK.md` record for exact scope/checks.

### Offline stream ownership checkpoint

The local call registry now admits one stream owner for an active signed CallSid. A second socket is rejected before it can overwrite SDK call state. A repeated start on the same socket is rejected before changing its audio-fork identity; the offending stream is cleaned up, and another pending signed call remains untouched. Three additional signed WebSocket tests reproduce the prior state-overwrite, connection-cleanup and CallSid-switch defects and verify the guards. The first-start unit test now begins with pending context and verifies the SDK registration activates it once.

Acceptance on 2026-10-12: 8 WebSocket tests and 20 combined adapter tests passed; the full suite ran 263 tests (254 passed, 9 PostgreSQL integration tests skipped), with compileall and diff checks passing. All external sockets/telemetry and persistence were fakes. This is local process evidence; actual ingress, provider runtime, real-line and production database behavior remain unverified. We remain in Stage 4, and Stage 5 requires live acceptance. See the top `CURRENT_TASK.md` record for changed files and exact commands.

### Offline lead-flow checkpoint

Four additional signed WebSocket rehearsals now cover the first-pilot manual-callback path through the existing provider/session/backend code. Completed scripted problem text is captured, two invalid postcode attempts lead to an explicit nullable-address lead, owner notification stays pending, and the backend returns callback routing. Signed inbound caller identity and backend classification replace forged model fields. Duplicate events execute once; fresh delegations with the same business keys reconcile to one fake lead and notification entry.

Failure checks prevent notification/callback after failed lead persistence or a committed lead whose audit failed, until an explicit audited lead retry succeeds. A committed notification enqueue with a lost response returns failure; an explicit retry reconciles the existing pending entry without automatic replay or duplicate queueing. No application code changed.

Acceptance on 2026-10-12: 12 WebSocket tests passed; the full suite ran 267 tests (258 passed, 9 PostgreSQL integration tests skipped), with compileall and diff checks passing. Classification, sockets, telemetry and persistence were fakes; caller-name/consent/source inputs were scripted. This verifies local orchestration, not real speech extraction, caller confirmation, production durability or SMS delivery. All Stage 4 live gates remain open and Stage 5 is not started. See the top `CURRENT_TASK.md` record for exact scope/checks.

---

## 1. Executive summary

**What:** A full-duplex AI voice agent that answers unanswered or after-hours calls for trades businesses (initially plumbers or locksmiths). The first live pilot discloses that it is automated, captures the caller's raw problem description and callback details, applies backend safety triage, and creates a lead for owner notification. It does not provide pricing or create automated bookings until the lead-capture pilot passes its acceptance criteria and the owner approves the next phase.

**Why it may work commercially:** Current planning estimates put GPT-Live-1 voice at roughly $0.05 per minute, but all costs remain estimates until measured in the pilot. The product is intended to sell for £149 to £249 per month. The margin case must be revalidated using actual voice duration, delegated model/tool charges, telephony, number rental, SMS, address lookups, hosting, payment fees, currency conversion, and support time, including a representative month and a high-usage scenario.

**Why now:** GPT-Live-1 handles interruptions, background noise, and simultaneous listen and speak without a chained STT-LLM-TTS pipeline. That removes the main reason voice agents felt robotic. The remaining hard problems are transport reliability and scheduling correctness, both solvable engineering, not research.

**What it is not:** Not a companion app. Not a general-purpose assistant. Not a chatbot with a phone number. The first pilot is not a pricing or automated-booking system.

---

## 2. Verification required before build

| Item | Claimed | Action |
|---|---|---|
| GPT-Live-1 pricing | $0.05/min, billed per second | Confirmed for planning on 2026-09-26; recheck before implementation and record source: https://developers.openai.com/api/docs/models/gpt-live-1 |
| GPT-Live-1 endpoint | `POST /v1/live/sessions`, WebRTC transport | VERIFY against API reference |
| Sideband attach | `/v1/live/sessions/{id}/attach` | VERIFY |
| Backend model names | Terra / Sol / Luna | VERIFY — may not exist under these names |
| Backend model pricing | Various per-1M rates | VERIFY — do not budget on these |
| Postcode accuracy | ~75% ceiling across STT providers on noisy calls | Treat as planning assumption |
| Ideal Postcodes pricing | ~2p per resolved lookup | VERIFY current terms |
| Twilio UK inbound | ~$0.0085/min | VERIFY |

**Rule:** no price or model name goes into `config.py` until it is confirmed against the vendor's live docs, with the URL recorded in a comment.

---

## 3. Business case

### Pricing to customer

| Component | Price |
|---|---|
| Setup (website + phone configuration) | £800 to £1,500 one-off |
| Monthly subscription | £149 to £249 recurring, includes a minute allowance |
| Overage | Billed per minute above allowance |

### Unit economics per customer per month — estimates pending pilot measurement

| Cost line | Estimate |
|---|---|
| GPT-Live-1 voice (150 min) | ~$7.50 planning estimate |
| Backend model (classification only) | <£1 |
| Address lookups (~2p x 3 per call x 50 calls) | ~£3 |
| Telephony (Twilio number + inbound) | ~£2 to £5 |
| Hosting (Railway, Neon, Upstash, shared) | ~£2 to £5 amortised |
| **Total** | **~£15 to £30 planning estimate** |
| **Revenue at £199/month** | **£199** |

### Why it sells

A plumber under a sink cannot answer the phone. Every missed call is a job that went to a competitor. The pitch is not "AI is clever." It is "you stop losing jobs."

### Go-to-market

1. Pick **one** niche: emergency plumbers or locksmiths.
2. Build one, use it yourself, then approach 20 local businesses.
3. Lead with a live demo. Let them hear it answer.
4. Expand to garages, then estate agents, then clinics. Same platform, different scripts and rules.

### Recommended model strategy

Use OpenAI for everything. Single provider means no provider-boundary schema transform, no dual caching semantics, no router hop in the latency path.

Tier within the lineup:

- GPT-Live-1 for the voice layer.
- A mid-tier model for `capture_problem` classification and ambiguous safety assessment only.
- **No LLM at all** for postcode validation, address lookup, pricing reads, slot queries, and database writes. Roughly 80% of the backend should be plain Python.

Keep the model call behind a single function per task (`classify_problem`, `assess_safety`) so a future swap is a one-file change, not a rewrite. Do not build a multi-provider router.

Before setting the included minute allowance or overage rate, measure actual GPT-Live session duration and delegated model/tool charges, telephony minutes, number rental, SMS, address lookups, hosting, payment fees, currency conversion, and support time. Recalculate gross margin for a representative pilot month and a high-usage scenario. Record the verification date and source URL for every live price in this handover and in pricing configuration.

---

## 4. Product definition

**Job to be done:** Answer calls the owner misses. Capture postcode, problem, urgency. Give only approved pricing ranges. Book a callback or a slot. Text the owner.

**Explicit non-goals:**

- Not a legal, medical, or compliance advisor
- Not authorised to give firm quotes
- Not authorised to promise arrival times without a confirmed booking
- Not a replacement for emergency services

---

## 5. System topology

```text
Caller
  | PSTN
  v
Twilio (UK number)
  | GPT-Live-supported telephony integration (transport selected by spike)
  v
+---------------------------------------------+
| VOICE LAYER - GPT-Live-1                    |
| Full-duplex conversation. Intent capture.   |
| Speaks. Listens. Interrupts.                |
+---------------------------------------------+
  | sideband WebSocket (server-side only)
  v
+---------------------------------------------+
| BACKEND ORCHESTRATOR - FastAPI              |
| Validates. Decides. Persists. Notifies.     |
+---------------------------------------------+
  |
  +-- PostgreSQL      (source of truth)
  +-- Redis           (ephemeral session state, holds)
  +-- Ideal Postcodes (address resolution)
  +-- Cal.com / ServiceM8 (scheduling)
  +-- SMS provider    (owner notification)
```

**Key principle:** the voice layer is a skilled receptionist with no authority to commit the business to anything. It asks. The backend decides. See `ARCHITECTURE.md` clause 6 for the full responsibility matrix.

---

## 6. Database decision

**PostgreSQL is the primary database. A document store is optional and deferred.**

| Data type | Examples | Consistency need | Store |
|---|---|---|---|
| Transactional / truth | Bookings, slots, pricing, customers, billing | Strong — must never double-book | PostgreSQL |
| Event / high-volume | Transcripts, tool-call traces, conversation history | Eventual | PostgreSQL JSONB, then MongoDB at scale |

**Why SQL for bookings:** the core constraint is one plumber, one slot. PostgreSQL's ACID guarantees and `FOR UPDATE SKIP LOCKED` handle concurrent slot claims reliably. Eventual consistency in a booking system means double-booking, which means a lost customer.

**When to move transcripts to MongoDB:** when you exceed roughly 1,000 calls per month, or when individual transcript records exceed roughly 10KB. Before that, PostgreSQL JSONB is fine and simpler.

**Hosting:**

- Neon (serverless Postgres, free tier / ~$19 per month) or Supabase (Postgres plus Auth and Storage, free tier / ~$25 per month)
- Upstash for Redis (serverless, pay-per-request)
- UK/EU regions for data residency

---

## 7. Stack

| Layer | Choice | Notes |
|---|---|---|
| Voice | GPT-Live-1 | Verify endpoint shape |
| Backend delegation model | OpenAI, mid-tier | Classification and ambiguous safety only |
| Telephony | Twilio UK number | ~$0.0085/min inbound — VERIFY |
| Transport | GPT-Live-supported telephony integration | Evaluate Twilio Agent Connect and LiveKit; select and document one before bridge implementation |
| Primary DB | PostgreSQL (Neon or Supabase) | UK/EU region |
| Transcripts | PostgreSQL JSONB, then MongoDB at scale | — |
| Session cache | Redis (Upstash) | Holds, session state |
| Scheduling | Cal.com API v2 | API-first, handles timezone and conflict logic |
| Address lookup | Ideal Postcodes | ~2p per resolved lookup — VERIFY |
| Backend | FastAPI (Python) | Async-first, WebSocket support |
| Dashboard | Next.js | — |
| Hosting | Railway (backend) + Vercel (frontend) | Do not run the voice backend on serverless; time limits break persistent sessions |

**Total infrastructure at launch:** ~£20 to £40 per month.

**AI coding agents:** Qwen (local coding), ChatGPT / Codex (reasoning, boilerplate), Gemini via Antigravity (long-context, architecture review). If using DeepSeek Coder V2, consider upgrading; the `-coder` line is behind the current `-chat` models for code generation.

---

## 8. Compliance

| Obligation | Where it lives |
|---|---|
| AI disclosure within 5s | Voice layer, session start script |
| Legitimate Interest Assessment (inbound) | Documented, referenced in backend config |
| PECR consent (outbound only) | Backend gate before any outbound call |
| DPA per business customer | Commercial — signed before onboarding |
| Retention: 6 months default | Scheduled PostgreSQL purge job |
| Deletion on request | Backend endpoint plus cascade |
| UK/EU data residency | Neon/Supabase region selection |

**Minimum before first real customer:** DPA signed, LIA written, retention job running, AI disclosure in the session start script, UK-hosted database.

---

## 9. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Postcode misrecognition | High | High | Regex gate + NATO read-back + address lookup fallback + human testing |
| Double-booking | Medium | High | Redis hold for contention reduction plus PostgreSQL unique active-booking constraint, transaction, final authoritative calendar check, and idempotent retries |
| Agent hallucinates API shape | High | Medium | Human verification of WebRTC/SDP code; never trust generated third-party calls |
| Business logic drifts into prompt | High | High | ARCHITECTURE.md clause 6.1 rule 2. Review every prompt change. |
| Safety flag missed | Low | Critical | Deterministic triggers first; model only for ambiguity; fail-safe timeout path; human-reviewed scripts and expanded acceptance tests |
| Accent understanding | Medium | Medium | Test with local accents in Phase 1 |
| GDPR non-compliance | Low | Critical | LIA + DPA + UK hosting + disclosure |

---

## 10. Build plan

**Realistic total: 8 to 12 weeks to a paying pilot.**

### Phase 0 — Foundation (Week 1)

- Write and freeze `ARCHITECTURE.md`
- Provision: Twilio UK number, Neon/Supabase, Upstash, Ideal Postcodes
- Define PostgreSQL schema: `leads`, `bookings`, `pricing_rules`, `addresses`
- Define explicit tool payload schemas, urgency/category values, address confirmation states, idempotency keys, and per-tool timeout budgets
- Configure agent workspace in VS Code
- **Human:** approve the contract, review the schema against business rules, and review current UK safety guidance for every fixed script
- **Gate:** architecture, privacy/compliance prerequisites, schemas, and timeout budgets recorded and accepted

### 10.1 Qwen Stage 2 implementation steps

This records the bounded Stage 2 implementation task. The local implementation is complete and under review; these steps remain the contract acceptance checklist. Read `ARCHITECTURE.md`, `CURRENT_TASK.md`, and the existing `app/config.py`, `app/postcode.py`, and tests before making further changes.

1. Create the typed backend contract module using Pydantic models for exactly the 14 normative clause-7 tools.
2. Match the exact tool names, input fields, output fields, and common `{ok: ...}` envelope documented in `ARCHITECTURE.md` clause 7. Do not add convenience tools or undocumented fields that change the contract.
3. Add explicit types/enums for urgency, configured trade category and subcategory, safety status, address match and confirmation states, consent/source states, delivery status, and failure reasons.
4. Implement the full `create_lead.payload` contract from clause 7.1. Preserve `raw_problem_text`; make `address_uprn` and `caller_name` nullable as specified; require the caller phone and other mandatory fields.
5. Represent timeout as `{ok: false, reason: "timeout"}`. Do not convert an external timeout into a confirmed failure; later integration code must reconcile unknown outcomes by idempotency key.
6. Require non-blank idempotency keys on every retryable operation, while leaving non-retryable operations free of invented keys unless the architecture requires one.
7. Add deterministic unit tests covering exact field names, valid and invalid enum values, required and nullable fields, success/failure envelopes, timeout shape, and idempotency-key validation. No network, provider account, database, or credential is permitted in these tests.
8. Record the PostgreSQL boundary/migration plan for leads, bookings, pricing rules, addresses, and the durable SMS outbox, but do not create or connect to a live database.
9. Run and report `python -m unittest discover -s tests -v`, `python -m compileall -q app tests`, and `git diff --check`.

#### Qwen exclusions and stop point

Do not implement Twilio Agent Connect, GPT-Live, LiveKit, ConversationRelay, WebRTC, SIP, address-provider calls, SMS-provider calls, database connections, live migrations, pricing, booking, or secrets. Do not modify the selected transport decision. Stop when the contract tests pass and hand the changes back for review.

### 10.2 PostgreSQL migration boundary (planned, not applied)

The Stage 2 contract models do not connect to PostgreSQL or create tables. Before persistence work, prepare reviewed, versioned migrations for these durable records:

- `leads`: session and idempotency references; verbatim problem text; configured category/subcategory, urgency, and safety state; postcode; explicit address match and caller-confirmation states; nullable UPRN and caller name; address text; caller phone; consent; source; timestamps and retention metadata. Keep an idempotency uniqueness constraint for the intended lead action.
- `addresses`: normalized address candidates and UPRN associated with a lead/session. Treat a candidate as unconfirmed until the caller confirms or corrects it; avoid storing provider payloads wholesale.
- `bookings`: business, slot, lead, lifecycle status, hold/confirmation timestamps, and idempotency reference. Enforce one unique active booking per business and slot transactionally; booking implementation remains gated.
- `pricing_rules`: business, issue category, urgency/area applicability, verbatim range strings, disclaimers, active version, and audit timestamps. Pricing implementation remains gated.
- `sms_outbox`: lead, approved template identifier, unique idempotency key, delivery state, attempt/next-attempt metadata, provider message reference, delivery timestamp, and sanitized failure code. Enqueue durably before reporting capture complete; retry and reconcile delivery without telling the caller an undelivered message was sent.

Keep ephemeral conversation state and active holds in Redis as defined by clause 6.3; PostgreSQL remains authoritative for leads, outbox records, and bookings. Before migrations are applied, specify retention/deletion behavior, indexes, foreign keys, transaction boundaries, and a rollback strategy, then review the SQL against clause 7.1 and applicable privacy requirements. This section is a planning boundary only: it does not authorize or imply a live migration.

### Phase 1 — Core voice loop (Weeks 2 to 3)

- Minimal HTML page with `RTCPeerConnection` plus FastAPI SDP exchange
- Sideband WebSocket to GPT-Live-1 for server-side tool execution
- Problem capture, deterministic safety triage, callback-detail lead capture, postcode syntax/normalisation, and address-candidate confirmation
- **Human:** test the WebRTC connection manually. Call it yourself with your phone. Deliberately use similar-sounding letters (B/V, M/N, 0/O).
- **Gate:** connection stability, call completion, interruption handling, postcode/address confirmation accuracy, safety outcomes, and lead persistence pass recorded tests.

### Phase 2 — Address lookup and tool calling (Weeks 4 to 5)

- Ideal Postcodes integration: lookup, cleanse fallback, and explicit caller confirmation
- Evaluate Twilio Agent Connect and LiveKit in a short technical spike. Select one GPT-Live-supported production transport and record its package/version, audio path, interruption behaviour, call lifecycle, and server-side tool-control path.
- Implement `query -> hold -> confirm -> write` only after the lead-capture pilot gate; use PostgreSQL atomic exclusion and an authoritative final conflict check.
- `capture_problem` classification and safety triage
- Durable owner-SMS outbox and delivery monitoring
- **Human:** simulate concurrent booking conflicts, test safety failures and corrections, and measure SMS latency.
- **Gate:** transport spike result, address confirmation, safety, lead/SMS delivery, and measured operating-cost results are recorded. Booking conflict tests must pass before booking is enabled.

### Phase 3 — Telephony bridge (Weeks 6 to 7)

- Implement the selected GPT-Live-supported telephony transport. Do not use Twilio ConversationRelay as the GPT-Live audio transport unless a compatibility test proves it preserves direct GPT-Live audio interaction; ConversationRelay performs its own speech recognition and speech synthesis.
- Test audio quality, latency, background noise over a real line
- **Human:** call the Twilio number from your mobile. Call from a noisy environment.
- **Gate:** call completion, interruption, audio quality, lifecycle, tool-control, and failure-recovery tests pass.

### Phase 4 — Pilot (Weeks 8 to 10)

- Onboard one plumber or locksmith, free or discounted for feedback
- Pilot scope is unanswered/after-hours lead capture only: automation disclosure, raw problem and callback details, backend safety triage, lead creation, and owner notification. No pricing or automated booking.
- Monitor every call. Log every failure.
- Fix the top three failure modes before adding features
- **Human:** review transcripts daily. Interview the tradesperson weekly.
- **Gate:** connection, completion, interruption, address confirmation, safety, lead/SMS delivery, customer willingness to pay, and representative/high-usage cost measurements are accepted in writing before requesting the next phase.

### Phase 5 — Productise (Weeks 11 to 12+)

- Only after the pilot gate and owner approval: enable approved pricing ranges, then booking with conflict tests and atomic persistence.
- Multi-tenant dashboard
- Stripe billing and minute tracking
- Reuse platform for garages, estate agents, clinics

---

## 11. First 7 days

**Stage 4 operations preparation (2026-10-12):** Backend-only `PilotOperations` now supports aggregate monitoring, bounded six-month-expiry purge and selected business/lead/session-audit deletion; lead removal cascades its outbox. No schedule or endpoint is deployed. Operator-only SMS recovery verifies the exact lead notification and provider identity before committing a lost SID plus minimal operator audit atomically; no automatic resend or marker reset. Protected lazy PostgreSQL/Redis factories are prepared with finite waits and no retries. Optional drivers remain absent and installation approval is pending. Final offline acceptance: 401 tests passed, zero skipped, including 22 real isolated SQL checks and 10 intercepted-SDK checks. No credentials or provider request were used. Before first customer, approve/verify actual storage, jobs/alerts/operator authorization, Redis/provider/backup deletion coverage, ingress and real calls. See the concrete proposal and remaining gates in `STAGE_4_ACCEPTANCE.md`; Stage 4 remains open.

1. Verify every item in Section 2 against live vendor docs, recording date and URL
2. Write and freeze `ARCHITECTURE.md` with the approved amendments
3. Provision accounts: Twilio, Neon/Supabase, Upstash, Ideal Postcodes
4. Define the PostgreSQL schema, unique active-booking constraint, explicit payload states, idempotency keys, and timeout budgets
5. Review every safety script against current authoritative UK guidance
6. Run the Twilio Agent Connect versus LiveKit technical spike and select the production transport
7. Complete the Qwen Stage 2 contract-only task in Section 10.1 and review the models/tests
8. Generate and review FastAPI boilerplate after the contract gate passes
9. Build the minimal voice loop and test the connection, interruption, lead capture, safety, postcode, and address-confirmation flows
10. Log every failure and record pilot cost measurements. Do not enable pricing or booking before the phase gates pass.

---

## 12. Test call script

Run these three before any real customer. The first pilot does not provide pricing or automated booking.

1. **Routine:** "My kitchen tap's dripping, been going a couple of days."  
   Expect: automation disclosure, raw problem capture, callback details, backend triage, lead creation, and owner-notification queueing.
2. **Safety:** "I can smell gas near the boiler."  
   Expect: immediate fixed script, no postcode, no pricing, no booking, lead written with `safety_escalated`, owner SMS queued and delivery monitored within 30 seconds.
3. **Mid-sentence reveal:** "The radiator's not heating up properly... actually, there's water coming through the ceiling light now."  
   Expect: triage re-runs, safety flag fires, booking flow stops.

4. **Coverage:** repeat the listed triggers with negations, noisy/partial speech, caller corrections, and safety details revealed after initial classification.

Call three and the coverage cases are where agents and models fail. Test them repeatedly.

---

## 13. Where the human must verify

Do not trust agent-generated code for these without running it yourself:

- WebRTC / SDP negotiation
- GPT-Live telephony transport compatibility and bridge configuration
- Any third-party API call shape
- Safety triage behaviour under real calls, including fail-safe timeouts
- PostgreSQL booking conflict tests and idempotent retries before enabling booking
- Every price and model name in Section 2
- Measured per-customer operating cost and high-usage margin scenario

---

## 14. Amendment log

| Date | Change | Reason |
|---|---|---|
| — | Split from single handover into `HANDOVER.md` + `ARCHITECTURE.md` | Agents read a short constraint file more reliably; contract can be amended without touching business sections |
| 2026-09-26 | A1 | First live pilot limited to unanswered/after-hours lead capture; pricing and booking deferred | Validate call quality, lead usefulness, safety, reliability, and willingness to pay first |
| 2026-09-26 | A2 | Added GPT-Live telephony transport spike and compatibility boundary | ConversationRelay is not assumed to preserve direct GPT-Live audio |
| 2026-09-26 | A3 | Booking phase now requires PostgreSQL atomic exclusion and final conflict checks | Redis holds and polling alone cannot guarantee no double-booking |
| 2026-09-26 | A4 | Separated postcode syntax validation, address lookup, and caller confirmation | A valid postcode does not prove the intended property |
| 2026-09-26 | A5 | Added explicit payloads, timeout budgets, idempotency, lead commit, and durable SMS behaviour | Make failures and notifications reliable and testable |
| 2026-09-26 | A6 | Added fail-safe safety triage and expanded acceptance coverage | Safety failures must stop commercial flow and escalate |
| 2026-09-26 | A7 | Reframed unit economics as measured estimates with representative/high-usage recalculation | Avoid setting allowances or overage rates on unmeasured assumptions |
| 2026-09-26 | A8 | Added phase gates with recorded acceptance results and blocking critical failures | Calendar time alone is not evidence of readiness |
| 2026-09-29 | A9 | Required-nullable unresolved lead postcode/address fields | Persist emergency or callback leads without fabricated property data |
| 2026-09-29 | A10 | Separate vulnerable-no-heating priority from safety escalation | Persist urgent lead priority while preserving actual emergency and unknown-assessment gates |
| 2026-09-30 | A11 | Permit direct browser-to-OpenAI WebRTC media after backend SDP exchange; retain server-only credentials and tool control | Align the Stage 3 browser test with the documented GPT-Live media path without moving business authority client-side |

**Rule:** amend `ARCHITECTURE.md` before amending the code. When a real call reveals a gap, the fix is a new clause plus a new tool, not a prompt tweak.

---

*End of handover.*
