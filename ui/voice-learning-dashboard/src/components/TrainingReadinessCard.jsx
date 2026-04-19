import Card from "./Card.jsx";
import ProgressBar from "./ProgressBar.jsx";

export default function TrainingReadinessCard({ adapterStatus, promptCoverage, trainingActivity }) {
  const thresholds = adapterStatus.thresholds;

  return (
    <Card>
      <div className="card-heading">
        <div>
          <p className="eyebrow">Training Readiness</p>
          <h2>Next adapter refresh</h2>
        </div>
      </div>

      <ProgressBar
        label="New accepted clips"
        value={adapterStatus.accepted_since_last_adapter_refresh}
        target={thresholds.min_new_accepted_recordings}
      />
      <ProgressBar
        label="New accepted seconds"
        value={adapterStatus.accepted_audio_seconds_since_last_adapter_refresh}
        target={thresholds.min_new_accepted_audio_seconds}
        unit=" sec"
      />
      <ProgressBar
        label="Unique prompts covered"
        value={promptCoverage.current}
        target={promptCoverage.target}
        note="prompt variety"
      />
      {trainingActivity?.detail ? (
        <p className="small-note">{trainingActivity.detail}</p>
      ) : null}
    </Card>
  );
}
