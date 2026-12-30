import { useEffect, useState } from "react";
import { api } from "../api";
import ConfusionMatrix from "./ConfusionMatrix";

export default function ThresholdLab({ defaultThreshold = 0.5 }) {
  const [t, setT] = useState(defaultThreshold);
  const [split, setSplit] = useState("test");
  const [metrics, setMetrics] = useState(null);
  const [roc, setRoc] = useState(null);

  useEffect(() => {
    api(`/api/threshold?t=${t.toFixed(2)}&split=${split}`).then(setMetrics).catch(() => setMetrics(null));
  }, [t, split]);

  useEffect(() => {
    api(`/api/roc?split=${split}`).then(setRoc).catch(() => setRoc(null));
  }, [split]);

  const pts = roc?.points ?? [];
  const d = pts
    .map((p, i) => `${i === 0 ? "M" : "L"}${(p.fpr * 300 + 24).toFixed(1)},${(210 - p.tpr * 186).toFixed(1)}`)
    .join(" ");

  return (
    <div className="grid-2">
      <div className="card">
        <div className="section-head">
          <h2 className="section-title">Interactive Threshold Tuner</h2>
          <div className="controls" style={{ marginBottom: 0 }}>
            <select value={split} onChange={(e) => setSplit(e.target.value)}>
              <option value="val">Validation</option>
              <option value="test">Test</option>
            </select>
          </div>
        </div>
        <div style={{ marginBottom: 14 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 8 }}>
            <span className="section-meta">Decision Threshold</span>
            <span className="mono" style={{ color: "#d9a05b", fontWeight: 600 }}>t = {t.toFixed(2)}</span>
          </div>
          <input type="range" min="0.10" max="0.90" step="0.01" value={t} onChange={(e) => setT(Number(e.target.value))} />
        </div>

        {metrics?.available ? (
          <>
            <div className="kpi-strip" style={{ gridTemplateColumns: "repeat(2, 1fr)", marginBottom: 14 }}>
              <div className="card" style={{ padding: 12 }}>
                <div className="kpi-label">Accuracy / Bal. Acc</div>
                <div className="kpi-num mono" style={{ fontSize: 18 }}>{(metrics.accuracy * 100).toFixed(1)}% / {(metrics.balanced_accuracy * 100).toFixed(1)}%</div>
              </div>
              <div className="card" style={{ padding: 12 }}>
                <div className="kpi-label">FPR / FNR</div>
                <div className="kpi-num mono" style={{ fontSize: 18 }}>{(metrics.fpr * 100).toFixed(1)}% / {(metrics.fnr * 100).toFixed(1)}%</div>
              </div>
            </div>
            <ConfusionMatrix matrix={metrics.confusion} title={`Confusion Matrix (t=${t.toFixed(2)})`} />
          </>
        ) : (
          <div className="section-meta">Run `rebuild_artifacts_v2.py` to generate `artifacts/cnn_{split}.csv`.</div>
        )}
      </div>

      <div className="card">
        <div className="section-head">
          <h2 className="section-title">ROC Curve ({split})</h2>
          <span className="section-meta mono">{roc?.auc != null ? `AUC = ${roc.auc.toFixed(3)}` : "No CSV yet"}</span>
        </div>
        <svg viewBox="0 0 340 240" style={{ width: "100%", height: 280, background: "#0b0d12", borderRadius: 12 }}>
          <line x1="24" y1="210" x2="324" y2="24" stroke="rgba(255,255,255,0.14)" strokeDasharray="4 4" />
          {d && <path className="trace-path" d={d} fill="none" stroke="#d9a05b" strokeWidth="2.2" />}
          {metrics?.available && (
            <circle cx={metrics.fpr * 300 + 24} cy={210 - metrics.trojan_recall * 186} r="5.5" fill="#5ec28f" stroke="#08090c" strokeWidth="2" />
          )}
        </svg>
      </div>
    </div>
  );
}
