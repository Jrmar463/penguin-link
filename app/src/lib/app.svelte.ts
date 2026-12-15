// What the person is looking at, plus their saved profiles.
import { core, coreUrl } from './core.svelte';
import { BROWSER_PRACTICE_URL, PREVIEW } from './browserCore';
import { loadProfiles, saveProfiles, type Profile } from './profiles';
import { prefs } from './prefs.svelte';
import type { Unit } from './units';

export type Screen = 'home' | 'fly' | 'plan' | 'code' | 'setup' | 'devices' | 'analyze' | 'teach';

export const WORKSPACES: { id: Screen; label: string; color: string; icon: string; about: string }[] = [
  { id: 'home', label: 'Home', color: '#EAF3FF', icon: 'M3 11l9-7 9 7M5 10v10h5v-6h4v6h5V10', about: '' },
  { id: 'fly', label: 'Fly', color: '#3FE0FF', icon: 'M12 3l3 6 6 1-4.5 4 1 6-5.5-3-5.5 3 1-6L3 10l6-1z', about: 'Map, camera and gauges. The drone panel on the right stays with you.' },
  { id: 'plan', label: 'Plan', color: '#7CF29A', icon: 'M4 6l5-2 6 2 5-2v14l-5 2-6-2-5 2z', about: 'Drag steps on the room map, test in the simulator, or turn it into code.' },
  { id: 'code', label: 'Code', color: '#B79BFF', icon: 'M8 8l-4 4 4 4M16 8l4 4-4 4', about: 'Blocks and Python side by side. Runs on the practice drone first, then on the real one.' },
  { id: 'setup', label: 'Setup', color: '#FFB547', icon: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v3M12 19v3M2 12h3M19 12h3', about: 'Ports, receiver, motors, sensors and safety, with Setup Doctor and undo.' },
  { id: 'devices', label: 'Devices', color: '#33E6C3', icon: 'M7 7h10v10H7zM9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4', about: 'Pair and check everything around the drone, including the drone computer over USB.' },
  { id: 'analyze', label: 'Analyze', color: '#FF7AC6', icon: 'M4 19V5M4 19h16M8 15l4-5 3 3 5-6', about: 'Logs, flight replay, plots and vibration.' },
  { id: 'teach', label: 'Teach', color: '#FF9A4D', icon: 'M3 7l9-4 9 4-9 4zM7 9v5c3 2 7 2 10 0V9', about: 'Lesson plans with "Teach this" notes for learning together.' },
];

class AppState {
  screen = $state<Screen>('home');
  history = $state<Screen[]>([]);
  view = $state<'student' | 'teacher'>('student');
  hud = $state(false);
  /** The teacher PIN box is open. */
  pinAsk = $state(false);
  profiles = $state<Profile[]>(loadProfiles());
  profileId = $state<string | null>(null);

  get profile(): Profile | null {
    return this.profiles.find((p) => p.id === this.profileId) ?? null;
  }
  /** Distance unit, from Settings (it belongs to this laptop, not the profile). */
  get units(): Unit {
    return prefs.p.length;
  }

  /** Switch Student/Teacher view. Teacher needs the PIN when the drone has one. */
  async setView(v: 'student' | 'teacher') {
    if (v === this.view) return;
    if (v === 'student') {
      this.view = 'student';
      if (core.connected) await core.command('lock');
    } else if (core.connected && (core.s?.pin_required ?? core.hello?.pin_required)) {
      this.pinAsk = true;
    } else {
      this.view = 'teacher';
    }
  }

  go(screen: Screen) {
    if (screen === this.screen) return;
    this.history = [...this.history.slice(-20), this.screen];
    this.screen = screen;
  }
  back() {
    const prev = this.history[this.history.length - 1];
    if (!prev) return;
    this.history = this.history.slice(0, -1);
    this.screen = prev;
  }

  saveProfile(p: Profile) {
    const i = this.profiles.findIndex((x) => x.id === p.id);
    this.profiles = i < 0 ? [...this.profiles, p] : this.profiles.map((x) => (x.id === p.id ? p : x));
    saveProfiles($state.snapshot(this.profiles) as Profile[]);
  }
  updateProfile(change: Partial<Profile>) {
    const p = this.profile;
    if (p) this.saveProfile({ ...p, ...change });
  }
  removeProfile(id: string) {
    this.profiles = this.profiles.filter((p) => p.id !== id);
    if (this.profileId === id) this.profileId = null;
    saveProfiles($state.snapshot(this.profiles) as Profile[]);
  }

  /** Open a profile: start the right Core and connect to it. */
  async open(p: Profile) {
    this.profileId = p.id;
    this.saveProfile({ ...p, lastUsed: Date.now() });
    let url: string;
    if (PREVIEW) {
      url = BROWSER_PRACTICE_URL;
    } else if (p.connection.kind === 'wifi') {
      url = coreUrl(p.connection.address);
    } else {
      url = 'ws://127.0.0.1:8765/ws';
      await startLocalCore(p.connection.kind === 'usb' ? p.connection.port : 'practice');
    }
    core.connect(url);
  }
}

export const app = new AppState();

const inTauri = () => typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;

/** In the desktop app, start the bundled Penguin Core on this laptop. In a
 * browser (development or web mode), Core is already running. */
async function startLocalCore(target: string) {
  if (!inTauri()) return;
  const { invoke } = await import('@tauri-apps/api/core');
  try {
    await invoke('start_core', { target });
  } catch (e) {
    core.problem = `Couldn't start Penguin Core on this laptop: ${e}`;
  }
}
