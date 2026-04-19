export default function InfoTooltip({ label, children }) {
  return (
    <span className="tooltip-wrap">
      <button className="tooltip-trigger" type="button" aria-label={`What ${label} means`}>
        ?
      </button>
      <span className="tooltip-panel" role="tooltip">
        {children}
      </span>
    </span>
  );
}
