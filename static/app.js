// Voice Collector frontend.
const $ = (s) => document.querySelector(s);
const fmtSec = (n) => `${n.toFixed(1)}s`;
const fmtTime = (ts) => new Date(ts * 1000).toLocaleString();

// --- Tabs ---
document.querySelectorAll(".tab").forEach((t) => {
  t.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((x) => x.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((x) => x.classList.remove("active"));
    t.classList.add("active");
    $("#tab-" + t.dataset.tab).classList.add("active");
    if (t.dataset.tab === "library" || t.dataset.tab === "speak") refreshVoices();
  });
});

// --- Recorder ---
let mediaRecorder = null;
let recChunks = [];
let recBlob = null;
let recStart = 0;
let recTimer = null;
let pickedFile = null;

const recBtn = $("#rec-btn");
const recTime = $("#rec-time");
const recPreview = $("#rec-preview");
const fileInput = $("#file-input");
const saveBtn = $("#save-btn");

function setSavable(yes) {
  saveBtn.disabled = !yes;
}

recBtn.addEventListener("click", async () => {
  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recChunks = [];
    const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";
    mediaRecorder = new MediaRecorder(stream, { mimeType: mime });
    mediaRecorder.ondataavailable = (e) => e.data.size && recChunks.push(e.data);
    mediaRecorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      clearInterval(recTimer);
      recBtn.classList.remove("recording");
      recBtn.textContent = "● Record";
      recBlob = new Blob(recChunks, { type: mime });
      pickedFile = null;
      const url = URL.createObjectURL(recBlob);
      recPreview.src = url;
      recPreview.hidden = false;
      const dur = (Date.now() - recStart) / 1000;
      recTime.textContent = fmtSec(dur);
      setSavable(true);
    };
    mediaRecorder.start();
    recStart = Date.now();
    recBtn.classList.add("recording");
    recBtn.textContent = "■ Stop";
    recTimer = setInterval(() => {
      recTime.textContent = fmtSec((Date.now() - recStart) / 1000);
    }, 100);
  } catch (e) {
    showMsg("collect-msg", "Mic permission denied: " + e.message, "err");
  }
});

fileInput.addEventListener("change", () => {
  const f = fileInput.files[0];
  if (!f) return;
  pickedFile = f;
  recBlob = null;
  const url = URL.createObjectURL(f);
  recPreview.src = url;
  recPreview.hidden = false;
  recTime.textContent = `(${(f.size / 1024).toFixed(0)} KB)`;
  setSavable(true);
});

$("#voice-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!recBlob && !pickedFile) return;
  const fd = new FormData();
  const file = pickedFile || new File([recBlob], "rec.webm", { type: recBlob.type });
  fd.append("audio", file);
  fd.append("name", $("#v-name").value);
  fd.append("language", $("#v-language").value);
  fd.append("transcript", $("#v-transcript").value);
  saveBtn.disabled = true;
  showMsg("collect-msg", "Saving…", "info");
  try {
    const r = await fetch("/api/voices", { method: "POST", body: fd });
    if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
    const v = await r.json();
    showMsg("collect-msg", `Saved “${v.name}” (${fmtSec(v.duration_sec)}).`, "ok");
    // reset
    $("#voice-form").reset();
    recPreview.hidden = true;
    recPreview.removeAttribute("src");
    recTime.textContent = "0.0s";
    recBlob = null;
    pickedFile = null;
    fileInput.value = "";
    refreshVoices();
  } catch (err) {
    showMsg("collect-msg", "Failed: " + err.message, "err");
  } finally {
    saveBtn.disabled = false;
  }
});

// --- Library ---
async function refreshVoices() {
  const r = await fetch("/api/voices");
  const voices = await r.json();
  $("#voice-count").textContent = voices.length;
  const list = $("#voice-list");
  const sel = $("#tts-voice");
  // Preserve selection
  const cur = sel.value;
  sel.innerHTML = '<option value="">— Auto voice (no clone) —</option>';
  voices.forEach((v) => {
    const opt = document.createElement("option");
    opt.value = v.id;
    opt.textContent = `${v.name} (${v.language}, ${fmtSec(v.duration_sec)})`;
    sel.appendChild(opt);
  });
  sel.value = cur;

  if (voices.length === 0) {
    list.innerHTML = '<li class="empty">No voices yet. Add one in the Collect tab.</li>';
    return;
  }
  list.innerHTML = "";
  voices.forEach((v) => {
    const li = document.createElement("li");
    li.className = "voice-item";
    li.innerHTML = `
      <div class="meta">
        <div class="name">${escapeHtml(v.name)}</div>
        <div class="info">${escapeHtml(v.language)} · ${fmtSec(v.duration_sec)} · ${fmtTime(v.created_at)}</div>
        ${v.transcript ? `<div class="transcript">“${escapeHtml(v.transcript)}”</div>` : ""}
      </div>
      <div class="actions">
        <button class="use" data-id="${v.id}">Use ▶</button>
        <button class="danger" data-del="${v.id}">Delete</button>
      </div>
      <audio controls preload="none" src="/api/voices/${v.id}/sample"></audio>
    `;
    list.appendChild(li);
  });
  list.querySelectorAll("[data-del]").forEach((b) =>
    b.addEventListener("click", async () => {
      if (!confirm("Delete this voice?")) return;
      await fetch("/api/voices/" + b.dataset.del, { method: "DELETE" });
      refreshVoices();
    })
  );
  list.querySelectorAll("[data-id]").forEach((b) =>
    b.addEventListener("click", () => {
      sel.value = b.dataset.id;
      document.querySelector('.tab[data-tab="speak"]').click();
      $("#tts-text").focus();
    })
  );
}

// --- Speak ---
$("#tts-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = {
    text: $("#tts-text").value,
    voice_id: $("#tts-voice").value || null,
    instruct: $("#tts-instruct").value || null,
  };
  const btn = $("#speak-btn");
  btn.disabled = true;
  btn.textContent = "Generating…";
  showMsg("speak-msg", "Synthesizing… (first run may take 30–60s)", "info");
  $("#speak-audio").hidden = true;
  try {
    const r = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
    const data = await r.json();
    const audio = $("#speak-audio");
    audio.src = data.url;
    audio.hidden = false;
    audio.play().catch(() => {});
    showMsg("speak-msg",
      `Done — ${data.voice_name ? "voice: " + data.voice_name : "auto voice"}.`,
      "ok");
  } catch (err) {
    showMsg("speak-msg", "Failed: " + err.message, "err");
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate";
  }
});

// --- Status polling ---
async function refreshStatus() {
  try {
    const r = await fetch("/api/status");
    const s = await r.json();
    const bar = $("#status-bar");
    const txt = $("#status-text");
    bar.classList.remove("idle", "loading", "ready", "error");
    bar.classList.add(s.status);
    let label = s.status;
    if (s.status === "ready") label = `ready (${s.device}, ${s.dtype})`;
    if (s.status === "loading") label = "loading model…";
    if (s.status === "error") label = "error: " + (s.error || "");
    if (s.status === "idle") label = "idle (loads on first use)";
    txt.textContent = label;
  } catch {
    /* ignore */
  }
}

// --- Helpers ---
function showMsg(id, text, kind) {
  const el = document.getElementById(id);
  el.className = "msg " + (kind || "");
  el.textContent = text;
}
function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

// --- Init ---
refreshVoices();
refreshStatus();
setInterval(refreshStatus, 4000);
