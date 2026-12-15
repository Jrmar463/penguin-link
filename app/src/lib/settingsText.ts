// Settings: shared types and the plain helpers that turn raw settings into
// words. The engine itself lives in Core (core/penguin_core/settings.py).

/** What a setting means, from the firmware's own docs (Core sends it). */
export type ParamInfo = {
  /** Display name, e.g. "Fence Maximum Altitude". */
  n?: string;
  /** Description. */
  d?: string;
  /** Units, e.g. "m", "s", "cm/s". */
  u?: string;
  /** Usual range [low, high]. */
  r?: [number, number];
  /** Step size. */
  i?: number;
  /** Named choices: value -> label. */
  v?: Record<string, string>;
  /** Bit options: bit number -> label. */
  b?: Record<string, string>;
  reboot?: 1;
  readonly?: 1;
  calibration?: 1;
  volatile?: 1;
  advanced?: 1;
};

export type Change = { name: string; old: number; new: number };

export type HistoryEntry = {
  id: number;
  /** Unix time, seconds. */
  t: number;
  kind: 'change' | 'undo' | 'restore' | 'baseline' | 'outside';
  label: string;
  who: string;
  changes: Change[];
  reboot: string[];
  undo_of: number | null;
  /** Id of the entry that undid this one; 0 if nothing needed writing. */
  undone_by: number | null;
};

export type BackupRow = {
  id: string;
  name: string;
  created: number;
  auto: boolean;
  who: string;
  firmware: string;
  firmware_version: string;
  count: number;
};

export type BackupFile = BackupRow & {
  format: 'penguin-link-backup';
  version: number;
  drone: { key: string; label: string } | null;
  params: Record<string, number>;
};

export type CompareRow = {
  name: string;
  now: number | null;
  want: number;
  pick: boolean;
  status: 'change' | 'missing' | 'skip' | 'calibration';
  why: string;
};

export type CompareResult = {
  rows: CompareRow[];
  same: number;
  other_drone: boolean;
  source: { kind: string; name?: string; mode?: string };
};

/**
 * Same as Core's tidy(): a clean number for people that is still exactly what
 * the flight controller stores (0.30000001 -> 0.3; device IDs like 2753035 stay whole).
 */
export function tidy(v: number): number {
  const f = Math.fround(v);
  if (!Number.isFinite(f) || Number.isInteger(f)) return f;
  for (let digits = 6; digits <= 9; digits++) {
    const r = Number(f.toPrecision(digits));
    if (Math.fround(r) === f) return r;
  }
  return f;
}

export function same(a: number | null | undefined, b: number | null | undefined): boolean {
  if (a == null || b == null) return a == b;
  const x = Math.fround(a), y = Math.fround(b);
  return Math.abs(x - y) <= Math.max(1e-6, 1e-6 * Math.max(Math.abs(x), Math.abs(y)));
}

export function label(name: string, info?: ParamInfo): string {
  return info?.n && info.n !== name ? info.n : name;
}

/** Which options of a bitmask setting are on. */
export function bitsOn(value: number, info?: ParamInfo): string[] {
  if (!info?.b || !Number.isInteger(value) || value < 0) return [];
  return Object.entries(info.b)
    .filter(([bit]) => Math.floor(value / 2 ** Number(bit)) % 2 === 1)
    .map(([, l]) => l);
}

/** A value as a person reads it: "1 (Quad)", "2.5 m", "3 options on". */
export function showValue(value: number | null | undefined, info?: ParamInfo): string {
  if (value == null) return 'not on this drone';
  const v = tidy(value);
  const named = info?.v?.[String(v)];
  if (named) return `${v} (${named})`;
  if (info?.b) {
    const on = bitsOn(v, info);
    return on.length === 0 ? `${v} (none)` : on.length <= 2 ? `${v} (${on.join(', ')})` : `${v} (${on.length} options on)`;
  }
  return info?.u ? `${v} ${info.u}` : String(v);
}

/** '' if the value is one the firmware documents, else a short warning. Same rules as Core. */
export function outOfRange(value: number, info?: ParamInfo): string {
  if (!info) return '';
  const v = tidy(value);
  if (info.r && !(info.r[0] - 1e-6 <= value && value <= info.r[1] + 1e-6))
    return `${v} is outside the usual range, ${tidy(info.r[0])} to ${tidy(info.r[1])}`;
  if (info.v && !info.b && !info.r && !Object.keys(info.v).some((k) => same(Number(k), value)))
    return `${v} isn't one of the listed choices`;
  if (info.b && Number.isInteger(value) && value >= 0) {
    let known = 0;
    for (const bit of Object.keys(info.b)) known += 2 ** Number(bit);
    let extra = false;
    for (let bit = 0; bit < 32; bit++) {
      const on = Math.floor(value / 2 ** bit) % 2 === 1;
      if (on && Math.floor(known / 2 ** bit) % 2 === 0) extra = true;
    }
    if (extra) return `${v} turns on options this setting doesn't have`;
  }
  return '';
}

/** The group a setting belongs to: "FENCE_ALT_MAX" -> "FENCE". */
export function groupOf(name: string): string {
  const m = /^([A-Z]+[0-9]*)_/.exec(name);
  return m ? m[1] : name;
}

/**
 * Find settings by name or by plain words, best matches first.
 * "fence height" finds FENCE_ALT_MAX through its display name and description.
 */
