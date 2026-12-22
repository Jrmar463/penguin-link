// ArduPilot's serial settings <-> the Ports page's rows. Everything ArduPilot
// about the page lives here, read from AP_SerialManager.cpp (4.6.3): the
// SERIALn_PROTOCOL jobs, SERIALn_BAUD's short codes, SERIALn_OPTIONS bits, and
// AP_BoardConfig's BRD_SERn_RTSCTS.
import type { Board, BoardPort } from '../../../lib/core.svelte';
import type { ParamInfo } from '../../../lib/settingsText';
import { NOTHING, device, type Device, type DeviceId, type Edits, type PortRow } from './model';

type Params = Record<string, number>;
type Info = Record<string, ParamInfo>;

/** SERIALn_PROTOCOL for each part. MAVLink (1 and 2) is shared by three. */
const PROTOCOL: Record<DeviceId, number> = {
  none: -1, pi: 2, telem: 2, flow: 1, gps: 5, range: 9, esc: 16, flow_serial: 18, receiver: 23, runcam: 26,
  script: 28, dji: 33, smartaudio: 37, osd: 42, tramp: 44,
};
const MAVLINK = new Set([1, 2, 43]);
/** Protocols whose speed ArduPilot sets by itself (AP_SerialManager::init and each driver). */
const FIXED_SPEED = new Set([3, 4, 7, 8, 10, 14, 15, 16, 18, 23, 26, 37, 44]);
const NO_FORWARD = 1024; // SERIALn_OPTIONS bit 10: "Don't forward mavlink to/from"
const SWAP = 8; // bit 3: SwapTXRX

// AP_SerialManager::map_baudrate
const CODES: Record<number, number> = { 1: 1200, 2: 2400, 4: 4800, 9: 9600, 19: 19200, 38: 38400, 57: 57600, 100: 100000, 111: 111100, 115: 115200, 230: 230400, 256: 256000, 460: 460800, 500: 500000, 921: 921600, 1500: 1500000, 2000: 2000000 };
/** Speeds to choose from. */
export const SPEEDS = [9600, 19200, 38400, 57600, 115200, 230400, 460800, 500000, 921600, 1500000, 2000000];

export function toBps(code: number): number {
  if (!(code > 0)) return 57600;
  return CODES[code] ?? (code > 2000 ? code : code * 1000);
}
export function toCode(bps: number): number {
  const c = Object.entries(CODES).find(([, b]) => b === bps);
  return c ? Number(c[0]) : bps;
}

const bit = (v: number | undefined, mask: number) => Math.floor((v ?? 0) / mask) % 2 === 1;

/** Which part a port's settings describe. `remembered` tells MAVLink parts apart. */
export function deviceFor(p: Params, info: Info, n: number, remembered?: DeviceId): Device {
  const proto = p[`SERIAL${n}_PROTOCOL`];
  if (proto === undefined || proto === -1) return NOTHING;
  if (MAVLINK.has(proto)) {
    if (remembered && MAVLINK.has(PROTOCOL[remembered])) return device(remembered)!;
    if (bit(p[`SERIAL${n}_OPTIONS`], NO_FORWARD)) return device('flow')!;
    return device(toBps(p[`SERIAL${n}_BAUD`]) >= 460800 ? 'pi' : 'telem')!;
  }
  const id = Object.keys(PROTOCOL).find((k) => PROTOCOL[k] === proto);
  return id ? device(id)! : other(proto, info);
}

/** A job with no friendly name of its own: ArduPilot's name for it. */
function other(proto: number, info: Info): Device {
  const name = info.SERIAL1_PROTOCOL?.v?.[String(proto)] ?? `Job number ${proto}`;
  return { id: `proto:${proto}`, name, short: name.replace(/\s*\(.*\)$/, ''), group: 'Other', uses: 'both', autoSpeed: FIXED_SPEED.has(proto) };
}

/** Every other job ArduPilot has, for the "all jobs" list. */
export function otherDevices(info: Info): Device[] {
  const known = new Set([...Object.values(PROTOCOL), 0, 1, 2]);
  return Object.keys(info.SERIAL1_PROTOCOL?.v ?? {})
    .map(Number)
    .filter((v) => !known.has(v))
    .map((v) => other(v, info))
    .sort((a, b) => a.name.localeCompare(b.name));
}

