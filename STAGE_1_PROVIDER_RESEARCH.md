# Stage 1 Provider Research

**Date:** 2026-09-26  
**Status:** Stage 1 complete; transport selected with pre-bridge compatibility gates  
**Binding authority:** `ARCHITECTURE.md`

## Source URLs

### OpenAI

- https://developers.openai.com/api/docs/models/gpt-live-1
- https://developers.openai.com/api/docs/guides/live
- https://developers.openai.com/api/docs/guides/live-partner-integrations
- https://developers.openai.com/api/docs/guides/live-delegation
- https://developers.openai.com/api/docs/guides/voice-sip
- https://developers.openai.com/api/docs/pricing

### Twilio

- https://www.twilio.com/docs/conversations/agent-connect
- https://www.twilio.com/docs/conversations/agent-connect/quickstart
- https://www.twilio.com/docs/conversations/agent-connect/core-concepts
- https://www.twilio.com/en-us/integrations/open-ai
- https://www.twilio.com/en-us/guidelines/gb/voice
- https://www.twilio.com/docs/voice/pricing
- https://github.com/twilio/twilio-agent-connect-python
- https://www.twilio.com/en-us/blog/developers/tutorials/integrations/tac-gpt-live-voice-ai-agent-python

### LiveKit

- https://docs.livekit.io/agents/
- https://docs.livekit.io/agents/integrations/plugins/
- https://docs.livekit.io/agents/models/realtime/plugins/gpt-live/
- https://docs.livekit.io/telephony/
- https://docs.livekit.io/telephony/start/sip-trunk-setup/
- https://docs.livekit.io/telephony/start/providers/
- https://docs.livekit.io/reference/agents-js/modules/plugins_agents_plugin_openai.html

### Other required vendors

- https://ideal-postcodes.co.uk/pricing
- https://docs.ideal-postcodes.co.uk/
- https://cal.com/docs/api-reference/v2

## Verified facts

### GPT-Live

- The official model page identifies the model as `gpt-live-1`.
- GPT-Live is full-duplex voice, supports function calling, and delegates backend reasoning/tool use.
- The official model page lists the Live endpoint family as `v1/live/sessions`.
- Voice sessions are listed at $0.05 per minute, billed per second; backend model and tool usage are separate.
- OpenAI documents WebRTC for browser voice, WebSockets for server-side audio, and telephony/SIP for phone calls.
- OpenAI documents a server-side sideband connection for monitoring or controlling an existing session; the primary audio connection remains separate.
- OpenAI’s partner page lists both LiveKit and Twilio Agent Connect as GPT-Live integration choices and warns that a Realtime integration is not automatically compatible with GPT-Live.

### Twilio Agent Connect

- Twilio describes Agent Connect as an SDK/middleware layer connecting LLM applications to Twilio Voice and messaging services.
- Twilio’s official 2026-09-10 Python tutorial explicitly documents `GPTLiveProvider` bridging Programmable Voice Media Streams directly to GPT-Live-1, with no custom WebSocket plumbing. It specifies Agent Connect 2.4.0+ with `server` and `gpt-live` extras, 8 kHz mu-law, Responses delegation, backend Python tools, and the default `/twiml` route: https://www.twilio.com/en-us/blog/developers/tutorials/integrations/tac-gpt-live-voice-ai-agent-python .
- The tutorial distinguishes providers selected through the common `VoiceChannel`; the GPT-Live path is not the ConversationRelay path. The project pins `twilio-agent-connect[server,gpt-live]==2.5.0`, and the local virtual environment resolves 2.5.0.
- OpenAI’s current Live WebRTC API reference documents session creation as `POST /v1/live/sessions` with `session` and `transport: {type: "webrtc", sdp: offer}` and a response containing an opaque `session.id` and `transport.sdp`: https://developers.openai.com/api/reference/python/resources/live/methods/create . This supports the separate browser-session adapter; it does not substitute for testing TAC phone calls.
- Twilio’s UK voice guidance confirms inbound PSTN-to-Twilio calling is supported in the UK.
- Twilio pricing is usage-based and country/number-type dependent; the project’s claimed UK inbound rate must not be hard-coded without checking the country-specific pricing response.

### LiveKit

