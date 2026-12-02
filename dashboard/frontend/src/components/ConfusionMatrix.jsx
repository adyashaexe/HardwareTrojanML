import CountUp from "./CountUp.jsx";

export default function ConfusionMatrix({ classes, matrix }) {
  const max = Math.max(...matrix.flat(), 1);
  return (
    <table className="cm">
      <thead><tr><th>true \ pred</th>{classes.map((c) => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>
        {matrix.map((row, i) => (
          <tr key={classes[i]}>
            <th>{classes[i]}</th>
            {row.map((v, j) => {
              const k = v / max, diag = i === j;
              return (
                <td key={j} style={{ animationDelay: `${(i * row.length + j) * 50}ms`,
                  background: diag ? `rgba(34,211,238,${0.12 + k * 0.7})` : `rgba(251,63,94,${k * 0.75})`,
                  color: k > 0.4 ? "#06101f" : "inherit" }}>
                  <CountUp value={v} decimals={0} />
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