export function searchParams(names: string[], info: Record<string, ParamInfo>, query: string): string[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return names;
  const scored: [string, number][] = [];
  for (const name of names) {
    const i = info[name];
    const n = name.toLowerCase(), title = (i?.n ?? '').toLowerCase(), desc = (i?.d ?? '').toLowerCase();
    let score = 0;
    for (const w of words) {
      if (n === w) score += 100;
      else if (n.startsWith(w)) score += 40;
      else if (n.includes(w)) score += 20;
      else if (title.includes(w)) score += 15;
      else if (desc.includes(w)) score += 3;
      else {
        score = -1;
        break;
      }
    }
    if (score > 0) scored.push([name, score]);
  }
  return scored.sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([n]) => n);
}

/** "just now", "5 min ago", "yesterday 14:05", "3 Dec 09:12". */
export function when(t: number, now = Date.now() / 1000): string {
  const s = now - t;
  if (s < 45) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  const d = new Date(t * 1000), today = new Date(now * 1000);
  const hm = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  if (d.toDateString() === today.toDateString()) return `today ${hm}`;
  const y = new Date(today);
  y.setDate(y.getDate() - 1);
  if (d.toDateString() === y.toDateString()) return `yesterday ${hm}`;
  return `${d.toLocaleDateString([], { day: 'numeric', month: 'short' })} ${hm}`;
}

export const KIND_LABEL: Record<HistoryEntry['kind'], string> = {
  change: 'Changed',
  undo: 'Undo',
  restore: 'Restored',
  baseline: 'Baseline',
  outside: 'Changed elsewhere',
};

/** The Undo button's words for an entry. */
export function undoLabel(e: HistoryEntry): string {
  return e.kind === 'undo' ? 'Redo' : 'Undo';
}

/** One line per change: "Fence Maximum Altitude: 10 m → 42 m". */
export function describeChange(c: Change, info?: ParamInfo): string {
  return `${label(c.name, info)}: ${showValue(c.old, info)} → ${showValue(c.new, info)}`;
}

// ---------------------------------------------------------------- files
/**
 * Settings as a file for other tools: Mission Planner / MAVProxy (.param,
 * NAME,VALUE) or QGroundControl (.params, tab separated with vehicle and
 * component IDs, as its ParameterManager writes).
 */
export function toParamFile(params: Record<string, number>, kind: 'mp' | 'qgc', integer: Set<string> = new Set()): string {
  const names = Object.keys(params).sort();
  if (kind === 'mp') return names.map((n) => `${n},${tidy(params[n])}`).join('\n') + '\n';
  const head = '# Onboard parameters for Vehicle 1\n#\n# Saved by Penguin Link\n#\n# Vehicle-Id Component-Id Name Value Type\n';
  return head + names.map((n) => `1\t1\t${n}\t${tidy(params[n])}\t${integer.has(n) ? 6 : 9}`).join('\n') + '\n';
}

/** File name for a download: "Before the lesson" -> "before-the-lesson.json". */
export function fileName(name: string, ext: string): string {
  const base = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'settings';
  return `${base}.${ext}`;
}

/**
 * Read a settings file: a Penguin Link backup (JSON), QGroundControl .params
 * or Mission Planner / MAVProxy .param. Same rules as Core's parse_settings_file.
 */
export function parseSettingsFile(text: string): { params: Record<string, number>; meta: Record<string, any> } {
  text = text.replace(/^﻿/, '');
  if (text.trimStart().startsWith('{')) {
    let doc: any;
    try {
      doc = JSON.parse(text);
    } catch {
      throw new Error("This file isn't a Penguin Link backup (it can't be read)");
    }
    if (doc?.format !== 'penguin-link-backup' || typeof doc.params !== 'object' || !doc.params)
      throw new Error("This file isn't a Penguin Link backup");
    const params: Record<string, number> = {};
    for (const [k, v] of Object.entries(doc.params)) {
      const n = Number(v);
      if (!Number.isFinite(n)) throw new Error("This backup has a setting that isn't a number");
      params[k.toUpperCase()] = n;
    }
    return { params, meta: { kind: 'penguin-link', name: doc.name, drone: doc.drone, created: doc.created } };
  }
  const params: Record<string, number> = {};
  let kind = 'param';
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i];
    const line = raw.split('#')[0].trim();
    if (!line) continue;
    const tabs = raw.trim().split('\t');
    let name: string, value: string;
    if (tabs.length === 5 && /^\d+$/.test(tabs[0].trim()) && /^\d+$/.test(tabs[1].trim())) {
      name = tabs[2].trim();
      value = tabs[3].trim();
      kind = 'qgc';
    } else {
      const parts = line.split(/[ ,\t]+/).filter(Boolean);
      if (parts.length < 2) continue;
      [name, value] = parts;
    }
    if (!/^[A-Za-z0-9_]{1,16}$/.test(name)) throw new Error(`Line ${i + 1}: '${name}' isn't a setting name`);
    const v = Number(value);
    if (value === '' || !Number.isFinite(v)) throw new Error(`Line ${i + 1}: ${name} isn't set to a number (${value})`);
    params[name.toUpperCase()] = v;
  }
  if (!Object.keys(params).length) throw new Error('No settings found in this file');
  return { params, meta: { kind } };
}
