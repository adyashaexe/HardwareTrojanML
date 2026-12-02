import { useEffect, useRef, useState } from "react";
import { getJSON, wsURL } from "../api.js";
import Trace from "./Trace.jsx";
import Gauge from "./Gauge.jsx";

const MAX_POINTS = 1000;

export default function LiveMonitor() {
  const [info, setInfo] = useState({ classes: [], sessions: [] });
  const [ports, setPorts] = useState([]);
  const [mode, setMode] = useState("replay");
  const [session, setSession] = useState("");
  const [port, setPort] = useState("");
  const [segment, setSegment] = useState("test");
  const [speed, setSpeed] = useState(1);
  const [threshold, setThreshold] = useState(0.5);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [current, setCurrent] = useState([]);
  const [power, setPower] = useState([]);
  const [probs, setProbs] = useState(null);
  const [decision, setDecision] = useState(null);
  const [tally, setTally] = useState({ flagged: 0, total: 0 });
  const ws = useRef(null);

  useEffect(() => {
    getJSON("/api/health").then((h) => { setInfo(h); setSession(h.sessions[0] || ""); }).catch((e) => setError(String(e)));
    getJSON("/api/ports").then((p) => { setPorts(p); setPort(p[0] || ""); }).catch(() => {});
    return () => ws.current?.close();
  }, []);

  const stop = () => { ws.current?.close(); setRunning(false); };

  const start = () => {
    setError(""); setCurrent([]); setPower([]); setProbs(null); setDecision(null); setTally({ flagged: 0, total: 0 });
    const url = mode === "replay"
      ? wsURL("/ws/replay", { session, segment, speed, threshold })
      : wsURL("/ws/serial", { port, threshold });
    const sock = new WebSocket(url);
    ws.current = sock;
    sock.onopen = () => setRunning(true);
    sock.onclose = () => setRunning(false);
    sock.onerror = () => setError("WebSocket error. Is the backend running on port 8000?");
    sock.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.error) return setError(m.error);
      if (m.done) return stop();
      setCurrent((c) => [...c, ...m.samples.map((s) => s[0])].slice(-MAX_POINTS));
      setPower((c) => [...c, ...m.samples.map((s) => s[1])].slice(-MAX_POINTS));
      if (m.probs) {
        setProbs(m.probs); setDecision(m.decision);
        setTally((t) => ({ flagged: t.flagged + (m.decision.flag ? 1 : 0), total: t.total + 1 }));
      }
    };
  };

  return (
    <section>
      <div className="controls">
        <label>Source
          <select value={mode} onChange={(e) => setMode(e.target.value)} disabled={running}>
            <option value="replay">Replay recorded session</option>
            <option value="serial">Live serial (Arduino)</option>
          </select>
        </label>
        {mode === "replay" ? (
          <>
            <label>Session
              <select value={session} onChange={(e) => setSession(e.target.value)} disabled={running}>
                {info.sessions.map((s) => <option key={s}>{s}</option>)}
              </select>
            </label>
            <label>Segment
              <select value={segment} onChange={(e) => setSegment(e.target.value)} disabled={running}>
                <option value="test">test (held out)</option>
                <option value="val">validation</option>
                <option value="train">train (seen by model)</option>
              </select>
            </label>
            <label>Speed {speed}x
              <input type="range" min="1" max="20" value={speed} onChange={(e) => setSpeed(+e.target.value)} disabled={running} />
            </label>
          </>
        ) : (
          <label>Port
            <input list="ports" value={port} onChange={(e) => setPort(e.target.value)} disabled={running} placeholder="COM3 or /dev/ttyACM0" />
            <datalist id="ports">{ports.map((p) => <option key={p} value={p} />)}</datalist>
          </label>
        )}
        <label>Flag threshold {threshold.toFixed(2)}
          <input type="range" min="0.05" max="0.95" step="0.05" value={threshold} onChange={(e) => setThreshold(+e.target.value)} disabled={running} />
        </label>
        <button className="primary" onClick={running ? stop : start}>{running ? "Stop" : "Start"}</button>
      </div>
      {error && <p className="error">{error}</p>}

      <div className="grid">
        <div className={`card ${running ? "live" : ""}`}>
          <Trace data={current} label="Current (mA)" />
          <Trace data={power} label="Power (mW)" color="#e76f51" />
        </div>
        <div className="card">
          <Gauge value={decision ? decision.p_trojan : 0} />
          <div className={`badge ${decision ? (decision.flag ? "bad" : "ok") : ""}`}>
            {decision ? (decision.flag ? "SUSPECTED TROJAN" : "LOOKS CLEAN") : "AWAITING 128 SAMPLES"}
          </div>
          {probs && Object.entries(probs).map(([k, v]) => (
            <div key={k} className={`bar ${decision && decision.top === k ? "top" : ""}`}><span>{k}</span><div><i style={{ width: `${v * 100}%` }} /></div><em>{(v * 100).toFixed(0)}%</em></div>
          ))}
          <p className="muted">Windows flagged: {tally.flagged} of {tally.total}</p>
        </div>
      </div>
    </section>
  );
}
