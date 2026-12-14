// Plain words for what the drone is doing, and help for common refusals.
import type { DroneState } from './core.svelte';

export function doing(s: DroneState | null): string {
  if (!s) return 'Not connected';
  if (!s.link_ok) return 'No signal from the flight controller';
  if (s.flying) {
    if (s.mode === 'LAND') return 'Landing';
    if (s.mode === 'BRAKE' || s.mode === 'LOITER') return 'Hovering';
    return 'Flying';
  }
  if (s.armed) return 'Motors on, on the ground';
  return 'On the ground, motors off';
}

const HELP: [RegExp, string][] = [
  [/checklist/i, 'Open the pre-flight checklist with the Arm button and tick every line.'],
  [/teacher.*unlock|unlock flying/i, 'Your teacher switches to Teacher view and enters the PIN.'],
  [/Stop page/i, 'With no radio controller, a teacher must have the Stop page open on a phone: http://<drone address>:8765/stop'],
  [/outside the flight box|outside/i, 'Pick a point inside the dashed flight area, or ask your teacher to make the area bigger.'],
  [/Height must be/i, 'Choose a height between the floor limit and the ceiling of the flight area.'],
  [/Take off before/i, 'Press Take off first. Moves only work in the air.'],
  [/Arm the drone/i, 'Press Arm and finish the checklist first.'],
  [/after landing/i, 'Land and let the motors stop, then change the area.'],
  [/Not connected|No answer/i, 'Check the drone is on and this laptop is on its Wi-Fi, then try again.'],
];
export function helpFor(error: string): string {
  return HELP.find(([re]) => re.test(error))?.[1] ?? '';
}
