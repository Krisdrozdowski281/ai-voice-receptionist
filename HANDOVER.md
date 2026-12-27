# UK Trades AI Receptionist

**Project:** AI phone receptionist for UK trades businesses, sold with a website  
**Status:** Stage 4 (offline provider-runtime integration) is accepted as an offline checkpoint; Stage 4 stays open until live acceptance. Pricing and booking are disabled. The module-level app is closed to telephony by default.
**Last updated:** 2026-12-27
**Owner:** [your name]

**Companion files:** `ARCHITECTURE.md` (binding contract, read before writing code), `CURRENT_TASK.md` (active task), `BUILD_PLAN.md` (stage order), `STAGE_4_ACCEPTANCE.md` (gate matrix and proposals), `HANDOVER_CHECKPOINTS.md` (dated acceptance history).

---

## 0. Read this first

### Where the project stands (2026-12-27)

The receptionist is built and tested offline. Real OpenAI voice sessions have run through the browser test. It has never taken a real phone call, and nothing has run against real Twilio, PostgreSQL or Redis services. The owner has decided to drop Twilio, so a replacement phone provider is the main open item.

### Done

| Area | State |
|---|---|
| Stage 1: provider research | Complete. Twilio Agent Connect (TAC) selected, LiveKit documented as the fallback |
| Stage 2: backend | Complete offline. 14 tool contracts, postcode/safety/address logic, lead storage, owner-SMS queue |
| Stage 3: voice loop | Complete offline. Signed inbound calls, automation disclosure first, transcripts, tool calls |
| Stage 4: offline part | Classification, owner SMS, retention/purge, monitoring and lost-SMS recovery accepted 2026-10-12 (`b123d96`) |
| Stage 4: pilot host | One command assembles the whole service (`d30e789`, 2026-11-14). Accepted by the owner 2026-12-21 as an offline checkpoint. Its phone and SMS parts are Twilio-specific |
| Safety scripts | Five scripts plus the lockout wording are owner-approved. Do not alter without owner approval |
| Browser voice test | Works with real calls; the first kept result did not pass. Fixes made 2026-12-27, not yet retested live |
| Voice model | Changed to `gpt-live-1.2` on 2026-12-21 (below). Offline tests only |

Pricing, automated booking and live call transfer are deliberately off for the first pilot.

### Voice model change (2026-12-21)

