// Three parts speak MAVLink (the Pi, a telemetry radio, the flow sensor), and
// the drone's settings can't tell them apart. So this laptop remembers which
// one was chosen for each drone. That is also how a wrong speed is noticed:
// "this port was the Pi at 921600, and now it says 57600".
import type { DeviceId, PortRow } from './model';

const key = (drone: string) => `penguin-link.ports.${drone}`;

export function recall(drone: string): Record<number, DeviceId> {
  try {
    const v = JSON.parse(localStorage.getItem(key(drone)) ?? '{}');
    return Object.fromEntries(Object.entries(v).filter(([n, d]) => /^\d+$/.test(n) && typeof d === 'string')) as Record<number, DeviceId>;
  } catch {
    return {};
  }
}

export function remember(drone: string, parts: Record<number, DeviceId>) {
  try {
    localStorage.setItem(key(drone), JSON.stringify(parts));
  } catch {
    /* private mode: the page still works, it just guesses from the speed */
  }
}

/** What to remember after looking at the ports: the Pi and the flow sensor. */
export function noticed(rows: PortRow[], before: Record<number, DeviceId>): Record<number, DeviceId> {
  const out: Record<number, DeviceId> = {};
  for (const r of rows) {
    if (['pi', 'flow'].includes(r.device.id) || (r.device.id === 'telem' && before[r.n] === 'telem')) out[r.n] = r.device.id;
  }
  return out;
}
