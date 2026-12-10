// VoiceOps browser client: record voice, send to the API, show the confirmation card.
const $ = (id) => document.getElementById(id);
const sessionId = crypto.randomUUID();
let pending = null;

$("userName").value = localStorage.getItem("voiceops-name") || "";
$("userName").addEventListener("change", (e) => localStorage.setItem("voiceops-name", e.target.value));
const userName = () => $("userName").value.trim() || "Technician";

function addMessage(text, who) {
  const div = document.createElement("div");
  div.className = `msg ${who}`;
  div.textContent = text;
  $("messages").append(div);
  div.scrollIntoView({ behavior: "smooth" });
}

function speak(text) {
  if (!("speechSynthesis" in window) || !text) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-IN"; // reads both English and Hinglish reasonably well
  speechSynthesis.cancel();
  speechSynthesis.speak(u);
}

function showPending(action) {
  pending = action;
  $("pending").classList.toggle("hidden", !action);
  if (action) $("pendingSummary").textContent = action.summary;
}

function handleResponse(data) {
  if (data.transcript) addMessage(data.transcript, "user");
  addMessage(data.reply, "bot");
  speak(data.reply);
  showPending(data.pending_action);
}

async function post(url, body) {
  const res = await fetch(url, body instanceof FormData
    ? { method: "POST", body }
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
  return res.json();
}

$("textForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("textInput").value.trim();
  if (!text) return;
  $("textInput").value = "";
  try {
    handleResponse(await post("/api/chat", { session_id: sessionId, text, user_name: userName() }));
  } catch (err) { addMessage(err.message, "system"); }
});

async function decide(kind) {
  if (!pending) return;
  try {
    const r = await post(`/api/actions/${pending.action_id}/${kind}`,
      { session_id: sessionId, user_name: userName() });
    addMessage(r.message, "system");
    speak(r.message);
    showPending(null);
  } catch (err) { addMessage(err.message, "system"); }
}
$("confirmBtn").onclick = () => decide("confirm");
$("cancelBtn").onclick = () => decide("cancel");

// ---- Voice: record with MediaRecorder, convert to 16 kHz mono WAV, upload.
let recorder = null;
let chunks = [];

$("micBtn").onclick = async () => {
  if (recorder && recorder.state === "recording") { recorder.stop(); return; }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recorder = new MediaRecorder(stream);
    chunks = [];
    recorder.ondataavailable = (e) => chunks.push(e.data);
    recorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      $("micBtn").classList.remove("recording");
      const wav = await toWav(new Blob(chunks, { type: recorder.mimeType }));
      const form = new FormData();
      form.append("audio", wav, "voice.wav");
      form.append("session_id", sessionId);
      form.append("user_name", userName());
      addMessage("Listening…", "system");
      try { handleResponse(await post("/api/voice", form)); }
      catch (err) { addMessage(err.message, "system"); }
    };
    recorder.start();
    $("micBtn").classList.add("recording");
  } catch (err) { addMessage(`Microphone error: ${err.message}`, "system"); }
};

async function toWav(blob) {
  const rate = 16000;
  const decoded = await new AudioContext().decodeAudioData(await blob.arrayBuffer());
  const offline = new OfflineAudioContext(1, Math.ceil(decoded.duration * rate), rate);
  const src = offline.createBufferSource();
  src.buffer = decoded;
  src.connect(offline.destination);
  src.start();
  const samples = (await offline.startRendering()).getChannelData(0);
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const str = (o, s) => [...s].forEach((c, i) => view.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); str(8, "WAVE");
  str(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
  view.setUint16(22, 1, true); view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  str(36, "data"); view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true));
  return new Blob([view], { type: "audio/wav" });
}

// ---- Audit view
document.querySelectorAll(".tab").forEach((btn) => {
  btn.onclick = () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("hidden", v.id !== btn.dataset.view));
    if (btn.dataset.view === "audit") loadAudit();
  };
});

async function loadAudit() {
  const [stats, rows] = await Promise.all([
    fetch("/api/stats").then((r) => r.json()),
    fetch("/api/audit").then((r) => r.json()),
  ]);
  const labels = { confirmed_today: "Confirmed today", blocked_today: "Blocked by policy",
    open_tickets: "Open tickets", escalated_open: "Escalated" };
  $("kpis").replaceChildren(...Object.entries(stats).map(([k, v]) => {
    const d = document.createElement("div");
    d.className = "kpi";
    d.innerHTML = `<b>${v}</b><span class="muted">${labels[k] || k}</span>`;
    return d;
  }));
  $("auditRows").replaceChildren(...rows.map((r) => {
    const tr = document.createElement("tr");
    [new Date(r.ts).toLocaleTimeString(), r.actor, r.event, r.tool, r.sop_chunk_ids.join(", ")]
      .forEach((t) => { const td = document.createElement("td"); td.textContent = t; tr.append(td); });
    tr.onclick = () => {
      $("auditDetail").classList.remove("hidden");
      $("auditDetail").textContent = JSON.stringify(r, null, 2);
    };
    return tr;
  }));
}
