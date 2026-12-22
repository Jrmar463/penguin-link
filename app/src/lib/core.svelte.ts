// Live link to Penguin Core over the penguin-link/1 WebSocket protocol
// (docs/core-protocol.md). The app never talks to the flight controller.

export type Box = {
  half_width_north: number;
  half_width_east: number;
  max_altitude: number;
  min_altitude: number;
  max_speed: number;
};

export type CoreEvent = { t: number; kind: string; text: string };

/** Core's settings engine, as seen in every state message. */
export type SettingsSummary = {
  loaded: boolean;
  count: number;
  total: number;
  /** Goes up whenever the history or the backups change. */
  rev: number;
  /** Settings that work only after the drone restarts. */
  reboot_needed: string[];
  drone: { key: string; label: string } | null;
};

/** One serial port on the board, firmware-neutral (core/penguin_core/boards.py). */
export type BoardPort = {
  n: number;
  /** SERIAL1 (ArduPilot) or UART1 (Betaflight). */
  name: string;
  /** The chip's own name for it: UART7, USART1, OTG1. */
  uart: string;
  /** What the board maker calls it: Telem1, GPS, RC input. */
  label: string;
  usb: boolean;
  tx: string;
  rx: string;
  /** Has RTS/CTS flow-control pins. */
  flow: boolean;
  dma: boolean;
  /** What the firmware uses it for out of the box. */
  default: string;
  rx_only?: boolean;
  tx_only?: boolean;
  /** Betaflight: what the port is set to do now. */
  functions?: string[];
};

export type Board = {
  name: string;
  firmware: string;
  firmware_version?: string;
  /** How we know: board_id (ArduPilot), msp (Betaflight), usb, sitl, practice. */
  source: string;
  board_id?: number | string | null;
  variants: string[];
  mcu: string;
  maker: string;
  /** Found in Penguin Link's board list. */
  known: boolean;
  ports: BoardPort[];
  /** Betaflight boards: the ArduPilot firmware made for the same board. */
  ardupilot_targets?: string[];
  practice?: boolean;
  sitl?: boolean;
};

/** Bytes moving on one port right now (ArduPilot's @SYS/uarts.txt). */
export type LivePort = { uart: string; tx_bytes: number; rx_bytes: number; tx_rate: number; rx_rate: number; errors: number; flow: boolean };

/** A part on the CAN bus (core/penguin_core/dronecan.py). */
export type CanDevice = {
  id: number;
  name: string;
  health: 'ok' | 'warning' | 'error' | 'critical';
  mode: string;
  /** Seconds since it switched on. */
  uptime: number;
  software: string;
  hardware: string;
  uid: string;
};

/** Something plugged into this computer (core/penguin_core/usb.py). */
export type UsbPort = {
  device: string;
  kind: 'flight_controller' | 'bootloader' | 'dfu' | 'radio' | 'pi' | 'gps' | 'serial_adapter' | 'other';
  name: string;
  board: string;
  firmware: string | null;
  usb_id: string;
  manufacturer: string;
  product: string;
  description: string;
  primary: boolean;
  has_port: boolean;
  driver_problem: number;
};

export type LinkSpec =
  | { kind: 'practice'; radio?: boolean }
  | { kind: 'serial'; device: string; baud?: number }
  | { kind: 'udp'; port: number }
  | { kind: 'tcp'; host: string; port: number };

export type LinkProblem = { code: string; text: string; device: string };

/** Which drone Core is talking to (state.link). */
export type LinkSummary = {
  status: 'off' | 'searching' | 'opening' | 'on' | 'identified';
  auto: boolean;
  spec: LinkSpec | null;
  label: string;
  board: Board | null;
  problem: LinkProblem | null;
  /** Things plugged in that need attention: flashing mode, bootloader, no driver. */
  hints: UsbPort[];
  forward: { host: string; port: number; sent: number; errors: number } | null;
  forward_to: [string, number] | null;
  rev: number;
};

export type DroneState = {
  link_ok: boolean;
  firmware: string;
  firmware_version: string;
  armed: boolean;
  mode: string;
  flying: boolean;
  roll: number;
  pitch: number;
  yaw: number;
  altitude: number;
  x_north: number;
  x_east: number;
  position_ok: boolean;
  battery_voltage: number;
  battery_percent: number | null;
  radio_required: boolean;
  no_controller: boolean;
  prearm_ok: boolean;
  prearm_messages: string[];
  last_message: string;
  heartbeat_age: number | null;
  flight_box: Box;
  class_box?: Box;
  student_box?: Box | null;
  unlocked: boolean;
  /** The drone has a teacher PIN right now (it can be set from the app). */
  pin_required?: boolean;
  teacher_stop_present: boolean;
  events: CoreEvent[];
  practice?: boolean;
  settings?: SettingsSummary;
  /** Older Cores (before F2) leave this out. */
  link?: LinkSummary;
};

