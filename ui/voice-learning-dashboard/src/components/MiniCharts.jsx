export function LineChart({ data, suffix = "", lowerIsBetter = false }) {
  const width = 520;
  const height = 180;
  const padding = 28;
  const values = data.map((point) => point.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = Math.max(max - min, 1);

  const points = data.map((point, index) => {
    const x = padding + (index / Math.max(data.length - 1, 1)) * (width - padding * 2);
    const y = height - padding - ((point.value - min) / range) * (height - padding * 2);
    return { ...point, x, y };
  });

  const path = points.map((point, index) => `${index === 0 ? "M" : "L"} ${point.x} ${point.y}`).join(" ");

  return (
    <div className="chart-wrap">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Line chart">
        <path className="chart-grid-line" d={`M ${padding} ${height - padding} H ${width - padding}`} />
        <path className="line-path" d={path} />
        {points.map((point) => (
          <g key={point.label}>
            <circle className="line-dot" cx={point.x} cy={point.y} r="5" />
            <text x={point.x} y={height - 6} textAnchor="middle">
              {point.label}
            </text>
            <text x={point.x} y={Math.max(point.y - 12, 14)} textAnchor="middle" className="chart-value">
              {point.value}
              {suffix}
            </text>
          </g>
        ))}
      </svg>
      <p className="small-note">{lowerIsBetter ? "Lower is better." : "Higher means more data is ready."}</p>
    </div>
  );
}

export function StackedBarChart({ data }) {
  const max = Math.max(...data.map((point) => point.accepted + point.rejected), 1);

  return (
    <div className="stacked-chart" role="img" aria-label="Accepted and rejected recordings">
      {data.map((point) => {
        const acceptedHeight = Math.max((point.accepted / max) * 100, 4);
        const rejectedHeight = Math.max((point.rejected / max) * 100, point.rejected ? 4 : 0);
        return (
          <div className="bar-group" key={point.label}>
            <div className="bars">
              <span className="bar accepted-bar" style={{ height: `${acceptedHeight}%` }} />
              <span className="bar rejected-bar" style={{ height: `${rejectedHeight}%` }} />
            </div>
            <strong>{point.accepted}/{point.rejected}</strong>
            <span>{point.label}</span>
          </div>
        );
      })}
    </div>
  );
}
