// Connect (segment F2): one flow for every drone. The app always talks to a
// Penguin Core. For USB, TCP, UDP and the practice drone that's the Core on
// this laptop, which the app starts once and then tells which drone to use.
// For a Penguin on Wi-Fi it's the Core on the drone's own Pi.
//
// Like QGroundControl's auto-connect and Betaflight's port picker: the list
// of drones refreshes by itself, and plugging a board in connects to it.
import { core, coreUrl, type LinkReply, type LinkSpec, type UsbPort, type Hello } from './core.svelte';
import { BROWSER_PRACTICE_URL, PREVIEW } from './browserCore';
import { prefs } from './prefs.svelte';

export const LOCAL_CORE = 'ws://127.0.0.1:8765/ws';
/** The Penguin's hotspot: its Pi is the router (NetworkManager's shared mode). */
export const PENGUIN_HOTSPOT = '10.42.0.1';
/** A Pi plugged in by USB with rpi-usb-gadget (shared mode). */
export const USB_PI = '10.12.194.1';

export const inTauri = () => typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;

export type Nearby = { address: string; via: 'wifi' | 'usb'; hello: Hello };

async function invoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  const { invoke } = await import('@tauri-apps/api/core');
  return invoke<T>(cmd, args);
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

class ConnectState {
  /** The Connect panel is open. */
  open = $state(false);
  ports = $state<UsbPort[]>([]);
  nearby = $state<Nearby[]>([]);
  /** What we are connecting to right now, for a spinner. */
  busy = $state('');
  /** Core's refusal of the last request (the safety gate, a bad address). */
  error = $state('');
  #watchers = 0;
  #timer: ReturnType<typeof setInterval> | null = null;

  /** The app is talking to the Core on this laptop (or the preview's in-page one). */
  get local() {
    return core.url === LOCAL_CORE || core.url === BROWSER_PRACTICE_URL || (!inTauri() && !PREVIEW && /127\.0\.0\.1|localhost/.test(core.url));
  }

  /** Start this laptop's Core (desktop app) and talk to it. */
  async ensureLocal(): Promise<boolean> {
    const url = PREVIEW ? BROWSER_PRACTICE_URL : LOCAL_CORE;
    if (core.url !== url || core.status === 'off') {
      if (inTauri()) {
        try {
          await invoke('start_core', { target: 'none' });
        } catch (e) {
          core.problem = `Couldn't start Penguin Core on this laptop: ${e}`;
          return false;
        }
      }
      core.connect(url);
    }
    for (let i = 0; i < 80 && (core.status !== 'on' || !core.s); i++) await sleep(100);
    if (core.status === 'on') await this.#syncAuto();
    return core.status === 'on';
  }

  async #syncAuto() {
    if (this.local && core.s?.link && core.s.link.auto !== prefs.p.autoConnect) await core.link('auto', { on: prefs.p.autoConnect });
  }

  async #run(what: string, fn: () => Promise<LinkReply>): Promise<LinkReply> {
    this.busy = what;
    this.error = '';
    try {
      const r = await fn();
      if (!r.ok && r.error) this.error = r.error;
      return r;
    } finally {
      this.busy = '';
    }
  }

  /** Connect this laptop's Core to one drone. */
  async connect(spec: LinkSpec, what = 'drone'): Promise<LinkReply> {
    return this.#run(what, async () => {
      if (!(await this.ensureLocal())) return { ok: false, error: 'Penguin Core is not running on this laptop' };
      return core.link('connect', spec, 20000);
    });
  }

  /** A Penguin on Wi-Fi (or over USB): talk to the Core on its own Pi. */
  async penguin(address: string): Promise<LinkReply> {
    return this.#run(address, async () => {
      if (this.local && core.s?.armed) return { ok: false, error: 'Land and turn the motors off before changing the connection' };
      core.connect(coreUrl(address));
      for (let i = 0; i < 50 && core.status !== 'on'; i++) await sleep(100);
      return core.status === 'on' ? { ok: true } : { ok: false, error: `Can't reach Penguin Core at ${address}` };
    });
  }

  async disconnect(): Promise<LinkReply> {
    return this.#run('', async () => {
      if (this.local) return core.link('disconnect');
      if (core.s?.armed) return { ok: false, error: 'Land and turn the motors off before changing the connection' };
      core.disconnect();
      await this.ensureLocal();
      return { ok: true };
    });
  }

  async setAuto(on: boolean) {
    prefs.set({ autoConnect: on });
    if (this.local && core.status === 'on') await core.link('auto', { on });
  }

  /** Re-read what is plugged in and which Penguins answer. */
  async refresh() {
    if (this.local && core.status === 'on') {
      const r = await core.link('ports');
      if (r.ok && r.ports) this.ports = r.ports;
    }
    void this.findNearby();
  }

  /** Penguins whose Core answers: the hotspot address, the USB address, and saved ones. */
  async findNearby(extra: string[] = []) {
    if (PREVIEW || typeof fetch === 'undefined') return;
    const list = [...new Set([PENGUIN_HOTSPOT, USB_PI, ...extra])];
    const found: Nearby[] = [];
    await Promise.all(
      list.map(async (address) => {
        try {
          const r = await fetch(`http://${address}:8765/api/hello`, { signal: AbortSignal.timeout(1500) });
          const hello = (await r.json()) as Hello;
          if (hello?.protocol) found.push({ address, via: address === USB_PI ? 'usb' : 'wifi', hello });
        } catch {
          /* not there */
        }
      }),
    );
    this.nearby = found.sort((a, b) => a.address.localeCompare(b.address));
  }

  /** Keep the lists fresh while a screen shows them. Returns a stop function. */
  watch(): () => void {
    this.#watchers++;
    if (!this.#timer) {
      void this.refresh();
      this.#timer = setInterval(() => void this.refresh(), 2500);
    }
    return () => {
      this.#watchers--;
      if (this.#watchers <= 0 && this.#timer) {
        clearInterval(this.#timer);
        this.#timer = null;
        this.#watchers = 0;
      }
    };
  }
}

export const connect = new ConnectState();
