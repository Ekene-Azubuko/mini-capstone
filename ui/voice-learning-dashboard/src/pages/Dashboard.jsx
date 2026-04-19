import { useState } from "react";

import LearningProgress from "../components/LearningProgress.jsx";
import PerformanceSection from "../components/PerformanceSection.jsx";
import PipelineTimeline from "../components/PipelineTimeline.jsx";
import RecordingPanel from "../components/RecordingPanel.jsx";
import StatusChip from "../components/StatusChip.jsx";
import SystemSummary from "../components/SystemSummary.jsx";
import TrainingReadinessCard from "../components/TrainingReadinessCard.jsx";
import VoiceProfileStatus from "../components/VoiceProfileStatus.jsx";
import { useDashboardData } from "../hooks/useDashboardData.js";
import { useRecorder } from "../hooks/useRecorder.js";

const PAGES = [
  {
    id: "overview",
    label: "Dashboard",
    title: "Dashboard",
    description: "Record a prompt, review the result, and see the current voice profile state.",
  },
  {
    id: "learning",
    label: "Learning Process",
    title: "Learning Process",
    description: "Track clean recordings, accepted audio seconds, and readiness for refresh.",
  },
  {
    id: "pipeline",
    label: "Pipeline Timeline",
    title: "Pipeline Timeline",
    description: "Follow a recording from capture through review, snapshot, training, and publish.",
  },
  {
    id: "performance",
    label: "Performance",
    title: "Performance",
    description: "Review quality trends and how accepted data accumulates over time.",
  },
];

export default function Dashboard({ session, onLogout }) {
  const dashboard = useDashboardData(session.user);
  const recorder = useRecorder();
  const [activePage, setActivePage] = useState("overview");

  if (!dashboard.snapshot) {
    return (
      <main className="loading-shell">
        {dashboard.error ? null : <span className="loader" />}
        <p>{dashboard.error || "Loading voice profile"}</p>
        {dashboard.error ? (
          <button className="secondary-button" type="button" onClick={onLogout}>
            Back to login
          </button>
        ) : null}
      </main>
    );
  }

  const data = dashboard.snapshot;
  const currentPage = PAGES.find((page) => page.id === activePage) || PAGES[0];

  async function handleSubmit(audioBlob) {
    const submitted = await dashboard.submitRecording(audioBlob);
    if (submitted) {
      recorder.reset();
    }
  }

  return (
    <div className="app-frame">
      <Sidebar activePage={activePage} onPageChange={setActivePage} />

      <main className="app-main">
        <TopNav
          page={currentPage}
          user={data.user}
          voiceProfile={data.voiceProfile}
          adapterStatus={data.adapterStatus}
          onLogout={onLogout}
        />

        <div className="page-content">
          {activePage === "overview" ? (
            <OverviewPage
              data={data}
              dashboard={dashboard}
              recorder={recorder}
              onSubmit={handleSubmit}
            />
          ) : null}

          {activePage === "learning" ? (
            <LearningPage data={data} />
          ) : null}

          {activePage === "pipeline" ? (
            <PipelinePage data={data} stages={dashboard.pipeline} />
          ) : null}

          {activePage === "performance" ? (
            <PerformanceSection performance={data.performance} />
          ) : null}
        </div>
      </main>
    </div>
  );
}

function Sidebar({ activePage, onPageChange }) {
  return (
    <aside className="sidebar" aria-label="Dashboard navigation">
      <div className="sidebar-brand">
        <div>
          <strong>YOICE</strong>
          <span>Adaptive ASR</span>
        </div>
      </div>

      <nav className="sidebar-nav">
        {PAGES.map((page) => (
          <button
            key={page.id}
            type="button"
            className={activePage === page.id ? "nav-button active" : "nav-button"}
            onClick={() => onPageChange(page.id)}
          >
            {page.label}
          </button>
        ))}
      </nav>

      <div className="sidebar-note">
        <span>Live backend</span>
        <p>Dashboard state loads from the API database.</p>
      </div>
    </aside>
  );
}

