export default function ConfusionMatrix({ matrix = [[0, 0], [0, 0]], classes = ["clean", "trojan"], title = "CNN-1D Confusion Matrix" }) {
  return (
    <div className="card">
      <div className="section-head">
        <h3 className="section-title">{title}</h3>
        <span className="section-meta">Rows: true · Cols: pred</span>
      </div>
      <div className="cm-grid">
        {matrix.flatMap((row, r) =>
          row.map((val, c) => (
            <div key={`${r}-${c}`} className={`cm-cell ${r === c ? (r === 0 ? "ok" : "alert") : ""}`}>
              <div className="section-meta mono">{classes[r]} → {classes[c]}</div>
              <div className="kpi-num mono" style={{ marginTop: 4, fontSize: 24 }}>{val}</div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
