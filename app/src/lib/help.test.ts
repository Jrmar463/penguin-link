import { describe, expect, it } from 'vitest';
import { byImportance, helpForError, type Help } from './help';
import { LEARN } from './learn';
import { TEACH, teachFor } from './teach';
import { rankSearch, settingItems, type SearchItem } from './search';
import { UNIT_SETS, fmtSpeed, fmtTemp, fmtWeight, fromSpeed, toSpeed, unitSetOf } from './units';
import { DEFAULT_PREFS, cleanPrefs } from './prefs.svelte';
import { SETUP_PAGES, SETUP_TOOLS } from '../screens/setup/pages';

describe('help cards', () => {
  it('puts the most important problem first and keeps order inside a level', () => {
    const h = (what: string, level: Help['level']): Help => ({ what, level });
    const list = byImportance([h('a', 'info'), h('b', 'warn'), h('c', 'stop'), h('d', 'warn')]);
    expect(list.map((x) => x.what)).toEqual(['c', 'b', 'd', 'a']);
  });

  it("explains Core's refusals with why, how to fix and Learn more", () => {
    const pin = helpForError('Ask your teacher to unlock settings');
    expect(pin.why).toBeTruthy();
    expect(pin.fix).toEqual({ label: 'Switch to Teacher view', go: 'teacher' });
    expect(pin.learn).toBe('teacher-pin');
    const box = helpForError('That point is outside the flight box');
    expect(box.steps?.length).toBeGreaterThan(0);
    expect(box.learn).toBe('flight-area');
  });

  it('still makes a card for a message it has never seen', () => {
    const h = helpForError('Something new went wrong');
    expect(h).toMatchObject({ level: 'warn', what: 'Something new went wrong' });
  });

  it('only points at Learn more entries that exist', () => {
    const texts = [
      'Ask your teacher to unlock flying', 'That PIN is not right', 'A PIN is 4 to 8 numbers',
      'Finish the pre-flight checklist first', 'With no radio controller, open the Stop page', 'Turn on the radio controller first',
      'That point is outside the flight box', 'Height must be between 0.3 and 2 m', 'Take off before moving',
      'Arm the drone before take-off', 'Change settings after landing, with the motors off',
      "The drone doesn't know where it is yet", 'The drone is not connected', 'Battery too low to arm',
    ];
    for (const t of texts) {
      const h = helpForError(t);
      expect(h.why, t).toBeTruthy();
      if (h.learn) expect(LEARN[h.learn], `${t} -> ${h.learn}`).toBeTruthy();
    }
    for (const [k, t] of Object.entries(TEACH)) for (const w of t.words ?? []) expect(LEARN[w], `${k} -> ${w}`).toBeTruthy();
  });

  it('keeps Learn more short enough for a student', () => {
    for (const [id, e] of Object.entries(LEARN)) {
      const sentences = e.kid.split(/[.!?](\s|$)/).filter((s) => s.trim().length > 1);
      expect(sentences.length, id).toBeLessThanOrEqual(3);
    }
  });
});

describe('Teach this', () => {
  it("uses a page's own notes, then its workspace's", () => {
    expect(teachFor('setup', 'history')?.key).toBe('setup/history');
    expect(teachFor('setup', 'ports')?.key).toBe('setup');
    expect(teachFor('fly')?.key).toBe('fly');
    expect(teachFor('plan')).toBeNull();
    const own = { what: 'x', say: [], mistakes: [] };
    expect(teachFor('setup', 'ports', own)).toEqual({ key: 'setup/ports', teach: own });
  });
});