- The model name now lives in one place, `GPT_LIVE_MODEL` in `app/config.py`, used by both the phone and browser paths. Tests assert the phone path sends `gpt-live-1.2`.
- The change was needed anyway: `gpt-live-1` is deprecated and shuts down on 2027-06-01 ([deprecations](https://developers.openai.com/api/docs/deprecations)).
- Audio price is unchanged at $0.05 per active minute. The model page also lists $0.02 per standby minute and $0.07 per minute with video, which this project does not use ([model page](https://developers.openai.com/api/docs/models/gpt-live-1.2)).
- Real `gpt-live-1.2` sessions work in a browser. Not verified over the phone. OpenAI's SDK accepts the name for WebSocket sessions, but that is not proof the 8 kHz phone audio works through TAC.
- `speech_eagerness` (`low`, `medium`, `high`) is a new optional setting for how quickly the model speaks during a pause. It is not set. Consider `low` if real callers get cut off.
- `ARCHITECTURE.md` now names GPT-Live-1.2 (amendment A12, owner-approved).

### Browser voice test (2026-12-21)

`start-browser-test.cmd` (or `.venv\Scripts\python.exe -m app.browser_test --env-file .env`) opens a page at `http://127.0.0.1:8010/` for the three Section 12 calls. It uses the real voice session, triage and lead code, with leads held in memory only. No database, phone line or text message is involved.

- **Owner-approved limits:** 3 minutes per call and $2 in total. The server enforces both. Options can lower them, not raise them. The $2 is an estimate kept in `.browser-test-spend.json` (git-ignored): $0.05 a minute for voice plus $0.03 a call for text. Also set a limit in the OpenAI account.
- **Text model:** `gpt-6-luna` for delegation and classification, chosen for this test. The pilot models are still undecided.
- **Caller words** come from OpenAI's live transcript, which marks no end of turn. The phone path waits for a completed turn. Treat browser results as test evidence, not proof of phone triage.
- **Safety scripts:** all six owner-approved wordings are allow-listed for this test only.
- **First real calls (2026-12-21):** key, microphone, voice, transcript and tool calls worked on Windows. Three calls were expected; only the "water" result was kept, and it did not pass. The emergency line was never said. Results for "routine" and "gas" are unknown.
- **Saved results:** every call is written to `browser-test-results/` (git-ignored).

Changes after that call (2026-12-27, owner-approved, tested offline only):

- **Safety classifier:** it called an ordinary radiator fault "unknown", which stopped the normal questions. Its instructions now define each status. Anything doubtful must still not be "safe". The fixed emergency rules are unchanged. This also affects the phone path.
- **Added details:** the classifier now sees the caller's earlier words with each new detail. Before, "since Tuesday" was judged alone.
- **Phone number:** the receptionist no longer asks for a number it already has. A different UK number is saved only if its digits appear in the server transcript. The phone path does not use this yet.
- **Confirmation:** the caller is told once that the request is saved.
- **`check-safety-classifier.cmd`:** sends 25 example problems to the classifier three times each. It costs under 1p. A small regression check, not proof of safety.

Problems found and fixed while building it:

- `app/live_sideband.py` needed a response ID that real tool events don't carry, so the first real browser tool call would have failed. The phone path did not have this fault.
- Both paths let the model guess the lead's safety status and category. A wrong guess lost the lead. The backend's own values are now used.
- A slow tool call held back caller transcripts on the browser path. They are now read separately.
- The classifier can now set reasoning effort. Without that, a reasoning model can use up the 300-token reply limit and mark every call unknown. The pilot host does not set it yet.
- The phone path sends its text model no workflow instructions. The browser test's `BACKEND_INSTRUCTIONS` and `DELEGATION_POLICY` are a starting point once proven.

### To do, in order

1. **Run `check-safety-classifier.cmd` (owner).** It must report no missed danger before any more test calls.
2. **Repeat the three browser calls (owner)** with `start-browser-test.cmd`, then fix what they show. Results are saved in `browser-test-results/`.
3. **Choose the replacement phone provider (owner).** Twilio is dropped (owner decision, 2026-12-21). LiveKit is the documented fallback but still needs a phone-number/SIP supplier. OpenAI also documents direct SIP, Telnyx and Bandwidth routes; none has been evaluated here. Check UK numbers, onboarding requirements, price and SMS.
4. **Replace the Twilio parts.** The phone path, call signatures and owner SMS need new adapters. The backend, safety logic, lead storage and voice model carry over. Keep the Twilio code until its replacement passes the same tests. Do not set up a Twilio account.
5. **Add credentials privately** to the ignored `.env`, then run both preflight checks below. The OpenAI key is needed for step 1; the rest depend on step 3, and the Twilio settings will change with the new provider.
6. **Install the storage drivers and test real PostgreSQL and Redis.** Needs approval; neither driver has been exercised.
7. **Set up staging.** Choose a host, apply `app/stage2_schema.sql` then `app/stage4_sms_dispatch.sql`, configure public HTTPS, and confirm forged requests are rejected.
8. **Owner choices before live calls:** backend and classification models, SMS wording and recipient, readable safety scripts, worker schedule, alerts, and SDK telemetry staying disabled.
9. **Three supervised test calls** (Section 12), at most 60 seconds each, with a spend limit. Further noisy-line, correction and disconnect tests follow.
10. **Accept Stage 4 and authorise the pilot (owner).** Stage 5 has not started.

`STAGE_4_ACCEPTANCE.md` lists the evidence each gate needs. Nothing here grants live approval.

### Rebuild the environment

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
$env:TAC_ANALYTICS_DISABLED = "true"
.venv\Scripts\python.exe -m unittest discover -s tests
```

Needs Python 3.11 or newer. Expected result: 459 tests, OK, 22 skipped (the skipped ones need a disposable PostgreSQL container). Keep `twilio-agent-connect` at the pinned 2.5.0; newer releases exist but are untested here.

### Uncommitted files

Leave these alone unless the owner says otherwise; they predate this update: changes to `tools/stage-runner/common.ps1` and `complete-stage.ps1`, plus untracked `.cline/`, `.codex-remote-attachments/` and `grep_arch.py`.

Three rules before you touch anything:

1. **`ARCHITECTURE.md` is binding.** Where any agent's generated code conflicts with it, the contract wins. Where the contract is silent, stop and ask rather than assume.
2. **Everything in Section 2 marked VERIFY must be checked** against live vendor docs before it is hard-coded. Model names, prices, and API shapes in this document come from briefings and may be stale or wrong.
3. **This is a business, not a technical demo.** The unit economics in Section 3 are the reason it works. If a technical decision threatens the margin, the margin wins.

### Local credential preparation

The root `.env.example` lists `OPENAI_API_KEY`, `TWILIO_ACCOUNT_SID`, and `TWILIO_AUTH_TOKEN` with blank values. It also lists the additional installed TAC 2.5.0 inputs: `TWILIO_API_KEY`, `TWILIO_API_SECRET`, `TWILIO_PHONE_NUMBER`, and `TWILIO_VOICE_PUBLIC_DOMAIN`. Create/fill the ignored root `.env` privately; preserve any existing file and never paste values into chat or logs. The optional file is a local source for backend configuration, not a credential verified with either provider.

`app.voice_credentials.load_voice_credentials(environment, env_file=...)` validates these explicit inputs locally. Pass the server's environment mapping deliberately (for example, `os.environ`); supply a file path only when authorized to load that file. Environment entries override file entries, including blanks, which fail validation. No file discovery or variable expansion occurs. The returned credential fields are excluded from repr and serialization; a server-side caller must deliberately access each `SecretStr.get_secret_value()` when building an approved integration.

`app.twilio_voice_config.build_tac_voice_config(credentials, twilio_api_key=..., twilio_api_secret=..., phone_number=..., voice_public_domain=...)` adapts those explicit inputs to `ReceptionistTACConfig`. The installed SDK requires the API key/secret and phone fields even for this inbound voice configuration. The helper validates API key SID/phone formats and a TLS hostname, excludes credentials/phone from repr and serialization, and leaves Orchestrator, Knowledge and transfer unset; Memory remains disabled. It does not read ambient configuration or construct external-service clients. It validates syntax, not ownership, number capability or public reachability.

The protected config can be passed explicitly to `TAC(config)` and then the existing `create_tac_voice_application` and `app.main.create_application` factories. Fake-only tests verify that this path preserves signature rejection, disclosure-first TwiML, and the seven pilot tools. The public voice domain, backend model, explicit backend/transcript adapters and approved per-call script allow-list still belong to the authorized composition caller.

Loading/building configuration does not mount TAC routes, start a server, or authorize a session/call. The module-level `app.main.app` remains closed to telephony. Public ingress signature handling, live provider behavior and real-line tests remain Stage 4 gates. Credentials are intentionally not supplied until the replacement phone provider is chosen.

### Local configuration preflight

When the ignored `.env` has been filled privately, the owner can check its seven required configuration fields from this checkout:

```powershell
.venv\Scripts\python.exe -m app.voice_preflight --env-file .env
```

For server process variables instead, use `--use-environment`. To combine both sources, use `--env-file .env --use-environment`; explicit process entries override the file, including blank entries. Without either flag, the command reads neither source and reports missing inputs. Only the named file is read, without interpolation or process-environment mutation.

The JSON report contains setting names/statuses only, never credentials, phone/domain values, paths or internal errors. It reports all missing fields together; once complete, it reports the first invalid field. `present` does not mean individually validated. Unreadable files return `unavailable` with fields `unchecked`; they do not fall back. Exit 0 means local syntax passed; exit 1 means incomplete/invalid/unavailable input; unsupported/malformed arguments return a fixed error and exit 2. Every report records `live_verification=not_performed`.

This command builds no provider clients, mounts no routes and starts no server/call. Valid syntax does not verify provider credential ownership, phone capabilities, public ingress, backend adapters or production readiness, and grants no live approval.

### Pilot host assembly (offline, 2026-11-14)

The whole pilot process can now be assembled from one explicit settings source. Nothing starts unless an operator runs the serve command, and serving with real credentials answers real calls, so it needs the owner's explicit approval.

Check the full configuration (names and statuses only, never values):

```powershell
.venv\Scripts\python.exe -m app.pilot_host_config --env-file .env
```

It covers the seven voice settings plus `PILOT_BUSINESS_ID`, `PILOT_BUSINESS_NAME`, `PILOT_VOICE_BACKEND_MODEL`, `OWNER_SMS_RECIPIENT`, `OWNER_SMS_SENDER` and the `POSTGRES_*`/`REDIS_*` endpoint settings listed in `.env.example`. Four optional settings stay closed when blank: `PILOT_CLASSIFICATION_MODEL` (no model means assessment stays unknown and normal flow is blocked), `PILOT_APPROVED_SCRIPTS` (comma-separated existing fixed script IDs; blank means no safety script can be read aloud, so list the owner-approved IDs deliberately), and the two CA files (required whenever TLS is on; TLS may be off only for loopback).

Assemble without starting anything (a dry run that reports a fixed status):

```powershell
.venv\Scripts\python.exe -m app.pilot_host --env-file .env
```

`--serve` starts the listener on `127.0.0.1:8000` by default (`--bind-host`, `--port`). `--enable-notifications` runs owner SMS passes and `--enable-operations` runs monitoring snapshots and expired-record purges; both are off unless given. The worker uses the proposed cadence in `STAGE_4_ACCEPTANCE.md` (notifications every 5 seconds with a batch of 25, snapshot every 30 seconds, purge every five minutes with at most ten passes of 100) and logs aggregate counts only.

The pinned Twilio Agent Connect SDK sends usage telemetry keyed by the Twilio account SID to a third-party analytics service unless `TAC_ANALYTICS_DISABLED=true` is set before its first event. The host command sets that switch itself, and `build_pilot_host` refuses to assemble while telemetry is active unless `--allow-sdk-telemetry` / `allow_sdk_telemetry=True` is given deliberately.

Evidence is fake-only: 29 new tests; full suite 430 tests (408 passed, 22 PostgreSQL integration tests skipped without the disposable container). The storage drivers are still not installed, so the dry run reports `storage_driver_unavailable` once the settings are valid. No real setting, driver, connection, listener, call or SMS was exercised.

Dated acceptance records for the runtime, notification, provider-adapter, recovery, WebSocket, lead-flow and operations checkpoints are in `HANDOVER_CHECKPOINTS.md`.

---

## 1. Executive summary

**What:** A full-duplex AI voice agent that answers unanswered or after-hours calls for trades businesses (initially plumbers or locksmiths). The first live pilot discloses that it is automated, captures the caller's raw problem description and callback details, applies backend safety triage, and creates a lead for owner notification. It does not provide pricing or create automated bookings until the lead-capture pilot passes its acceptance criteria and the owner approves the next phase.

**Why it may work commercially:** Current planning estimates put GPT-Live-1.2 voice at roughly $0.05 per minute, but all costs remain estimates until measured in the pilot. The product is intended to sell for £149 to £249 per month. The margin case must be revalidated using actual voice duration, delegated model/tool charges, telephony, number rental, SMS, address lookups, hosting, payment fees, currency conversion, and support time, including a representative month and a high-usage scenario.

**Why now:** GPT-Live-1.2 handles interruptions, background noise, and simultaneous listen and speak without a chained STT-LLM-TTS pipeline. That removes the main reason voice agents felt robotic. The remaining hard problems are transport reliability and scheduling correctness, both solvable engineering, not research.

**What it is not:** Not a companion app. Not a general-purpose assistant. Not a chatbot with a phone number. The first pilot is not a pricing or automated-booking system.

---

## 2. Verification required before build

| Item | Claimed | Action |
|---|---|---|
| GPT-Live-1.2 pricing | $0.05/min active audio, $0.02/min standby | Confirmed on 2026-12-21: https://developers.openai.com/api/docs/models/gpt-live-1.2. Backend model and tool usage billed separately |
| GPT-Live-1.2 endpoint | `POST /v1/live/sessions`, WebRTC transport | VERIFY against API reference |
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
| GPT-Live-1.2 voice (150 min) | ~$7.50 planning estimate |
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

- GPT-Live-1.2 for the voice layer.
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
| VOICE LAYER - GPT-Live-1.2                  |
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
| Voice | GPT-Live-1.2 | Verify endpoint shape |
| Backend delegation model | OpenAI, mid-tier | Classification and ambiguous safety only |
| Telephony | To be chosen | Twilio dropped by owner decision, 2026-12-21; existing adapters are Twilio-specific |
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

**AI coding agents:** Codex and Claude are the only active orchestrators and implementers (see `AGENTS.md`). Qwen, DeepSeek and Gemini are out of the project; this plan was originally authored by DeepSeek 4.1, and earlier work by those tools is historical.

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

### 10.1 Stage 2 contract implementation steps (completed, historical)

This records the bounded Stage 2 task, originally assigned to Qwen. The implementation is complete and accepted; these steps remain the contract acceptance checklist. Read `ARCHITECTURE.md`, `CURRENT_TASK.md`, and the existing `app/config.py`, `app/postcode.py`, and tests before making further changes.

1. Create the typed backend contract module using Pydantic models for exactly the 14 normative clause-7 tools.
2. Match the exact tool names, input fields, output fields, and common `{ok: ...}` envelope documented in `ARCHITECTURE.md` clause 7. Do not add convenience tools or undocumented fields that change the contract.
3. Add explicit types/enums for urgency, configured trade category and subcategory, safety status, address match and confirmation states, consent/source states, delivery status, and failure reasons.
4. Implement the full `create_lead.payload` contract from clause 7.1. Preserve `raw_problem_text`; make `address_uprn` and `caller_name` nullable as specified; require the caller phone and other mandatory fields.
5. Represent timeout as `{ok: false, reason: "timeout"}`. Do not convert an external timeout into a confirmed failure; later integration code must reconcile unknown outcomes by idempotency key.
6. Require non-blank idempotency keys on every retryable operation, while leaving non-retryable operations free of invented keys unless the architecture requires one.
7. Add deterministic unit tests covering exact field names, valid and invalid enum values, required and nullable fields, success/failure envelopes, timeout shape, and idempotency-key validation. No network, provider account, database, or credential is permitted in these tests.
8. Record the PostgreSQL boundary/migration plan for leads, bookings, pricing rules, addresses, and the durable SMS outbox, but do not create or connect to a live database.
9. Run and report `python -m unittest discover -s tests -v`, `python -m compileall -q app tests`, and `git diff --check`.

#### Stage 2 exclusions and stop point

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
- Sideband WebSocket to GPT-Live-1.2 for server-side tool execution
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

**Stage 4 operations preparation:** see `HANDOVER_CHECKPOINTS.md`, `STAGE_4_ACCEPTANCE.md` and `CURRENT_TASK.md`. Stage 4 remains open.

1. Verify every item in Section 2 against live vendor docs, recording date and URL
2. Write and freeze `ARCHITECTURE.md` with the approved amendments
3. Provision accounts: Twilio, Neon/Supabase, Upstash, Ideal Postcodes
4. Define the PostgreSQL schema, unique active-booking constraint, explicit payload states, idempotency keys, and timeout budgets
5. Review every safety script against current authoritative UK guidance
6. Run the Twilio Agent Connect versus LiveKit technical spike and select the production transport
7. Complete the Stage 2 contract-only task in Section 10.1 (done) and review the models/tests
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
| 2026-12-21 | Voice model changed from `gpt-live-1` to `gpt-live-1.2`; Section 0 rewritten as done / to do | Owner request; `gpt-live-1` shuts down on 2027-06-01 |
| 2026-12-21 | Twilio dropped; pilot host `d30e789` accepted; A12 applied | Owner decisions |

**Rule:** amend `ARCHITECTURE.md` before amending the code. When a real call reveals a gap, the fix is a new clause plus a new tool, not a prompt tweak.

---

*End of handover.*
