// The app's view of the drone's settings. Every page that changes a setting
// calls settings.save(...): Core checks it with the safety gate, writes it,
// and records it in the drone's history so it can be undone. Pages never
// write a setting any other way.
import { core, type SettingsProblem, type SettingsReply } from './core.svelte';
import type { BackupFile, BackupRow, CompareResult, HistoryEntry, ParamInfo } from './settingsText';

export type SaveOptions = {
  /** Shown in the history, e.g. "Ports: receiver on SERIAL6". Start with the page name. */
  label?: string;
  /** The teacher already saw the "outside the usual range" warning and said yes. */
  allowOutOfRange?: boolean;
};

/** What the last save or undo did, for the "Saved. Undo" bar. */
export type LastChange = { entry: HistoryEntry; t: number };

class SettingsStore {
  params = $state<Record<string, number>>({});
  info = $state<Record<string, ParamInfo>>({});
  history = $state<HistoryEntry[]>([]);
  backups = $state<BackupRow[]>([]);
  /** Busy reading the list from Core. */
  loading = $state(false);
  error = $state('');
  last = $state<LastChange | null>(null);
  #rev = -1;
  #listed = false;
  #drone = '';
  #infoCount = -1;

  get summary() {
    return core.s?.settings ?? null;
  }
  get loaded() {
    return !!this.summary?.loaded;
  }
  get rebootNeeded(): string[] {
    return this.summary?.reboot_needed ?? [];
  }

  /** Called by pages while open: re-reads whatever Core says has changed. */
  async sync(force = false) {
    const s = this.summary;
    if (!core.connected || !s) return;
    if (!force && s.rev === this.#rev && this.#listed) return;
    this.#rev = s.rev;
    await Promise.all([this.list(), this.loadHistory(), this.loadBackups()]);
  }

  async list() {
    if (!this.loaded) return;
    this.loading = true;
    // What each setting means never changes, so it comes once per drone, and
    // again when the number of settings changes (turning a feature on adds some).
    const needInfo = !Object.keys(this.info).length || this.#drone !== this.summary?.drone?.key || this.#infoCount !== this.summary?.count;
    const r = await core.settings<{ params: Record<string, number>; info?: Record<string, ParamInfo> }>('list', { info: needInfo });
    this.loading = false;
    if (!r.ok) {
      this.error = r.error ?? "Couldn't read the settings";
      return;
    }
    this.error = '';
    this.params = r.params;
    if (r.info) {
      this.info = r.info;
      this.#infoCount = Object.keys(r.params).length;
    }
    this.#drone = this.summary?.drone?.key ?? '';
    this.#listed = true;
  }

  async loadHistory() {
    const r = await core.settings<{ history: HistoryEntry[] }>('history');
    if (r.ok) this.history = r.history;
  }

  async loadBackups() {
    const r = await core.settings<{ backups: BackupRow[] }>('backups');
    if (r.ok) this.backups = r.backups;
  }

  /** Read every setting from the drone again. */
  async refresh() {
    this.loading = true;
    const r = await core.settings('refresh', {}, 90000);
    this.loading = false;
    if (r.ok) await this.sync(true);
    return r;
  }

  /** Change one or more settings in one step (one line in the history). */
  async save(changes: Record<string, number>, opts: SaveOptions = {}) {
    const r = await core.settings<{ entry: HistoryEntry | null }>('write', {
      changes,
      label: opts.label ?? '',
      allow_out_of_range: !!opts.allowOutOfRange,
    });
    return this.#after(r);
  }

  async undo(entry: HistoryEntry, force = false) {
    const r = await core.settings<{ entry: HistoryEntry | null }>('undo', { entry: entry.id, force });
    return this.#after(r);
  }

  async apply(changes: Record<string, number>, label: string, kind: 'restore' | 'baseline', allowOutOfRange = false) {
    const r = await core.settings<{ entry: HistoryEntry | null }>('apply', { changes, label, kind, allow_out_of_range: allowOutOfRange }, 120000);
    return this.#after(r);
  }

  async #after<T extends SettingsReply & { entry?: HistoryEntry | null }>(r: T) {
    if (r.ok && r.entry) this.last = { entry: r.entry, t: Date.now() };
    if (r.ok) await this.sync(true);
    return r;
  }

  async makeBackup(name: string) {
    const r = await core.settings<{ backup: BackupRow }>('backup', { name });
    if (r.ok) await this.loadBackups();
    return r;
  }
  async getBackup(id: string) {
    return core.settings<{ file: BackupFile }>('get_backup', { id });
  }
  async renameBackup(id: string, name: string) {
    const r = await core.settings('rename_backup', { id, name });
    if (r.ok) await this.loadBackups();
    return r;
  }
  async deleteBackup(id: string) {
    const r = await core.settings('delete_backup', { id });
    if (r.ok) await this.loadBackups();
    return r;
  }
  compare(args: { against: 'baseline'; mode?: 'radio' | 'no_controller' } | { against: 'backup'; id: string } | { against: 'file'; text: string }) {
    return core.settings<CompareResult>('compare', args);
  }
  async reboot() {
    return core.settings('reboot');
  }
}

export const settings = new SettingsStore();

/** Problems from Core, one line each, for a warning box. */
export function problemLines(r: SettingsReply): SettingsProblem[] {
  return r.problems?.length ? r.problems : r.error ? [{ name: '', kind: 'error', text: r.error }] : [];
}

/** Save a file to the computer (works in the desktop app and the browser). */
export function download(name: string, text: string, type = 'application/json') {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