describe('Ctrl K search', () => {
  const params = { FENCE_ALT_MAX: 2, FENCE_ENABLE: 1, BATT_LOW_VOLT: 14, FS_THR_ENABLE: 1, SERIAL6_BAUD: 115, INS_ACC2_ID: 1 };
  const info = {
    FENCE_ALT_MAX: { n: 'Fence Maximum Altitude', d: 'Maximum altitude allowed before geofence triggers' },
    FENCE_ENABLE: { n: 'Fence enable/disable' },
    BATT_LOW_VOLT: { n: 'Low battery voltage', d: 'Battery voltage that triggers a low battery failsafe.' },
    FS_THR_ENABLE: { n: 'Throttle Failsafe Enable', d: 'The throttle failsafe allows you to configure a software failsafe activated by a setting on the throttle input channel' },
    SERIAL6_BAUD: { n: 'Serial 6 Baud Rate' },
    INS_ACC2_ID: { n: 'Accelerometer2 ID', advanced: 1 as const },
  };
  const items: SearchItem[] = [
    ...settingItems(params, info),
    { id: 'pref:units', kind: 'app', label: 'Units: feet or metres', where: 'Settings', words: 'units ft m', go: { prefs: 'units' } },
    { id: 'setup:ports', kind: 'page', label: 'Ports', where: 'Setup', words: 'What is plugged in where', go: { screen: 'setup', setup: 'ports' } },
  ];
  const top = (q: string, teacher = false) => rankSearch(items, q, { teacher })[0]?.id;

  it('finds a setting by its plain-English name', () => {
    expect(top('height limit')).toBe('param:FENCE_ALT_MAX');
    expect(top('fence height')).toBe('param:FENCE_ALT_MAX');
    expect(top('low battery')).toBe('param:BATT_LOW_VOLT');
    expect(top('lost radio')).toBe('param:FS_THR_ENABLE');
  });

  it('finds a setting by its code name, typed any way', () => {
    expect(top('FENCE_ALT_MAX')).toBe('param:FENCE_ALT_MAX');
    expect(top('fence alt max')).toBe('param:FENCE_ALT_MAX');
  });

  it('puts pages before raw settings with the same match', () => {
    expect(top('ports')).toBe('setup:ports');
    expect(top('feet')).toBe('pref:units');
  });

  it('hides advanced settings from students unless named exactly', () => {
    expect(rankSearch(items, 'accelerometer').map((r) => r.id)).not.toContain('param:INS_ACC2_ID');
    expect(rankSearch(items, 'accelerometer', { teacher: true }).map((r) => r.id)).toContain('param:INS_ACC2_ID');
    expect(top('INS_ACC2_ID')).toBe('param:INS_ACC2_ID');
  });

  it('finds nothing for an empty search or nonsense', () => {
    expect(rankSearch(items, '  ')).toEqual([]);
    expect(rankSearch(items, 'zzzz qqq')).toEqual([]);
  });

  it("every page's search entry has a unique id", () => {
    const ids = [...SETUP_PAGES, ...SETUP_TOOLS].flatMap((p) => (p.search ?? []).map((e) => e.id));
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe('units and app settings', () => {
  it('converts speed, temperature and weight', () => {
    expect(fmtSpeed(1, 'ft/s')).toBe('3.3 ft/s');
    expect(fmtSpeed(1, 'mph')).toBe('2.2 mph');
    expect(fmtSpeed(1, 'km/h')).toBe('3.6 km/h');
    expect(fromSpeed(toSpeed(1.5, 'mph'), 'mph')).toBeCloseTo(1.5);
    expect(fmtTemp(100, 'F')).toBe('212 °F');
    expect(fmtTemp(45, 'C')).toBe('45 °C');
    expect(fmtWeight(250, 'oz')).toBe('8.8 oz');
  });

  it('knows the one-click unit sets', () => {
    expect(unitSetOf(UNIT_SETS.us)).toBe('us');
    expect(unitSetOf(UNIT_SETS.metric)).toBe('metric');
    expect(unitSetOf({ ...UNIT_SETS.us, temp: 'C' })).toBe('mixed');
  });

  it('starts in feet and dark, and ignores values it does not know', () => {
    expect(cleanPrefs(null)).toEqual(DEFAULT_PREFS);
    expect(DEFAULT_PREFS.length).toBe('ft');
    expect(cleanPrefs({ length: 'm', theme: 'purple', textSize: 999, speed: 'knots' })).toEqual({ ...DEFAULT_PREFS, length: 'm' });
  });
});
