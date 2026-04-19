const state = {
  mode: "live",
  apiBase: defaultApiBase(),
  userId: "",
  promptPacks: [],
  session: null,
  prompts: [],
  promptIndex: 0,
  recordings: [],
  progress: null,
  voiceProfile: null,
  adapterStatus: null,
  job: null,
  trainingResult: null,
  inference: null,
  queueStats: null,
  events: [],
};

const el = {};
for (const node of document.querySelectorAll("[id]")) {
  el[node.id] = node;
}

init();

function init() {
  el.apiBaseInput.value = state.apiBase;
  const params = new URLSearchParams(window.location.search);
  if (params.has("user_id")) {
    state.userId = params.get("user_id") || "";
    el.userIdInput.value = state.userId;
  }

  el.loadLiveButton.addEventListener("click", () => loadLiveStatus());
  el.replayInput.addEventListener("change", handleReplayFolder);
  el.startSessionButton.addEventListener("click", startSession);
  el.nextBatchButton.addEventListener("click", nextBatch);
  el.uploadClipButton.addEventListener("click", uploadCurrentClip);
  el.uploadBatchButton.addEventListener("click", uploadBatchClips);
  el.advancePromptButton.addEventListener("click", advancePrompt);
  el.runJobButton.addEventListener("click", runOpenJob);
  el.refreshJobButton.addEventListener("click", refreshOpenJob);
  el.runInferenceButton.addEventListener("click", runInference);
  el.clearLogButton.addEventListener("click", () => {
    state.events = [];
    render();
  });

  loadPromptPacks();
  addEvent("Console ready", "Load live status or select a replay run folder.");
  render();
}

function defaultApiBase() {
  if (window.location.protocol === "file:") {
    return "http://127.0.0.1:8000";
  }
  return window.location.origin;
}

function getApiBase() {
  return (el.apiBaseInput.value || state.apiBase || "").replace(/\/+$/, "");
}

function getUserId() {
  return (el.userIdInput.value || state.userId || "").trim();
}

function addEvent(title, detail = "", tone = "neutral") {
  state.events.unshift({
    title,
    detail,
    tone,
    at: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
  });
  state.events = state.events.slice(0, 12);
}

function setMode(mode) {
  state.mode = mode;
  el.modePill.textContent = mode === "replay" ? "Replay mode" : "Live mode";
}

async function apiFetch(path, options = {}) {
  const response = await fetch(`${getApiBase()}${path}`, options);
  const text = await response.text();
  const body = parseMaybeJson(text);
  if (!response.ok) {
    const detail = body && typeof body === "object" && "detail" in body ? body.detail : text;
    throw new Error(`${response.status} ${detail || response.statusText}`);
  }
  return body;
}

async function safeApi(path, options = {}) {
  try {
    return await apiFetch(path, options);
  } catch (error) {
    addEvent("API request failed", `${path}: ${error.message}`, "bad");
    return null;
  }
}

async function loadPromptPacks() {
  const packs = await safeApi("/enrollment/packs");
  if (packs) {
    state.promptPacks = packs;
    renderPackSelect();
  }
}

async function loadLiveStatus() {
  const userId = getUserId();
  if (!userId) {
    addEvent("User ID required", "Paste the UUID from the prompt bundle or user record.", "bad");
    render();
    return;
  }

  setMode("live");
  state.apiBase = getApiBase();
  state.userId = userId;
  addEvent("Loading live state", userId);

  const [voiceProfile, adapterStatus, progress, queueStats] = await Promise.all([
    safeApi(`/users/${userId}/voice-profile`),
    safeApi(`/adapters/${userId}/status`),
    safeApi(`/enrollment/${userId}/progress`),
    safeApi("/adapters/queue/stats"),
  ]);

  if (voiceProfile) {
    state.voiceProfile = voiceProfile;
  }
  if (adapterStatus) {
    state.adapterStatus = adapterStatus;
  }
  if (progress) {
    state.progress = progress;
  }
  if (queueStats) {
    state.queueStats = queueStats;
  }

  await refreshOpenJob({ quiet: true });
  render();
}

