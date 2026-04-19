import Card from "./Card.jsx";
import SectionHeader from "./SectionHeader.jsx";

export default function PipelineTimeline({ stages }) {
  return (
    <section className="page-section">
      <SectionHeader
        eyebrow="Pipeline Timeline"
        title="From recording to voice profile"
        description="Each step reflects the backend workflow: upload, normalize, review, snapshot, queue, train, evaluate, and publish."
      />

      <Card className="timeline-card">
        <ol className="timeline">
          {stages.map((stage) => (
            <li key={stage.id} className={`timeline-item ${stage.status}`}>
              <div className="timeline-marker" />
              <div>
                <div className="timeline-title-row">
                  <h3>{stage.label}</h3>
                  <span>{stage.meta}</span>
                </div>
                <p>{stage.detail}</p>
              </div>
            </li>
          ))}
        </ol>
      </Card>
    </section>
  );
}
