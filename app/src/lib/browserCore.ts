// A practice drone that runs inside the page, for the preview build (no
// Penguin Core program). It speaks the same penguin-link/1 messages and
// follows the same safety rules as core/penguin_core (gate.py, practice.py),
// so the app behaves the same. The real app always uses the real Core.
import type { Box } from './core.svelte';
import { BrowserSettings } from './browserSettings';

const HARD_MAX: Box = { half_width_north: 6.096, half_width_east: 6.096, max_altitude: 12.192, min_altitude: 0.3, max_speed: 2 };
const FIELDS = ['half_width_north', 'half_width_east', 'max_altitude', 'min_altitude', 'max_speed'] as const;
const within = (a: Box, b: Box): Box => ({
  half_width_north: Math.min(a.half_width_north, b.half_width_north),
  half_width_east: Math.min(a.half_width_east, b.half_width_east),
  max_altitude: Math.min(a.max_altitude, b.max_altitude),
  min_altitude: Math.max(a.min_altitude, b.min_altitude),
  max_speed: Math.min(a.max_speed, b.max_speed),
});
/** Settings operations that need the teacher unlock when a PIN is set (Core's gate). */
const TEACHER_OPS = new Set(['write', 'undo', 'apply', 'reboot', 'rename_backup', 'delete_backup']);
const TICK = 50;
const CLIMB = 0.6;
const DESCEND = 0.4;
const YAW_RATE = 45;
const FULL = 16.8;
const EMPTY = 14.0;

type Result = { ok: boolean; error?: string; did?: string; args?: any };

