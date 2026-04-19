import Card from "./Card.jsx";
import { LineChart, StackedBarChart } from "./MiniCharts.jsx";
import SectionHeader from "./SectionHeader.jsx";

export default function PerformanceSection({ performance }) {
  return (
    <section className="page-section">
      <SectionHeader
        eyebrow="Performance"
        title="How the profile changes over time"
        description="Recordings help gradually. A clip improves the dataset first; only a published adapter changes the transcription path."
      />

      <div className="chart-grid">
        <Card>
          <div className="card-heading">
            <div>
              <p className="eyebrow">Recognition Quality</p>
              <h2>Evaluation word error rate</h2>
            </div>
          </div>
          <LineChart data={performance.qualityTrend} suffix="%" lowerIsBetter />
        </Card>

        <Card>
          <div className="card-heading">
            <div>
              <p className="eyebrow">Recording Review</p>
              <h2>Accepted vs rejected</h2>
            </div>
          </div>
          <StackedBarChart data={performance.acceptedRejected} />
          <div className="legend-row">
            <span><i className="legend accepted" /> Accepted</span>
            <span><i className="legend rejected" /> Rejected</span>
          </div>
        </Card>

        <Card>
          <div className="card-heading">
            <div>
              <p className="eyebrow">Readiness</p>
              <h2>Accepted audio seconds</h2>
            </div>
          </div>
          <LineChart data={performance.readinessAccumulation.slice(-5)} suffix=" sec" />
        </Card>
      </div>
    </section>
  );
}
