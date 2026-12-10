import { useCallback, useEffect, useState } from "react";

/* Shapes of dashboard/public/data/results.json as `dsr export` writes it. Only the fields the dashboard shows. */
export interface Design {
  undersized_per_year: number; oversize_kw: number; tco2: number; engineer_hours: number; physics_rooms: number; audit_rooms: number;
  surrogate_rooms: number; surrogate_share: number; promotions: number; regressions: number; blocked_by_gate: number; blocked_by_shadow: number;
  rollbacks: number; decision_checks: number; cost_eur: number; monthly_fallback_share: number[];
  per_year: { undersized: number[]; cost_eur: number[] };
}
export interface Claim { id: string; text: string; holds: boolean }
export interface Results {
  split: string; order: string[]; short: Record<string, string>; labels: Record<string, string>; notes: Record<string, string>; lead: string;
  results: {
    seed: number; years: number; projects: number; rooms: number; designs: Record<string, Design>;
    derived: { hours_saved_share: number; cost_vs_physics_eur: number; break_even_hours_per_room: number | null };
  };
  claims: { held: number; total: number; claims: Claim[] } | null;
  markets: Record<string, { opens: number; summer: number; winter: number }>;
  costs: { engineer_hour_eur: number; physics_hours_per_room: number; review_hours_per_room: number };
}

export type Load<T> = { state: "loading" } | { state: "error"; message: string } | { state: "empty" } | { state: "ready"; data: T };

export function useJson<T>(path: string, isEmpty: (d: T) => boolean = () => false): Load<T> & { retry: () => void } {
  const [load, setLoad] = useState<Load<T>>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((a) => a + 1), []);
  useEffect(() => {
    let live = true;
    setLoad({ state: "loading" });
    fetch(path)
      .then(async (r) => {
        if (r.status === 404) { if (live) setLoad({ state: "empty" }); return; }
        if (!r.ok) throw new Error(`${path} answered HTTP ${r.status}`);
        const data = (await r.json()) as T;
        if (live) setLoad(isEmpty(data) ? { state: "empty" } : { state: "ready", data });
      })
      .catch((e: Error) => { if (live) setLoad({ state: "error", message: e.message }); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, attempt]);
  return { ...load, retry } as Load<T> & { retry: () => void };
}