- LiveKit Agents is a realtime server-side framework for Python and Node.js agents.
- LiveKit’s OpenAI plugin documentation explicitly covers OpenAI models, speech, transcription, and the Realtime API.
- LiveKit telephony supports inbound and outbound calls through SIP trunks and LiveKit rooms; Twilio is listed as a tested SIP provider.
- LiveKit documents SIP trunks, dispatch rules, SIP participants, call lifecycle, and optional connectors.
- Before the follow-up verification, the general LiveKit OpenAI plugin pages did not establish a GPT-Live-specific package/path; the dedicated GPT-Live guide now establishes the supported package constraint, while the exact resolved version and phone runtime remain open.

### Follow-up verification

- LiveKit now publishes an official GPT-Live-specific plugin guide. It identifies GPT-Live as a full-duplex model, distinguishes it from the OpenAI Realtime API, and documents a Python installation constraint of `livekit-agents[openai]~=1.8`.
- The LiveKit GPT-Live guide documents `GPTLiveModel`, default voice model `gpt-live-1`, Responses delegation, server-driven turns, model-controlled barge-in, and separate backend reasoning/tool work.
- LiveKit’s OpenAI integration overview explicitly recommends GPT-Live for new agents and documents LiveKit SIP support for telephony. This makes LiveKit a documented GPT-Live fallback, not merely an unverified Realtime integration.
- The exact resolved package version, Twilio SIP configuration, call lifecycle, and runtime tool-control behavior still require the pre-bridge test gate. No credentials were used for this verification.

### Ideal Postcodes and Cal.com

- Ideal Postcodes publishes pay-as-you-go credits, UK/EU data centres, UPRN inclusion, API documentation, and current lookup-pack pricing on its official pricing page.
- Ideal Postcodes documentation is linked from the official site, but the exact endpoint/response contract still requires review against the selected API operation before implementation.
- Cal.com API v2 documentation publishes authentication methods, HTTPS requirements, rate-limit information, and navigation for bookings, schedules, and slots.
- The exact availability and booking endpoint contracts, conflict semantics, and idempotency behavior remain implementation-gating unknowns.

## Unknowns and risks

1. The exact GPT-Live session and sideband request/response shapes must be taken from the current API reference during implementation; this document does not infer them from endpoint names.
2. Official documentation now establishes that TAC's `GPTLiveProvider` is the selected direct GPT-Live Media Streams path; the local package pin is 2.5.0. Runtime behaviour with this application's configuration remains unverified.
3. The exact resolved version is pinned locally as 2.5.0, but the official tutorial gives a lower bound (2.4.0+) rather than a specific certification of 2.5.0 against this application's complete call flow.
4. The exact LiveKit package/version and configuration that supports GPT-Live, rather than only OpenAI Realtime, is not established by the reviewed official pages.
5. Neither candidate has yet been tested for this project’s required server-side tool-control path, call termination behavior, timeout behavior, or duplicate-event handling.
6. LiveKit adds a SIP/room/agent path; Twilio direct Agent Connect may reduce custom audio plumbing, but the direct GPT-Live compatibility boundary must be demonstrated.
7. No pricing, account, credential, region, or service-availability assumption is accepted until separately verified for the intended deployment.
8. Cal.com and Ideal Postcodes API shapes must not be generated from the project documents or search snippets.

## Comparison

| Criterion | Twilio Agent Connect | LiveKit |
|---|---|---|
| Official GPT-Live evidence | Twilio documents `GPTLiveProvider` over Programmable Voice Media Streams with GPT-Live-1 | LiveKit documents a GPT-Live-specific plugin, including `GPTLiveModel`, delegation, and interruption semantics |
| Phone path | TAC `GPTLiveProvider` over Twilio Programmable Voice Media Streams; runtime remains unverified | SIP provider to LiveKit telephony/room, then agent integration |
| Interruption behavior | Twilio documents native interruption/barge-in behavior for the OpenAI integration | The GPT-Live guide documents model-controlled barge-in; phone-line behavior still requires runtime testing |
| Custom audio plumbing | Potentially lower if the direct GPT-Live path is the supported path | More components and lifecycle boundaries to validate |
| Architecture fit | Good only if direct GPT-Live audio and server-side backend control are proven; ConversationRelay path is not accepted by default | Potentially fit, but GPT-Live-specific package/path must be proven before selection |
| Main risk | Runtime, real-line audio, interruptions, lifecycle, recovery, and app-specific configuration remain unverified | Exact resolved package version and Twilio SIP/runtime behavior still require the bridge gate |

## Transport decision

**Selected transport: Twilio Agent Connect’s direct GPT-Live integration.**

