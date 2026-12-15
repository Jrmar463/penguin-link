// Drone profiles: saved set-ups a returning flyer can pick, and share
// between laptops as files. Importing a profile never changes the drone;
// a teacher applies the class flight area from it after looking it over.
import type { Box } from './core.svelte';
import type { Unit } from './units';

export type MarkerKind = 'april' | 'image' | 'color';
export type Marker = {
  id: string;
  name: string; // used in missions, code and the log
  kind: MarkerKind;
  tagId?: number; // AprilTag ID
  image?: string; // trained image name ("Teach the camera")
  color?: string; // colour marker
  north: number; // metres from the take-off spot
  east: number;
  log: boolean; // log it when the camera sees it
  led: string; // LED colour when seen, or "off"
};

export type Connection = { kind: 'practice' } | { kind: 'wifi'; address: string } | { kind: 'usb'; port: string };

export type Profile = {
  id: string;
  name: string;
  drone: string; // e.g. "Penguin-01"
  connection: Connection;
  units: Unit;
  classBox: Box | null; // teacher's area for this room
  studentBox: Box | null;
  markers: Marker[];
  lastUsed: number;
  /** Cards shown on the Devices page (F2), besides the ones in use. */
  devices?: string[];
};

export const FILE_FORMAT = 'penguin-link-profile';
const KEY = 'penguin-link.profiles';

export const newId = () => Math.random().toString(36).slice(2, 10);

export function practiceProfile(): Profile {
  return {
    id: newId(),
    name: 'Practice drone',
    drone: 'Practice drone',
    connection: { kind: 'practice' },
    units: 'ft',
    // Practice drone: the full 40 x 40 x 40 ft sandbox. Teachers can pick
    // the 12 x 40 x 12 ft practice room (or anything smaller) in Teacher view.
    classBox: { half_width_north: 6.096, half_width_east: 6.096, max_altitude: 12.192, min_altitude: 0.3, max_speed: 1 },
    studentBox: null,
    markers: [
      { id: newId(), name: 'Start pad', kind: 'april', tagId: 0, north: 0, east: 0, log: false, led: 'off' },
      { id: newId(), name: 'Drop zone', kind: 'april', tagId: 7, north: 4.572, east: 0.6096, log: true, led: 'green' },
    ],
    lastUsed: Date.now(),
  };
}

// Storage can be missing or refuse (a sandboxed preview page): run without it.
function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function loadProfiles(store: Storage | null = storage()): Profile[] {
  try {
    const list = JSON.parse(store?.getItem(KEY) ?? '[]');
    return Array.isArray(list) ? list.map(checkProfile).filter((p): p is Profile => !!p) : [];
  } catch {
    return [];
  }
}

export function saveProfiles(list: Profile[], store: Storage | null = storage()) {
  try {
    store?.setItem(KEY, JSON.stringify(list));
  } catch {
    // not saved; the app still works for this visit
  }
}

export function exportProfile(p: Profile): string {
  return JSON.stringify({ format: FILE_FORMAT, version: 1, exported: new Date().toISOString(), profile: p }, null, 2);
}

const num = (v: unknown) => typeof v === 'number' && Number.isFinite(v);
const isBox = (b: any): b is Box =>
  b && ['half_width_north', 'half_width_east', 'max_altitude', 'min_altitude', 'max_speed'].every((k) => num(b[k]) && b[k] > 0);

function checkProfile(p: any): Profile | null {
  if (!p || typeof p.name !== 'string' || !p.connection) return null;
  const c = p.connection;
  const connection: Connection | null =
    c.kind === 'practice'
      ? { kind: 'practice' }
      : c.kind === 'wifi' && typeof c.address === 'string'
        ? { kind: 'wifi', address: c.address }
        : c.kind === 'usb' && typeof c.port === 'string'
          ? { kind: 'usb', port: c.port }
          : null;
  if (!connection) return null;
  const markers: Marker[] = (Array.isArray(p.markers) ? p.markers : [])
    .filter((m: any) => m && typeof m.name === 'string' && num(m.north) && num(m.east) && ['april', 'image', 'color'].includes(m.kind))
    .map((m: any) => ({
      id: typeof m.id === 'string' ? m.id : newId(),
      name: m.name.slice(0, 40),
      kind: m.kind,
      tagId: num(m.tagId) ? m.tagId : undefined,
      image: typeof m.image === 'string' ? m.image : undefined,
      color: typeof m.color === 'string' ? m.color : undefined,
      north: m.north,
      east: m.east,
      log: !!m.log,
      led: typeof m.led === 'string' ? m.led : 'off',
    }));
  return {
    id: typeof p.id === 'string' ? p.id : newId(),
    name: p.name.slice(0, 60),
    drone: typeof p.drone === 'string' ? p.drone : p.name,
    connection,
    units: p.units === 'm' ? 'm' : 'ft',
    classBox: isBox(p.classBox) ? p.classBox : null,
    studentBox: isBox(p.studentBox) ? p.studentBox : null,
    markers,
    lastUsed: num(p.lastUsed) ? p.lastUsed : 0,
    devices: Array.isArray(p.devices) ? p.devices.filter((d: unknown) => typeof d === 'string' && /^[a-z]{1,20}$/.test(d)).slice(0, 20) : undefined,
  };
}

/** Read a profile file. Returns the profile and plain-language notes, or an error. */
export function importProfile(text: string): { profile: Profile; notes: string[] } | { error: string } {
  let data: any;
  try {
    data = JSON.parse(text);
  } catch {
    return { error: "That file isn't a Penguin Link profile (it isn't readable)." };
  }
  if (data?.format !== FILE_FORMAT) return { error: "That file isn't a Penguin Link profile." };
  if (data.version !== 1) return { error: 'That profile was made by a newer Penguin Link. Update this app first.' };
  const profile = checkProfile(data.profile);
  if (!profile) return { error: 'That profile file is damaged.' };
  profile.id = newId();
  profile.lastUsed = Date.now();
  const notes = [`${profile.markers.length} marker(s) for the field map.`];
  if (profile.classBox) notes.push('Has a class flight area. A teacher applies it to the drone; importing changes nothing on the drone.');
  return { profile, notes };
}
