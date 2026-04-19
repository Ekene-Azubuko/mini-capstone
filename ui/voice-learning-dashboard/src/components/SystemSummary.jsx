import Card from "./Card.jsx";
import StatusChip from "./StatusChip.jsx";

export default function SystemSummary({ summary, adapterStatus, trainingJob, trainingActivity }) {
  return (
    <Card>
      <div className="card-heading">
        <div>
          <p className="eyebrow">System Summary</p>
          <h2>What is happening</h2>
        </div>
        <StatusChip status={adapterStatus.auto_enqueue_adapter_training ? "active" : "blocked"} label={adapterStatus.auto_enqueue_adapter_training ? "Auto queue on" : "Auto queue off"} />
      </div>

      <dl className="fact-grid compact">
        <div>
          <dt>Runtime</dt>
          <dd>{summary.modelRuntime}</dd>
        </div>
        <div>
          <dt>Storage</dt>
          <dd>{summary.storage}</dd>
        </div>
        <div>
          <dt>Training queue</dt>
          <dd>{summary.queue}</dd>
        </div>
        <div>
          <dt>Latest job</dt>
          <dd>{trainingJob?.id || "None"}</dd>
        </div>
        <div>
          <dt>Worker state</dt>
          <dd>{trainingActivity?.label || "Collecting data"}</dd>
        </div>
      </dl>
      <p className="small-note">{summary.currentPath}</p>
      {trainingActivity?.detail ? (
        <p className="small-note">{trainingActivity.detail}</p>
      ) : null}
    </Card>
  );
}
