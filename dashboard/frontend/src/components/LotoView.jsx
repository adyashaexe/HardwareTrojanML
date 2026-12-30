import { useEffect, useState } from "react";
import { api } from "../api";

// Fallback from your latest 6-fold multi-session LOTO v2 run
const FALLBACK_FOLDS = [
  { variant: "burst", cnn_1d: 0.759, svm: 0.713, random_forest: 0.738 },
  { variant: "counter", cnn_1d: 0.571, svm: 0.668, random_forest: 0.399 },
  { variant: "drain", cnn_1d: 0.747, svm: 0.664, random_forest: 0.565 },
  { variant: "hamming", cnn_1d: 0.591, svm: 0.683, random_forest: 0.708 },
  { variant: "leak", cnn_1d: 0.613, svm: 0.702, random_forest: 0.503 },
  { variant: "tiny", cnn_1d: 0.809, svm: 0.624, random_forest: 0.614 },
];

export default function LotoView() {
  const [loto, setLoto] = useState(null);

  useEffect(() => {
    api("/api/loto").then(setLoto).catch(() => setLoto(null));
  }, []);

  const summary = loto?.summary ?? [];
  const folds = loto?.folds?.length ? loto.folds : FALLBACK_FOLDS;

  return (
    <div className="grid-2">
      <div className="card">
        <div className="section-head">
          <h2 className="section-title">Unseen Trojan Recall (Leave-One-Trojan-Out v2)</h2>
          <span className="section-meta mono">6 sessions held out per variant</span>
        </div>
        {folds.map((f) => {
          const cnn = Number(f.cnn_1d?.trojan_recall ?? f.cnn_1d ?? 0);
          const svm = Number(f.svm?.trojan_recall ?? f.svm ?? 0);
          const hard = svm > cnn;
          return (
            <div key={f.variant} style={{ marginBottom: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6, fontSize: 12.5 }}>
                <span className="mono">{f.variant}</span>
                {hard ? <span className="badge badge-warn">SVM leads recall</span> : <span className="badge badge-ok">CNN leads</span>}
              </div>
              <div className="bar-row">
                <span className="section-meta">cnn_1d</span>
                <div className="bar-track"><div className="bar-fill" style={{ width: `${cnn * 100}%`, background: "#d9a05b" }} /></div>
                <span className="mono">{(cnn * 100).toFixed(1)}%</span>
              </div>
              <div className="bar-row" style={{ marginBottom: 0 }}>
                <span className="section-meta">svm</span>
                <div className="bar-track"><div className="bar-fill" style={{ width: `${svm * 100}%`, background: "#5ec28f" }} /></div>
                <span className="mono">{(svm * 100).toFixed(1)}%</span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="card">
        <div className="section-head">
          <h2 className="section-title">Six-Fold Mean ± Std</h2>
          <span className="section-meta">{loto?.available ? "Loaded from artifacts_loto_v2/" : "Snapshot fallback"}</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Model</th><th>Metric</th><th>Mean</th><th>Std</th></tr>
            </thead>
            <tbody>
              {(summary.length ? summary : [
                { model: "cnn_1d", metric: "accuracy", mean: 0.704, std: 0.087 },
                { model: "cnn_1d", metric: "balanced_accuracy", mean: 0.756, std: 0.055 },
                { model: "cnn_1d", metric: "f1_weighted", mean: 0.744, std: 0.072 },
                { model: "svm", metric: "accuracy", mean: 0.679, std: 0.031 },
                { model: "svm", metric: "balanced_accuracy", mean: 0.685, std: 0.034 },
                { model: "random_forest", metric: "accuracy", mean: 0.597, std: 0.111 },
              ]).map((r, i) => (
                <tr key={i}>
                  <td>{r.model}</td>
                  <td>{r.metric}</td>
                  <td>{Number(r.mean).toFixed(3)}</td>
                  <td>±{Number(r.std).toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
