// Layer: local browser-media contract tests (ARCHITECTURE.md clause 9/A11).
import test from "node:test";
import assert from "node:assert/strict";
import { BrowserAudio } from "../app/browser_audio.mjs";

class Emitter {
  constructor() { this.listeners = new Map(); }
  addEventListener(name, callback) {
    if (!this.listeners.has(name)) this.listeners.set(name, new Set());
    this.listeners.get(name).add(callback);
  }
  removeEventListener(name, callback) { this.listeners.get(name)?.delete(callback); }
  emit(name, value = {}) { for (const callback of this.listeners.get(name) ?? []) callback(value); }
}

function fixture({ exchange = async () => ({ session: { id: "live_1" }, transport: { sdp: "answer" } }) } = {}) {
  const events = [];
  const channel = Object.assign(new Emitter(), {
    readyState: "open", sent: [], send(value) { this.sent.push(JSON.parse(value)); },
    close() { this.readyState = "closed"; this.emit("close"); },
  });
  const peer = Object.assign(new Emitter(), {
    iceGatheringState: "complete", connectionState: "connected", localDescription: null,
    added: [], remote: null, closed: false,
    addTrack(track) { this.added.push(track); },
    createDataChannel(label) { assert.equal(label, "oai-events"); return channel; },
    async createOffer() { return { type: "offer", sdp: "offer" }; },
    async setLocalDescription(value) { this.localDescription = value; },
    async setRemoteDescription(value) { this.remote = value; },
    close() { this.closed = true; },
  });
  const track = { stopped: false, stop() { this.stopped = true; } };
  const microphone = { getAudioTracks: () => [track], getTracks: () => [track] };
  const audio = new BrowserAudio({
    peerFactory: () => peer, getMicrophone: async () => microphone, exchange,
    onEvent: (event) => events.push(event),
  });
  const receive = (event) => channel.emit("message", { data: JSON.stringify(event) });
  return { audio, peer, channel, track, events, receive };
}

test("SDP exchange, trusted session identity, close and cleanup", async () => {
  let offer;
  const f = fixture({ exchange: async (sdp) => {
    offer = sdp;
    return { session: { id: "live_1" }, transport: { sdp: "answer" } };
  } });
  await f.audio.start();
  assert.equal(offer, "offer");
  assert.equal(f.peer.remote.sdp, "answer");
  assert.equal(f.audio.state, "connecting");
  assert.deepEqual(f.channel.sent, []);
  f.receive({ type: "session.started", session: { id: "live_1" } });
  assert.equal(f.audio.state, "active");
  assert.equal(f.audio.close(), true);
  assert.deepEqual(f.channel.sent, [{ type: "session.close" }]);
  f.receive({ type: "session.closed", usage: { seconds: 4 } });
  assert.equal(f.audio.state, "closed");
  assert.equal(f.track.stopped, true);
  assert.equal(f.peer.closed, true);
});

test("rejects mismatched session and never sends delegated tool calls", async () => {
  const f = fixture();
  await f.audio.start();
  f.receive({ type: "session.started", session: { id: "wrong" } });
  assert.equal(f.audio.state, "failed");
  assert.deepEqual(f.channel.sent, []);
});

test("delegation events are ignored and disconnect fails closed", async () => {
  const f = fixture();
  await f.audio.start();
  f.receive({ type: "session.started", session: { id: "live_1" } });
  f.receive({ type: "response.event", event: { type: "response.output_item.done" } });
  assert.equal(f.events.length, 1);
  assert.deepEqual(f.channel.sent, []);
  f.channel.close();
  assert.equal(f.audio.state, "failed");
  assert.equal(f.track.stopped, true);
});

test("failed exchange releases microphone and does not claim a session", async () => {
  const f = fixture({ exchange: async () => { throw new Error("backend unavailable"); } });
  await assert.rejects(f.audio.start(), /backend unavailable/);
  assert.equal(f.audio.state, "failed");
  assert.equal(f.track.stopped, true);
  assert.equal(f.audio.close(), false);
});

test("ICE timeout fails without contacting session exchange", async () => {
  let exchanges = 0;
  const f = fixture({ exchange: async () => { exchanges++; throw new Error("unexpected"); } });
  f.peer.iceGatheringState = "gathering";
  const timers = new Map();
  f.audio.clock = {
    setTimeout(fn) { const id = timers.size + 1; timers.set(id, fn); return id; },
    clearTimeout(id) { timers.delete(id); },
  };
  const pending = f.audio.start();
  await new Promise((resolve) => setImmediate(resolve));
  for (const timer of timers.values()) timer();
  await assert.rejects(pending, /ICE gathering timed out/);
  assert.equal(exchanges, 0);
  assert.equal(f.audio.state, "failed");
});

test("close timeout reports incomplete finalization", async () => {
  const f = fixture();
  let timeout;
  f.audio.clock = {
    setTimeout(fn) { timeout = fn; return 1; },
    clearTimeout() {},
  };
  await f.audio.start();
  f.receive({ type: "session.started", session: { id: "live_1" } });
  assert.equal(f.audio.close(), true);
  timeout();
  assert.equal(f.audio.state, "failed");
  assert.equal(f.events.at(-1).reason, "Session close timed out");
});
