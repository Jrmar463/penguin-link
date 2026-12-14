import { describe, expect, it } from 'vitest';
import { bodyToNed, calibrationError, insideBox, moveTarget } from './moves';
import { exportProfile, importProfile, practiceProfile } from './profiles';
import { HARD_MAX, presetBox, PRESETS_FT, within } from './area';
import { coreUrl } from './core.svelte';
import { FT, snap } from './units';

describe('moves', () => {
  it('forward follows the heading', () => {
    const d = bodyToNed(1, 0, 90);
    expect(d.north).toBeCloseTo(0);
    expect(d.east).toBeCloseTo(1);
  });
  it('right of north is east', () => {
    const p = moveTarget({ north: 0, east: 0, altitude: 1 }, 'right', 1.524, 0);
    expect(p).toEqual({ north: 0, east: 1.524, altitude: 1 });
  });
  it('up changes only height', () => {
    expect(moveTarget({ north: 1, east: 1, altitude: 1 }, 'up', 0.5, 45)).toEqual({ north: 1, east: 1, altitude: 1.5 });
  });
  it('box check and calibration', () => {
    const b = presetBox(PRESETS_FT[0], 1);
    expect(insideBox({ north: 6, east: 1.8, altitude: 2 }, b)).toBe(true);
    expect(insideBox({ north: 0, east: 2, altitude: 2 }, b)).toBe(false);
    expect(calibrationError(1.524, 1.676)).toBe(10);
    expect(calibrationError(0, 1)).toBeNull();
  });
});

describe('area', () => {
  it('never past 40 x 40 x 40 ft', () => {
    const b = within(presetBox({ w: 100, l: 100, h: 100 }, 5), HARD_MAX);
    expect(b.half_width_east * 2).toBeCloseTo(40 * FT);
    expect(b.max_altitude).toBeCloseTo(40 * FT);
    expect(b.max_speed).toBe(2);
  });
  it('snaps to whole feet', () => expect(snap(1.0, 'ft')).toBeCloseTo(3 * FT));
});

describe('profiles', () => {
  it('round-trips through a file with a new id', () => {
    const p = practiceProfile();
    const r = importProfile(exportProfile(p));
    expect('profile' in r).toBe(true);
    if ('profile' in r) {
      expect(r.profile.name).toBe(p.name);
      expect(r.profile.markers.length).toBe(2);
      expect(r.profile.id).not.toBe(p.id);
    }
  });
  it('refuses other files', () => {
    expect(importProfile('nope')).toHaveProperty('error');
    expect(importProfile('{"format":"x"}')).toHaveProperty('error');
    expect(importProfile(JSON.stringify({ format: 'penguin-link-profile', version: 2 }))).toHaveProperty('error');
  });
  it('drops bad boxes and markers', () => {
    const p: any = practiceProfile();
    p.classBox = { half_width_north: -1 };
    p.markers.push({ name: 'bad', kind: 'laser', north: 0, east: 0 });
    const r = importProfile(JSON.stringify({ format: 'penguin-link-profile', version: 1, profile: p }));
    expect('profile' in r && r.profile.classBox).toBe(null);
    expect('profile' in r && r.profile.markers.length).toBe(2);
  });
});

it('core url', () => {
  expect(coreUrl('10.42.0.1')).toBe('ws://10.42.0.1:8765/ws');
  expect(coreUrl('penguin.local:9000')).toBe('ws://penguin.local:9000/ws');
});
