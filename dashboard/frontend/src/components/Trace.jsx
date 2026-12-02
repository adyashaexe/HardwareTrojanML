import { useEffect, useRef } from "react";

export default function Trace({ data, label, color = "#22d3ee" }) {
  const ref = useRef(null);
  useEffect(() => {
    const c = ref.current, ctx = c.getContext("2d"), dpr = window.devicePixelRatio || 1;
    c.width = c.clientWidth * dpr; c.height = c.clientHeight * dpr;
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.fillStyle = "#7d8ba8"; ctx.font = `${11 * dpr}px Inter,sans-serif`;
    if (data.length < 2) return ctx.fillText(`${label}  waiting for data`, 8 * dpr, 14 * dpr);
    const lo = Math.min(...data), hi = Math.max(...data), span = hi - lo || 1;
    const pt = (v, i) => [(i / (data.length - 1)) * c.width, c.height - ((v - lo) / span) * (c.height - 36 * dpr) - 12 * dpr];
    ctx.beginPath(); data.forEach((v, i) => ctx[i ? "lineTo" : "moveTo"](...pt(v, i)));
    ctx.save(); ctx.shadowColor = color; ctx.shadowBlur = 14 * dpr; ctx.strokeStyle = color; ctx.lineWidth = 1.8 * dpr; ctx.stroke(); ctx.restore();
    ctx.lineTo(c.width, c.height); ctx.lineTo(0, c.height); ctx.closePath();
    const g = ctx.createLinearGradient(0, 0, 0, c.height); g.addColorStop(0, color + "44"); g.addColorStop(1, color + "00");
    ctx.fillStyle = g; ctx.fill();
    const [x, y] = pt(data[data.length - 1], data.length - 1);
    ctx.beginPath(); ctx.arc(x - 4 * dpr, y, 4 * dpr, 0, 7); ctx.fillStyle = "#fff"; ctx.shadowColor = color; ctx.shadowBlur = 16 * dpr; ctx.fill();
    ctx.shadowBlur = 0; ctx.fillStyle = "#7d8ba8"; ctx.fillText(`${label}   ${lo.toFixed(1)} to ${hi.toFixed(1)}`, 8 * dpr, 14 * dpr);
  }, [data, label, color]);
  return <canvas ref={ref} className="trace" />;
}
