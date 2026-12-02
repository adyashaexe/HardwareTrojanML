import { useState } from "react";
import LiveMonitor from "./components/LiveMonitor.jsx";
import Results from "./components/Results.jsx";

export default function App() {
  const [tab, setTab] = useState("live");
  return (
    <div className="app">
      <header>
        <div><h1>HardwareTrojanML</h1><div className="sub">Power side-channel Trojan screening</div></div>
        <nav>
          <button className={tab === "live" ? "on" : ""} onClick={() => setTab("live")}>Live monitor</button>
          <button className={tab === "results" ? "on" : ""} onClick={() => setTab("results")}>Model results</button>
        </nav>
      </header>
      <p className="notice">
        Research prototype. The model was trained on one recording session per class, so live
        predictions on new sessions may be much less accurate than the reported test numbers.
      </p>
      {tab === "live" ? <LiveMonitor /> : <Results />}
    </div>
  );
}
