// Local test page. All decisions, limits and tool calls live on the server.
import { BrowserAudio } from "/browser_audio.mjs";

const $ = (id) => document.getElementById(id);
const headers = { "X-Test-Token": document.querySelector('meta[name="test-token"]').content };
let audio = null;
let starting = false;
let latest = {};

const TOOL_NAMES = {
  capture_problem: "Captured the problem", reassess_safety: "Re-checked safety",
  get_safety_script: "Fetched the safety script", validate_postcode: "Checked the postcode",
  create_lead: "Saved the lead", send_owner_sms: "Queued the owner text",
  escalate_to_human: "Marked for a callback",
};
const scenario = () => document.querySelector('input[name="scenario"]:checked').value;
const setStatus = (text) => { $("status").textContent = text; };
const showProblem = (text) => { $("problem").textContent = text ?? ""; $("problem").hidden = !text; };
const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

// The phone path plays this before the caller speaks, so the test does too.
function speak(text) {
  return new Promise((resolve) => {
    if (!window.speechSynthesis) { resolve(false); return; }
    const speech = new SpeechSynthesisUtterance(text);
    speech.lang = "en-GB";
    const timer = setTimeout(() => { speechSynthesis.cancel(); resolve(false); }, 15000);
    const done = (spoken) => { clearTimeout(timer); resolve(spoken); };
    speech.onend = () => done(true);
    speech.onerror = () => done(false);
    speechSynthesis.cancel();
    speechSynthesis.speak(speech);
  });
}

async function exchange(sdp) {
  const response = await fetch("/browser/session", {
    method: "POST", headers: { ...headers, "Content-Type": "application/json", "X-Test-Scenario": scenario() }, body: JSON.stringify({ sdp }),
  });
  if (!response.ok) throw new Error((await response.json()).detail);
  return response.json();
}

async function start() {
  starting = true;
  showProblem(null);
  let microphone;
  try {
    setStatus("Waiting for your microphone…");
    microphone = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  } catch {
    setStatus("");
    showProblem("The microphone is blocked or missing. Allow it in your browser and try again.");
    starting = false;
    return;
  }
  setStatus(`“${latest.disclosure}”`);
  const spoken = await speak(latest.disclosure);
  audio = new BrowserAudio({
    peerFactory: () => new RTCPeerConnection(),
    getMicrophone: async () => microphone,
    exchange,
    onAudio: (track) => { $("audio").srcObject = new MediaStream([track]); },
    onEvent: (event) => {
      if (event.type === "session.closed" || event.type === "local.failure") audio = null;
      if (event.type === "local.failure") {
        // The server may still hold the session open; make sure it ends.
        fetch("/test/stop", { method: "POST", headers }).catch(() => {});
      }
    },
  });
  setStatus("Connecting…");
  try {
    await audio.start();
    setStatus(spoken ? "Connected. Say your line." : "Connected, but this browser couldn't speak the opening message. Say your line.");
  } catch (error) {
    microphone.getTracks().forEach((track) => track.stop());
    audio = null;
    await refresh();
    setStatus("");
    showProblem(latest.problem ?? error.message);
  } finally {
    starting = false;
    render();
  }
}

async function stop() {
  $("stop").disabled = true;
  setStatus("Ending the call…");
  if (!audio?.close()) await fetch("/test/stop", { method: "POST", headers }).catch(() => {});
}

function render() {
  const live = latest.status === "active" || latest.status === "connecting";
  const busy = live || starting;
  $("start").hidden = live;
  $("start").disabled = busy || !latest.spend?.calls_left;
  $("stop").hidden = !live;
  if (!live) $("stop").disabled = false;
  document.querySelectorAll('input[name="scenario"]').forEach((input) => { input.disabled = busy; });
  if (latest.spend) {
    $("spend").textContent = `Estimated spend $${latest.spend.estimated_usd.toFixed(2)} of $${latest.spend.budget_usd.toFixed(2)}, ${latest.spend.calls_left} calls left`;
    if (!latest.spend.calls_left && !live) setStatus("The spending limit is used up, so no more calls can start.");
  }
  $("time").textContent = latest.elapsed === undefined ? "" : `${clock(latest.elapsed)} of ${clock(latest.limit_seconds)}`;
  if (latest.problem) showProblem(latest.problem);
  if (latest.status === "closed" && !starting) setStatus(latest.saved_as ? `Call ended. Result saved in ${latest.saved_as}` : "Call ended.");

  const list = $("transcript");
  const following = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
  list.replaceChildren(...(latest.transcript ?? []).map(({ speaker, text }) => {
    const row = element("li", undefined, speaker);
    row.append(element("b", speaker === "caller" ? "You" : "Receptionist"), text);
    return row;
  }));
  if (!list.children.length) list.append(element("li", "Nothing said yet.", "empty"));
  if (following) list.scrollTop = list.scrollHeight;

  $("checks").replaceChildren(...(latest.checks ?? []).map(({ label, passed }) => {
    const row = element("li", undefined, live || passed === null ? "" : passed ? "pass" : "fail");
    // Mid-call a missing step may simply not have happened yet.
    row.append(element("b", passed && live ? "So far" : live ? "Not yet" : passed === null ? "Not tested" : passed ? "Pass" : "Fail"), label);
    return row;
  }));
  if (!$("checks").children.length) $("checks").append(element("li", "Results appear during a call.", "empty"));
  $("tools").replaceChildren(...(latest.tools ?? []).map(({ tool, result, ms }) => element("li",
    `${TOOL_NAMES[tool] ?? tool}${result.ok ? "" : ` - failed (${result.reason ?? "timed out"})`}, ${ms} ms`)));
  if (!$("tools").children.length) $("tools").append(element("li", "Nothing yet.", "empty"));
  const lead = latest.leads?.at(-1);
  $("lead").replaceChildren(...(lead ? [
    ["Problem", lead.raw_problem_text], ["Type", `${lead.problem_category}, ${lead.problem_subcategory}`],
    ["Urgency", lead.urgency], ["Safety", lead.safety_status], ["Name", lead.caller_name ?? "not given"],
    ["Postcode", lead.postcode_normalised ?? "not given"], ["Phone", lead.caller_phone === "+447700900123" ? `${lead.caller_phone} (test number)` : lead.caller_phone],
  ].flatMap(([name, value]) => [element("dt", name), element("dd", value)]) : [element("dd", "None yet.", "empty")]));
  $("copy").hidden = live || !latest.transcript?.length;
}

async function refresh() {
  try {
    const response = await fetch("/test/state", { headers });
    if (!response.ok) throw new Error();
    latest = await response.json();
    render();
  } catch {
    showProblem("The local test server isn't responding. Restart it, then reload this page.");
    $("start").disabled = true;
  }
}

$("start").addEventListener("click", start);
$("stop").addEventListener("click", stop);
$("copy").addEventListener("click", async () => {
  const { disclosure, ...result } = latest;
  await navigator.clipboard.writeText(JSON.stringify(result, null, 2));
  $("copy").textContent = "Copied";
  setTimeout(() => { $("copy").textContent = "Copy result"; }, 2000);
});
await refresh();
setInterval(refresh, 700);
