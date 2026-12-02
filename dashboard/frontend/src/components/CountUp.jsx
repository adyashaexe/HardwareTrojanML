import { useEffect, useState } from "react";

export default function CountUp({ value, decimals = 1, suffix = "" }) {
  const [v, setV] = useState(0);
  useEffect(() => {
    let raf, t0;
    const tick = (t) => {
      t0 ??= t;
      const k = Math.min((t - t0) / 900, 1);
      setV(value * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  return <>{v.toFixed(decimals)}{suffix}</>;
}
