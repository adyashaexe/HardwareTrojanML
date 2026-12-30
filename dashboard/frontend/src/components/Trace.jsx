import { useEffect, useState } from "react";
import { api } from "../api";

function buildPath(pts, w = 720, h = 180) {
  if (!pts?.length) return "";
  const maxV = Math.max(...pts);
  const minV = Math.min(...pts);
  const span = Math.max(1e-6, maxV - minV);
  return pts
    .map((v, i) => {
      const x = (i / Math.max(1, pts.length - 1)) * w;
      const y = h - ((v - minV) / span) * (h - 24) - 12;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export default function Trace({ sessions = [] }) {
  const [session, setSession] = useState(sessions[0] || "");
  const [compare, setCompare] = useState("");
  const [norm, setNorm] = useState(false);
  const [payload, setPayload] = useState(null);
  const [cmpPayload, setCmpPayload] = useState(null);

  useEffect(() => {
    if (!session && sessions.length) setSession(sessions[0]);
  }, [sessions, session]);

  useEffect(() => {
    if (!session) return;
    api(`/api/trace/${encodeURIComponent(session)}?segment=test&limit=320&normalize=${norm}`)
      .then(setPayload)
      .catch(() => setPayload(null));
  }, [session, norm]);

  useEffect(() => {
    if (!compare) { setCmpPayload(null); return; }
    api(`/api/trace/${encodeURIComponent(compare)}?segment=test&limit=320&normalize=${norm}`)
      .then(setCmpPayload)
      .catch(() => setCmpPayload(null));
  }, [compare, norm]);

  const samples = Math.max(1, payload?.samples ?? 320);

  return (
    <div className="card">
      <div className="section-head">
        <h2 className="section-title">Dual-Channel Trace Inspector</h2>
        <div className="controls" style={{ marginBottom: 0 }}>
          <select value={session} onChange={(e) => setSession(e.target.value)}>
            {sessions.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select value={compare} onChange={(e) => setCompare(e.target.value)}>
            <option value="">No comparison</option>
            {sessions.map((s) => <option key={s} value={s}>Compare: {s}</option>)}
          </select>
          <button type="button" className={`btn ${norm ? "btn-accent" : ""}`} onClick={() => setNorm(!norm)}>
            {norm ? "Z-Normalized" : "Raw Scale"}
          </button>
        </div>
      </div>

      <svg viewBox="0 0 720 180" style={{ width: "100%", height: 260, background: "#0b0d12", borderRadius: 12 }}>
        {(payload?.windows ?? []).map((w, i) => (
          <rect
            key={i}
            x={(w.start / samples) * 720}
            y="0"
            width={Math.max(4, ((w.end - w.start) / samples) * 720)}
            height="180"
            fill={`rgba(224,99,90,${Math.min(0.28, w.p_trojan * 0.28).toFixed(3)})`}
          />
        ))}
        <path className="trace-path" d={buildPath(payload?.power_mW)} fill="none" stroke="#d9a05b" strokeWidth="1.9" />
        <path className="trace-path" d={buildPath(payload?.current_mA)} fill="none" stroke="#5ec28f" strokeWidth="1.3" opacity="0.85" />
        {cmpPayload && <path d={buildPath(cmpPayload?.power_mW)} fill="none" stroke="#9a9891" strokeWidth="1.2" strokeDasharray="4 4" />}
      </svg>
      <div className="section-meta mono" style={{ marginTop: 10 }}>
        Amber: power_mW · Green: current_mA · Shaded bands: window p(trojan) · Mean p(trojan) = {((payload?.mean_trojan_prob ?? 0) * 100).toFixed(1)}%
      </div>
    </div>
  );
}
