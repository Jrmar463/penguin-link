// This laptop's app settings: units, theme, text size and language
// (QGroundControl's Units and App settings, Betaflight's dark theme and UI
// scale). They belong to the person at this laptop, not to the drone, so
// they live in local storage and never go through Core.
import { UNIT_SETS, type SpeedUnit, type TempUnit, type Unit, type UnitSet, type WeightUnit } from './units';

export type Theme = 'dark' | 'light' | 'system';
export type Prefs = UnitSet & {
  theme: Theme;
  /** Percent: 90, 100, 115 or 130. */
  textSize: number;
  language: string;
  /** Connect by itself when a drone is plugged in (F2). */
  autoConnect: boolean;
};

export const TEXT_SIZES = [
  { v: 90, label: 'Small' },
  { v: 100, label: 'Normal' },
  { v: 115, label: 'Big' },
  { v: 130, label: 'Biggest' },
];
export const LANGUAGES = [{ v: 'en', label: 'English' }];

export const DEFAULT_PREFS: Prefs = { ...UNIT_SETS.us, theme: 'dark', textSize: 100, language: 'en', autoConnect: true };
const KEY = 'penguin-link.prefs';

const pick = <T>(v: unknown, ok: readonly T[], d: T): T => (ok.includes(v as T) ? (v as T) : d);

/** Read saved settings, keeping only values the app knows. */
export function cleanPrefs(raw: unknown): Prefs {
  const r = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>;
  const d = DEFAULT_PREFS;
  return {
    length: pick<Unit>(r.length, ['ft', 'm'], d.length),
    speed: pick<SpeedUnit>(r.speed, ['ft/s', 'mph', 'm/s', 'km/h'], d.speed),
    temp: pick<TempUnit>(r.temp, ['F', 'C'], d.temp),
    weight: pick<WeightUnit>(r.weight, ['oz', 'g'], d.weight),
    theme: pick<Theme>(r.theme, ['dark', 'light', 'system'], d.theme),
    textSize: pick(r.textSize, TEXT_SIZES.map((t) => t.v), d.textSize),
    language: pick(r.language, LANGUAGES.map((l) => l.v), d.language),
    autoConnect: typeof r.autoConnect === 'boolean' ? r.autoConnect : d.autoConnect,
  };
}

function load(): Prefs {
  try {
    return cleanPrefs(JSON.parse(localStorage.getItem(KEY) ?? '{}'));
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

class PrefsStore {
  p = $state<Prefs>(load());
  /** The computer is set to light mode (for theme "system"). */
  #osLight = $state(false);

  constructor() {
    if (typeof window !== 'undefined' && window.matchMedia) {
      const mq = window.matchMedia('(prefers-color-scheme: light)');
      this.#osLight = mq.matches;
      mq.addEventListener?.('change', (e) => (this.#osLight = e.matches));
    }
  }

  get theme(): 'dark' | 'light' {
    return this.p.theme === 'system' ? (this.#osLight ? 'light' : 'dark') : this.p.theme;
  }

  set(change: Partial<Prefs>) {
    this.p = cleanPrefs({ ...this.p, ...change });
    try {
      localStorage.setItem(KEY, JSON.stringify(this.p));
    } catch {
      /* storage refused (private window, sandboxed preview): keep it for this visit */
    }
  }
  reset() {
    this.set({ ...DEFAULT_PREFS });
  }
}

export const prefs = new PrefsStore();
