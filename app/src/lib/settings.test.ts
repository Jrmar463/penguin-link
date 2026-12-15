import { describe, expect, it } from 'vitest';
import { BrowserSettings, safetyParams } from './browserSettings';
import {
  bitsOn,
  describeChange,
  fileName,
  outOfRange,
  parseSettingsFile,
  same,
  searchParams,
  showValue,
  tidy,
  toParamFile,
  type ParamInfo,
} from './settingsText';

const FENCE: ParamInfo = { n: 'Fence Maximum Altitude', u: 'm', r: [10, 1000] };
const FRAME: ParamInfo = { n: 'Frame Class', v: { '1': 'Quad', '2': 'Hexa' } };
const CHECKS: ParamInfo = { n: 'Arm Checks', b: { '0': 'All', '1': 'Barometer', '2': 'Compass' } };

describe('settings words', () => {
  it('rounds like a 32-bit float', () => {
    expect(tidy(0.30000001192092896)).toBe(0.3);
    expect(tidy(2753035)).toBe(2753035); // device IDs must survive a restore
    expect(Math.fround(tidy(0.123456789))).toBe(Math.fround(0.123456789));
    expect(same(0.3, Math.fround(0.3))).toBe(true);
    expect(same(1, 2)).toBe(false);
  });
  it('shows values with units, names and options', () => {
    expect(showValue(42, FENCE)).toBe('42 m');
    expect(showValue(1, FRAME)).toBe('1 (Quad)');
    expect(showValue(6, CHECKS)).toBe('6 (Barometer, Compass)');
    expect(bitsOn(6, CHECKS)).toEqual(['Barometer', 'Compass']);
    expect(showValue(null)).toBe('not on this drone');
    expect(describeChange({ name: 'FENCE_ALT_MAX', old: 100, new: 42 }, FENCE)).toBe('Fence Maximum Altitude: 100 m → 42 m');
  });
  it('warns about unusual values, like Core does', () => {
    expect(outOfRange(5, FENCE)).toMatch(/usual range, 10 to 1000/);
    expect(outOfRange(50, FENCE)).toBe('');
    expect(outOfRange(7, FRAME)).toMatch(/listed choices/);
    expect(outOfRange(8, CHECKS)).toMatch(/options this setting doesn't have/);
  });
  it('finds settings by plain words', () => {
    const info = { FENCE_ALT_MAX: FENCE, FRAME_CLASS: FRAME };
    expect(searchParams(['FENCE_ALT_MAX', 'FRAME_CLASS'], info, 'maximum altitude')).toEqual(['FENCE_ALT_MAX']);
    expect(searchParams(['FENCE_ALT_MAX', 'FRAME_CLASS'], info, 'frame')[0]).toBe('FRAME_CLASS');
  });
  it('writes and reads Mission Planner, QGroundControl and Penguin files', () => {
    const p = { FENCE_ALT_MAX: 42, FRAME_CLASS: 1 };
    expect(parseSettingsFile(toParamFile(p, 'mp')).params).toEqual(p);
    const q = parseSettingsFile(toParamFile(p, 'qgc', new Set(['FRAME_CLASS'])));
    expect(q.params).toEqual(p);
    expect(q.meta.kind).toBe('qgc');
    expect(parseSettingsFile(JSON.stringify({ format: 'penguin-link-backup', params: p })).params).toEqual(p);
    expect(() => parseSettingsFile('FENCE_ALT_MAX,abc')).toThrow(/number/);
    expect(() => parseSettingsFile('')).toThrow(/No settings/);
    expect(fileName('Before the lesson!', 'json')).toBe('before-the-lesson.json');
  });
});

describe('preview practice drone settings', () => {
  it('has a real ArduCopter setting list', async () => {
    const s = new BrowserSettings();
    const r = await s.handle('list', {}, false);
    expect(Object.keys(r.params).length).toBeGreaterThan(1000);
    expect(r.info.FENCE_ALT_MAX.n).toBe('Fence Maximum Altitude');
  });
  it('change, history, undo and redo', async () => {
    const s = new BrowserSettings();
    await s.handle('list', {}, false);
    const before = s.params.FENCE_ALT_MAX;
    const w = await s.handle('write', { changes: { FENCE_ALT_MAX: 42 }, label: 'Ceiling' }, false);
    expect(w.ok).toBe(true);
    expect(s.params.FENCE_ALT_MAX).toBe(42);
    const u = await s.handle('undo', { entry: w.entry.id }, false);
    expect(u.entry.label).toBe('Undo: Ceiling');
    expect(s.params.FENCE_ALT_MAX).toBe(before);
    const redo = await s.handle('undo', { entry: u.entry.id }, false);
    expect(redo.entry.label).toBe('Redo: Ceiling');
    const h = await s.handle('history', {}, false);
    expect(h.history.map((e: any) => e.kind)).toEqual(['undo', 'undo', 'change']);
  });
  it('refuses while armed and explains bad values', async () => {
    const s = new BrowserSettings();
    expect((await s.handle('write', { changes: { FENCE_ALT_MAX: 42 } }, true)).error).toMatch(/after landing/);
    const r = await s.handle('write', { changes: { NOPE: 1, FRAME_CLASS: 1.5, FENCE_ALT_MAX: 2 } }, false);
    expect(r.can_override).toBe(false);
    expect(r.problems.map((p: any) => p.kind).sort()).toEqual(['range', 'unknown', 'whole']);
    const ok = await s.handle('write', { changes: { FENCE_ALT_MAX: 2 }, allow_out_of_range: true }, false);
    expect(ok.ok).toBe(true);
  });
  it('backup, compare, restore in one step, baseline', async () => {
    const s = new BrowserSettings();
    const b = await s.handle('backup', { name: 'good' }, false);
    await s.handle('write', { changes: { FENCE_ALT_MAX: 30, FENCE_RADIUS: 80 } }, false);
    const c = await s.handle('compare', { against: 'backup', id: b.backup.id }, false);
    expect(c.rows.map((r: any) => r.name)).toEqual(['FENCE_ALT_MAX', 'FENCE_RADIUS']);
    const want = Object.fromEntries(c.rows.map((r: any) => [r.name, r.want]));
    const a = await s.handle('apply', { changes: want, label: 'Restore: good', kind: 'restore' }, false);
    expect(a.entry.changes).toHaveLength(2);
    expect((await s.handle('backups', {}, false)).backups[0].name).toBe('Before: Restore: good');
    const base = await s.handle('compare', { against: 'baseline' }, false);
    expect(base.source.mode).toBe('radio');
    const bw = Object.fromEntries(base.rows.map((r: any) => [r.name, r.want]));
    expect((await s.handle('apply', { changes: bw, label: 'Penguin baseline', kind: 'baseline' }, false)).ok).toBe(true);
    expect((await s.handle('compare', { against: 'baseline' }, false)).rows).toEqual([]);
    expect(safetyParams(true).FS_THR_ENABLE).toBe(0);
  });
  it('restart clears the restart warning', async () => {
    const s = new BrowserSettings();
    await s.handle('write', { changes: { FRAME_CLASS: 2 } }, false);
    expect(s.summary().reboot_needed).toEqual(['FRAME_CLASS']);
    await s.handle('reboot', {}, false);
    expect(s.summary().reboot_needed).toEqual([]);
    expect((await s.handle('write', { changes: { FRAME_CLASS: 1 } }, false)).error).toMatch(/not connected/); // still restarting
    s.downUntil = 0;
    // Undoing back to the start-up value means no restart is needed after all.
    const w = await s.handle('write', { changes: { FRAME_CLASS: 1 } }, false);
    expect(s.summary().reboot_needed).toEqual(['FRAME_CLASS']);
    await s.handle('undo', { entry: w.entry.id }, false);
    expect(s.summary().reboot_needed).toEqual([]);
  });
});
