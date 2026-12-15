// Units. Inside the app and in Core everything is metric (metres, m/s, °C,
// grams). People see what they picked in Settings (QGroundControl's Units
// group: distance, speed, temperature, weight). Students see feet by default.
export type Unit = 'ft' | 'm';
export type SpeedUnit = 'ft/s' | 'mph' | 'm/s' | 'km/h';
export type TempUnit = 'F' | 'C';
export type WeightUnit = 'oz' | 'g';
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

const SPEED: Record<SpeedUnit, number> = { 'ft/s': FT, mph: 0.44704, 'm/s': 1, 'km/h': 1 / 3.6 };
export const SPEED_UNITS = Object.keys(SPEED) as SpeedUnit[];
/** m/s to the chosen speed unit, and back. */
export const toSpeed = (ms: number, u: SpeedUnit) => ms / SPEED[u];
export const fromSpeed = (v: number, u: SpeedUnit) => v * SPEED[u];
export const fmtSpeed = (ms: number, u: SpeedUnit, digits = 1) => `${Number(toSpeed(ms, u).toFixed(digits))} ${u}`;

export const toTemp = (c: number, u: TempUnit) => (u === 'F' ? (c * 9) / 5 + 32 : c);
export const fmtTemp = (c: number, u: TempUnit) => `${Math.round(toTemp(c, u))} °${u}`;

export const toWeight = (g: number, u: WeightUnit) => (u === 'oz' ? g / 28.349523125 : g);
export const fmtWeight = (g: number, u: WeightUnit) => `${Number(toWeight(g, u).toFixed(u === 'oz' ? 1 : 0))} ${u}`;

export type UnitSet = { length: Unit; speed: SpeedUnit; temp: TempUnit; weight: WeightUnit };
/** One-click sets, so nobody has to pick four things. */
export const UNIT_SETS: Record<'us' | 'metric', UnitSet> = {
  us: { length: 'ft', speed: 'ft/s', temp: 'F', weight: 'oz' },
  metric: { length: 'm', speed: 'm/s', temp: 'C', weight: 'g' },
};
/** Which one-click set these match, or 'mixed'. */
export function unitSetOf(u: UnitSet): 'us' | 'metric' | 'mixed' {
  for (const k of ['us', 'metric'] as const) {
    const s = UNIT_SETS[k];
    if (s.length === u.length && s.speed === u.speed && s.temp === u.temp && s.weight === u.weight) return k;
  }
  return 'mixed';
}
