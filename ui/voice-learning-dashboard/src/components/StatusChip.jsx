const toneByStatus = {
  accepted: "success",
  published: "success",
  succeeded: "success",
  active: "success",
  queued: "attention",
  pending: "attention",
  retrying: "attention",
  training: "info",
  running: "info",
  collecting_data: "neutral",
  blocked: "danger",
  failed: "danger",
  rejected: "danger",
  dead_letter: "danger",
};

export default function StatusChip({ status, label }) {
  const normalized = status || "unknown";
  const tone = toneByStatus[normalized] || "neutral";
  return <span className={`status-chip ${tone}`}>{label || formatStatus(normalized)}</span>;
}

export function formatStatus(status) {
  return String(status || "unknown").replaceAll("_", " ");
}
