import { useEffect, useState } from "react";
import { api } from "../api";

export default function LiveMonitor({ health, threshold = 0.5 }) {
  const [ports, setPorts] = useState([]);
  const [selected, setSelected] = useState("");
  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState([]);
  const [prob, setProb] = useState(0);

  useEffect(() => {
    api("/api/ports").then(setPorts).catch(() => setPorts([]));
  }, []);

  useEffect(() => {
    if (!selected && health?.sessions?.length) setSelected(health.sessions[0]);
  }, [health, selected]);

  useEffect(() => {
    if (!running || !selected) return;
    const id = setInterval(() => {
      api(`/api/trace/${encodeURIComponent(selected)}?segment=test&limit=128`)
        .then((res) => {
          const p = res?.mean_trojan_prob ?? 0;
          setProb(p);
          const verdict = p >= threshold ? "ALERT" : "CLEAN";
          setEvents((prev) => [
            { ts: new Date().toLocaleTimeString(), source: selected, p: p.toFixed(3), verdict },
            ...prev.slice(0, 24),
          ]);
        })
        .catch(() => {});
    }, 1800);
    return () => clearInterval(id);
  }, [running, selected, threshold]);

  const exportCsv = () => {
    const header = "timestamp,source,p_trojan,verdict\n";
    const body = events.map((e) => `${e.ts},${e.source},${e.p},${e.verdict}`).join("\n");
    const blob = new Blob([header + body], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "trojan_alerts.csv";
    a.click();
  };

  const alert = prob >= threshold;

  return (
    <div className="grid-2">
      <div className="card">
        <div className="section-head">
          <h2 className="section-title">Stream Control</h2>
          <span className="section-meta mono">{ports.length} serial ports</span>
        </div>
        <div className="controls">
          <select value={selected} onChange={(e) => setSelected(e.target.value)}>
            {(health?.sessions ?? []).map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <button type="button" className="btn btn-accent" onClick={() => setRunning(!running)}>
            {running ? "Stop Feed" : "Start Feed"}
          </button>
          <button type="button" className="btn" onClick={exportCsv} disabled={!events.length}>
            Export CSV
          </button>
        </div>
        <div className="kpi-num mono" style={{ color: alert ? "#e0635a" : "#5ec28f" }}>
          {(prob * 100).toFixed(1)}% {alert ? "ALERT" : "NOMINAL"}
        </div>
        <div className="section-meta mono" style={{ marginTop: 8 }}>
          Ports: {ports.length ? ports.join(", ") : "None detected"}
        </div>
      </div>

      <div className="card">
        <div className="section-head">
          <h2 className="section-title">Alert Timeline</h2>
          <span className="section-meta mono">{events.length} events</span>
        </div>
        <div className="table-wrap" style={{ maxHeight: 280, overflowY: "auto" }}>
          <table>
            <thead><tr><th>Time</th><th>Source</th><th>p(trojan)</th><th>Verdict</th></tr></thead>
            <tbody>
              {events.map((e, i) => (
                <tr key={i}>
                  <td>{e.ts}</td>
                  <td>{e.source}</td>
                  <td>{e.p}</td>
                  <td><span className={`badge ${e.verdict === "ALERT" ? "badge-alert" : "badge-ok"}`}>{e.verdict}</span></td>
                </tr>
              ))}
              {!events.length && <tr><td colSpan="4" className="section-meta">Start the feed to record live window events.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
