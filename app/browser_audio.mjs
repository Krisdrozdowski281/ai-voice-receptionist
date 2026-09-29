// Layer: browser media adapter. Implements ARCHITECTURE.md clauses 9 and 10 (A11).
// No credentials, tool calls, business decisions, or provider session creation live here.
// The injected exchange must be supplied by an authenticated backend integration.

export class BrowserAudio {
  constructor({ peerFactory, getMicrophone, exchange, onAudio = () => {}, onEvent = () => {}, clock = globalThis }) {
    this.peerFactory = peerFactory;
    this.getMicrophone = getMicrophone;
    this.exchange = exchange;
    this.onAudio = onAudio;
    this.onEvent = onEvent;
    this.clock = clock;
    this.state = "idle";
    this.peer = null;
    this.channel = null;
    this.microphone = null;
    this.sessionId = null;
    this.closeTimer = null;
  }

  async start() {
    if (this.state !== "idle") throw new Error("Connection already started");
    this.state = "connecting";
    try {
      this.peer = this.peerFactory();
      this.peer.addEventListener("track", (event) => this.onAudio(event.track));
      this.microphone = await this.getMicrophone();
      for (const track of this.microphone.getAudioTracks()) this.peer.addTrack(track, this.microphone);
      this.channel = this.peer.createDataChannel("oai-events");
      this.channel.addEventListener("message", ({ data }) => this.#receive(data));
      this.channel.addEventListener("close", () => {
        if (this.state !== "closed") this.#fail("Event channel closed before session.closed");
      });
      this.peer.addEventListener("connectionstatechange", () => {
        if (this.peer.connectionState === "failed" || this.peer.connectionState === "disconnected") {
          this.#fail("WebRTC connection lost");
        }
      });
      const offer = await this.peer.createOffer();
      await this.peer.setLocalDescription(offer);
      await this.#gatherIce();
      const sdp = this.peer.localDescription?.sdp;
      if (!sdp) throw new Error("Missing local SDP offer");
      const result = await this.exchange(sdp);
      if (this.state !== "connecting") throw new Error("Connection closed during exchange");
      if (typeof result?.session?.id !== "string" || !result.session.id ||
          typeof result?.transport?.sdp !== "string" || !result.transport.sdp) {
        throw new Error("Invalid session answer");
      }
      this.sessionId = result.session.id;
      await this.peer.setRemoteDescription({ type: "answer", sdp: result.transport.sdp });
      if (this.state !== "connecting") throw new Error("Connection closed during negotiation");
      // The backend's SDP exchange starts the session; do not send session.start.
    } catch (error) {
      this.#fail("Connection failed");
      throw error;
    }
  }

  async #gatherIce() {
    if (this.peer.iceGatheringState === "complete") return;
    await new Promise((resolve, reject) => {
      const timeout = this.clock.setTimeout(() => {
        this.peer.removeEventListener("icegatheringstatechange", onChange);
        reject(new Error("ICE gathering timed out"));
      }, 10_000);
      const onChange = () => {
        if (this.peer.iceGatheringState !== "complete") return;
        this.clock.clearTimeout(timeout);
        this.peer.removeEventListener("icegatheringstatechange", onChange);
        resolve();
      };
      this.peer.addEventListener("icegatheringstatechange", onChange);
      onChange();
    });
  }

  #receive(raw) {
    let event;
    try { event = JSON.parse(raw); } catch { this.#fail("Invalid session event"); return; }
    if (!event || typeof event !== "object") { this.#fail("Invalid session event"); return; }
    if (event.type === "session.started") {
      if (this.state !== "connecting" || event.session?.id !== this.sessionId) {
        this.#fail("Unexpected session identity");
        return;
      }
      this.state = "active";
    } else if (event.type === "session.closed") {
      this.state = "closed";
      this.onEvent(event);
      this.#cleanup();
      return;
    }
    // Delegated work is sideband-only. Do not expose its payload to browser callbacks.
    if (this.state === "active" && event.type !== "response.event") this.onEvent(event);
  }

  close() {
    if (this.state !== "active" || this.channel?.readyState !== "open") return false;
    this.state = "closing";
    this.channel.send(JSON.stringify({ type: "session.close" }));
    this.closeTimer = this.clock.setTimeout(() => this.#fail("Session close timed out"), 5_000);
    return true;
  }

  #fail(reason) {
    if (this.state === "closed" || this.state === "failed") return;
    this.state = "failed";
    this.onEvent({ type: "local.failure", reason });
    this.#cleanup();
  }

  #cleanup() {
    if (this.closeTimer !== null) this.clock.clearTimeout(this.closeTimer);
    this.closeTimer = null;
    this.microphone?.getTracks().forEach((track) => track.stop());
    this.channel?.close();
    this.peer?.close();
  }
}
