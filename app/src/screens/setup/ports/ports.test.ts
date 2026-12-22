import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import drone from '../../../../../core/penguin_core/data/practice_drone.json';
import { BrowserCore } from '../../../lib/browserCore';
import { BrowserSettings } from '../../../lib/browserSettings';
import { LEARN } from '../../../lib/learn';
import type { Board } from '../../../lib/core.svelte';
import { isMavlink, mavlinkMax, otherDevices, passthrough, readPorts, toBps, toCode, toSettings } from './ardupilot';
import { DEVICES, assign, checkPorts, suggestPenguin, wires, type CheckContext, type DeviceId, type Live, type PortRow } from './model';
import { noticed } from './remember';
import { wiringSheet } from './sheet';

type Params = Record<string, number>;
const info = drone.info as any;
const FRESH = drone.params as Params; // a real ArduCopter 4.6.3, out of the box
const PENGUIN: Params = { ...FRESH, SERIAL1_BAUD: 921, SERIAL3_PROTOCOL: -1, SERIAL4_PROTOCOL: -1, SERIAL5_PROTOCOL: 1, SERIAL5_BAUD: 115, SERIAL5_OPTIONS: 1024, SERIAL6_PROTOCOL: 23, SERIAL2_PROTOCOL: -1 };

const port = (n: number, uart: string, label: string, tx: string, rx: string, more = {}) =>
  ({ n, name: `SERIAL${n}`, uart, label, usb: false, tx, rx, flow: false, dma: true, default: '', ...more });
const board = {
  name: 'MatekH743', firmware: 'ardupilot', source: 'board_id', variants: [], mcu: 'STM32H743', maker: '', known: true,
  ports: [port(0, 'OTG1', 'USB', '', '', { usb: true }), port(1, 'UART7', 'Telem1', 'PE8', 'PE7'), port(2, 'USART1', 'Telem2', 'PA9', 'PA10'), port(3, 'USART2', 'GPS1', 'PD5', 'PD6'),
    port(4, 'USART3', 'GPS2', 'PD8', 'PD9'), port(5, 'UART8', 'Spare', 'PE1', 'PE0'), port(6, 'UART4', 'Spare', 'PB9', 'PB8'), port(7, 'USART6', 'RC input', 'PC6', '', { dma: false })],
} as Board;

const read = (p: Params, known: Record<number, DeviceId> = {}, reboot: string[] = []) => readPorts(p, info, board, known, reboot);
function check(p: Params, o: { known?: Record<number, DeviceId>; live?: Record<number, Partial<Live>>; reboot?: string[]; rows?: PortRow[] } = {}) {
  const now = { ...p };
  const rows = o.rows ?? read(p, o.known, o.reboot);
  const ctx: CheckContext = {
    live: o.live ? Object.fromEntries(Object.entries(o.live).map(([n, l]) => [n, { rx: 0, tx: 0, garbled: false, ...l }])) : null,
    mavlinkMax: mavlinkMax(board), isMavlink: (r) => isMavlink(p, r),
    apply: (e) => Object.assign(now, toSettings(p, e)),
  };
  const checks = checkPorts(rows, ctx);
  return { checks, ids: checks.map((c) => c.id), fix: (id: string) => (checks.find((c) => c.id === id)!.fix!.run!(), now) };
}

