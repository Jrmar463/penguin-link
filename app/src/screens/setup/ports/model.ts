// The Ports page's rules, with no firmware in them: what can be plugged into a
// port, which wires it needs, and what can be wrong. Each firmware turns its
// own settings into PortRow[] and back (ardupilot.ts is the first).
//
// Designed from Betaflight Configurator (usePortsRules, usePortConflicts: one
// port per job, a job moves instead of doubling), QGroundControl
// (PX4SerialPortsController: conflicts named per port, moving a job frees its
// old port) and Mission Planner (ConfigSerial and SerialOptionRules.json: the
// right speed and options are filled in with the job, count the MAVLink ports).
import type { Help } from '../../../lib/help';

export type DeviceId = string;

/** Something you can plug into a port. */
export interface Device {
  id: DeviceId;
  name: string;
  /** Short name for the wiring pictures. */
  short: string;
  group: 'Penguin parts' | 'Radio and position' | 'Video' | 'Other' | '';
  /** Which way messages go: both ways, only to the drone's brain, or only from it. */
  uses: 'both' | 'listen' | 'talk';
  /** The speed it needs. `strict`: any other speed is a mistake. */
  speed?: { bps: number; strict: boolean };
  /** The firmware finds or fixes the speed by itself, so there's nothing to pick. */
  autoSpeed?: boolean;
  /** Only one port can do this job. */
  single?: boolean;
  /** It sends messages all the time, so silence means something is wrong. */
  talks?: boolean;
  /** Its own names for its pads, and where its power comes from. */
  pads?: { tx?: string; rx?: string; gnd?: string; power?: string };
  /** False: it has its own power, so no 5V wire from the board. */
  powered?: boolean;
  powerNote?: string;
  /** What to check first when it is quiet. */
  quiet?: string;
  learn?: string;
}

export const NOTHING: Device = { id: 'none', name: 'Nothing', short: 'Nothing', group: '', uses: 'both' };

export const DEVICES: Device[] = [
  NOTHING,
  {
    id: 'pi', name: 'Raspberry Pi (drone computer)', short: 'Raspberry Pi', group: 'Penguin parts', uses: 'both',
    speed: { bps: 921600, strict: true }, talks: true, powered: false,
    pads: { tx: 'pin 8 TXD', rx: 'pin 10 RXD', gnd: 'pin 6 GND' },
    powerNote: 'The Pi gets power from its own 5V supply (BEC), never from this port.',
    quiet: 'Check the Pi is switched on. Its lights should blink.', learn: 'uart',
  },
  {
    id: 'receiver', name: 'Radio receiver (ELRS, Crossfire, SBUS)', short: 'Receiver', group: 'Penguin parts', uses: 'both',
    autoSpeed: true, single: true, talks: true, quiet: 'Turn on the hand controller. Many receivers stay quiet until they hear it.', learn: 'receiver',
  },
  {
    id: 'flow', name: 'Flow sensor (MicoAir MTF-01, MTF-02P)', short: 'Flow sensor', group: 'Penguin parts', uses: 'both',
    speed: { bps: 115200, strict: true }, single: true, talks: true,
    quiet: 'Check its little light is on. In its own app (MicoAssistant) it must be set to "mav-apm".', learn: 'flow-sensor',
  },
  { id: 'gps', name: 'GPS', short: 'GPS', group: 'Radio and position', uses: 'both', speed: { bps: 230400, strict: false }, talks: true, learn: 'port' },
  {
    id: 'telem', name: 'Telemetry radio, or another MAVLink device', short: 'Telemetry radio', group: 'Radio and position', uses: 'both',
    speed: { bps: 57600, strict: false }, learn: 'telemetry-radio',
  },
  { id: 'range', name: 'Rangefinder (height sensor)', short: 'Rangefinder', group: 'Radio and position', uses: 'both', speed: { bps: 115200, strict: false }, talks: true, learn: 'rangefinder' },
  { id: 'flow_serial', name: 'Flow sensor, other kinds (CXOF, UPFLOW)', short: 'Flow sensor', group: 'Radio and position', uses: 'both', autoSpeed: true, single: true, talks: true, learn: 'flow-sensor' },
  { id: 'osd', name: 'Digital video (HDZero, Walksnail, DJI O3)', short: 'Digital video', group: 'Video', uses: 'both', speed: { bps: 115200, strict: false }, powered: false, powerNote: 'Video transmitters need their own power. Check its manual for the voltage.' },
  { id: 'dji', name: 'DJI FPV goggles (older kind)', short: 'DJI FPV', group: 'Video', uses: 'both', speed: { bps: 115200, strict: false }, powered: false, powerNote: 'Video transmitters need their own power. Check its manual for the voltage.' },
  { id: 'smartaudio', name: 'Video transmitter control (SmartAudio)', short: 'SmartAudio', group: 'Video', uses: 'talk', autoSpeed: true, single: true, powered: false, pads: { rx: 'SmartAudio' } },
  { id: 'tramp', name: 'Video transmitter control (Tramp)', short: 'Tramp', group: 'Video', uses: 'talk', autoSpeed: true, single: true, powered: false, pads: { rx: 'Tramp' } },
  { id: 'runcam', name: 'RunCam camera control', short: 'RunCam', group: 'Video', uses: 'both', autoSpeed: true, single: true },
  { id: 'esc', name: 'ESC telemetry (motor speeds and heat)', short: 'ESC telemetry', group: 'Other', uses: 'listen', autoSpeed: true, single: true, powered: false, pads: { tx: 'TLM' }, learn: 'esc' },
  { id: 'script', name: 'A Lua script on the drone', short: 'Lua script', group: 'Other', uses: 'both', speed: { bps: 115200, strict: false } },
];