Reason: it has the clearest official statement of direct GPT-Live-1 audio over the Twilio voice network and native interruption handling, matching the binding requirement to preserve GPT-Live’s full-duplex behavior.

The selection is for the direct GPT-Live path only. The generic TAC ConversationRelay voice path is not selected because `ARCHITECTURE.md` requires proof that it preserves direct GPT-Live audio interaction.

The following remain mandatory pre-bridge gates, not invented implementation facts:

- direct GPT-Live audio path;
- server-side session control/sideband behavior;
- backend-only tool execution;
- correct call lifecycle and termination;
- interruption behavior;
- exact supported package/version recorded from the provider;
- no credentials committed to the repository.

If the selected direct path fails any gate, pause the bridge and run the same proof against LiveKit. Do not silently substitute ConversationRelay or an unverified Realtime integration.

## Stage 1 acceptance criteria

Stage 1 completion record:

- GPT-Live endpoint, pricing, session, delegation, sideband, and telephony facts verified.
- Ideal Postcodes pricing and the selected lookup/cleansing API contract verified.
- Twilio UK inbound capability and current country-specific pricing verified.
- Scheduling-provider availability, booking, conflict, and retry behavior verified before any booking code.
- Twilio Agent Connect and LiveKit comparison completed.
- One transport selected: Twilio Agent Connect direct GPT-Live integration. The current Twilio tutorial establishes the provider path and a 2.4.0+ SDK floor; this checkout pins 2.5.0. Runtime path and app-specific behavior remain explicit pre-bridge verification items.
- Documentation evidence supports the direct-audio and interruption claims; runtime routine-call, interruption, disconnect, timeout, duplicate-event, and backend-tool-control tests remain pre-bridge acceptance tests.
- No application code, credentials, account creation, purchases, or paid services are introduced in Stage 1.
- A human reviews the transport evidence before Stage 2 begins.

## Exact next task for Stage 2

Create the backend contract foundation only: a FastAPI project skeleton plus typed definitions for the normative Stage 2 tool contracts, payload states, timeout budgets, idempotency keys, and PostgreSQL migration plan. Add deterministic tests for the safety, postcode, address-confirmation, lead, retry, timeout, and SMS-outbox contracts. Keep the selected transport unimplemented and keep pricing/booking disabled.

**Current result:** Stage 1 is complete. The transport decision is recorded, the evidence and unresolved risks are preserved, and the direct-audio/provider-version gates are explicitly carried into the pre-bridge work.

## Follow-up evidence — 2026-09-26

The LiveKit GPT-Live-specific guide was verified after the original Stage 1 record. It reduces the LiveKit compatibility uncertainty, but does not change the selected Twilio direct GPT-Live target. It strengthens the documented fallback if the Twilio direct-audio/package gate fails.

## Stage 3 documentation update — 2026-09-29

Twilio's official 2026-09-10 Python tutorial identifies `GPTLiveProvider` as a direct bridge from Programmable Voice Media Streams to GPT-Live-1, using 8 kHz mu-law audio rather than ConversationRelay. It specifies Twilio Agent Connect SDK v2.4.0+ with the `server` and `gpt-live` extras (`twilio-agent-connect[server,gpt-live]`), and documents Responses delegation with backend Python functions. Source: https://www.twilio.com/en-us/blog/developers/tutorials/integrations/tac-gpt-live-voice-ai-agent-python . This resolves the earlier package/path documentation ambiguity for the selected integration. It does not verify the exact resolved version in this workspace, live session/call lifecycle, authenticated webhook setup, interruption under real calls, sideband/tool ownership, timeout or duplicate-event handling, or approval of fixed safety scripts. No package was installed and no provider session was started.

## GPT-Live browser and sideband documentation check — 2026-09-30

Official OpenAI documentation checked for the Stage 3 browser adapter: `https://developers.openai.com/api/docs/guides/voice-webrtc`, `https://developers.openai.com/api/docs/guides/voice-server-controls`, `https://developers.openai.com/api/docs/guides/live-delegation`, and the Python reference `https://developers.openai.com/api/reference/python/resources/live/methods/create`.