function TopNav({ page, user, voiceProfile, adapterStatus, onLogout }) {
  return (
    <header className="top-nav">
      <div>
        <p className="eyebrow">YOICE</p>
        <h1>{page.title}</h1>
        <p>{page.description}</p>
      </div>

      <div className="user-profile-card" aria-label="User profile">
        <div className="avatar">{initialsFromEmail(user.email)}</div>
        <div>
          <strong>{user.email}</strong>
          <span>{user.language_code}</span>
        </div>
        <StatusChip status={adapterStatus.status || voiceProfile.training_status} />
        <button className="logout-button" type="button" onClick={onLogout}>
          Log out
        </button>
      </div>
    </header>
  );
}

function OverviewPage({ data, dashboard, recorder, onSubmit }) {
  return (
    <>
      <section className="overview-stats" aria-label="Current system state">
        <CompactStat
          label="Personalization"
          value={personalizationLabel(data.voiceProfile, data.inferenceProof)}
        />
        <CompactStat
          label="Clean clips"
          value={`${data.adapterStatus.accepted_since_last_adapter_refresh} / ${data.adapterStatus.thresholds.min_new_accepted_recordings}`}
        />
        <CompactStat
          label="Worker"
          value={data.trainingActivity?.label || formatState(data.adapterStatus.status)}
        />
        <CompactStat
          label="Snapshot"
          value={data.enrollmentProgress.latest_snapshot_version || "Waiting"}
        />
      </section>

      <section className="overview-stack" aria-label="Dashboard overview">
        <RecordingPanel
          currentPrompt={dashboard.currentPrompt}
          session={data.session}
          refreshWindow={data.refreshWindow}
          promptIndex={dashboard.currentPromptIndex}
          promptCount={dashboard.promptCount}
          latestRecording={data.latestRecording}
          recorder={recorder}
          submitStatus={dashboard.submitStatus}
          submitError={dashboard.error}
          onSubmit={onSubmit}
          onResetSubmit={dashboard.resetSubmitStatus}
        />
        <VoiceProfileStatus
          voiceProfile={data.voiceProfile}
          adapterStatus={data.adapterStatus}
          inferenceProof={data.inferenceProof}
        />
      </section>
    </>
  );
}

function LearningPage({ data }) {
  return (
    <>
      <div className="split-page-grid">
        <TrainingReadinessCard
          adapterStatus={data.adapterStatus}
          promptCoverage={data.promptCoverage}
          trainingActivity={data.trainingActivity}
        />
        <SystemSummary
          summary={data.systemSummary}
          adapterStatus={data.adapterStatus}
          trainingJob={data.trainingJob}
          trainingActivity={data.trainingActivity}
        />
      </div>
      <LearningProgress
        adapterStatus={data.adapterStatus}
        progress={data.enrollmentProgress}
        promptCoverage={data.promptCoverage}
      />
    </>
  );
}

function PipelinePage({ data, stages }) {
  return (
    <>
      <SystemSummary
        summary={data.systemSummary}
        adapterStatus={data.adapterStatus}
        trainingJob={data.trainingJob}
        trainingActivity={data.trainingActivity}
      />
      <PipelineTimeline stages={stages} />
    </>
  );
}

function CompactStat({ label, value }) {
  return (
    <div>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function personalizationLabel(voiceProfile, inferenceProof) {
  if (inferenceProof.fallback_used) {
    return "Fallback to base model";
  }
  if (inferenceProof.acoustic_personalization_used && voiceProfile.active_adapter_version) {
    return "Acoustic adapter active";
  }
  return "Base model only";
}

function formatState(value) {
  return String(value).replaceAll("_", " ");
}

function initialsFromEmail(email) {
  return String(email || "user")
    .split("@")[0]
    .split(/[._-]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("") || "U";
}
