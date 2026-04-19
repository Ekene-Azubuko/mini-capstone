import Card from "./Card.jsx";
import ProgressBar from "./ProgressBar.jsx";
import SectionHeader from "./SectionHeader.jsx";

export default function LearningProgress({ adapterStatus, progress, promptCoverage }) {
  const thresholds = adapterStatus.thresholds;

  return (
    <section className="page-section">
      <SectionHeader
        eyebrow="Learning Progress"
        title="Enough clean data for the next refresh"
        description="Accepted recordings update counters. Rejected clips are kept for debugging, but they do not train the adapter."
      />

      <div className="progress-grid">
        <Card>
          <ProgressBar
            label="Accepted recordings since last refresh"
            value={adapterStatus.accepted_since_last_adapter_refresh}
            target={thresholds.min_new_accepted_recordings}
          />
          <ProgressBar
            label="Accepted audio seconds since last refresh"
            value={adapterStatus.accepted_audio_seconds_since_last_adapter_refresh}
            target={thresholds.min_new_accepted_audio_seconds}
            unit=" sec"
          />
        </Card>

        <Card>
          <CountStat
            label="Total accepted recordings"
            value={adapterStatus.total_accepted_recordings}
          />
          <CountStat
            label="Total accepted audio seconds"
            value={adapterStatus.total_accepted_audio_seconds}
            unit=" sec"
          />
        </Card>

        <Card>
          <CountStat
            label={promptCoverage.label}
            value={promptCoverage.current}
          />
          <dl className="fact-grid compact">
            <div>
              <dt>Accepted</dt>
              <dd>{progress.accepted_recordings}</dd>
            </div>
            <div>
              <dt>Rejected</dt>
              <dd>{progress.rejected_recordings}</dd>
            </div>
            <div>
              <dt>Sessions</dt>
              <dd>{progress.completed_sessions} complete</dd>
            </div>
            <div>
              <dt>Latest snapshot</dt>
              <dd>{progress.latest_snapshot_version || "None"}</dd>
            </div>
          </dl>
          <p className="small-note">{promptCoverage.note}</p>
        </Card>
      </div>
    </section>
  );
}

function CountStat({ label, value, unit = "" }) {
  return (
    <div className="count-stat">
      <span>{label}</span>
      <strong>
        {formatNumber(Number(value) || 0)}
        {unit}
      </strong>
    </div>
  );
}

function formatNumber(value) {
  if (Number.isInteger(value)) {
    return value.toLocaleString();
  }
  return value.toFixed(1);
}