export type Hello = {
  protocol: string;
  firmware: string;
  capabilities: Record<string, boolean>;
  flight_box: Box;
  pin_required: boolean;
  practice?: boolean;
  hard_max_box?: Box;
  client: string;
  /** False while Core has no drone (F2). Older Cores leave it out. */
  connected?: boolean;
};

export type Result = { ok: boolean; error?: string; did?: string; args?: any };
export type SettingsProblem = { name: string; kind: string; text: string };
export type SettingsReply = { ok: boolean; error?: string; problems?: SettingsProblem[]; can_override?: boolean };
export type LinkReply = { ok: boolean; error?: string; problem?: string; link?: LinkSummary; ports?: UsbPort[]; board?: Board | null; live?: Record<string, LivePort> | null; devices?: CanDevice[] };
export type Point = { north: number; east: number; altitude: number };
export type Status = 'off' | 'connecting' | 'on' | 'lost';

import { BrowserCore, BROWSER_PRACTICE_URL } from './browserCore';

export const PROTOCOL = 'penguin-link/1';
const PING_MS = 1000;
const TRAIL_MAX = 600;

export class CoreLink {
  url = $state('');
  status = $state<Status>('off');
  hello = $state<Hello | null>(null);
  s = $state<DroneState | null>(null);
  trail = $state<[number, number][]>([]);
  /** Where we last told the drone to go (metres from take-off). */
  target = $state<Point | null>(null);
  problem = $state('');
  /** Last refusal or error, shown as a friendly note. */
  note = $state<{ text: string; ok: boolean; t: number } | null>(null);

  #ws: WebSocket | null = null;
  #pending = new Map<number, (r: Result) => void>();
  #id = 0;
  #ping: ReturnType<typeof setInterval> | null = null;
  #retry: ReturnType<typeof setTimeout> | null = null;
  #wanted = false;
  #wasArmed = false;

  get connected() {
    return this.status === 'on' && !!this.s;
  }

  connect(url: string) {
    this.disconnect();
    this.url = url;
    this.#wanted = true;
    this.#open();
  }

