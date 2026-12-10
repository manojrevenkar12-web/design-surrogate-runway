import type { Results } from "../../shared/data";
import { pct } from "../../shared/format";

/* Share of rooms the platform sends to the engineering calculation, month by month, with market openings marked. */
export function Months({ data }: { data: Results }) {
  const s = data.results.designs[data.lead]?.monthly_fallback_share ?? [];
  if (!s.length) return <p className="lede">No monthly figures in this file.</p>;
  const W = 640, H = 180, x0 = 40, x1 = W - 10, y0 = 14, y1 = H - 28;
  const X = (m: number) => x0 + (m / (s.length - 1)) * (x1 - x0);
  const Y = (v: number) => y1 - v * (y1 - y0);
  const openings = Object.entries(data.markets).filter(([, v]) => v.opens > 0);
  return (
    <svg className="months" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Share of rooms sent to the engineering calculation by month">
      {[0, 0.5, 1].map((v) => <g key={v}><line x1={x0} x2={x1} y1={Y(v)} y2={Y(v)} className="grid" /><text x={x0 - 6} y={Y(v) + 4} className="tick end">{pct(v)}</text></g>)}
      {openings.map(([k, v]) => <g key={k}><line x1={X(v.opens)} x2={X(v.opens)} y1={y0} y2={y1} className="open" /><text x={X(v.opens) + 3} y={y0 + 10} className="tick start">{k}</text></g>)}
      <path d={s.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ")} className="fb" />
      {s.map((_, i) => <text key={i} x={X(i)} y={H - 8} className="tick">{i + 1}</text>)}
    </svg>
  );
}