export class BrowserCore {
  readyState = 0; // WebSocket.CONNECTING
  onmessage: ((ev: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;

  #timer: ReturnType<typeof setInterval> | null = null;
  #stateTimer: ReturnType<typeof setInterval> | null = null;
  #box: Box = { half_width_north: 1.5, half_width_east: 1.5, max_altitude: 1.5, min_altitude: 0.3, max_speed: 1 };
  #student: Box | null = null;
  #lastStop = 0;
  #events: { t: number; kind: string; text: string }[] = [];
  // vehicle
  #armed = false;
  #mode = 'STABILIZE';
  #flying = false;
  #n = 0;
  #e = 0;
  #up = 0;
  #yaw = 0;
  #pitch = 0;
  #center = { n: 0, e: 0 };
  #target: { n: number; e: number; u: number } | null = null;
  #yawTarget: number | null = null;
  #speed = 1;
  #armedAt = 0;
  #flown = false;
  #used = 0;
  #msg = 'Practice drone ready';
  #settings = new BrowserSettings();
  /** Teacher PIN, set from Settings like the real Core (kept for this visit only). */
  #pin: string | null = null;
  #unlocked = false;

  constructor() {
    setTimeout(() => {
      this.readyState = 1; // OPEN
      this.#emit({
        type: 'hello',
        protocol: 'penguin-link/1',
        firmware: 'ardupilot',
        capabilities: { autonomous_flight: true, position_hold: true, gripper: false, led_control: false, parameters: true, motor_test: false },
        flight_box: this.#box,
        pin_required: false,
        practice: true,
        hard_max_box: HARD_MAX,
        client: 'preview',
      });
      let last = performance.now();
      this.#timer = setInterval(() => {
        const now = performance.now();
        this.#step((now - last) / 1000);
        last = now;
      }, TICK);
      this.#stateTimer = setInterval(() => this.#emit({ type: 'state', ...this.#state() }), 200);
    }, 300);
  }

  send(raw: string) {
    const m = JSON.parse(raw);
    if (m.type === 'command') this.#emit({ type: 'result', id: m.id, ...this.#command(m.name, m.args ?? {}) });
    else if (m.type === 'join') {
      const ok = m.role === 'student' || this.#pin === null || m.pin === this.#pin;
      this.#emit({ type: 'joined', id: m.id, ok, role: m.role });
    } else if (m.type === 'settings') {
      if (this.#pin !== null && !this.#unlocked && TEACHER_OPS.has(m.op))
        return this.#emit({ type: 'settings', id: m.id, ok: false, error: 'Ask your teacher to unlock settings' });
      this.#settings.handle(m.op, m.args, this.#armed).then((r) => this.#emit({ type: 'settings', id: m.id, ...r }));
    }
  }

  close() {
    if (this.#timer) clearInterval(this.#timer);
    if (this.#stateTimer) clearInterval(this.#stateTimer);
    this.readyState = 3;
    this.onclose?.();
  }

  #emit(m: object) {
    const data = JSON.stringify(m);
    queueMicrotask(() => this.onmessage?.({ data }));
  }

  #lesson(): Box {
    const box = within(this.#box, HARD_MAX);
    return this.#student ? within(this.#student, box) : box;
  }

  #state() {
    const pct = Math.max(0, Math.round(100 * (1 - this.#used)));
    return {
      link_ok: performance.now() >= this.#settings.downUntil, firmware: 'ardupilot', firmware_version: 'practice', armed: this.#armed, mode: this.#mode,
      flying: this.#flying, roll: 0, pitch: this.#pitch, yaw: this.#yaw, altitude: Math.round(this.#up * 1000) / 1000,
      north: this.#n, east: this.#e, down: -this.#up,
      x_north: Math.round((this.#n - this.#center.n) * 100) / 100, x_east: Math.round((this.#e - this.#center.e) * 100) / 100,
      position_ok: true, ekf_origin_set: true,
      battery_voltage: Math.round((FULL - (FULL - EMPTY) * this.#used) * 100) / 100, battery_percent: pct,
      rc_present: false, radio_required: true, no_controller: false, prearm_ok: true, prearm_messages: [],
      last_message: this.#msg, heartbeat_age: 0.05,
      flight_box: this.#lesson(), class_box: this.#box, student_box: this.#student,
      unlocked: this.#unlocked, pin_required: this.#pin !== null, teacher_stop_present: false, events: this.#events.slice(-5), practice: true,
      settings: this.#settings.summary(),
    };
  }

  #step(dt: number) {
    if (this.#armed) this.#used = Math.min(1, this.#used + (dt / 480) * (this.#flying ? 1 : 0.15));
    if (this.#armed && this.#mode === 'LAND') {
      this.#up = Math.max(0, this.#up - DESCEND * dt);
      if (this.#up <= 0) this.#touchdown('Landed. Motors off.');
    } else if (this.#armed && this.#target) {
      const t = this.#target;
      const dn = t.n - this.#n, de = t.e - this.#e;
      const dist = Math.hypot(dn, de), stp = this.#speed * dt;
      if (dist <= stp) { this.#n = t.n; this.#e = t.e; }
      else { this.#n += (dn / dist) * stp; this.#e += (de / dist) * stp; }
      const du = t.u - this.#up, c = CLIMB * dt;
      this.#up = Math.abs(du) <= c ? t.u : this.#up + Math.sign(du) * c;
    }
    const was = this.#flying;
    this.#flying = this.#armed && this.#up > 0.05;
    if (this.#flying) this.#flown = true;
    if (was && !this.#flying && this.#mode !== 'LAND') this.#touchdown('Touched down. Motors off.');
    if (this.#yawTarget !== null) {
      const diff = ((this.#yawTarget - this.#yaw + 540) % 360) - 180, turn = YAW_RATE * dt;
      if (Math.abs(diff) <= turn) { this.#yaw = this.#yawTarget; this.#yawTarget = null; }
      else this.#yaw = (this.#yaw + Math.sign(diff) * turn + 360) % 360;
    }
    const moving = !!this.#target && this.#flying && Math.hypot(this.#target.n - this.#n, this.#target.e - this.#e) > 0.02;
    this.#pitch = moving ? -5 : 0;
    if (this.#armed && !this.#flown && performance.now() - this.#armedAt > 15000) {
      this.#armed = false;
      this.#msg = 'Disarmed: no take-off';
    }
    if (this.#used >= 1 && this.#flying && this.#mode !== 'LAND') this.#mode = 'LAND';
  }

  #touchdown(msg: string) {
    this.#armed = false; this.#flying = false; this.#up = 0; this.#pitch = 0;
    this.#target = null; this.#yawTarget = null; this.#msg = msg;
  }

  #command(name: string, args: any): Result {
    const box = this.#lesson();
    switch (name) {
      case 'stop': {
        const now = performance.now();
        const land = now - this.#lastStop < 3000;
        this.#lastStop = now;
        return land ? this.#land() : this.#hold();
      }
      case 'land': return this.#land();
      case 'hold': return this.#hold();
      case 'lock': this.#unlocked = false; return { ok: true };
      case 'unlock':
        if (this.#pin !== null && String(args.pin ?? '') !== this.#pin) return { ok: false, error: 'That PIN is not right' };
        this.#unlocked = true;
        return { ok: true };
      case 'set_pin': {
        if (this.#pin !== null && !this.#unlocked) return { ok: false, error: 'Ask your teacher to unlock settings' };
        if (this.#armed) return { ok: false, error: 'Change the PIN after landing, with the motors off' };
        const pin = args.pin == null || args.pin === '' ? null : String(args.pin).trim();
        if (pin !== null && !/^\d{4,8}$/.test(pin)) return { ok: false, error: 'A PIN is 4 to 8 numbers' };
        this.#pin = pin;
        this.#unlocked = pin !== null;
        this.#events.push({ t: Date.now() / 1000, kind: 'pin', text: pin ? 'Teacher PIN set' : 'Teacher PIN removed' });
        return { ok: true, did: 'set_pin', args: { pin_required: pin !== null } };
      }
      case 'arm':
        if (this.#armed) return { ok: false, error: 'Already armed' };
        if (this.#pin !== null && !this.#unlocked) return { ok: false, error: 'Ask your teacher to unlock flying' };
        if (!args.checklist_done) return { ok: false, error: 'Finish the pre-flight checklist first' };
        if (this.#used >= 0.95) return { ok: false, error: 'Battery too low to arm' };
        this.#mode = 'GUIDED'; this.#armed = true; this.#armedAt = performance.now(); this.#flown = false;
        this.#target = null; this.#center = { n: this.#n, e: this.#e }; this.#msg = 'Armed';
        return { ok: true, did: 'arm', args };
      case 'disarm':
        if (this.#flying) return { ok: false, error: "Can't turn motors off while flying. Use Land." };
        this.#armed = false; this.#msg = 'Disarmed';
        return { ok: true, did: 'disarm', args };
      case 'takeoff': {
        if (!this.#armed) return { ok: false, error: 'Arm the drone before take-off' };
        const alt = Math.min(Math.max(Number(args.altitude ?? 1) || 1, box.min_altitude), box.max_altitude);
        this.#speed = box.max_speed;
        this.#target = { n: this.#n, e: this.#e, u: alt };
        return { ok: true, did: 'takeoff', args: { altitude: alt, speed: box.max_speed } };
      }
      case 'goto': {
        if (!this.#flying) return { ok: false, error: 'Take off before moving' };
        const n = Number(args.north), e = Number(args.east), alt = Number(args.altitude ?? this.#up);
        if (![n, e, alt].every(Number.isFinite)) return { ok: false, error: 'Move needs north, east and altitude in metres' };
        if (Math.abs(n) > box.half_width_north || Math.abs(e) > box.half_width_east) return { ok: false, error: 'That point is outside the flight box' };
        if (alt < box.min_altitude || alt > box.max_altitude) return { ok: false, error: `Height must be between ${box.min_altitude} and ${box.max_altitude.toFixed(2)} m` };
        this.#mode = 'GUIDED';
        this.#speed = box.max_speed;
        this.#target = { n: this.#center.n + n, e: this.#center.e + e, u: alt };
        return { ok: true, did: 'goto', args: { north: n, east: e, altitude: alt, speed: box.max_speed } };
      }
      case 'turn': {
        if (!this.#flying) return { ok: false, error: 'Take off before turning' };
        const deg = Number(args.degrees), rel = args.relative ?? true;
        if (!Number.isFinite(deg)) return { ok: false, error: 'Turn needs degrees, like 90 or -90' };
        if (rel && Math.abs(deg) > 360) return { ok: false, error: 'Turn between -360 and 360 degrees' };
        this.#yawTarget = (((rel ? this.#yaw : 0) + deg) % 360 + 360) % 360;
        return { ok: true, did: 'turn', args: { degrees: deg, relative: rel } };
      }
      case 'set_box': {
        const scope = args.scope ?? 'student';
        if (this.#armed) return { ok: false, error: 'Change the flight area after landing' };
        if (args.box == null) {
          if (scope === 'class') return { ok: false, error: 'The class flight area needs a size' };
          this.#student = null;
          return { ok: true, did: 'set_box', args: { scope, box: null } };
        }
        const base: Box = scope === 'student' ? this.#box : { half_width_north: 1.5, half_width_east: 1.5, max_altitude: 1.5, min_altitude: 0.3, max_speed: 1 };
        const vals = {} as Box;
        for (const k of FIELDS) vals[k] = Number(args.box[k] ?? base[k]);
        if (FIELDS.some((k) => !(vals[k] > 0))) return { ok: false, error: 'Flight area sizes must be more than zero' };
        if (vals.min_altitude >= vals.max_altitude) return { ok: false, error: 'The ceiling must be above the lowest height' };
        const b = within(vals, scope === 'class' ? HARD_MAX : within(this.#box, HARD_MAX));
        if (scope === 'class') {
          this.#box = b;
          if (this.#student) this.#student = within(this.#student, b);
        } else this.#student = b;
        return { ok: true, did: 'set_box', args: { scope, box: b } };
      }
      default:
        return { ok: false, error: `Unknown command '${name}'` };
    }
  }

  #land(): Result {
    if (this.#armed) this.#mode = 'LAND';
    return { ok: true, did: 'land', args: {} };
  }
  #hold(): Result {
    if (this.#mode !== 'GUIDED') this.#mode = 'BRAKE';
    this.#target = { n: this.#n, e: this.#e, u: this.#up };
    this.#yawTarget = null;
    return { ok: true, did: 'hold', args: {} };
  }
}

/** The preview build has no Core program: the practice drone runs in the page. */
export const PREVIEW = import.meta.env.MODE === 'preview';
export const BROWSER_PRACTICE_URL = 'practice://in-page';