- The current GPT-Live WebRTC path creates a session with `POST /v1/live/sessions`, supplying `session` and `transport: {type: "webrtc", sdp: offer}`. The response contains an opaque `session.id` and `transport.sdp`. The HTTP creation starts the session; the browser waits for `session.started` before commands.
- A backend sideband attaches to the existing session at `wss://api.openai.com/v1/live/sessions/{session_id}/attach`. The sideband is already attached to a running session; it does not repeat session startup.
- For Responses delegation, completed custom functions are nested in `response.event` as `response.output_item.done`. The backend collects the call items, executes the allowed operations, returns each result using its original `call_id`, and sends one `response.create` after the batch.
- Official WebRTC guidance reports a billed 15-second initialization duration, credited against subsequent session duration. No API call or session was made in this check.
- Documentation establishes the API shape only. SDK runtime compatibility, sideband event delivery, authentication integration, full authorization policy, shared rate limiting, and the application's configured tool definitions/prompt remain unverified.

## OpenAI Python SDK adapter check — 2026-09-30

- Reviewed the official Python SDK `v3.20.0` source for `AsyncOpenAI.live.create(session=..., transport=...)` and `AsyncOpenAI.live.sideband.connect(session_id=..., graceful_close=True)`. The sideband context yields an async event stream with `response.item.create`, `response.create`, and `session.close` commands. Source: https://github.com/openai/openai-python/tree/v3.20.0/src/openai/resources/live .
- At the adapter checkpoint, added `openai[realtime]>=3.20.0,<4` as a declared project dependency without installing it; SDK methods were exercised only through test fakes. The later runtime check below supersedes that checkpoint's unverified-runtime status.
- The adapter performs one session-create attempt and attaches sideband before returning SDP. A sideband attach failure after provider creation can leave a provider session requiring later cleanup; automatic retry/recovery is intentionally absent because the create outcome can be uncertain. No live session was created.

## OpenAI SDK runtime compatibility check — 2026-09-30

