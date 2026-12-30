import { useEffect, useState } from "react";
import { api } from "../api";

export default function DatasetView() {
  const [data, setData] = useState(null);
  const [filter, setFilter] = useState("all");

  useEffect(() => {
    api("/api/datasets").then(setData).catch(() => setData(null));
  }, []);

  const rows = (data?.sessions ?? []).filter((r) => filter === "all" || r.split === filter);

  return (
    <div className="card">
      <div className="section-head">
        <h2 className="section-title">Dataset &amp; Outlier Hygiene</h2>
        <div className="controls" style={{ marginBottom: 0 }}>
          <span className="section-meta mono">
            {data?.totals ? `${data.totals.files} files · ${data.totals.rows.toLocaleString()} rows · ${data.totals.dropped} dropped` : "Loading…"}
          </span>
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">All splits</option>
            <option value="train">train</option>
            <option value="val">val</option>
            <option value="test">test</option>
          </select>
        </div>
      </div>
      <div className="table-wrap" style={{ maxHeight: 420, overflowY: "auto" }}>
        <table>
          <thead><tr><th>File</th><th>Variant</th><th>Label</th><th>Rows</th><th>Dropped</th><th>Split</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.file}>
                <td>{r.file}</td>
                <td>{r.variant}</td>
                <td><span className={`badge ${r.label === "clean" ? "badge-ok" : "badge-alert"}`}>{r.label}</span></td>
                <td>{r.rows}</td>
                <td style={{ color: r.dropped > 0 ? "#d9a05b" : undefined }}>{r.dropped}</td>
                <td><span className="badge badge-warn">{r.split}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
