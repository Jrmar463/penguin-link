// Plain words for what the drone is doing.
import type { DroneState } from './core.svelte';

export function doing(s: DroneState | null): string {
  if (!s) return 'Not connected';
  const link = s.link?.status;
  if (link === 'off' || link === 'searching' || link === 'identified') return 'No drone connected';
  if (link === 'opening') return 'Connecting to the drone…';
  if (!s.link_ok) return 'No signal from the flight controller';
  if (s.flying) {
    if (s.mode === 'LAND') return 'Landing';
    if (s.mode === 'BRAKE' || s.mode === 'LOITER') return 'Hovering';
    return 'Flying';
  }
  if (s.armed) return 'Motors on, on the ground';
  return 'On the ground, motors off';
}

// Help for refusals and errors lives in help.ts (helpForError), shown with the help card.
