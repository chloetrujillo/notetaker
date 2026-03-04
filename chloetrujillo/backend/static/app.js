const tabs = document.querySelectorAll(".tab");
const panels = document.querySelectorAll(".panel");

tabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    tabs.forEach((t) => t.classList.remove("active"));
    panels.forEach((p) => p.classList.remove("active"));
    tab.classList.add("active");
    document.getElementById(tab.dataset.tab).classList.add("active");
  });
});

const uploadForm = document.getElementById("upload-form");
const uploadStatus = document.getElementById("upload-status");
const recordingList = document.getElementById("recording-list");
const turnsTitle = document.getElementById("turns-title");
const turnsView = document.getElementById("turns-view");
const refreshBtn = document.getElementById("refresh-recordings");
const draftForm = document.getElementById("draft-form");
const draftStatus = document.getElementById("draft-status");
const draftView = document.getElementById("draft-view");

async function api(path, options = {}) {
  const res = await fetch(path, options);
  const payload = await res.json();
  if (!res.ok) {
    throw new Error(payload.detail || "Request failed");
  }
  return payload;
}

function renderTurn(turn) {
  const concepts = (turn.key_concepts || [])
    .map((c) => `<span class="concept">${c}</span>`)
    .join("");
  return `
    <article class="turn">
      <div class="meta">#${turn.turn_index} • ${turn.speaker_label} • ${turn.time_label}</div>
      <div><strong>Transcript:</strong> ${turn.verbatim_text}</div>
      <div class="summary"><strong>Summary:</strong> ${turn.turn_summary}</div>
      <div class="concepts">${concepts || "<span class='source'>No key concepts</span>"}</div>
    </article>
  `;
}

async function loadRecordings() {
  const data = await api("/api/recordings");
  recordingList.innerHTML = "";

  if (!data.recordings.length) {
    recordingList.innerHTML = "<li class='source'>No recordings yet.</li>";
    return;
  }

  data.recordings.forEach((rec) => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.textContent = `#${rec.id} ${rec.title} (${rec.status})`;
    btn.addEventListener("click", () => loadTurns(rec.id, rec.title));
    li.appendChild(btn);
    recordingList.appendChild(li);
  });
}

async function loadTurns(recordingId, title) {
  const data = await api(`/api/recordings/${recordingId}`);
  turnsTitle.textContent = `${title} - Turn Notes`;
  turnsView.innerHTML = data.turns.map(renderTurn).join("");
  if (!data.turns.length) {
    turnsView.innerHTML = "<p class='source'>No turns generated for this recording.</p>";
  }
}

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  uploadStatus.textContent = "Uploading and processing...";
  const formData = new FormData(uploadForm);
  try {
    const data = await api("/api/recordings/upload", {
      method: "POST",
      body: formData,
    });
    uploadStatus.textContent = `Processed successfully. Recording #${data.recording_id}`;
    uploadForm.reset();
    await loadRecordings();
  } catch (error) {
    uploadStatus.textContent = error.message;
  }
});

refreshBtn.addEventListener("click", async () => {
  await loadRecordings();
});

draftForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  draftStatus.textContent = "Generating draft blocks with Gemma...";
  const formData = new FormData(draftForm);
  try {
    const data = await api("/api/drafts/generate", {
      method: "POST",
      body: formData,
    });
    draftStatus.textContent = `Draft created: #${data.draft_id}`;
    const draftData = await api(`/api/drafts/${data.draft_id}`);
    const blocks = draftData.draft.blocks || [];
    draftView.innerHTML = blocks
      .map(
        (block, idx) => `
        <div class="draft-block">
          <div><strong>Block ${idx + 1}</strong></div>
          <div>${block.content}</div>
          <div class="source">Sources: ${JSON.stringify(block.source_turn_refs)}</div>
        </div>
      `
      )
      .join("");
    if (!blocks.length) {
      draftView.innerHTML = "<p class='source'>No blocks generated.</p>";
    }
  } catch (error) {
    draftStatus.textContent = error.message;
  }
});

loadRecordings().catch((err) => {
  console.error(err);
});
