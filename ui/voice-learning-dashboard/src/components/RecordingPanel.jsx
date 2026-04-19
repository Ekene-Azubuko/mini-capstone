import Card from "./Card.jsx";
import ResultCard from "./ResultCard.jsx";
import StatusChip from "./StatusChip.jsx";
import microphoneImage from "../../../assets/closeup-shot-microphone-black.jpg";

export default function RecordingPanel({
  currentPrompt,
  session,
  refreshWindow,
  promptIndex,
  promptCount,
  latestRecording,
  recorder,
  submitStatus,
  submitError,
  onSubmit,
  onResetSubmit,
}) {
  const canSubmit = recorder.audioBlob && submitStatus !== "reviewing";
  const isRecording = recorder.status === "recording";

  function handlePrimaryClick() {
    if (isRecording) {
      recorder.stopRecording();
      return;
    }
    recorder.startRecording();
    onResetSubmit();
  }

  function handleSubmit() {
    if (canSubmit) {
      onSubmit(recorder.audioBlob);
    }
  }

  return (
    <Card className="recording-card">
      <div className="recording-layout">
        <div className="prompt-side">
          <div className="card-heading">
            <div>
              <p className="eyebrow">Read This Prompt</p>
              <h2>Voice sample</h2>
            </div>
            <StatusChip
              status={isRecording ? "running" : "collecting_data"}
              label={recordingLabel(recorder.status)}
            />
          </div>

          <blockquote>{currentPrompt?.text || "Loading the next prompt."}</blockquote>

          <div className="prompt-meta">
            <span>{currentPrompt?.prompt_id || "prompt"}</span>
            <span>{currentPrompt?.pack_id?.replaceAll("_", " ") || "prompt pack"}</span>
            <span>
              {Math.min(promptIndex + 1, promptCount)} of {promptCount}
            </span>
          </div>

          <div className="session-summary" aria-label="Session progress">
            <div>
              <strong>{refreshWindow?.accepted_recordings ?? 0}</strong>
              <span>accepted this refresh</span>
            </div>
            <div>
              <strong>
                {refreshWindow?.rejected_recordings ?? session.rejected_recordings_count}
              </strong>
              <span>needs retake this refresh</span>
            </div>
            <div>
              <strong>
                {refreshWindow?.attempted_recordings ?? session.prompts_served_count}
              </strong>
              <span>attempted this refresh</span>
            </div>
          </div>

          <div className="record-controls">
            <button className={isRecording ? "danger-button" : "primary-button"} onClick={handlePrimaryClick}>
              {isRecording ? "Stop recording" : "Start recording"}
            </button>
            <button className="secondary-button" onClick={handleSubmit} disabled={!canSubmit}>
              Submit clip
            </button>
          </div>

          <div className="recording-state" aria-live="polite">
            <span className={isRecording ? "live-dot live" : "live-dot"} />
            <span>
              {submitStatus === "reviewing"
                ? "Reviewing clip"
                : `${recorder.durationSeconds.toFixed(1)} seconds captured`}
            </span>
          </div>

          {recorder.error ? <p className="inline-warning">{recorder.error}</p> : null}
          {submitError ? <p className="inline-warning">{submitError}</p> : null}
          {recorder.audioUrl ? (
            <audio className="audio-preview" src={recorder.audioUrl} controls aria-label="Recorded audio preview" />
          ) : null}
        </div>

        <div className="review-side">
          <img
            src={microphoneImage}
            alt="Close-up studio microphone"
          />
          {submitStatus === "reviewing" ? (
            <div className="reviewing-box">
              <span className="loader" />
              <p>Reviewing clip</p>
            </div>
          ) : (
            <ResultCard recording={latestRecording} />
          )}
        </div>
      </div>
    </Card>
  );
}

function recordingLabel(status) {
  if (status === "recording") {
    return "Recording";
  }
  if (status === "ready") {
    return "Ready to submit";
  }
  if (status === "unavailable") {
    return "Microphone unavailable";
  }
  return "Waiting";
}