  disconnect() {
    this.#wanted = false;
    if (this.#retry) clearTimeout(this.#retry);
    if (this.#ping) clearInterval(this.#ping);
    this.#ws?.close();
    this.#ws = null;
    this.status = 'off';
    this.hello = null;
    this.s = null;
    this.trail = [];
    this.target = null;
    this.#failAll('Disconnected');
  }

  #open() {
    this.status = this.status === 'on' || this.status === 'lost' ? 'lost' : 'connecting';
    let ws: WebSocket;
    try {
      ws = this.url === BROWSER_PRACTICE_URL ? (new BrowserCore() as unknown as WebSocket) : new WebSocket(this.url);
    } catch {
      this.problem = 'That address does not look right.';
      this.#scheduleRetry();
      return;
    }
    this.#ws = ws;
    ws.onmessage = (ev) => this.#onMessage(JSON.parse(ev.data));
    ws.onclose = () => {
      if (this.#ws !== ws) return;
      if (this.#ping) clearInterval(this.#ping);
      this.#failAll('Lost the connection');
      if (this.status === 'on') this.status = 'lost';
      this.#scheduleRetry();
    };
    ws.onerror = () => {
      this.problem = "Can't reach Penguin Core at " + this.url;
    };
  }

  #scheduleRetry() {
    if (!this.#wanted) return;
    this.#retry = setTimeout(() => this.#wanted && this.#open(), 1000);
  }

  #failAll(error: string) {
    for (const done of this.#pending.values()) done({ ok: false, error });
    this.#pending.clear();
  }

  #onMessage(m: any) {
    if (m.type === 'hello') {
      if (m.protocol !== PROTOCOL) {
        this.problem = `Penguin Core speaks ${m.protocol}; this app needs ${PROTOCOL}. Update one of them.`;
        this.#wanted = false;
        this.#ws?.close();
        return;
      }
      this.hello = m;
      this.status = 'on';
      this.problem = '';
      this.#send({ type: 'ping' });
      if (this.#ping) clearInterval(this.#ping);
      this.#ping = setInterval(() => this.#send({ type: 'ping' }), PING_MS);
    } else if (m.type === 'state') {
      this.#onState(m as DroneState);
    } else if (m.type === 'result' || m.type === 'joined' || m.type === 'settings' || m.type === 'link') {
      const done = this.#pending.get(m.id);
      if (done) {
        this.#pending.delete(m.id);
        done(m);
      }
    }
  }

  #onState(s: DroneState) {
    if (s.armed && !this.#wasArmed) {
      this.trail = [];
      this.target = null;
    }
    if (!s.armed && this.#wasArmed) this.target = null;
    this.#wasArmed = s.armed;
    if (s.flying) {
      const last = this.trail[this.trail.length - 1];
      if (!last || Math.hypot(last[0] - s.x_north, last[1] - s.x_east) > 0.05) {
        this.trail = [...this.trail.slice(-TRAIL_MAX + 1), [s.x_north, s.x_east]];
      }
    }
    this.s = s;
  }

  #send(msg: object) {
    if (this.#ws?.readyState === 1) {
      this.#ws.send(JSON.stringify(msg));
      return true;
    }
    return false;
  }

  /** Send one command through Core's safety gate. Never throws. */
  command(name: string, args: Record<string, unknown> = {}): Promise<Result> {
    const id = ++this.#id;
    return new Promise<Result>((resolve) => {
      if (!this.#send({ type: 'command', id, name, args })) {
        resolve(this.#report({ ok: false, error: 'Not connected to a drone' }, name));
        return;
      }
      const timer = setTimeout(() => {
        this.#pending.delete(id);
        resolve(this.#report({ ok: false, error: 'No answer from the drone' }, name));
      }, 8000);
      this.#pending.set(id, (r) => {
        clearTimeout(timer);
        resolve(this.#report(r, name));
      });
    });
  }

  #report(r: Result, name: string): Result {
    if (r.ok) {
      const s = this.s;
      if (r.did === 'goto') this.target = { ...r.args };
      else if (r.did === 'takeoff' && s)
        this.target = { north: s.x_north, east: s.x_east, altitude: r.args.altitude };
      else if (r.did === 'hold' || r.did === 'land') this.target = null;
    }
    this.note = r.ok ? null : { text: r.error ?? `${name} failed`, ok: false, t: Date.now() };
    return r;
  }

  /** One request to Core's settings engine (docs/core-protocol.md). Never throws. */
  settings<T = Record<string, any>>(op: string, args: Record<string, unknown> = {}, timeoutMs = 20000): Promise<SettingsReply & T> {
    const id = ++this.#id;
    return new Promise((resolve) => {
      if (!this.#send({ type: 'settings', id, op, args })) {
        resolve({ ok: false, error: 'Not connected to a drone' } as SettingsReply & T);
        return;
      }
      const timer = setTimeout(() => {
        this.#pending.delete(id);
        resolve({ ok: false, error: 'No answer from the drone' } as SettingsReply & T);
      }, timeoutMs);
      this.#pending.set(id, (r) => {
        clearTimeout(timer);
        resolve(r as unknown as SettingsReply & T);
      });
    });
  }

  /** One Connect request to Core (docs/core-protocol.md, "Connect"). Never throws. */
  link(op: string, args: Record<string, unknown> = {}, timeoutMs = 15000): Promise<LinkReply> {
    const id = ++this.#id;
    return new Promise((resolve) => {
      if (!this.#send({ type: 'link', id, op, args })) {
        resolve({ ok: false, error: 'Penguin Link is not running on this laptop yet' });
        return;
      }
      const timer = setTimeout(() => {
        this.#pending.delete(id);
        resolve({ ok: false, error: 'No answer from Penguin Core' });
      }, timeoutMs);
      this.#pending.set(id, (r) => {
        clearTimeout(timer);
        resolve(r as unknown as LinkReply);
      });
    });
  }

  /** Core is up but has no drone yet (F2: Core can wait for the app to pick one). */
  get noDrone() {
    return this.status === 'on' && (this.hello?.connected === false || this.s?.link?.status === 'off' || this.s?.link?.status === 'searching' || this.s?.link?.status === 'identified');
  }

  join(role: 'student' | 'teacher', pin?: string): Promise<boolean> {
    const id = ++this.#id;
    return new Promise((resolve) => {
      if (!this.#send({ type: 'join', id, role, pin })) return resolve(false);
      this.#pending.set(id, (r) => resolve(!!r.ok));
      setTimeout(() => this.#pending.delete(id) && resolve(false), 4000);
    });
  }
}

export const core = new CoreLink();

/** Address helper: "192.168.4.1" -> "ws://192.168.4.1:8765/ws". */
export function coreUrl(address: string): string {
  const a = address.trim();
  if (/^wss?:\/\//.test(a)) return a;
  const host = a.includes(':') ? a : `${a}:8765`;
  return `ws://${host}/ws`;
}