describe('reading ArduPilot ports', () => {
  it("knows the Penguin's Pi, flow sensor and receiver", () => {
    const by = Object.fromEntries(read(PENGUIN).map((r) => [r.name, r.device.id]));
    expect(by).toMatchObject({ SERIAL1: 'pi', SERIAL5: 'flow', SERIAL6: 'receiver', SERIAL3: 'none' });
    expect(read(PENGUIN).find((r) => r.n === 1)).toMatchObject({ label: 'Telem1', tx: 'PE8', rx: 'PE7', bps: 921600 });
  });
  it('reads a fresh ArduCopter, and a board it does not know', () => {
    expect(read(FRESH).map((r) => r.device.id)).toEqual(['telem', 'telem', 'telem', 'gps', 'gps', 'none', 'none', 'none']);
    const bare = readPorts(FRESH, info, null);
    expect(bare).toHaveLength(8);
    expect(bare[0].usb && bare[7].canListen).toBe(true);
  });
  it("uses ArduPilot's short speed codes both ways", () => {
    for (const [code, bps] of [[57, 57600], [115, 115200], [921, 921600], [1500, 1500000], [12500000, 12500000], [0, 57600], [250, 250000]]) expect(toBps(code)).toBe(bps);
    expect([toCode(921600), toCode(9600), toCode(12500000)]).toEqual([921, 9, 12500000]);
  });
  it('can still name every job ArduPilot has', () => {
    const jobs = Object.keys(info.SERIAL1_PROTOCOL.v).map(Number);
    const others = otherDevices(info).map((o) => Number(o.id.slice(6)));
    for (const v of jobs) {
      const r = read({ ...FRESH, SERIAL2_PROTOCOL: v })[2];
      expect(r.device.name, String(v)).toBeTruthy();
      if (!others.includes(v)) expect(DEVICES.map((d) => d.id), String(v)).toContain(r.device.id);
    }
    expect(others).toContain(10);
  });
  it('remembers which MAVLink part is which', () => {
    const slow = { ...PENGUIN, SERIAL1_BAUD: 57 };
    expect(read(slow)[1].device.id).toBe('telem');
    expect(read(slow, { 1: 'pi' })[1].device.id).toBe('pi');
    // ...but not once the port has a different job.
    expect(read({ ...slow, SERIAL1_PROTOCOL: 5 }, { 1: 'pi' })[1].device.id).toBe('gps');
    expect(noticed(read(PENGUIN), {})).toEqual({ 1: 'pi', 5: 'flow' });
  });
});

describe('changing a port', () => {
  it('fills in the job, speed and options, and touches nothing else', () => {
    const rows = read(FRESH);
    expect(toSettings(FRESH, assign(rows, 1, 'pi'))).toEqual({ SERIAL1_BAUD: 921 });
    expect(toSettings(FRESH, assign(rows, 5, 'flow'))).toEqual({ SERIAL5_PROTOCOL: 1, SERIAL5_OPTIONS: 1024, SERIAL5_BAUD: 115 });
    expect(toSettings(FRESH, assign(rows, 6, 'receiver'))).toEqual({ SERIAL6_PROTOCOL: 23 });
    expect(toSettings(FRESH, assign(rows, 3, 'none'))).toEqual({ SERIAL3_PROTOCOL: -1 });
    expect(toSettings(FRESH, assign(rows, 2, 'proto:10', 115200))).toEqual({ SERIAL2_PROTOCOL: 10 });
  });
  it('turns a flow sensor port back into a Pi port', () => {
    expect(toSettings(PENGUIN, assign(read(PENGUIN), 5, 'pi'))).toEqual({ SERIAL5_PROTOCOL: 2, SERIAL5_OPTIONS: 0, SERIAL5_BAUD: 921 });
  });
  it('keeps wire options like InvertRX', () => {
    const p = { ...FRESH, SERIAL5_OPTIONS: 1 };
    expect(toSettings(p, assign(read(p), 5, 'flow')).SERIAL5_OPTIONS).toBe(1025);
  });
  it('moves a receiver instead of doubling it', () => {
    expect(toSettings(PENGUIN, assign(read(PENGUIN), 2, 'receiver'))).toEqual({ SERIAL2_PROTOCOL: 23, SERIAL6_PROTOCOL: -1 });
  });
  it('leaves out settings the drone does not have', () => {
    expect(toSettings(FRESH, { 1: { flowControl: false }, 9: { device: 'gps' } })).toEqual({});
  });
  it('picks sensible Penguin ports', () => {
    expect(suggestPenguin(read(FRESH))).toEqual({ pi: 1, receiver: 5, flow: 6 });
    expect(suggestPenguin(read(PENGUIN))).toEqual({ pi: 1, receiver: 6, flow: 5 });
  });
});

