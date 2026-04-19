import { rejectionReasonHelp, rejectionReasonLabels } from "../data/recordingReviewCopy.js";
import StatusChip from "./StatusChip.jsx";

export default function ResultCard({ recording }) {
  if (!recording) {
    return (
      <div className="result-card neutral">
        <StatusChip status="collecting_data" label="No clip reviewed yet" />
        <p>Record a prompt to see whether it can help the voice profile.</p>
      </div>
    );
  }

  if (recording.accepted_for_training) {
    return (
      <div className="result-card accepted">
        <StatusChip status="accepted" label="Accepted for learning" />
        <h3>This clip counts toward the next refresh.</h3>
        <div className="mini-facts">
          <span>{recording.duration_seconds.toFixed(1)} sec</span>
          <span>Quality {Math.round((recording.quality_score || 0) * 100)}%</span>
          <span>Prompt match {Math.round((recording.prompt_match_score || 0) * 100)}%</span>
        </div>
        <p>
          The backend stored the clip, normalized the audio, and added it to the clean data
          counters. It does not retrain instantly.
        </p>
      </div>
    );
  }

  const reason = recording.rejection_reason || "low_speech_content";

  return (
    <div className="result-card rejected">
      <StatusChip status="rejected" label="Needs another take" />
      <h3>{rejectionReasonLabels[reason] || "Review did not pass"}</h3>
      <div className="mini-facts">
        <span>{recording.duration_seconds.toFixed(1)} sec</span>
        <span>Stored for review</span>
        <span>Not used for training</span>
      </div>
      <p>{rejectionReasonHelp[reason] || "Try recording the prompt again in a quiet spot."}</p>
    </div>
  );
}
