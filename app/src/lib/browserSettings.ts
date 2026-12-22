// The practice drone's settings engine, for the preview build (no Core
// program). It follows the same rules as core/penguin_core/settings.py and
// answers the same "settings" requests, so the pages behave the same. Like
// Core's practice drone, it starts fresh each time and keeps its history and
// backups in memory. The real app always uses Core.
import {
  outOfRange,
  parseSettingsFile,
  same,
  tidy,
  type BackupFile,
  type Change,
  type CompareRow,
  type HistoryEntry,
  type ParamInfo,
} from './settingsText';

type Practice = { params: Record<string, number>; integer: string[]; info: Record<string, ParamInfo> };
type Reply = Record<string, any> & { ok: boolean };

// Mission Planner's ParamFile skip list: counters and ground readings.
const NEVER_RESTORE = new Set([
  'SYSID_SW_MREV', 'WP_TOTAL', 'CMD_TOTAL', 'FENCE_TOTAL', 'SYS_NUM_RESETS', 'ARSPD_OFFSET', 'GND_ABS_PRESS', 'GND_TEMP',
  'BARO1_GND_PRESS', 'BARO2_GND_PRESS', 'BARO3_GND_PRESS', 'BARO_GND_TEMP', 'CMD_INDEX', 'LOG_LASTFILE', 'FORMAT_VERSION',
]);

// Copy of core/penguin_core/baseline.py (keep the two the same).
const COMMON = { FS_GCS_ENABLE: 5, FS_GCS_TIMEOUT: 3, FS_CRASH_CHECK: 1, FENCE_ENABLE: 1, FENCE_TYPE: 1, FENCE_ALT_MAX: 2.5, FENCE_ACTION: 4, FENCE_MARGIN: 0.5 };
const WITH_RADIO = { FS_THR_ENABLE: 3 };
const NO_CONTROLLER = { FS_THR_ENABLE: 0, FS_GCS_TIMEOUT: 2, ARMING_CHECK: 2 ** 20 - 1 - 1 - 64, FENCE_ALT_MAX: 2.0 };
export function safetyParams(noController: boolean): Record<string, number> {
  return { ...COMMON, ...(noController ? NO_CONTROLLER : WITH_RADIO) };
}

// The practice drone's own choices on top of a fresh ArduCopter (practice.py).
const PRACTICE = { FS_THR_ENABLE: 1, FS_GCS_ENABLE: 1, FS_GCS_TIMEOUT: 5, WPNAV_SPEED: 100, DISARM_DELAY: 15,
  // Wired like a Penguin: Pi, flow sensor, receiver.
  SERIAL1_PROTOCOL: 2, SERIAL1_BAUD: 921, SERIAL5_PROTOCOL: 1, SERIAL5_BAUD: 115, SERIAL5_OPTIONS: 1024, SERIAL6_PROTOCOL: 23,
};

class Problem extends Error {
  constructor(text: string, public problems: { name: string; kind: string; text: string }[] = [], public canOverride = false) {
    super(text);
  }
}

function skipped(name: string, info: ParamInfo = {}): string {
  if (NEVER_RESTORE.has(name) || name.startsWith('STAT_')) return 'The drone keeps count of this by itself';
  if (info.readonly) return 'Read-only: the drone sets this itself';
  if (info.volatile) return 'The drone changes this by itself';
  return '';
}

export class BrowserSettings {
  params: Record<string, number> = {};
  info: Record<string, ParamInfo> = {};
  #integer = new Set<string>();
  #history: HistoryEntry[] = [];
  #nextId = 1;
  #backups = new Map<string, BackupFile>();
  #seen: Record<string, number> = {};
  rev = 0;
  /** Settings that need a restart: name -> value at start-up. */
  #restart = new Map<string, number>();
  loaded = false;
  /** Restarting: the link is down until this time (performance.now()). */
  downUntil = 0;
  #ready: Promise<void>;

