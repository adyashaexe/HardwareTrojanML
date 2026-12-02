import { useEffect, useState } from "react";
import { getJSON } from "../api.js";
import CountUp from "./CountUp.jsx";
import ConfusionMatrix from "./ConfusionMatrix.jsx";

const NAMES = { random_forest: "Random Forest", svm: "RBF-SVM", cnn_1d: "1D-CNN" };

export default function Results() {
  const [data, setData] = useState(null);
  const [model, setModel] = useState("cnn_1d");
  const [error, setError] = useState("");

  useEffect(() => { getJSON("/api/results").then(setData).catch((e) => setError(String(e))); }, []);
  if (error) return <p className="error">{error}</p>;
  if (!data) return <p>Computing test-set metrics...</p>;

  const m = data.models[model], b = m.binary;
  const fnr = b.fn / (b.fn + b.tp), fpr = b.fp / (b.fp + b.tn);
  return (
    <section>
      <div className="controls">
        {Object.keys(data.models).map((k) => (
          <button key={k} className={model === k ? "on" : ""} onClick={() => setModel(k)}>{NAMES[k]}</button>
        ))}
      </div>
      <div className="grid">
        <div className="card">
          <h3>Four-class test set</h3>
          <div className="stat"><CountUp value={m.accuracy * 100} suffix="%" /></div><p className="muted">accuracy | weighted F1 <CountUp value={m.f1_weighted} decimals={3} /></p>
          <h3>Binary view (clean vs any Trojan)</h3>
          <p>FNR <b><CountUp value={fnr * 100} suffix="%" /></b> | FPR <b><CountUp value={fpr * 100} suffix="%" /></b></p>
          <p className="muted">TP {b.tp}, FN {b.fn}, FP {b.fp}, TN {b.tn}</p>
        </div>
        <div className="card">
          <h3>Confusion matrix</h3>
          <ConfusionMatrix classes={data.classes} matrix={m.confusion} />
        </div>
      </div>
    </section>
  );
}
