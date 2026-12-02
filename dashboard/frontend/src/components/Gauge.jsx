export default function Gauge({ value = 0 }) {
  const r = 62, c = 2 * Math.PI * r * 0.75, col = `hsl(${Math.round(150 * (1 - value))} 90% 58%)`;
  return (
    <svg className="gauge" viewBox="0 0 160 150">
      <g transform="rotate(135 80 80)" fill="none" strokeWidth="12" strokeLinecap="round">
        <circle cx="80" cy="80" r={r} stroke="#ffffff12" strokeDasharray={`${c} 999`} />
        <circle cx="80" cy="80" r={r} stroke={col} strokeDasharray={`${c * value} 999`}
          style={{ transition: "all .6s cubic-bezier(.2,.9,.3,1.1)", filter: `drop-shadow(0 0 8px ${col})` }} />
      </g>
      <text x="80" y="84" textAnchor="middle" className="v">{(value * 100).toFixed(0)}%</text>
      <text x="80" y="102" textAnchor="middle" className="s">P(Trojan)</text>
    </svg>
  );
}