async function startSession() {
  const userId = getUserId();
  if (!userId) {
    addEvent("User ID required", "Create or load a user before starting a session.", "bad");
    render();
    return;
  }
  setMode("live");
  state.userId = userId;
  const payload = sessionPayload();
  const result = await safeApi(`/enrollment/${userId}/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!result) {
    render();
    return;
  }
  state.session = result.session;
  state.prompts = result.prompts || [];
  state.promptIndex = 0;
  state.recordings = [];
  addEvent("Session started", `${state.prompts.length} prompts loaded.`);
  await loadLiveStatus();
}

async function nextBatch() {
  const userId = getUserId();
  const sessionId = state.session?.id || currentPromptBundleSessionId();
  if (!userId || !sessionId) {
    addEvent("Session required", "Start a live session before requesting the next batch.", "bad");
    render();
    return;
  }
  setMode("live");
  const result = await safeApi(`/enrollment/${userId}/sessions/${sessionId}/next`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(sessionPayload()),
  });
  if (!result) {
    render();
    return;
  }
  state.session = result.session;
  state.prompts = result.prompts || [];
  state.promptIndex = 0;
  addEvent("Next batch loaded", `${state.prompts.length} prompts loaded.`);
  render();
}

function sessionPayload() {
  const promptCount = clampInt(Number(el.promptCountInput.value), 1, 20, 5);
  return {
    prompt_count: promptCount,
    include_templates: false,
    pack_id: el.packSelect.value || null,
  };
}

async function uploadCurrentClip() {
  const file = el.clipInput.files?.[0];
  if (!file) {
    addEvent("Clip required", "Choose one audio file for the current prompt.", "bad");
    render();
    return;
  }
  const prompt = currentPrompt();
  if (!prompt) {
    addEvent("Prompt required", "Start a session or load replay prompts first.", "bad");
    render();
    return;
  }
  await uploadClipForPrompt(file, prompt);
}

async function uploadBatchClips() {
  const files = Array.from(el.batchClipInput.files || []).sort((a, b) =>
    a.name.localeCompare(b.name, undefined, { numeric: true })
  );
  if (!files.length) {
    addEvent("Clips required", "Choose audio clips named in prompt order.", "bad");
    render();
    return;
  }
  if (!state.prompts.length) {
    addEvent("Prompts required", "Start a live session or load a prompt bundle first.", "bad");
    render();
    return;
  }
  const startIndex = state.promptIndex;
  const count = Math.min(files.length, state.prompts.length - startIndex);
  for (let i = 0; i < count; i += 1) {
    await uploadClipForPrompt(files[i], state.prompts[startIndex + i], { advance: false });
  }
  state.promptIndex = Math.min(state.prompts.length - 1, startIndex + count);
  addEvent("Batch upload finished", `${count} clips submitted.`);
  await loadLiveStatus();
}

async function uploadClipForPrompt(file, prompt, options = {}) {
  const userId = getUserId();
  const sessionId = state.session?.id || currentPromptBundleSessionId();
  if (!userId || !sessionId) {
    addEvent("Session required", "Start a live session before uploading clips.", "bad");
    render();
    return null;
  }

  const formData = new FormData();
  formData.append("session_id", sessionId);
  formData.append("prompt_id", prompt.prompt_id || "");
  formData.append("prompt_type", prompt.category || prompt.pack_id || "read_aloud");
  formData.append("prompt_text", prompt.text || "");
  formData.append("device_type", "voice_profile_console");
  formData.append("environment_type", "local_demo");
  formData.append("file", file, file.name);

  const recording = await safeApi(`/enrollment/${userId}/recordings`, {
    method: "POST",
    body: formData,
  });
  if (!recording) {
    render();
    return null;
  }

  state.recordings.push(recording);
  state.recordings = dedupeById(state.recordings);
  state.progress = null;
  state.adapterStatus = null;
  state.job = null;
  state.inference = null;
  if (options.advance !== false) {
    advancePrompt({ quiet: true });
  }
  addEvent(
    recording.accepted_for_training ? "Accepted for training" : "Stored but not accepted",
    recording.rejection_reason || recording.prompt_id || recording.id,
    recording.accepted_for_training ? "good" : "bad"
  );
  await loadLiveStatus();
  return recording;
}

function advancePrompt(options = {}) {
  if (!state.prompts.length) {
    return;
  }
  state.promptIndex = Math.min(state.prompts.length - 1, state.promptIndex + 1);
  if (!options.quiet) {
    addEvent("Prompt advanced", currentPrompt()?.prompt_id || "End of prompt list.");
    render();
  }
}

async function runOpenJob() {
  const jobId = openJobId();
  if (!jobId) {
    addEvent("No open job", "Upload accepted clips until the refresh threshold is reached.", "bad");
    render();
    return;
  }
  setMode("live");
  addEvent("Running job", jobId);
  const job = await safeApi(`/adapters/jobs/${jobId}/run`, { method: "POST" });
  if (job) {
    state.job = job;
    state.trainingResult = job.result_payload || state.trainingResult;
    addEvent("Job run finished", job.status, job.status === "succeeded" ? "good" : "neutral");
  }
  await loadLiveStatus();
}

async function refreshOpenJob(options = {}) {
  const jobId = openJobId();
  if (!jobId) {
    if (!options.quiet) {
      addEvent("No open job", "No queued, running, or retrying adapter job is linked.", "neutral");
      render();
    }
    return;
  }
  const job = await safeApi(`/adapters/jobs/${jobId}`);
  if (job) {
    state.job = job;
    if (job.result_payload && Object.keys(job.result_payload).length) {
      state.trainingResult = job.result_payload;
    }
    if (!options.quiet) {
      addEvent("Job refreshed", job.status);
    }
  }
  if (!options.quiet) {
    render();
  }
}

async function runInference() {
  const userId = getUserId();
  if (!userId) {
    addEvent("User ID required", "Load a user before running inference.", "bad");
    render();
    return;
  }

  const file = el.inferenceFileInput.files?.[0];
  const recordingId = el.recordingIdInput.value.trim();
  let result = null;
  if (file) {
    const formData = new FormData();
    formData.append("file", file, file.name);
    result = await safeApi(`/inference/${userId}/batch`, {
      method: "POST",
      body: formData,
    });
  } else if (recordingId) {
    result = await safeApi(`/inference/${userId}/recordings/${recordingId}`, {
      method: "POST",
    });
  } else {
    addEvent("Inference input required", "Choose a file or paste a stored recording ID.", "bad");
    render();
    return;
  }

  if (result) {
    state.inference = result;
    addEvent(
      result.acoustic_personalization_used ? "Inference used adapter" : "Inference used base path",
      result.transcript || "",
      result.acoustic_personalization_used ? "good" : "neutral"
    );
  }
  render();
}

async function handleReplayFolder(event) {
  const files = Array.from(event.target.files || []);
  if (!files.length) {
    return;
  }
  setMode("replay");
  const parsed = [];
  for (const file of files) {
    if (!file.name.endsWith(".json")) {
      continue;
    }
    try {
      parsed.push({
        name: file.name,
        path: file.webkitRelativePath || file.name,
        json: parseMaybeJson(await file.text()),
      });
    } catch (error) {
      addEvent("Replay file skipped", `${file.name}: ${error.message}`, "bad");
    }
  }

  const byName = (name) => parsed.find((item) => item.name === name)?.json || null;
  const promptBundle = byName("prompt_bundle.json");
  const sessionBundle = byName("session.json");
  const job = byName("job_final.json") || byName("job.json");
  const status = byName("adapter_status_final.json") || byName("adapter_status.json");
  const trainingResult = job?.result_payload || byName("train.json");
  const recordings = parsed
    .filter((item) => /^recording_\d+\.json$/.test(item.name))
    .sort((a, b) => fileNumber(a.name) - fileNumber(b.name))
    .map((item) => item.json)
    .filter(Boolean);

  state.userId = promptBundle?.user_id || job?.user_id || state.userId;
  state.apiBase = promptBundle?.app_url || state.apiBase;
  state.session = sessionBundle?.session || {
    id: promptBundle?.session_id || null,
    user_id: promptBundle?.user_id || null,
    status: "replay",
    current_pack_id: promptBundle?.prompts?.[0]?.pack_id || null,
  };
  state.prompts = promptBundle?.prompts || sessionBundle?.prompts || [];
  state.promptIndex = 0;
  state.recordings = recordings;
  state.progress = byName("progress.json");
  state.voiceProfile = byName("voice_profile.json");
  state.adapterStatus = status;
  state.job = job;
  state.trainingResult = trainingResult;
  state.inference = byName("inference.json");
  state.queueStats = null;
  el.userIdInput.value = state.userId || "";
  el.apiBaseInput.value = state.apiBase || defaultApiBase();
  addEvent("Replay loaded", `${recordings.length} recordings and ${state.prompts.length} prompts.`);
  render();
}

function render() {
  renderPackSelect();
  renderHeader();
  renderSession();
  renderPrompts();
  renderRefresh();
  renderJob();
  renderArtifacts();
  renderInferenceState();
  renderTimeline();
  renderEvents();
}

function renderPackSelect() {
  if (!state.promptPacks.length) {
    return;
  }
  const currentValue = el.packSelect.value;
  el.packSelect.innerHTML = '<option value="">Auto rotation</option>';
  for (const pack of state.promptPacks) {
    const option = document.createElement("option");
    option.value = pack.pack_id;
    option.textContent = `${pack.title} (${pack.prompt_count})`;
    el.packSelect.append(option);
  }
  el.packSelect.value = currentValue;
}

function renderHeader() {
  const status = refreshStatus();
  const payload = adapterPayload();
  const adapterKind = payload.adapter_kind || inferAdapterKind();
  el.statusPill.textContent = status === "unknown" ? "No status loaded" : status;
  el.statusPill.className = `pill ${pillTone(status)}`;
  el.adapterPill.textContent = adapterKind ? `Adapter: ${adapterKind}` : "Adapter unknown";
  el.adapterPill.className = `pill ${adapterKind ? "" : "neutral"}`;
  el.modePill.textContent = state.mode === "replay" ? "Replay mode" : "Live mode";
}

function renderSession() {
  const session = state.session;
  const promptCount = state.prompts.length;
  const accepted = state.recordings.filter((recording) => recording.accepted_for_training).length;
  const rejected = state.recordings.filter((recording) => !recording.accepted_for_training).length;
  el.sessionMeta.textContent = session?.id
    ? `Session ${session.id} - ${promptCount} prompts - ${accepted} accepted - ${rejected} rejected`
    : "No active session";
  el.promptCountPill.textContent = `${promptCount} prompt${promptCount === 1 ? "" : "s"}`;
}

function renderPrompts() {
  const prompt = currentPrompt();
  el.currentPromptText.textContent = prompt?.text || "Load a live session or replay folder.";
  el.promptMeta.textContent = prompt
    ? `${prompt.prompt_id || "prompt"} - ${prompt.pack_id || "pack"} - ${prompt.category || "category"}`
    : "Prompt metadata will appear here.";

  const latestRecording = state.recordings.at(-1);
  if (!latestRecording) {
    el.lastUploadStatus.textContent = "No clip uploaded in this view.";
    el.lastUploadStatus.className = "callout neutral";
  } else {
    const status = latestRecording.accepted_for_training ? "Accepted for training." : "Needs rerecording.";
    const detail = latestRecording.rejection_reason
      || scoreSummary(latestRecording)
      || latestRecording.prompt_id
      || latestRecording.id;
    el.lastUploadStatus.textContent = `${status} ${detail}`;
    el.lastUploadStatus.className = latestRecording.accepted_for_training
      ? "callout good"
      : "callout bad";
  }

  el.promptList.innerHTML = "";
  for (const [index, item] of state.prompts.entries()) {
    const recording = recordingForPrompt(item.prompt_id);
    const row = document.createElement("li");
    row.className = [
      "prompt-row",
      index === state.promptIndex ? "current" : "",
      recording?.accepted_for_training ? "accepted" : "",
      recording && !recording.accepted_for_training ? "rejected" : "",
    ].filter(Boolean).join(" ");

    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Use";
    button.addEventListener("click", () => {
      state.promptIndex = index;
      addEvent("Prompt selected", item.prompt_id || item.text || "");
      render();
    });

    const title = document.createElement("div");
    title.className = "prompt-title";
    const strong = document.createElement("strong");
    strong.textContent = item.text || "Untitled prompt";
    const meta = document.createElement("span");
    meta.textContent = `${item.prompt_id || "prompt"} - ${item.category || item.pack_id || "read_aloud"}`;
    title.append(strong, meta);

    const status = document.createElement("span");
    status.className = `pill ${recording?.accepted_for_training ? "" : "neutral"}`;
    status.textContent = recording
      ? recording.accepted_for_training ? "accepted" : "rejected"
      : "waiting";

    row.append(button, title, status);
    el.promptList.append(row);
  }
}

function renderRefresh() {
  const status = state.adapterStatus || {};
  const thresholds = status.thresholds || {};
  setMeter(
    "newClipsValue",
    "newClipsBar",
    status.accepted_since_last_adapter_refresh || 0,
    thresholds.min_new_accepted_recordings || 0,
    "int"
  );
  setMeter(
    "newSecondsValue",
    "newSecondsBar",
    status.accepted_audio_seconds_since_last_adapter_refresh || 0,
    thresholds.min_new_accepted_audio_seconds || 0,
    "seconds"
  );
  setMeter(
    "totalClipsValue",
    "totalClipsBar",
    status.total_accepted_recordings || fallbackTotalAcceptedClips(),
    thresholds.min_total_accepted_recordings || 0,
    "int"
  );
  setMeter(
    "totalSecondsValue",
    "totalSecondsBar",
    status.total_accepted_audio_seconds || fallbackTotalAcceptedSeconds(),
    thresholds.min_total_accepted_audio_seconds || 0,
    "seconds"
  );

  const statusText = refreshStatus();
  el.refreshStatus.textContent = statusText;
  el.openJobId.textContent = status.job_id || "none";
  el.activeAdapterVersion.textContent =
    status.active_adapter_version || state.voiceProfile?.active_adapter_version || "none";
  el.publishedAdapterVersion.textContent =
    status.published_adapter_version || state.voiceProfile?.published_adapter_version || "none";
  el.autoEnqueuePill.textContent = status.auto_enqueue_adapter_training === undefined
    ? "Auto enqueue unknown"
    : `Auto enqueue: ${yesNo(status.auto_enqueue_adapter_training)}`;
  el.autoEnqueuePill.className = `pill ${
    status.auto_enqueue_adapter_training ? "" : "neutral"
  }`;
}

function renderJob() {
  const job = state.job || {};
  const payload = adapterPayload();
  el.jobId.textContent = job.id || "none";
  el.jobStatus.textContent = job.status || "none";
  el.jobStatusPill.textContent = job.status || "No job";
  el.jobStatusPill.className = `pill ${pillTone(job.status || "unknown")}`;
  el.jobRetries.textContent = `${job.retry_count || 0} / ${job.max_attempts || 0}`;
  el.datasetSnapshot.textContent =
    job.dataset_snapshot_version || payload.dataset_snapshot_version || "none";
  el.trainMinutes.textContent = payload.train_minutes === undefined
    ? "unknown"
    : fmtNumber(payload.train_minutes, 3);
  el.publishResult.textContent = payload.published === undefined ? "unknown" : yesNo(payload.published);
  el.jobError.textContent = job.error_message || "No job error.";
  el.jobError.className = job.error_message ? "callout bad" : "callout neutral";
}

function renderArtifacts() {
  const payload = adapterPayload();
  const artifactKind = payload.adapter_kind || inferAdapterKind() || "unknown";
  el.artifactKindPill.textContent = artifactKind;
  el.artifactKindPill.className = `pill ${artifactKind === "unknown" ? "neutral" : ""}`;

  const entries = [
    ["adapter version", payload.adapter_version || state.adapterStatus?.active_adapter_version],
    ["acoustic training status", payload.acoustic_training_status],
    ["adapter_metadata.json", payload.adapter_uri],
    ["adapter_config.json", payload.adapter_config_uri],
    ["adapter_weights.pt", payload.adapter_weights_uri],
    ["phrase_set.json", payload.phrase_set_uri],
    ["evaluation_report.json", payload.evaluation_report_uri],
    ["acoustic_training_report.json", payload.acoustic_training_report_uri],
    ["legacy acoustic_model.nemo", payload.acoustic_model_uri],
    ["adapter name", payload.adapter_name],
    ["trainable parameters", payload.adapter_trainable_parameter_count || payload.trainable_parameter_count],
    ["artifact size", payload.adapter_artifact_size_bytes],
  ];

  el.artifactList.innerHTML = "";
  for (const [label, value] of entries) {
    const item = document.createElement("div");
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = value === undefined || value === null || value === "" ? "not present" : String(value);
    item.append(dt, dd);
    el.artifactList.append(item);
  }
}

function renderInferenceState() {
  const result = state.inference || {};
  const usingAdapter = result.acoustic_personalization_used === true && result.fallback_used !== true;
  el.adapterUsePill.textContent = state.inference
    ? `Using trained adapter: ${yesNo(usingAdapter)}`
    : "Not checked";
  el.adapterUsePill.className = `pill ${
    !state.inference ? "neutral" : usingAdapter ? "" : "warning"
  }`;
  el.acousticUsed.textContent =
    result.acoustic_personalization_used === undefined
      ? "unknown"
      : yesNo(result.acoustic_personalization_used);
  el.phraseUsed.textContent =
    result.personalization_applied === undefined ? "unknown" : yesNo(result.personalization_applied);
  el.fallbackUsed.textContent =
    result.fallback_used === undefined ? "unknown" : yesNo(result.fallback_used);
  el.inferenceAdapterVersion.textContent = result.adapter_version || "none";
  el.transcriptText.textContent = result.transcript || "No inference result loaded.";

  const firstAccepted = state.recordings.find((recording) => recording.accepted_for_training);
  if (firstAccepted && !el.recordingIdInput.value) {
    el.recordingIdInput.value = firstAccepted.id;
  }
}

function renderTimeline() {
  const status = refreshStatus();
  const job = state.job || {};
  const payload = adapterPayload();
  const inference = state.inference || {};
  const steps = [
    ["Prompt shown", state.prompts.length > 0, "Prompt batch loaded"],
    ["Clip uploaded", state.recordings.length > 0, `${state.recordings.length} clip records loaded`],
    [
      "QA accepted",
      state.recordings.some((recording) => recording.accepted_for_training),
      `${state.recordings.filter((recording) => recording.accepted_for_training).length} accepted clips`,
    ],
    ["Threshold reached", thresholdReached() || Boolean(openJobId()), status],
    [
      "Training job queued",
      Boolean(openJobId() || job.id || state.adapterStatus?.published_adapter_version),
      job.status || "No open job",
    ],
    [
      "Adapter trained",
      job.status === "succeeded"
        || payload.acoustic_training_status === "completed"
        || status === "published",
      payload.acoustic_training_status || "not complete",
    ],
    ["Adapter published", Boolean(payload.published || state.adapterStatus?.published_adapter_version), "publish gate"],
    [
      "Inference uses adapter",
      inference.acoustic_personalization_used === true && inference.fallback_used !== true,
      inference.transcript || "not checked",
    ],
  ];

  el.pipelineTimeline.innerHTML = "";
  for (const [index, step] of steps.entries()) {
    const [label, done, detail] = step;
    const item = document.createElement("li");
    item.className = timelineTone(done, status, index, steps);
    const strong = document.createElement("strong");
    strong.textContent = label;
    const span = document.createElement("span");
    span.textContent = detail || "waiting";
    item.append(strong, span);
    el.pipelineTimeline.append(item);
  }

  if (state.queueStats) {
    el.queueStats.textContent = `Queue ${state.queueStats.queue_name || "adapter"}: ${
      state.queueStats.queue_depth ?? "unknown"
    } waiting`;
  } else {
    el.queueStats.textContent = "Queue stats not loaded";
  }
}

function renderEvents() {
  el.eventLog.innerHTML = "";
  if (!state.events.length) {
    const item = document.createElement("li");
    item.textContent = "No events yet.";
    el.eventLog.append(item);
    return;
  }
  for (const event of state.events) {
    const item = document.createElement("li");
    item.className = event.tone === "bad" ? "bad" : event.tone === "good" ? "good" : "";
    const title = document.createElement("strong");
    title.textContent = `${event.at} ${event.title}`;
    const detail = document.createElement("span");
    detail.textContent = event.detail ? ` - ${event.detail}` : "";
    item.append(title, detail);
    el.eventLog.append(item);
  }
}

function currentPrompt() {
  return state.prompts[state.promptIndex] || null;
}

function currentPromptBundleSessionId() {
  return state.session?.id || null;
}

function recordingForPrompt(promptId) {
  if (!promptId) {
    return null;
  }
  return state.recordings.find((recording) => recording.prompt_id === promptId) || null;
}

function adapterPayload() {
  if (state.job?.result_payload && Object.keys(state.job.result_payload).length) {
    return state.job.result_payload;
  }
  return state.trainingResult || {};
}

function inferAdapterKind() {
  const payload = adapterPayload();
  if (payload.adapter_weights_uri) {
    return "nemo_linear_adapter";
  }
  if (payload.acoustic_model_uri) {
    return "legacy_full_model_nemo";
  }
  if (state.voiceProfile?.active_adapter_version || state.adapterStatus?.active_adapter_version) {
    return "active_adapter";
  }
  return "";
}

function refreshStatus() {
  return state.adapterStatus?.status || state.voiceProfile?.training_status || "unknown";
}

function openJobId() {
  return state.adapterStatus?.job_id || state.job?.id || null;
}

function thresholdReached() {
  const status = state.adapterStatus || {};
  const thresholds = status.thresholds || {};
  if (["queued", "training", "published", "blocked", "failed"].includes(refreshStatus())) {
    return true;
  }
  return (
    (status.total_accepted_recordings || 0) >= (thresholds.min_total_accepted_recordings || Infinity)
    && (status.total_accepted_audio_seconds || 0) >= (thresholds.min_total_accepted_audio_seconds || Infinity)
    && (status.accepted_since_last_adapter_refresh || 0) >= (thresholds.min_new_accepted_recordings || Infinity)
    && (status.accepted_audio_seconds_since_last_adapter_refresh || 0)
      >= (thresholds.min_new_accepted_audio_seconds || Infinity)
  );
}

function fallbackTotalAcceptedClips() {
  return state.progress?.accepted_recordings
    || state.recordings.filter((recording) => recording.accepted_for_training).length;
}

function fallbackTotalAcceptedSeconds() {
  return state.recordings
    .filter((recording) => recording.accepted_for_training)
    .reduce((total, recording) => total + Number(recording.duration_seconds || 0), 0);
}

function setMeter(valueId, barId, rawValue, rawTarget, kind) {
  const value = Number(rawValue || 0);
  const target = Number(rawTarget || 0);
  const valueText = kind === "seconds" ? fmtNumber(value, 1) : String(Math.round(value));
  const targetText = kind === "seconds" ? fmtNumber(target, 1) : String(Math.round(target));
  el[valueId].textContent = `${valueText} / ${targetText}`;
  el[barId].style.width = `${target > 0 ? Math.min(100, (value / target) * 100) : 0}%`;
}

function scoreSummary(recording) {
  const parts = [];
  if (recording.quality_score !== null && recording.quality_score !== undefined) {
    parts.push(`quality ${fmtNumber(recording.quality_score, 2)}`);
  }
  if (recording.prompt_match_score !== null && recording.prompt_match_score !== undefined) {
    parts.push(`prompt match ${fmtNumber(recording.prompt_match_score, 2)}`);
  }
  if (recording.duration_seconds !== null && recording.duration_seconds !== undefined) {
    parts.push(`${fmtNumber(recording.duration_seconds, 1)} sec`);
  }
  return parts.join(" - ");
}

function timelineTone(done, status, index, steps) {
  if (done) {
    return "done";
  }
  if (status === "failed" || status === "blocked") {
    return "blocked";
  }
  const firstMissingIndex = steps.findIndex((step) => !step[1]);
  return index === firstMissingIndex ? "active" : "";
}

function pillTone(status) {
  if (!status || status === "unknown" || status === "collecting_data") {
    return "neutral";
  }
  if (["failed", "dead_letter", "blocked"].includes(status)) {
    return "danger";
  }
  if (["retrying", "queued", "pending", "running", "training"].includes(status)) {
    return "warning";
  }
  return "";
}

function yesNo(value) {
  return value ? "Yes" : "No";
}

function fmtNumber(value, digits) {
  const number = Number(value);
  if (!Number.isFinite(number)) {
    return "0";
  }
  return number.toFixed(digits);
}

function clampInt(value, min, max, fallback) {
  if (!Number.isFinite(value)) {
    return fallback;
  }
  return Math.max(min, Math.min(max, Math.round(value)));
}

function fileNumber(name) {
  const match = name.match(/recording_(\d+)\.json$/);
  return match ? Number(match[1]) : 0;
}

function dedupeById(items) {
  const seen = new Set();
  const result = [];
  for (const item of items) {
    if (!item.id || seen.has(item.id)) {
      continue;
    }
    seen.add(item.id);
    result.push(item);
  }
  return result;
}

function parseMaybeJson(text) {
  if (!text) {
    return null;
  }
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}
