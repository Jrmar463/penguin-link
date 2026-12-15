// Ctrl K search: find any setting, page or word by its plain-English name.
// Like Betaflight Configurator's settings search (an index of every setting
// with its tab and section, ranked label > section > tab > key, then jump to
// the tab and flash the row), plus the drone's own settings by their
// ArduPilot names and notes, plain-word synonyms, and Learn more entries.
//
// Pure functions only, so it is easy to test. The open/close state and the
// "jump there" are in search.svelte.ts.

export type SearchKind = 'setting' | 'page' | 'tool' | 'workspace' | 'app' | 'learn';

/** Where an item takes you. */
export type SearchTarget =
  | { screen: string; setup?: string; anchor?: string }
  | { prefs: string }
  | { learn: string };

export type SearchItem = {
  /** Unique, and the data-search-id of the row to flash when there is one. */
  id: string;
  kind: SearchKind;
  /** What people see first, in plain words. */
  label: string;
  /** Where it lives, like "Setup › All settings". */
  where: string;
  /** Extra words that should find it (code names, other ways to say it). */
  words?: string;
  /** Long description: matched last and weakly. */
  about?: string;
  /** Hidden from Student view unless the search names it exactly. */
  advanced?: boolean;
  /** Only a teacher can change it (it still shows, read-only, for students). */
  teacherOnly?: boolean;
  go: SearchTarget;
};

/** Ways people say things, mapped to the words settings use. */
const SYNONYMS: Record<string, string[]> = {
  height: ['altitude', 'alt', 'high'],
  high: ['altitude', 'alt', 'height'],
  altitude: ['height', 'alt'],
  low: ['minimum', 'min'],
  speed: ['velocity', 'spd', 'fast'],
  fast: ['speed', 'velocity'],
  battery: ['batt', 'voltage', 'volt'],
  radio: ['rc', 'receiver', 'controller', 'throttle'],
  controller: ['radio', 'rc', 'receiver'],
  remote: ['radio', 'rc', 'controller'],
  wall: ['fence', 'box', 'area'],
  box: ['fence', 'area'],
  fence: ['box', 'area', 'limit'],
  limit: ['max', 'maximum', 'fence'],
  max: ['maximum', 'limit'],
  lost: ['failsafe', 'fs'],
  failsafe: ['fs'],
  motor: ['mot', 'esc'],
  motors: ['mot', 'esc'],
  light: ['led', 'ntf'],
  lights: ['led', 'ntf'],
  compass: ['mag', 'compass'],
  level: ['ahrs', 'trim', 'accel'],
  port: ['serial', 'uart'],
  ports: ['serial', 'uart'],
  wire: ['serial', 'port'],
  arm: ['arming'],
  password: ['pin'],
  pin: ['password', 'unlock'],
  colour: ['color', 'theme'],
  color: ['colour', 'theme'],
  dark: ['theme'],
  feet: ['units', 'ft'],
  metres: ['units', 'm'],
  meters: ['units', 'm'],
  claw: ['gripper', 'grip'],
};

const norm = (s: string) => s.toLowerCase().replace(/[_\-./]+/g, ' ');

function wordHit(word: string, text: string): boolean {
  if (text.includes(word)) return true;
  return (SYNONYMS[word] ?? []).some((w) => text.includes(w));
}

/**
 * Best matches first. Like Betaflight's rankSettings, an exact or leading
 * match on the label beats a match on where it lives, which beats a code
 * name, which beats the long description. Every word must match somewhere.
 * Lower score = better.
 */
export function rankSearch(items: SearchItem[], query: string, opts: { teacher?: boolean; limit?: number } = {}): SearchItem[] {
  const q = norm(query).trim();
  if (!q) return [];
  const words = q.split(/\s+/);
  const scored: [SearchItem, number][] = [];
  for (const it of items) {
    const label = norm(it.label);
    const where = norm(it.where);
    const code = norm(`${it.id} ${it.words ?? ''}`);
    const about = norm(it.about ?? '');
    const exactCode = it.kind === 'setting' && norm(it.id.replace(/^param:/, '')) === q;
    if (it.advanced && !opts.teacher && !exactCode) continue;
    let score: number;
    if (exactCode || label === q) score = 0;
    else if (label.startsWith(q)) score = 1;
    else if (label.includes(q)) score = 2;
    else if (words.every((w) => wordHit(w, label))) score = 3;
    else if (words.every((w) => wordHit(w, `${label} ${code}`))) score = 4;
    else if (words.every((w) => wordHit(w, `${label} ${where} ${code}`))) score = 5;
    else if (words.every((w) => wordHit(w, `${label} ${where} ${code} ${about}`))) score = 7;
    else continue;
    // Pages and app settings before the thousand raw settings, at the same score.
    if (it.kind !== 'setting' && score > 0) score -= 0.5;
    if (it.advanced) score += 0.25;
    // BATT2_MONITOR, BATT3_MONITOR...: the first one (BATT_MONITOR) comes first.
    if (/^param:[A-Z]+[0-9]+_/.test(it.id)) score += 0.1;
    scored.push([it, score]);
  }
  return scored
    .sort((a, b) => a[1] - b[1] || a[0].label.length - b[0].label.length || a[0].label.localeCompare(b[0].label))
    .slice(0, opts.limit ?? 30)
    .map(([it]) => it);
}

/** Drone settings as search items (the firmware's own names and notes). */
export function settingItems(
  params: Record<string, number>,
  info: Record<string, { n?: string; d?: string; advanced?: 1 }>,
  where = 'Setup › All settings',
): SearchItem[] {
  return Object.keys(params).map((name) => {
    const i = info[name];
    return {
      id: `param:${name}`,
      kind: 'setting' as const,
      label: i?.n && i.n !== name ? i.n : name,
      where,
      words: name,
      about: i?.d,
      advanced: !!i?.advanced,
      teacherOnly: true,
      go: { screen: 'setup', setup: 'params', anchor: name },
    };
  });
}
