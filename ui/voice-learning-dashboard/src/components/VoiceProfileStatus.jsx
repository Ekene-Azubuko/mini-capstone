import Card from "./Card.jsx";
import InfoTooltip from "./InfoTooltip.jsx";
import StatusChip, { formatStatus } from "./StatusChip.jsx";

export default function VoiceProfileStatus({ voiceProfile, adapterStatus, inferenceProof }) {
  const mode = personalizationMode(voiceProfile, inferenceProof);

  return (
    <Card>
      <div className="card-heading">
        <div>
          <p className="eyebrow">Voice Profile</p>
          <h2>Personalization state</h2>
        </div>
        <StatusChip status={adapterStatus.status} />
      </div>

      <div className="mode-callout">
        <span>{mode.label}</span>
        <p>{mode.description}</p>
      </div>

      <dl className="fact-grid">
        <div>
          <FactLabel
            label="Base model"
            help="The shared speech-to-text model every user starts with before personalization."
          />
          <dd>{voiceProfile.base_model_version}</dd>
        </div>
        <div>
          <FactLabel
            label="Training status"
            help="Where this user's adapter refresh loop is right now, such as collecting data, queued, training, published, blocked, or failed."
          />
          <dd>{formatStatus(voiceProfile.training_status)}</dd>
        </div>
        <div>
          <FactLabel
            label="Active adapter"
            help="The current published NeMo linear adapter weights the backend can attach during speech-to-text for this user."
          />
          <dd>{voiceProfile.active_adapter_version || "None"}</dd>
        </div>
      </dl>
    </Card>
  );
}

function FactLabel({ label, help }) {
  return (
    <dt className="fact-label">
      <span>{label}</span>
      <InfoTooltip label={label}>{help}</InfoTooltip>
    </dt>
  );
}

function personalizationMode(voiceProfile, inferenceProof) {
  if (inferenceProof?.fallback_used) {
    return {
      label: "Fallback to base model",
      description: "Inference tried personalization but used the shared base ASR path instead.",
    };
  }
  if (inferenceProof?.acoustic_personalization_used && voiceProfile.active_adapter_version) {
    return {
      label: "Acoustic adapter active",
      description: "Speech-to-text uses this user's active NeMo adapter weights.",
    };
  }
  return {
    label: "Base model only",
    description: "No active NeMo adapter weights are available, so speech-to-text uses the shared base model unchanged.",
  };
}
