import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import type { Results } from "../../shared/data";
import { eur, f1, int, pct } from "../../shared/format";
import "./designs.css";

export function Designs({ data }: { data: Results }) {
  const D = data.results.designs;
  const [open, setOpen] = useState<string | null>(data.lead);
  return (
    <div className="designs" role="list">
      <div className="designs-head" aria-hidden="true">
        <span>Design</span><span>Engineer hours</span><span>By surrogate</span><span>Regressions shipped</span><span>Oversized kW</span><span>Cost a year</span>
      </div>
      {data.order.map((k) => {
        const d = D[k];
        if (!d) return null;
        return (
          <div key={k} role="listitem" className={`design ${k === data.lead ? "design-lead" : ""}`}>
            <button className="design-row" aria-expanded={open === k} onClick={() => setOpen(open === k ? null : k)}>
              <span className="design-name">{data.labels[k]}</span>
              <span className="num">{int(d.engineer_hours)} h</span>
              <span className="num">{pct(d.surrogate_share)}</span>
              <span className="num">{f1(d.regressions)}</span>
              <span className="num">{int(d.oversize_kw)}</span>
              <span className="num">{eur(d.cost_eur)}</span>
            </button>
            <AnimatePresence initial={false}>
              {open === k && (
                <motion.div className="design-note" initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
                  transition={{ duration: 0.22, ease: [0.2, 0, 0, 1] }}>
                  <p>{data.notes[k]}</p>
                  <p className="facts">
                    <span>stopped at the gate <b className="num">{f1(d.blocked_by_gate)}</b></span>
                    <span>stopped in shadow <b className="num">{f1(d.blocked_by_shadow)}</b></span>
                    <span>rollbacks <b className="num">{f1(d.rollbacks)}</b></span>
                    <span>buildings checked by hand <b className="num">{int(d.decision_checks)}</b></span>
                  </p>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        );
      })}
    </div>
  );
}