  constructor(load: () => Promise<Practice> = async () => (await import('../../../core/penguin_core/data/practice_drone.json')).default as unknown as Practice) {
    this.#ready = load().then((d) => {
      this.params = { ...d.params, ...PRACTICE };
      this.info = d.info;
      this.#integer = new Set(d.integer);
      this.#seen = { ...this.params };
      this.loaded = true;
      this.rev++;
    });
  }

  summary() {
    const n = Object.keys(this.params).length;
    return { loaded: this.loaded, count: n, total: n, rev: this.rev, reboot_needed: this.rebootNeeded(), drone: { key: 'practice', label: 'Practice drone' } };
  }

  rebootNeeded(): string[] {
    return [...this.#restart].filter(([n, boot]) => !same(this.params[n], boot)).map(([n]) => n).sort();
  }

  /** One "settings" request. `armed` comes from the practice drone; the preview has no PIN. */
  async handle(op: string, args: any, armed: boolean): Promise<Reply> {
    await this.#ready;
    try {
      if (['write', 'undo', 'apply', 'reboot'].includes(op)) {
        if (performance.now() < this.downUntil) throw new Problem('The drone is not connected');
        if (armed) throw new Problem('Change settings after landing, with the motors off');
      }
      return { ok: true, ...this.#op(op, args ?? {}) };
    } catch (e) {
      if (e instanceof Problem) return { ok: false, error: e.message, problems: e.problems, can_override: e.canOverride };
      return { ok: false, error: e instanceof Error ? e.message : 'That settings request was missing something' };
    }
  }

  #op(op: string, a: any): Record<string, any> {
    switch (op) {
      case 'list': {
        if (a.info === false) return { params: { ...this.params }, ...this.summary() };
        const info: Record<string, ParamInfo> = {};
        for (const k of Object.keys(this.params)) if (this.info[k]) info[k] = this.info[k];
        return { params: { ...this.params }, info, ...this.summary() };
      }
      case 'refresh':
        return { count: Object.keys(this.params).length, outside: null };
      case 'write':
        return { entry: this.write(a.changes ?? {}, String(a.label ?? '').slice(0, 120), 'teacher', 'change', !!a.allow_out_of_range) };
      case 'undo':
        return { entry: this.undo(Number(a.entry), !!a.force) };
      case 'history':
        return { history: [...this.#history].reverse() };
      case 'backups':
        return { backups: [...this.#backups.values()].map(row).sort((x, y) => y.created - x.created) };
      case 'backup':
        return { backup: row(this.makeBackup(String(a.name ?? ''))) };
      case 'get_backup':
        return { file: this.#backup(a.id) };
      case 'rename_backup': {
        const b = this.#backup(a.id);
        if (!String(a.name ?? '').trim()) throw new Problem('Give the backup a name');
        b.name = String(a.name).trim().slice(0, 80);
        this.rev++;
        return { backup: row(b) };
      }
      case 'delete_backup':
        this.#backup(a.id);
        this.#backups.delete(a.id);
        this.rev++;
        return {};
      case 'compare':
        return this.compare(a);
      case 'apply': {
        const kind = a.kind ?? 'restore';
        if (kind !== 'restore' && kind !== 'baseline') throw new Problem('Apply is for a restore or the baseline');
        const changes = a.changes ?? {};
        if (!Object.keys(changes).length) return { entry: null };
        const allow = kind === 'baseline' || !!a.allow_out_of_range;
        this.plan(changes, allow);
        this.makeBackup(`Before: ${a.label ?? 'Restore'}`, true);
        return { entry: this.write(changes, String(a.label ?? 'Restore'), 'teacher', kind, allow) };
      }
      case 'reboot':
        this.params.STAT_BOOTCNT = (this.params.STAT_BOOTCNT ?? 0) + 1;
        this.#restart.clear();
        this.downUntil = performance.now() + 2000;
        this.rev++;
        return {};
      default:
        throw new Problem(`Unknown settings request '${op}'`);
    }
  }

  plan(changes: Record<string, unknown>, allowOutOfRange: boolean): Change[] {
    const problems: { name: string; kind: string; text: string }[] = [];
    const plan: Change[] = [];
    let hard = false;
    for (const [raw, rawValue] of Object.entries(changes)) {
      const name = raw.toUpperCase(), info = this.info[name] ?? {}, lbl = info.n ?? name;
      if (!(name in this.params)) {
        problems.push({ name, kind: 'unknown', text: `This drone has no setting called ${name}` });
        hard = true;
        continue;
      }
      const value = typeof rawValue === 'number' ? rawValue : rawValue === '' || rawValue == null ? NaN : Number(rawValue);
      if (!Number.isFinite(value)) {
        problems.push({ name, kind: 'number', text: `${lbl} must be a number` });
        hard = true;
        continue;
      }
      const old = this.params[name];
      if (same(old, value)) continue;
      if (info.readonly) {
        problems.push({ name, kind: 'readonly', text: `${lbl} is read-only: the drone sets it itself` });
        hard = true;
        continue;
      }
      if (this.#integer.has(name) && !Number.isInteger(value)) {
        problems.push({ name, kind: 'whole', text: `${lbl} needs a whole number` });
        hard = true;
        continue;
      }
      const warn = outOfRange(value, info);
      if (warn && !allowOutOfRange) problems.push({ name, kind: 'range', text: `${lbl}: ${warn}` });
      plan.push({ name, old: tidy(old), new: tidy(value) });
    }
    if (problems.length) {
      const text = problems.length === 1 ? problems[0].text : `${problems.length} settings need a look before saving`;
      throw new Problem(text, problems, !hard);
    }
    return plan;
  }

  write(changes: Record<string, unknown>, label: string, who: string, kind: HistoryEntry['kind'], allow: boolean, undoOf: number | null = null): HistoryEntry | null {
    const plan = this.plan(changes, allow);
    if (!plan.length) return null;
    plan.sort((x, y) => Number(x.name.endsWith('_ENABLE')) - Number(y.name.endsWith('_ENABLE')));
    for (const c of plan) this.params[c.name] = c.new;
    if (!label) label = plan.length === 1 ? `Changed ${plan[0].name}` : `Changed ${plan.length} settings`;
    const entry = this.#record(kind, label, who, plan, undoOf);
    this.#seen = { ...this.params };
    return entry;
  }

  #record(kind: HistoryEntry['kind'], label: string, who: string, changes: Change[], undoOf: number | null): HistoryEntry {
    const reboot = changes.filter((c) => this.info[c.name]?.reboot).map((c) => c.name).sort();
    for (const c of changes) if (reboot.includes(c.name) && !this.#restart.has(c.name)) this.#restart.set(c.name, c.old);
    const e: HistoryEntry = { id: this.#nextId++, t: Date.now() / 1000, kind, label, who, changes, reboot, undo_of: undoOf, undone_by: null };
    this.#history = [...this.#history, e].slice(-500);
    this.rev++;
    return e;
  }

  undo(id: number, force: boolean): HistoryEntry | null {
    const e = this.#history.find((x) => x.id === id);
    if (!e) throw new Problem("That change isn't in this drone's history any more");
    if (e.undone_by !== null) throw new Problem('That change was already undone');
    const moved = e.changes.filter((c) => c.name in this.params && !same(this.params[c.name], c.new));
    if (moved.length && !force) {
      const problems = moved.map((c) => ({
        name: c.name,
        kind: 'moved',
        text: `${this.info[c.name]?.n ?? c.name} was changed again since (it is ${tidy(this.params[c.name])} now). Undo puts it back to ${c.old}.`,
      }));
      throw new Problem(problems.length === 1 ? problems[0].text : `${moved.length} of these settings were changed again since`, problems, true);
    }
    const changes: Record<string, number> = {};
    for (const c of e.changes) if (c.name in this.params) changes[c.name] = c.old;
    const label = e.kind === 'undo' ? `Redo: ${e.label.replace(/^Undo: /, '')}` : `Undo: ${e.label}`;
    const n = this.write(changes, label, 'teacher', 'undo', true, id);
    e.undone_by = n ? n.id : 0;
    this.rev++;
    return n;
  }

  makeBackup(name: string, auto = false): BackupFile {
    const now = Date.now();
    const d = new Date(now);
    const pad = (x: number, n = 2) => String(x).padStart(n, '0');
    const id = `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}-${pad(now % 1000, 3)}`;
    const b: BackupFile = {
      format: 'penguin-link-backup', version: 1, id,
      name: name.trim() || `Backup ${d.toLocaleDateString([], { day: '2-digit', month: 'short', year: 'numeric' })}, ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`,
      created: now / 1000, auto, who: 'teacher', drone: { key: 'practice', label: 'Practice drone' },
      firmware: 'ardupilot', firmware_version: 'practice', params: { ...this.params }, count: Object.keys(this.params).length,
    };
    this.#backups.set(id, b);
    this.rev++;
    return b;
  }

  #backup(id: unknown): BackupFile {
    const b = this.#backups.get(String(id));
    if (!b) throw new Problem("That backup isn't here any more");
    return b;
  }

  compare(a: any) {
    let wanted: Record<string, number>, sourceKey: string | null = null, source: Record<string, any>;
    if ((a.against ?? 'baseline') === 'baseline') {
      const mode = a.mode ?? (this.params.FS_THR_ENABLE ? 'radio' : 'no_controller');
      wanted = safetyParams(mode === 'no_controller');
      source = { kind: 'baseline', mode };
    } else if (a.against === 'backup') {
      const b = this.#backup(a.id);
      wanted = b.params;
      sourceKey = b.drone?.key ?? null;
      source = { kind: 'backup', name: b.name };
    } else if (a.against === 'file') {
      let parsed;
      try {
        parsed = parseSettingsFile(String(a.text ?? ''));
      } catch (e) {
        throw new Problem((e as Error).message);
      }
      wanted = parsed.params;
      sourceKey = parsed.meta.drone?.key ?? '';
      source = parsed.meta;
    } else throw new Problem('Compare with the baseline, a backup or a file');
    const other = sourceKey !== null && sourceKey !== 'practice';
    const rows: CompareRow[] = [];
    let sameCount = 0;
    for (const name of Object.keys(wanted).sort()) {
      const want = tidy(wanted[name]), info = this.info[name] ?? {};
      const r: CompareRow = { name, now: this.params[name] ?? null, want, pick: true, status: 'change', why: '' };
      if (!(name in this.params)) Object.assign(r, { pick: false, status: 'missing', why: "This drone doesn't have this setting" });
      else if (same(this.params[name], want)) {
        sameCount++;
        continue;
      } else if (skipped(name, info)) Object.assign(r, { pick: false, status: 'skip', why: skipped(name, info) });
      else if (info.calibration && other)
        Object.assign(r, { pick: false, status: 'calibration', why: 'Calibration from a different drone. Usually leave this as it is.' });
      else r.why = source.kind === 'baseline' ? '' : outOfRange(want, info); // the baseline's indoor values are low on purpose
      rows.push(r);
    }
    return { rows, same: sameCount, other_drone: other, source };
  }
}

function row(b: BackupFile) {
  const { params: _p, format: _f, version: _v, drone: _d, ...rest } = b;
  return { ...rest, count: Object.keys(b.params).length };
}