export function device(id: DeviceId): Device | null {
  return DEVICES.find((d) => d.id === id) ?? null;
}

/** One serial port, in words the page can use for any firmware. */
export interface PortRow {
  n: number;
  /** SERIAL6 or UART6. */
  name: string;
  /** What the board calls it: Telem1. */
  label: string;
  uart: string;
  usb: boolean;
  /** The chip's pin names, or '' when we don't know them. */
  tx: string;
  rx: string;
  /** False when we know the pad is missing. */
  canTalk: boolean;
  canListen: boolean;
  /** False: no fast lane (DMA), so top speeds lose messages. */
  fast: boolean;
  device: Device;
  bps: number;
  /** Flow control forced on (needs two extra wires). */
  flowControl: boolean;
  /** TX and RX are swapped in the settings. */
  swapped: boolean;
  /** Messages from here are passed on to other ports. Null when it doesn't apply. */
  shares: boolean | null;
  /** Special options that are on, in the firmware's words. */
  options: string[];
  /** A saved change that waits for a restart. */
  waiting: boolean;
}

export type Live = { rx: number; tx: number; /** Errors went up since the last look. */ garbled: boolean };

/** The board's name for a port: "SERIAL1 (Telem1)". */
export function portName(r: Pick<PortRow, 'name' | 'label'>): string {
  return r.label && r.label !== 'Spare' ? `${r.name} (${r.label})` : r.name;
}

export const FAST_BPS = 460800;
export const bpsText = (bps: number) => bps.toLocaleString('en-US').replace(/,/g, ' ');

// ------------------------------------------------------------------ wires
export type Wire = {
  kind: 'talk' | 'listen' | 'power' | 'ground';
  /** Pad on the board, then pad on the device. */
  board: string;
  device: string;
};

/** Every wire between a port and what is plugged in. TX always meets RX. */
export function wires(r: PortRow): Wire[] {
  const d = r.device;
  if (d.id === 'none' || r.usb) return [];
  const p = d.pads ?? {};
  const [tx, rx] = r.swapped ? ['RX', 'TX'] : ['TX', 'RX'];
  const out: Wire[] = [];
  if (d.uses !== 'listen') out.push({ kind: 'talk', board: tx, device: p.rx ?? 'RX' });
  if (d.uses !== 'talk') out.push({ kind: 'listen', board: rx, device: p.tx ?? 'TX' });
  if (d.powered !== false) out.push({ kind: 'power', board: '5V', device: p.power ?? '5V' });
  out.push({ kind: 'ground', board: 'GND', device: p.gnd ?? 'GND' });
  return out;
}