describe('wiring checks', () => {
  const talking = { 1: { rx: 300 }, 5: { rx: 400 }, 6: { rx: 150 } };
  it('is happy with a Penguin', () => {
    expect(check(PENGUIN, { live: talking }).ids).toEqual([]);
  });
  it('catches a wrong speed, and Fix puts it right', () => {
    const c = check({ ...PENGUIN, SERIAL1_BAUD: 57 }, { known: { 1: 'pi' }, live: { ...talking, 1: { garbled: true } } });
    expect(c.ids).toEqual(['ports:speed:1']);
    expect(c.checks[0].what).toContain('921 600');
    expect(c.fix('ports:speed:1').SERIAL1_BAUD).toBe(921);
  });
  it('catches two receivers, and keeps the one that talks', () => {
    const c = check({ ...PENGUIN, SERIAL2_PROTOCOL: 23 }, { live: talking });
    expect(c.checks[0]).toMatchObject({ id: 'ports:twice:receiver', level: 'stop', ports: [2, 6] });
    expect(c.fix('ports:twice:receiver')).toMatchObject({ SERIAL2_PROTOCOL: -1, SERIAL6_PROTOCOL: 23 });
  });
  it('sees noise on a part whose speed it cannot know', () => {
    expect(check(FRESH, { live: { 2: { garbled: true } } }).ids).toEqual(['ports:noise:2']);
    expect(check(FRESH, { live: { 2: { garbled: true } }, reboot: ['SERIAL2_BAUD'] }).ids).toEqual([]);
  });
  it('puts silent GPS ports on one card', () => {
    const c = check(FRESH, { live: { 3: {}, 4: {} } });
    expect(c.ids).toEqual(['ports:quiet:gps']);
    expect(c.checks[0].what).toBe('SERIAL3 (GPS1) and SERIAL4 (GPS2) are set to GPS, but nothing is talking there.');
    expect(c.fix('ports:quiet:gps')).toMatchObject({ SERIAL3_PROTOCOL: -1, SERIAL4_PROTOCOL: -1 });
  });
  it('says nothing about silence before it has listened', () => {
    expect(check(FRESH).ids).toEqual([]);
  });
  it('catches a port with no RX pad, and a slow port at top speed', () => {
    const p = { ...PENGUIN, SERIAL6_PROTOCOL: -1, SERIAL7_PROTOCOL: 23 };
    expect(check(p).ids).toEqual(['ports:pads:7']);
    const rows = read(PENGUIN).map((r) => (r.n === 1 ? { ...r, fast: false } : r));
    expect(check(PENGUIN, { rows }).ids).toEqual(['ports:slow:1']);
  });
  it('catches flow control without wires, shared flow messages and too many MAVLink ports', () => {
    const rts = { ...PENGUIN, BRD_SER1_RTSCTS: 1 };
    expect(check(rts).fix('ports:rts:1').BRD_SER1_RTSCTS).toBe(0);
    const c = check({ ...PENGUIN, SERIAL5_OPTIONS: 0 }, { known: { 5: 'flow' } });
    expect(c.ids).toEqual(['ports:shares:5']);
    expect(c.fix('ports:shares:5').SERIAL5_OPTIONS).toBe(1024);
    expect(mavlinkMax({ ...board, mcu: 'STM32F405' })).toBe(5);
    const all = Object.fromEntries([1, 2, 3, 4, 5].map((n) => [`SERIAL${n}_PROTOCOL`, 2]));
    const rows = read({ ...FRESH, ...all });
    expect(checkPorts(rows, { live: null, mavlinkMax: 5, isMavlink: (r) => isMavlink({ ...FRESH, ...all }, r), apply: () => {} }).map((x) => x.id)).toContain('ports:mavlink');
  });
  it('notices joined ports', () => {
    expect(passthrough(FRESH)).toBeNull();
    expect(passthrough({ ...FRESH, SERIAL_PASS2: 3 })).toBe('SERIAL0 and SERIAL3');
  });
  it('every check has a why, a way to fix it and a real Learn more', () => {
    const bad = { ...PENGUIN, SERIAL1_BAUD: 57, SERIAL2_PROTOCOL: 23, SERIAL3_PROTOCOL: 5, SERIAL7_PROTOCOL: 18, BRD_SER3_RTSCTS: 1, SERIAL5_OPTIONS: 0 };
    const { checks } = check(bad, { known: { 1: 'pi', 5: 'flow' }, live: { 3: {}, 5: { garbled: true } } });
    expect(checks.length).toBeGreaterThan(5);
    for (const c of checks) {
      expect(c.why && c.steps?.length, c.id).toBeTruthy();
      expect(LEARN[c.learn!], `${c.id} -> ${c.learn}`).toBeTruthy();
    }
    for (const d of DEVICES) if (d.learn) expect(LEARN[d.learn], d.id).toBeTruthy();
  });
});

