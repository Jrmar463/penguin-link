// Lengths are metres inside the app and in Core. Students see feet by default.
export type Unit = 'ft' | 'm';
export const FT = 0.3048;

export const toUnit = (m: number, u: Unit) => (u === 'ft' ? m / FT : m);
export const fromUnit = (v: number, u: Unit) => (u === 'ft' ? v * FT : v);
/** Grid step for snapping: 1 ft, or 0.25 m. */
export const snapStep = (u: Unit) => (u === 'ft' ? FT : 0.25);
export const snap = (m: number, u: Unit) => {
  const st = snapStep(u);
  return Math.round(m / st) * st;
};
export function fmt(m: number, u: Unit, digits?: number): string {
  const v = toUnit(m, u);
  const d = digits ?? (u === 'ft' ? (Math.abs(v) < 10 ? 1 : 0) : 2);
  return `${Number(v.toFixed(d))} ${u}`;
}
