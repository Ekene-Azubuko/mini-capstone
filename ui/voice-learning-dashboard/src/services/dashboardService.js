export const API_BASE_URL = trimTrailingSlash(
  import.meta.env.VITE_API_BASE_URL || "/api"
);

export async function signup(payload) {
  return fetchJson(`${API_BASE_URL}/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function login(payload) {
  return fetchJson(`${API_BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function loadDashboardSnapshot(userId) {
  return fetchJson(`${API_BASE_URL}/dashboard/${userId}`);
}

export async function uploadEnrollmentRecording({
  userId,
  sessionId,
  prompt,
  file,
  deviceType = "browser_microphone",
  environmentType = "quiet_room",
}) {
  const uploadFile = await convertBlobToWav(file);
  const formData = new FormData();
  formData.append("session_id", sessionId);
  formData.append("prompt_id", prompt.prompt_id);
  formData.append("prompt_type", "scripted");
  formData.append("prompt_text", prompt.text);
  formData.append("device_type", deviceType);
  formData.append("environment_type", environmentType);
  formData.append("human_transcript", prompt.text);
  formData.append("file", uploadFile, `voice-sample-${Date.now()}.wav`);

  return fetchJson(`${API_BASE_URL}/enrollment/${userId}/recordings`, {
    method: "POST",
    body: formData,
  });
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail || response.statusText;
    throw new Error(`${response.status} ${detail}`);
  }
  return body;
}

function trimTrailingSlash(value) {
  return value.replace(/\/+$/, "");
}

async function convertBlobToWav(blob) {
  if (blob?.type?.includes("wav")) {
    return blob;
  }

  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) {
    throw new Error("This browser cannot prepare the recording for upload.");
  }
  const audioContext = new AudioContextClass();
  try {
    const arrayBuffer = await blob.arrayBuffer();
    const audioBuffer = await audioContext.decodeAudioData(arrayBuffer);
    return encodeWav(audioBuffer);
  } finally {
    await audioContext.close();
  }
}

function encodeWav(audioBuffer) {
  const channelData = mixToMono(audioBuffer);
  const sampleRate = audioBuffer.sampleRate;
  const dataLength = channelData.length * 2;
  const buffer = new ArrayBuffer(44 + dataLength);
  const view = new DataView(buffer);

  writeString(view, 0, "RIFF");
  view.setUint32(4, 36 + dataLength, true);
  writeString(view, 8, "WAVE");
  writeString(view, 12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(view, 36, "data");
  view.setUint32(40, dataLength, true);

  let offset = 44;
  for (let index = 0; index < channelData.length; index += 1) {
    const sample = Math.max(-1, Math.min(1, channelData[index]));
    view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
    offset += 2;
  }

  return new Blob([view], { type: "audio/wav" });
}

function mixToMono(audioBuffer) {
  const output = new Float32Array(audioBuffer.length);
  for (let channel = 0; channel < audioBuffer.numberOfChannels; channel += 1) {
    const input = audioBuffer.getChannelData(channel);
    for (let index = 0; index < input.length; index += 1) {
      output[index] += input[index] / audioBuffer.numberOfChannels;
    }
  }
  return output;
}

function writeString(view, offset, value) {
  for (let index = 0; index < value.length; index += 1) {
    view.setUint8(offset + index, value.charCodeAt(index));
  }
}
