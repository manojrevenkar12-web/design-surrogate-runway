import { motion, useReducedMotion } from "motion/react";
import type { Results } from "../../shared/data";
import { f1 } from "../../shared/format";
import "./units.css";

/* One square per undersized plant a year: the hero. Each design's row fills once, on load. */
export function Units({ data }: { data: Results }) {
  const reduce = useReducedMotion();
  const D = data.results.designs;
  const order = [...data.order].sort((a, b) => (D[b]?.undersized_per_year ?? 0) - (D[a]?.undersized_per_year ?? 0));
  return (
    <div className="units" role="list" aria-label="Undersized plants a year by design, one square per plant">
      {order.map((k, row) => {
        const n = D[k]?.undersized_per_year ?? 0;
        const whole = Math.floor(n), part = n - whole;
        return (
          <div key={k} role="listitem" className={`units-row ${k === data.lead ? "lead" : ""}`}>
            <span className="units-name">{data.short[k]}</span>
            <span className="units-squares" aria-label={`${f1(n)} undersized plants a year`}>
              {Array.from({ length: whole }, (_, i) => (
                <motion.i key={i} initial={reduce ? false : { opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }}
                  transition={{ duration: 0.18, delay: reduce ? 0 : Math.min(0.4, row * 0.05 + i * 0.004), ease: [0.2, 0, 0, 1] }} />
              ))}
              {part > 0.05 && <i className="partial" style={{ width: `calc(var(--unit) * ${part.toFixed(2)})` }} />}
            </span>
            <b className="num">{f1(n)}</b>
          </div>
        );
      })}
    </div>
  );
}
