import { useMemo, useState } from "react";
import type { Results } from "../../shared/data";
import { eur } from "../../shared/format";
import "./economics.css";

/* What each design costs a year as the engineering hours per room change: everything else stays as measured. */
export function Economics({ data }: { data: Results }) {
  const D = data.results.designs;
  const c = data.costs;
  const [hours, setHours] = useState(c.physics_hours_per_room);
  const keys = ["always_physics", "platform", "platform_no_decision_check"].filter((k) => D[k]);
  const costAt = useMemo(() => (k: string, h: number) => {
    const d = D[k]!;
    const other = d.cost_eur - d.engineer_hours * c.engineer_hour_eur;
    return other + ((d.physics_rooms + d.audit_rooms) * h + d.surrogate_rooms * c.review_hours_per_room) * c.engineer_hour_eur;
  }, [D, c]);
  const hs = Array.from({ length: 31 }, (_, i) => 0.1 + i * 0.05);
  const W = 640, H = 220, x0 = 56, y0 = 12, x1 = W - 12, y1 = H - 30;
  const all = keys.flatMap((k) => hs.map((h) => costAt(k, h)));
  const lo = Math.min(...all) * 0.9, hi = Math.max(...all) * 1.05;
  const X = (h: number) => x0 + ((h - hs[0]!) / (hs[hs.length - 1]! - hs[0]!)) * (x1 - x0);
  const Y = (v: number) => y1 - ((v - lo) / (hi - lo)) * (y1 - y0);
  const gap = costAt("platform", hours) - costAt("always_physics", hours);
  const be = data.results.derived.break_even_hours_per_room;
  return (
    <div className="econ">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Cost a year against engineering hours per room, for calculating every room and for the platform">
        {[0.25, 0.5, 0.75, 1, 1.25, 1.5].map((h) => <text key={h} x={X(h)} y={H - 10} className="tick">{h} h</text>)}
        {[lo, (lo + hi) / 2, hi].map((v) => <text key={v} x={x0 - 6} y={Y(v) + 4} className="tick end">{eur(v)}</text>)}
        {keys.map((k) => (
          <path key={k} className={`line line-${k}`} d={hs.map((h, i) => `${i ? "L" : "M"}${X(h).toFixed(1)},${Y(costAt(k, h)).toFixed(1)}`).join(" ")} />
        ))}
        {be && <line x1={X(be)} x2={X(be)} y1={y0} y2={y1} className="be" />}
        <line x1={X(hours)} x2={X(hours)} y1={y0} y2={y1} className="cursor" />
      </svg>
      <div className="econ-side">
        <label>
          <span>Engineering hours per room</span>
          <input type="range" min={0.1} max={1.6} step={0.05} value={hours} onChange={(e) => setHours(Number(e.target.value))} />
          <b className="num">{hours.toFixed(2)} h</b>
        </label>
        <p className={gap > 0 ? "worse" : "better"}>
          {gap > 0 ? `The platform costs ${eur(gap)} a year more than calculating every room.` : `The platform saves ${eur(-gap)} a year against calculating every room.`}
        </p>
        <p className="legend"><i className="k-phys" /> engineers, every room <i className="k-plat" /> platform <i className="k-ndc" /> platform, no decision check {be ? <>· breaks even at <b className="num">{be.toFixed(2)} h</b></> : null}</p>
      </div>
    </div>
  );
}
