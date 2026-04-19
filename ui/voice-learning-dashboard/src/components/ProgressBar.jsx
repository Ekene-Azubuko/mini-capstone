export default function ProgressBar({ label, value, target, unit = "", note }) {
  const safeTarget = Math.max(Number(target) || 0, 0);
  const safeValue = Math.max(Number(value) || 0, 0);
  const percent = safeTarget > 0 ? Math.min((safeValue / safeTarget) * 100, 100) : 0;
  const remaining = Math.max(safeTarget - safeValue, 0);

  return (
    <div className="progress-row">
      <div className="progress-copy">
        <span>{label}</span>
        <strong>
          {formatNumber(safeValue)} / {formatNumber(safeTarget)}
          {unit}
        </strong>
      </div>
      <div className="meter" aria-label={`${label}: ${Math.round(percent)} percent`}>
        <span style={{ width: `${percent}%` }} />
      </div>
      <p className="progress-note">
        {remaining > 0 ? `${formatNumber(remaining)}${unit} remaining` : "Ready"}
        {note ? ` - ${note}` : ""}
      </p>
    </div>
  );
}

function formatNumber(value) {
  if (Number.isInteger(value)) {
    return value.toLocaleString();
  }
  return value.toFixed(1);
}