// ----------------------------------------------------------------- changes
/** What the page wants a port to be. Only the given parts change. */
export type Edit = { device?: DeviceId; bps?: number; flowControl?: boolean; shares?: boolean };
export type Edits = Record<number, Edit>;

/**
 * Put a device on a port. A device that fits on one port only moves: its old
 * port is set to Nothing in the same step (like QGroundControl's assignPort).
 */
export function assign(rows: PortRow[], n: number, id: DeviceId, bps?: number): Edits {
  const d = device(id);
  const out: Edits = { [n]: { device: id, ...(bps ?? d?.speed?.bps ? { bps: bps ?? d!.speed!.bps } : {}) } };
  for (const r of movedFrom(rows, n, id)) out[r.n] = { device: 'none' };
  return out;
}

/** Ports that give the device up when it goes on port n. */
export function movedFrom(rows: PortRow[], n: number, id: DeviceId): PortRow[] {
  return device(id)?.single ? rows.filter((r) => r.n !== n && !r.usb && r.device.id === id) : [];
}

export const PENGUIN_PARTS = ['pi', 'receiver', 'flow'] as const;
export type PenguinPart = (typeof PENGUIN_PARTS)[number];

/**
 * Good ports for the Penguin's three parts: where they already are, then the
 * port the board made for them, then any free one. The Pi needs a fast port.
 */
export function suggestPenguin(rows: PortRow[]): Record<PenguinPart, number | null> {
  const ok = rows.filter((r) => !r.usb && r.canTalk && r.canListen);
  const out: Record<PenguinPart, number | null> = { pi: null, receiver: null, flow: null };
  const used = new Set<number>();
  for (const part of PENGUIN_PARTS) {
    const now = rows.find((r) => r.device.id === part);
    if (now) used.add((out[part] = now.n));
  }
  const free = (r: PortRow) => r.device.id === 'none';
  const wants: Record<PenguinPart, ((r: PortRow) => boolean)[]> = {
    pi: [(r) => r.fast && /telem/i.test(r.label), (r) => r.fast && free(r), (r) => r.fast],
    receiver: [(r) => /\b(rc|rx|elrs|crsf|receiver)\b/i.test(r.label), free, (r) => r.device.id === 'gps'],
    flow: [free, (r) => r.device.id === 'gps', (r) => r.device.id === 'telem'],
  };
  for (const part of PENGUIN_PARTS) {
    for (const want of out[part] === null ? wants[part] : []) {
      const r = ok.find((x) => !used.has(x.n) && want(x));
      if (!r) continue;
      used.add((out[part] = r.n));
      break;
    }
  }
  return out;
}

// ------------------------------------------------------------------ checks
export type CheckContext = {
  live: Record<number, Live> | null;
  /** How many MAVLink ports this board can run, counting USB. */
  mavlinkMax: number;
  isMavlink: (r: PortRow) => boolean;
  /** Two ports are joined together (serial pass-through). */
  passthrough?: { ports: string; off: () => unknown } | null;
  /** Save changes as one step in History. */
  apply: (edits: Edits, label: string) => unknown;
};

export type PortCheck = Help & { id: string; /** Ports it is about, to mark them in the list. */ ports: number[] };

const list = (a: string[]) => (a.length < 2 ? (a[0] ?? '') : `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}`);
const lower = (s: string) => (/^[A-Z][a-z]/.test(s) && !/^(Raspberry|Lua|Tramp)/.test(s) ? s[0].toLowerCase() + s.slice(1) : s);

