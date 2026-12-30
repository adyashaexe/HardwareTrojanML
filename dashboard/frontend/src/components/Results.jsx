import ConfusionMatrix from "./ConfusionMatrix";
import CountUp from "./CountUp";

export default function Results({ data }) {
  if (!data?.models) {
    return <div className="card"><span className="section-meta">Loading model metrics…</span></div>;
  }
  const entries = Object.entries(data.models);
  const cnnCm = data.models.cnn_1d?.confusion;

  return (
    <div className="grid-2">
      <div className="card">
        <div className="section-head">
          <h2 className="section-title">Held-Out Test Comparison</h2>
          <span className="section-meta mono">t={Number(data.cnn_threshold ?? 0.5).toFixed(2)}</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Model</th>
                <th>Accuracy</th>
                <th>Weighted F1</th>
                <th>TP / FP</th>
                <th>TN / FN</th>
              </tr>
            </thead>
            <tbody>
              {entries.map(([name, m]) => (
                <tr key={name}>
                  <td>{name}</td>
                  <td><CountUp value={m.accuracy} decimals={3} /></td>
                  <td><CountUp value={m.f1_weighted} decimals={3} /></td>
                  <td>{m.binary ? `${m.binary.tp} / ${m.binary.fp}` : "—"}</td>
                  <td>{m.binary ? `${m.binary.tn} / ${m.binary.fn}` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {cnnCm && <ConfusionMatrix matrix={cnnCm} classes={data.classes ?? ["clean", "trojan"]} />}
    </div>
  );
}