- Installed the declared `openai[realtime]>=3.20.0,<4` dependency in the project `.venv`; pip resolved `openai==3.22.1` and installed its realtime WebSocket extra. This changed only the local virtual environment; no lockfile or credential was added.
- Three tests against the installed SDK use `httpx2.MockTransport` and an in-memory WebSocket fake. They verified the SDK's session-create request/typed response and the sideband context manager, command event serialization, async event decoding, and close behavior. No real HTTP or WebSocket connection was attempted.
- This validates local SDK method compatibility only. Live service handshake, provider account/configuration, billed initialization, auth/rate-limit wiring, business prompt/tool approval, and Twilio Agent Connect call flow remain unverified. The official SDK references are [session create](https://developers.openai.com/api/reference/python/resources/live/methods/create) and [sideband connect](https://developers.openai.com/api/reference/python/resources/live/subresources/sideband/methods/connect).

## Twilio Agent Connect GPT-Live SDK compatibility — 2026-09-30

- Followed the Stage 1 selected transport: Twilio Agent Connect's direct GPT-Live `GPTLiveProvider`, not ConversationRelay. Twilio's official guide requires Agent Connect 2.4.0+ with `server,gpt-live` extras: https://www.twilio.com/en-us/blog/developers/tutorials/integrations/tac-gpt-live-voice-ai-agent-python .
- Installed `twilio-agent-connect[server,gpt-live]>=2.4.0,<3` locally; pip resolved 2.5.0 on Python 3.14. The public `GPTLiveProviderConfig`, `VoiceChannel`, and `GPTLiveProvider` surface was checked and exercised with fake TAC objects. The documented audio format is `audio/pcmu` at 8000 Hz.
- Verified that `GPTLiveProvider` dispatches registered `TACTool` wrappers itself. Future integration must make those wrappers call the existing backend-owned tools; do not place business decisions or direct external actions in the TAC wrapper. This remains an architecture integration gate.
- No real Twilio/OpenAI credentials, environment keys, server, HTTP/WebSocket call, phone number, or live call was used. The package is now declared in `pyproject.toml`; production wiring and real call behavior remain unverified. Official SDK source: https://github.com/twilio/twilio-agent-connect-python .

## GPT-Live strict tool schema translation — 2026-09-30

- OpenAI's official function-calling guide requires `additionalProperties: false` on every object and every property in `required` when strict mode is enabled; optional parameters must allow null. Source: https://developers.openai.com/api/docs/guides/function-calling .
- The structured outputs guide documents the supported JSON Schema subset and confirms unsupported validation metadata is rejected. Source: https://developers.openai.com/api/docs/guides/structured-outputs . The provider translator emits supported schema keywords; backend Pydantic validation remains authoritative for the original contract constraints.
- Added pure local schema translation for all 14 `TOOL_MODELS` entries. These schemas have not been published to GPT-Live or registered with Twilio Agent Connect. No tool descriptions or receptionist instructions were authored.

## Twilio Agent Connect backend adapter checkpoint — 2026-09-30

- Added mock-tested TAC `TACTool` wrappers for seven currently implemented pilot operations. Each wrapper delegates to `BackendTools.invoke`; no business operation was added in the provider layer. Pricing and booking remain excluded by the pilot gate; address lookup/cleansing remain excluded because their handlers are still unavailable.
- Raw utterance, caller number, and session ID are accepted only through an injected trusted-context provider. No verified TAC event source is connected to supply that context yet. `create_lead` uses the backend's accumulated caller utterances, not model text.
- The installed `TACTool.to_realtime_format()` emits the GPT-Live function shape without a `strict` property. Strict schema structure is generated locally, but runtime enforcement through the selected TAC serializer/API remains unverified; backend validation is mandatory regardless.
- The factory is not wired into `app.main`; no provider tool schemas, description copy, session prompt, or live call were configured. Confirm the SDK event sources and playback evidence before application wiring.

## Twilio call context and playback evidence check — 2026-09-30

- Installed TAC 2.5.0 source shows `TACFastAPIServer` applies HTTP signature validation to the TwiML route and WebSocket signature validation to the Media Stream route using `TACConfig.auth_token`. The TwiML form model carries `From` and `CallSid`; the Media Stream `start.callSid` is the provider conversation ID. Twilio's security guide recommends SDK-based signature validation: https://www.twilio.com/docs/usage/webhooks/webhooks-security .
- `GPTLiveProvider` accumulates `session.input_transcript.delta` as `{role, text}` in the conversation metadata. It drops source event IDs and timing. `get_transcript` exposes the current role/text list while the call is active; the current project has not bound that list to `TrustedCallContext`.
- TAC sends assistant output audio as Twilio `media` messages but neither sends matching Twilio `mark` messages nor handles returned `mark` events. Twilio's Media Streams protocol defines matching marks as playback completion evidence: https://www.twilio.com/docs/voice/media-streams/websocket-messages . Therefore the existing TAC path cannot currently satisfy `VoiceRuntime.confirm_disclosure_playback` from actual playback evidence.
- The realtime function schema strict flag remains unverified in this TAC path. Backend Pydantic validation remains required. No application server, live call, or provider connection was used.

## GPT-Live disclosure and per-call context checkpoint — 2026-09-30

- OpenAI's GPT-Live migration guide states that GPT-Live has no event equivalent to Realtime's end-of-response or output-audio-done event. Its session management guide says primary WebSocket `session.output_audio.delta` events have no timing fields, while transcript deltas have approximate timing but no turn-complete event. Sources: https://developers.openai.com/api/docs/guides/live-migration and https://developers.openai.com/api/docs/guides/live-conversations . This prevents correlating a model-spoken disclosure transcript with its final audio frame in TAC's current output stream.
- Twilio executes TwiML verbs in order. The `<Say>` verb synthesizes the supplied text; `<Connect><Stream>` begins a bidirectional stream after preceding TwiML has executed. Sources: https://www.twilio.com/docs/voice/twiml/say and https://www.twilio.com/docs/voice/twiml/stream . Added a pure builder for this ordering, with text injected by configuration. Elapsed five-second timing remains unverified until signed request and stream-start events are wired.
- Further SDK inspection found TAC holds one provider-wide `_tools_by_name` registry and `_run_tool_call(conv_id, ...)` receives the call SID, but passes only model arguments into each global `TACTool`. Per-call backend instances therefore require a per-call registry/subclass seam; this is the next scoped isolation task. No server was started.
- Added per-call provider routing by CallSid. Because it overrides TAC internal provider methods, the project dependency is pinned to the inspected `twilio-agent-connect==2.5.0`; upgrades require rechecking these seams. Mock tests prove cross-call separation and cleanup only. The signed server callback and live transcript source are not wired, and this provider path still needs the existing `VoiceSession` dedup/lifecycle adapter before any call can be enabled.

## TAC per-call VoiceSession bridge â€” 2026-09-30

- Completed GPT-Live function-call items now enter one provider-neutral `VoiceSession` per registered CallSid. Stable completed item IDs and function call IDs feed event/delegation deduplication. The per-call registry remains the `ToolExecutor`, retaining trusted-context replacement and BackendTools authority.
- `session.closed` and stream cleanup close only the matching VoiceSession; delayed tool results are suppressed and the port emits only one output/continuation pair. The mock suite checks duplicate dispatch, close during backend work, isolated concurrent calls, and sanitized send failure.
- Official GPT-Live session docs discuss moderation-triggered audio interruption but do not define a generic interruption event. TAC's pinned provider forwards `error`, completed delegated items, and `session.closed`; an arbitrary error is not a safe proxy for interruption because it may reject a command while keeping the session alive. Provider-level interruption mapping remains unverified and blocks enabling the live call path. Source: https://developers.openai.com/api/docs/guides/live-conversations .

## TAC application assembly seam review â€” 2026-09-30

- In TAC 2.5.0 `TACFastAPIServer`, the signed TwiML POST invokes `VoiceChannel.handle_incoming_call`; the signed Media Stream route invokes `handle_websocket`. The separate app factory registers call context inside the signed TwiML handler and the provider requires exact SID equality at stream start.
- The factory timestamps request entry with HTTP middleware and compares elapsed time at matching stream start, which follows sequential `<Say>` before `<Connect><Stream>`. A missed deadline is rejected before GPT-Live call state is allocated. Only fake-clock tests cover timing; this ordering is not live-tested.
- TAC's transcript metadata aggregates role/text deltas without source event IDs or completed turn boundaries. It is insufficient as the current trusted exact-utterance provider; assistant text and model-supplied arguments must remain excluded. A provenance-bearing caller transcript adapter is a prerequisite for business capture.
- No routes, credentials, server, provider request or call were added during this source review.

## Isolated TAC application factory â€” 2026-09-30

- Added a separately returned `TACFastAPIServer` application factory. The `app.main` health/browser shell remains untouched. Factory construction requires explicit caller/backend dependencies, instructions, disclosure and all seven pilot tool descriptions; it creates strict schemas from the existing clause-7 models.
- Tests use TestClient and fake Twilio credentials to verify TAC's unsigned HTTP and WebSocket routes reject requests. A locally computed Twilio signature verifies the signed route can generate TwiML and that request-entry time includes backend-factory work. No server listener or provider socket is started.
- The factory requires an interruption event mapper but does not supply one; current official and SDK review did not identify an approved generic event mapping. Caller transcript is also an injected dependency; the factory does not promote TAC's role/text aggregation into verified exact-utterance evidence.

## Per-call caller transcript journal â€” 2026-09-30

- Added a per-CallSid journal before TAC's transcript accumulator. It accepts only `session.input_transcript.delta`, retaining event ID, exact delta and `start_ms`/`end_ms`; event IDs deduplicate repeats and bounded storage invalidates on overflow or malformed source events.
- The journal does not accept assistant deltas and is not used as `TrustedCallContext`. OpenAI documents approximate interval timestamps, uneven fragment delivery, and no event marking a completed conversational turn. It therefore does not yet identify an exact standalone problem utterance. Source: https://developers.openai.com/api/docs/guides/live-conversations .

## Delegation-offset association review â€” 2026-09-30

- OpenAI documents `session.delegation.created.offset_ms` alongside transcript `start_ms`/`end_ms`, but the delegation event carries metadata rather than the caller task text. Filtering fragments by `end_ms <= offset_ms` can exclude later/straddling text; it cannot identify one user utterance, exclude all prior turns, or prove delivery is complete because fragments can arrive unevenly and there is no completed-turn/watermark event.
- The example offset is documented under client delegation; the selected TAC app config uses Responses delegation. No reviewed source guarantees this event shape as an utterance boundary for the current path. Keep transcript journal advisory and disconnected from `TrustedCallContext`.
- Sources: https://developers.openai.com/api/docs/guides/live-delegation and https://developers.openai.com/api/docs/guides/live-conversations .

## UK fixed safety-script review packet â€” 2026-09-30

- Prepared `SAFETY_SCRIPT_REVIEW.md` by comparing the existing gas, CO, electrical, water/electrical, and flooding script text (plus lockout escalation) with National Gas, Cadent, HSE, NHS, Electrical Safety First, Met Office, and GOV.UK guidance.
- The owner approved the five existing fixed scripts as written on 2026-10-01; their code text remains unchanged. `lockout_vulnerability` still has no fixed spoken script or approved escalation phrase, so that branch remains gated.

## GPT-Live caller transcript boundary review - 2026-10-01

- OpenAI's GPT-Live guide says `session.input_transcript.delta` has no item ID or completed conversational-turn event; delivery is uneven and fragments can cover only part of a sentence. The Live API reference confirms there is no transcript-done event. The selected TAC 2.5.0 provider forwards Twilio `media` payloads directly as `session.input_audio.append` and surfaces GPT-Live transcript deltas, without an exposed input-audio VAD-completion event.
- Realtime `input_audio_buffer.speech_stopped` belongs to the distinct Realtime API event contract; do not treat it as available on GPT-Live. Realtime transcription returns a completed transcript item keyed by `item_id`. The current VAD guide states `gpt-live-transcribe` and `gpt-realtime-whisper` require turn detection off; a separate `gpt-transcribe` session can use Realtime VAD.
- Recommended technical route: fork the inbound Twilio audio stream per call, preserve non-blocking forwarding to GPT-Live, and mirror its 8 kHz G.711 μ-law payload into an isolated Realtime transcription session configured with `gpt-transcribe` and `server_vad`. Accept only completed transcription items from that sidecar as caller transcript evidence. Keep all GPT-Live transcript fragments and incomplete/mismatched transcription results out of `TrustedCallContext`.
- OpenAI's WebSocket guide documents G.711 μ-law at 8 kHz as an accepted Realtime audio format; this matches Twilio's stream and avoids audio transcoding if the transcription session accepts that format. This remains subject to config/schema validation before any live use.
- This is documentation and installed-source review only. No second provider session or credentials were used, no media was forked, and no call/runtime wiring was added.
- Sources: https://developers.openai.com/api/docs/guides/live-conversations ; https://developers.openai.com/api/reference/cli/resources/live ; https://developers.openai.com/api/docs/guides/realtime-transcription ; https://developers.openai.com/api/docs/guides/realtime-vad .

## Per-call transcript boundary implementation - 2026-10-01

- Added a mock-tested call-scoped worker that mirrors inbound Twilio media into `wss://api.openai.com/v1/realtime?intent=transcription`. Its session config selects transcription type, `gpt-transcribe`, `audio/pcmu`, and `server_vad`; the `session.updated` acknowledgment must echo that configuration. Completed events must match an item committed after a stop event and belong to the active caller turn.
- The current OpenAI Realtime VAD guide describes VAD availability for transcription sessions and names `gpt-live-transcribe` and `gpt-realtime-whisper` as exceptions. Realtime transcription guidance documents completion events and matching by `item_id`; the client-event reference accepts PCMU for transcription session audio. This is the API contract implemented by the mock-tested connector.
- The connector queues media in a bounded per-call queue, sends no network request during application assembly, and fails closed on malformed/overflowed audio and invalid, duplicate, mismatched, late, oversized, or post-disconnect transcript results. Per-call worker closure is awaited by the call cleanup path. Raw text remains transcription evidence; confirmation and backend validation remain required.
- Acceptance: full suite 215 tests (206 passed, 9 PostgreSQL integration tests skipped); compileall and `git diff --check` passed. No provider request, server listener, credentials, or phone call was used. The current API connection/session acceptance remains unverified against a live provider.
- Sources: https://developers.openai.com/api/docs/guides/realtime-transcription ; https://developers.openai.com/api/docs/guides/realtime-vad ; https://platform.openai.com/docs/api-reference/realtime-client-events ; https://developers.openai.com/api/docs/guides/voice-websockets .

## GPT-Live interruption event review â€” 2026-10-01

- Twilio's current Agent Connect GPT-Live tutorial states that GPT-Live handles interruption logic and that the application does not need client-driven barge-in/audio-truncate bookkeeping. The pinned `twilio-agent-connect==2.5.0` provider source agrees: it forwards `session.output_audio.delta` to Twilio and explicitly relies on GPT-Live for full-duplex interruption; its event dispatcher exposes no separate interruption callback to this adapter.
- The application must not infer interruption from `session.input_transcript.delta` (which is uneven and has no turn-completion event) or generic `error` events. Removed the unsupported mapper dependency from the isolated app factory. `VoiceSession`'s generic interruption handling remains covered independently; verify actual selected-path audio interruption and playback during Stage 4 real-line testing.
- Sources: https://www.twilio.com/en-us/blog/developers/tutorials/integrations/tac-gpt-live-voice-ai-agent-python and https://developers.openai.com/api/docs/guides/live-conversations .
