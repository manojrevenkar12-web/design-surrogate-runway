export const eur = (v: number) => {
  const a = Math.abs(v), s = v < 0 ? "−" : "";
  return a >= 1e6 ? `${s}€${(a / 1e6).toFixed(2)}m` : `${s}€${Math.round(a / 1000)}k`;
};
export const f1 = (v: number) => v.toFixed(1);
export const pct = (v: number) => `${Math.round(100 * v)}%`;
export const int = (v: number) => Math.round(v).toLocaleString("en-GB");