export function readPorts(p: Params, info: Info, board: Board | null, remembered: Record<number, DeviceId> = {}, reboot: string[] = []): PortRow[] {
  const known = new Map((board?.ports ?? []).map((b) => [b.n, b]));
  const nums = Object.keys(p).map((k) => /^SERIAL(\d+)_PROTOCOL$/.exec(k)?.[1]).filter((x) => x !== undefined).map(Number).sort((a, b) => a - b);
  // A port the board doesn't have can still have settings: leave those out.
  return nums.filter((n) => !known.size || known.has(n)).map((n) => row(n, known.get(n)));

  function row(n: number, b: BoardPort | undefined): PortRow {
    const opts = p[`SERIAL${n}_OPTIONS`] ?? 0;
    const names = info[`SERIAL${n}_OPTIONS`]?.b ?? {};
    const pins = !!(b?.tx || b?.rx);
    return {
      n, name: `SERIAL${n}`, label: b?.label ?? '', uart: b?.uart ?? '', usb: b ? b.usb : n === 0,
      tx: b?.tx ?? '', rx: b?.rx ?? '', canTalk: !pins || !!b?.tx, canListen: !pins || !!b?.rx, fast: b ? b.dma : true,
      device: deviceFor(p, info, n, remembered[n]),
      bps: toBps(p[`SERIAL${n}_BAUD`]),
      flowControl: p[`BRD_SER${n}_RTSCTS`] === 1,
      swapped: bit(opts, SWAP),
      shares: MAVLINK.has(p[`SERIAL${n}_PROTOCOL`]) && `SERIAL${n}_OPTIONS` in p ? !bit(opts, NO_FORWARD) : null,
      options: Object.entries(names).filter(([i]) => Number(i) !== 10 && bit(opts, 2 ** Number(i))).map(([, l]) => l),
      waiting: reboot.some((k) => k.startsWith(`SERIAL${n}_`) || k === `BRD_SER${n}_RTSCTS`),
    };
  }
}

export function isMavlink(p: Params, r: PortRow): boolean {
  return MAVLINK.has(p[`SERIAL${r.n}_PROTOCOL`]);
}

/** The settings to write for some edits. Settings this drone doesn't have are left out. */
export function toSettings(p: Params, edits: Edits): Params {
  const out: Params = {};
  const put = (k: string, v: number) => {
    if (k in p && p[k] !== v) out[k] = v;
  };
  for (const [key, e] of Object.entries(edits)) {
    const n = Number(key), S = `SERIAL${n}_`;
    let opts = p[`${S}OPTIONS`] ?? 0, speed = true;
    const forward = (on: boolean) => (opts += (on ? -1 : 1) * (bit(opts, NO_FORWARD) === on ? NO_FORWARD : 0));
    if (e.device !== undefined) {
      const proto = e.device.startsWith('proto:') ? Number(e.device.slice(6)) : PROTOCOL[e.device];
      // A telemetry radio works with MAVLink 1 or 2: keep the one that is there.
      if (e.device !== 'telem' || !MAVLINK.has(p[`${S}PROTOCOL`])) put(`${S}PROTOCOL`, proto);
      // Like Mission Planner's SerialOptionRules: a MAVLink sensor keeps its messages to itself.
      forward(e.device !== 'flow');
      speed = !FIXED_SPEED.has(proto) && proto !== -1;
    }
    if (e.shares !== undefined) forward(e.shares);
    put(`${S}OPTIONS`, opts);
    if (e.bps !== undefined && speed) put(`${S}BAUD`, toCode(e.bps));
    if (e.flowControl !== undefined) put(`BRD_SER${n}_RTSCTS`, e.flowControl ? 1 : 0);
  }
  return out;
}

/** GCS_MAVLink.h: 8 MAVLink links on chips with more than 1 MB of flash, else 5. USB counts. */
export function mavlinkMax(board: Board | null): number {
  if (!board?.mcu) return 8;
  return /H743|H753|H755|H757|F42|F43|F76|F77/.test(board.mcu) ? 8 : 5;
}

/** Two ports joined with SERIAL_PASS1/2, or null. */
export function passthrough(p: Params): string | null {
  const a = p.SERIAL_PASS1, b = p.SERIAL_PASS2;
  return a >= 0 && b >= 0 && a !== b ? `SERIAL${a} and SERIAL${b}` : null;
}
