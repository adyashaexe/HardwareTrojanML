import { useEffect, useState } from "react";
import { api } from "./api";
import Results from "./components/Results";
import LotoView from "./components/LotoView";
import ThresholdLab from "./components/ThresholdLab";
import Trace from "./components/Trace";
import LiveMonitor from "./components/LiveMonitor";
import DatasetView from "./components/DatasetView";
import "./styles.css";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "loto", label: "LOTO v2" },
  { id: "threshold", label: "Threshold & ROC" },
  { id: "trace", label: "Trace Inspector" },
  { id: "live", label: "Live Monitor" },
  { id: "datasets", label: "Datasets" },
];

export default function App() {
  const [tab, setTab] = useState("overview");
  const [health, setHealth] = useState(null);
  const [results, setResults] = useState(null);
  const [error, setError] = useState("");
  const [showIntro, setShowIntro] = useState(true);

  useEffect(() => {
    const timer = setTimeout(() => setShowIntro(false), 1750);
    return () => clearTimeout(timer);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([api("/api/health"), api("/api/results")])
      .then(([h, r]) => {
        if (!active) return;
        setHealth(h);
        setResults(r);
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.message || "Backend unavailable");
      });
    return () => { active = false; };
  }, []);

  const cnn = results?.models?.cnn_1d;
  const threshold = results?.cnn_threshold ?? health?.cnn_threshold ?? 0.5;
  const fpr = cnn?.binary ? (cnn.binary.fp / Math.max(1, cnn.binary.fp + cnn.binary.tn)) * 100 : null;
  const fnr = cnn?.binary ? (cnn.binary.fn / Math.max(1, cnn.binary.fn + cnn.binary.tp)) * 100 : null;

  return (
    <>
      {showIntro && (
        <div className="intro-curtain" aria-hidden="true">
          <div className="intro-inner">
            <div className="intro-kicker mono">AES-128 · INA219 · Side-Channel Security</div>
            <h1 className="intro-title serif">HardwareTrojanML</h1>
            <div className="intro-line" />
          </div>
        </div>
      )}

      <div className="app-shell">
        <header className="topbar">
          <div className="brand">
            <h1 className="brand-name serif">HardwareTrojanML</h1>
            <span className="brand-tag mono">v2 Telemetry</span>
          </div>

          <nav className="nav-tabs" aria-label="Dashboard sections">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                className={`nav-tab ${tab === t.id ? "active" : ""}`}
                onClick={() => setTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </nav>

          <div className={`status-pill mono ${error ? "offline" : ""}`}>
            <span className="pulse-dot" />
            {error ? "OFFLINE" : health?.ok ? `${health.sessions?.length ?? 0} SESSIONS · t=${threshold.toFixed(2)}` : "SYNCING"}
          </div>
        </header>

        {error && (
          <div className="card reveal" style={{ marginBottom: 18, borderColor: "rgba(224,99,90,0.4)" }}>
            <strong>API Error:</strong> <span className="mono">{error}</span>
          </div>
        )}

        <section className="kpi-strip">
          <div className="card reveal delay-1">
            <div className="kpi-label">CNN-1D Accuracy</div>
            <div className="kpi-num mono">{cnn ? `${(cnn.accuracy * 100).toFixed(1)}%` : "—"}</div>
            <div className="kpi-foot">Session-held-out test split</div>
          </div>
          <div className="card reveal delay-2">
            <div className="kpi-label">Weighted F1</div>
            <div className="kpi-num mono">{cnn ? cnn.f1_weighted.toFixed(3) : "—"}</div>
            <div className="kpi-foot">Balanced train downsampling</div>
          </div>
          <div className="card reveal delay-3">
            <div className="kpi-label">Binary FPR / FNR</div>
            <div className="kpi-num mono">
              {fpr !== null ? `${fpr.toFixed(1)}% / ${fnr.toFixed(1)}%` : "—"}
            </div>
            <div className="kpi-foot">Clean false alarm vs. missed Trojan</div>
          </div>
          <div className="card reveal delay-4">
            <div className="kpi-label">Locked Threshold</div>
            <div className="kpi-num mono">{threshold.toFixed(2)}</div>
            <div className="kpi-foot">Validated on held-out sessions</div>
          </div>
        </section>

        <main key={tab} className="reveal">
          {tab === "overview" && <Results data={results} />}
          {tab === "loto" && <LotoView />}
          {tab === "threshold" && <ThresholdLab defaultThreshold={threshold} />}
          {tab === "trace" && <Trace sessions={health?.sessions ?? []} />}
          {tab === "live" && <LiveMonitor health={health} threshold={threshold} />}
          {tab === "datasets" && <DatasetView />}
        </main>
      </div>
    </>
  );
}