describe('wiring diagram', () => {
  const rows = read(PENGUIN);
  it('takes TX to RX, and never powers the Pi from the board', () => {
    expect(wires(rows[1])).toEqual([
      { kind: 'talk', board: 'TX', device: 'pin 10 RXD' }, { kind: 'listen', board: 'RX', device: 'pin 8 TXD' }, { kind: 'ground', board: 'GND', device: 'pin 6 GND' }]);
    expect(wires(rows[6]).map((w) => `${w.board}>${w.device}`)).toEqual(['TX>RX', 'RX>TX', '5V>5V', 'GND>GND']);
    expect(wires({ ...rows[6], swapped: true })[0]).toMatchObject({ board: 'RX', device: 'RX' });
    expect(wires(read({ ...FRESH, SERIAL2_PROTOCOL: 16 })[2]).map((w) => w.kind)).toEqual(['listen', 'ground']);
  });
  it('prints every wire, safely', () => {
    const html = wiringSheet(rows, { board: '<b>X', drone: 'D', date: 'today', pictures: ['<svg></svg>'] });
    expect(html.match(/class="box"/g)).toHaveLength(11);
    expect(html).toContain('PE8');
    expect(html).toContain('never from this port');
    expect(html).not.toContain('<b>X');
  });
});

describe('preview practice drone: ports', () => {
  beforeEach(() => void vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearInterval', 'performance'] }));
  afterEach(() => void vi.useRealTimers());
  it('is wired like a Penguin, hears noise at the wrong speed, and lists CAN devices', async () => {
    const got: any[] = [];
    const c = new BrowserCore();
    c.onmessage = (ev) => got.push(JSON.parse(ev.data));
    vi.advanceTimersByTime(400);
    const ask = async (m: any) => {
      c.send(JSON.stringify({ id: 99, ...m }));
      await vi.waitFor(() => { if (!got.some((x) => x.id === 99)) throw new Error('waiting'); });
      return got.splice(got.findIndex((x) => x.id === 99), 1)[0];
    };
    await ask({ type: 'link', op: 'connect', args: { kind: 'practice' } });
    const list = await ask({ type: 'settings', op: 'list' });
    expect(read(list.params).filter((r) => ['pi', 'flow', 'receiver'].includes(r.device.id)).map((r) => r.n)).toEqual([1, 5, 6]);
    expect((await ask({ type: 'link', op: 'board' })).live['1'].rx_rate).toBeGreaterThan(0);
    const w = await ask({ type: 'settings', op: 'write', args: { changes: { SERIAL1_BAUD: 57, CAN_P1_DRIVER: 1 } } });
    expect(w.entry.reboot).toEqual(['CAN_P1_DRIVER', 'SERIAL1_BAUD']);
    expect((await ask({ type: 'link', op: 'board' })).live['1']).toMatchObject({ rx_rate: 0 });
    expect((await ask({ type: 'link', op: 'can', args: { bus: 1 } })).devices).toHaveLength(2);
    c.close();
  });
  it('keeps the same practice wiring as Core', async () => {
    const s = new BrowserSettings();
    const { params } = await s.handle('list', {}, false);
    expect(params).toMatchObject({ SERIAL1_PROTOCOL: 2, SERIAL1_BAUD: 921, SERIAL5_PROTOCOL: 1, SERIAL5_BAUD: 115, SERIAL5_OPTIONS: 1024, SERIAL6_PROTOCOL: 23 });
  });
});