/** Everything that looks wrong with the ports, each with why and a fix. */
export function checkPorts(rows: PortRow[], ctx: CheckContext): PortCheck[] {
  const out: PortCheck[] = [];
  const used = rows.filter((r) => !r.usb && r.device.id !== 'none');
  const seen = new Set<string>();

  for (const r of used) {
    const d = r.device, where = portName(r), live = ctx.live?.[r.n];

    // Two ports with a job only one can do.
    const twins = d.single ? used.filter((x) => x.device.id === d.id) : [];
    if (twins.length > 1 && !seen.has(d.id)) {
      seen.add(d.id);
      const keep = twins.find((x) => (ctx.live?.[x.n]?.rx ?? 0) > 0) ?? twins[0];
      const drop = twins.filter((x) => x !== keep);
      const rx = d.id === 'receiver';
      out.push({
        id: `ports:twice:${d.id}`, ports: twins.map((x) => x.n), level: rx ? 'stop' : 'warn',
        what: `${twins.length} ports are set to ${lower(d.short)}: ${list(twins.map(portName))}.`,
        why: rx ? 'The drone listens to one receiver only, so it will not arm until this is fixed.' : 'The drone uses the first one and ignores the rest.',
        steps: [`Keep the port the ${lower(d.short)} is really plugged into.`, 'Set the other one to Nothing.'],
        fix: { label: `Keep ${keep.name}, clear ${list(drop.map((x) => x.name))}`, teacherOnly: true, run: () => ctx.apply(Object.fromEntries(drop.map((x) => [x.n, { device: 'none' }])), `Ports: only one ${lower(d.short)}`) },
        learn: d.learn ?? 'port',
      });
    }

    // The port is missing a wire the device needs.
    const noListen = d.uses !== 'talk' && !r.canListen, noTalk = d.uses !== 'listen' && !r.canTalk;
    if (noListen || (noTalk && d.id !== 'receiver')) {
      const better = rows.find((x) => !x.usb && x.device.id === 'none' && x.canListen && x.canTalk);
      out.push({
        id: `ports:pads:${r.n}`, ports: [r.n], level: 'warn',
        what: `${where} has no ${noListen ? 'RX' : 'TX'} pad, but ${lower(d.short)} needs one.`,
        why: noListen ? 'RX is the pad the drone listens with. Without it, the drone never hears this part.' : 'TX is the pad the drone talks with. Without it, this part never gets its instructions.',
        steps: [
          better ? `Move the wires to a full port, like ${portName(better)}.` : 'Move the wires to a port with both TX and RX.',
          'Then choose the same part on that port here.',
        ],
        learn: 'tx-rx',
        teacher: 'Some boards can switch this pad on with the BRD_ALT_CONFIG setting. The board\'s manual says which value.',
      });
      continue;
    }

    // The wrong speed.
    const bps = d.speed?.bps ?? 0;
    const wrong = !!d.speed?.strict && r.bps !== bps;
    if (wrong) {
      out.push({
        id: `ports:speed:${r.n}`, ports: [r.n], level: 'warn',
        what: `${where} runs at ${bpsText(r.bps)}, but the ${lower(d.short)} needs ${bpsText(bps)}.`,
        why: 'Both ends of a wire must use the same speed (baud rate). If not, they hear gibberish.',
        steps: [`Press Fix to set the speed to ${bpsText(bps)}.`, 'Then restart the drone when the page asks.'],
        fix: { label: `Fix: set ${bpsText(bps)}`, teacherOnly: true, run: () => ctx.apply({ [r.n]: { bps } }, `Ports: ${lower(d.short)} speed on ${r.name}`) },
        learn: 'baud-rate',
        teacher: d.id === 'pi' ? 'The Pi has its own speed setting, in the mavlink-router file. It must be 921600 there too.' : undefined,
      });
    } else if (live?.garbled && !r.waiting) {
      out.push({
        id: `ports:noise:${r.n}`, ports: [r.n], level: 'warn',
        what: `${where} hears noise, not messages.`,
        why: 'Something is talking on this wire, but the drone can\'t read it. Most of the time the two speeds (baud rates) are different.',
        steps: [
          d.autoSpeed ? 'Check the right part is chosen for this port.' : `Check the ${lower(d.short)} is set to ${bpsText(r.bps)} too.`,
          'Check the ground (GND) wire is connected.',
          'Keep the wires away from motor wires.',
        ],
        learn: 'baud-rate',
      });
    }

    if (!r.fast && r.bps >= FAST_BPS && !d.autoSpeed) {
      const better = rows.find((x) => !x.usb && x.fast && x.device.id === 'none' && x.canListen && x.canTalk);
      out.push({
        id: `ports:slow:${r.n}`, ports: [r.n], level: 'warn',
        what: `${where} is a slow port, and ${bpsText(r.bps)} is a top speed.`,
        why: 'This port has no fast lane into the chip, so some messages get lost when it is busy.',
        steps: [better ? `Move the ${lower(d.short)} to a fast port, like ${portName(better)}.` : `Move the ${lower(d.short)} to a fast port.`, 'Keep slow ports for slow things, like a receiver.'],
        learn: 'slow-port',
      });
    }

    if (r.flowControl) {
      out.push({
        id: `ports:rts:${r.n}`, ports: [r.n], level: 'warn',
        what: `${where} waits for two extra wires (RTS and CTS).`,
        why: 'Flow control is forced on. If those two wires are not connected, the port stops sending.',
        steps: ['If only TX and RX are wired, press Fix to turn it off.', 'If all the wires are there, leave it as it is.'],
        fix: { label: 'Fix: turn it off', teacherOnly: true, run: () => ctx.apply({ [r.n]: { flowControl: false } }, `Ports: no flow control on ${r.name}`) },
        learn: 'flow-control',
      });
    }

    if (d.id === 'flow' && r.shares) {
      out.push({
        id: `ports:shares:${r.n}`, ports: [r.n], level: 'info',
        what: `Flow sensor messages from ${where} are copied to every other port.`,
        why: 'The sensor sends a lot. The copies fill up the link to the Pi, and nobody there needs them.',
        steps: ['Press Fix to keep them on this port.'],
        fix: { label: 'Fix: stop the copies', teacherOnly: true, run: () => ctx.apply({ [r.n]: { shares: false } }, `Ports: keep flow messages on ${r.name}`) },
        learn: 'mavlink',
      });
    }
  }

  // Parts that should be talking and aren't. One card for each kind of part.
  const quiet = used.filter((r) => r.device.talks && ctx.live?.[r.n] && !r.waiting && ctx.live[r.n].rx <= 0 && !ctx.live[r.n].garbled && !out.some((c) => c.level !== 'info' && c.ports.includes(r.n)));
  for (const id of new Set(quiet.map((r) => r.device.id))) {
    const rs = quiet.filter((r) => r.device.id === id), d = rs[0].device, many = rs.length > 1;
    out.push({
      id: `ports:quiet:${id}`, ports: rs.map((r) => r.n), level: 'info',
      what: `${list(rs.map(portName))} ${many ? 'are' : 'is'} set to ${d.id === 'gps' ? 'GPS' : lower(d.short)}, but nothing is talking there.`,
      why: d.id === 'gps' ? 'A GPS finds the drone\'s position outdoors. If you don\'t have one, that is fine.' : 'The drone can\'t use a part it can\'t hear.',
      steps: [
        `Nothing plugged in? Press the button to set ${many ? 'them' : 'it'} to Nothing.`,
        ...(d.quiet ? [d.quiet] : []),
        'Check TX goes to RX, and RX goes to TX. Swapped wires are the most common mistake.',
        'Some boards only power their pads from the battery. Ask your teacher to plug one in, with props off.',
      ],
      fix: { label: many ? 'Set them to Nothing' : 'Set it to Nothing', teacherOnly: true, run: () => ctx.apply(Object.fromEntries(rs.map((r) => [r.n, { device: 'none' }])), `Ports: nothing on ${list(rs.map((r) => r.name))}`) },
      learn: 'tx-rx',
    });
  }

  const mav = rows.filter(ctx.isMavlink);
  if (mav.length > ctx.mavlinkMax) {
    out.push({
      id: 'ports:mavlink', ports: mav.slice(ctx.mavlinkMax).map((r) => r.n), level: 'warn',
      what: `${mav.length} ports speak MAVLink, but this board can run ${ctx.mavlinkMax}.`,
      why: `The last ones stay silent: ${list(mav.slice(ctx.mavlinkMax).map(portName))}.`,
      steps: ['Set the ports you don\'t use to Nothing.'],
      learn: 'mavlink',
    });
  }

  if (ctx.passthrough) {
    out.push({
      id: 'ports:pass', ports: [], level: 'warn',
      what: `Two ports are joined together: ${ctx.passthrough.ports}.`,
      why: 'Everything that comes in on one goes straight out of the other. While they are joined, neither does its own job.',
      steps: ['If you are not setting up a part through the drone, press Fix.', 'Restarting the drone also ends it.'],
      fix: { label: 'Fix: take them apart', run: ctx.passthrough.off, teacherOnly: true },
      learn: 'uart',
    });
  }
  return out;
}

