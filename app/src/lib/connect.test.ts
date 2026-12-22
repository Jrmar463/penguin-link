import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { BrowserCore } from './browserCore';
import { helpForLink, helpForPort, portLine } from './linkHelp';
import { LEARN } from './learn';
import { exportProfile, importProfile, practiceProfile, type Profile } from './profiles';
import { DEVICE_CARDS, shownCards } from '../screens/devices/cards';
import type { UsbPort } from './core.svelte';

const CODES = ['busy', 'permission', 'gone', 'open_failed', 'silent', 'no_heartbeat', 'px4_later', 'betaflight_later', 'unplugged', 'udp_busy', 'start_failed'];

describe('connect help cards', () => {
  it('explains every link problem with a why and a real Learn more', () => {
    for (const code of CODES) {
      const h = helpForLink({ code, text: `Problem ${code}`, device: 'COM5' }, { retry: () => {}, practice: () => {}, devices: () => {} });
      expect(h.what, code).toBeTruthy();
      expect(h.why, code).toBeTruthy();
      if (h.learn) expect(LEARN[h.learn], code).toBeTruthy();
    }
  });

  it('offers a Try again button for a busy port', () => {
    const h = helpForLink({ code: 'busy', text: 'COM5 is busy', device: 'COM5' }, { retry: () => {} });
    expect(h.fix?.label).toBe('Try again');
  });

  it('warns about DFU and driverless ports, not normal ones', () => {
    const base: UsbPort = { device: 'COM5', kind: 'flight_controller', name: 'Flight controller', board: 'MatekH743', firmware: 'ardupilot', vid: 0x1209, pid: 0x5740, usb_id: '1209:5740', primary: true, has_port: true, driver_problem: 0, manufacturer: 'ArduPilot', product: 'MatekH743', description: '' } as unknown as UsbPort;
    expect(helpForPort(base)).toBeNull();
    expect(helpForPort({ ...base, kind: 'dfu', has_port: false, device: 'usb:0483:df11' })?.what).toMatch(/flashing/i);
    expect(helpForPort({ ...base, driver_problem: 28 })?.level).toBe('warn');
    expect(portLine(base)).toBe('Flight controller · MatekH743 · COM5');
  });
});

describe('device cards', () => {
  it('shows only devices in use or added, never later-phase ones', () => {
    const none = { wifiProfile: false, usbPi: false, forwarding: false };
    expect(shownCards([], none)).toEqual([]);
    expect(shownCards(['backup', 'camera'], none)).toEqual(['backup']);
    expect(shownCards([], { ...none, wifiProfile: true, usbPi: true })).toEqual(['wifi', 'pi']);
    expect(DEVICE_CARDS.filter((c) => c.later).map((c) => c.id)).toEqual(['radio', 'gamepad', 'camera']);
  });

  it('keeps the chosen device cards in a profile, dropping junk', () => {
    const p = { ...practiceProfile(), devices: ['wifi', 42, 'x'.repeat(80)] } as unknown as Profile;
    const r = importProfile(exportProfile(p));
    expect('error' in r).toBe(false);
    if (!('error' in r)) expect(r.profile.devices).toEqual(['wifi']);
  });
});

describe('preview practice drone: connect', () => {
  let core: BrowserCore;
  let got: any[];
  beforeEach(async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearInterval', 'performance'] });
    got = [];
    core = new BrowserCore();
    // Its settings load from a file, in real time that fake timers don't move.
    await vi.dynamicImportSettled();
    core.onmessage = (ev) => got.push(JSON.parse(ev.data));
  });
  afterEach(() => {
    core.close();
    vi.useRealTimers();
  });

  async function link(op: string, args: object = {}) {
    core.send(JSON.stringify({ type: 'link', id: op, op, args }));
    await Promise.resolve();
    return got.filter((m) => m.type === 'link' && m.id === op).at(-1);
  }
  const lastState = () => got.filter((m) => m.type === 'state').at(-1);

  it('starts with no drone and refuses to arm', async () => {
    await vi.advanceTimersByTimeAsync(600);
    expect(got.find((m) => m.type === 'hello').connected).toBe(false);
    expect(lastState().link.status).toBe('off');
    core.send(JSON.stringify({ type: 'command', id: 'a', name: 'arm' }));
    await Promise.resolve();
    expect(got.find((m) => m.id === 'a').error).toMatch(/No drone/);
  });

  it('connects a plugged-in board by itself and names its ports', async () => {
    await vi.advanceTimersByTimeAsync(400);
    await link('auto', { on: true });
    await link('pretend_plug', { kind: 'ardupilot' });
    await vi.advanceTimersByTimeAsync(1600);
    const s = lastState();
    expect(s.link.status).toBe('on');
    expect(s.link.board.name).toBe('MatekH743');
    expect(got.filter((m) => m.type === 'hello').at(-1).connected).toBe(true);
    const b = await link('board');
    expect(b.board.ports.length).toBeGreaterThan(4);
    expect(b.live['1'].tx_rate).toBeGreaterThan(0);
    // Pulling the cable out drops the link and says why.
    await link('pretend_unplug', { device: 'COM5' });
    await vi.advanceTimersByTimeAsync(400);
    expect(lastState().link.problem.code).toBe('unplugged');
  });

  it('names a Betaflight board without driving it', async () => {
    await vi.advanceTimersByTimeAsync(400);
    await link('pretend_plug', { kind: 'betaflight' });
    const r = await link('connect', { kind: 'serial', device: 'COM6' });
    expect(r.link.status).toBe('identified');
    expect(r.link.problem.code).toBe('betaflight_later');
    expect(r.link.board.ardupilot_targets).toContain('MatekH743');
  });

  it('refuses bad port names and changes while armed', async () => {
    await vi.advanceTimersByTimeAsync(400);
    expect((await link('connect', { kind: 'serial', device: 'rm -rf' })).ok).toBe(false);
    await link('connect', { kind: 'practice' });
    core.send(JSON.stringify({ type: 'command', id: 'arm', name: 'arm' }));
    await Promise.resolve();
    if (got.find((m) => m.id === 'arm')?.ok) {
      const r = await link('disconnect');
      expect(r.ok).toBe(false);
      expect(r.error).toMatch(/Land/);
    }
  });
});
