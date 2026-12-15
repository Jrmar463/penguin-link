// Flight areas, same rules as Core's gate (core/penguin_core/gate.py).
import type { Box } from './core.svelte';
import { FT } from './units';

export const HARD_MAX: Box = { half_width_north: 6.096, half_width_east: 6.096, max_altitude: 12.192, min_altitude: 0.3, max_speed: 2 };
export const CORE_DEFAULT: Box = { half_width_north: 1.5, half_width_east: 1.5, max_altitude: 1.5, min_altitude: 0.3, max_speed: 1 };

export function within(a: Box, b: Box): Box {
  return {
    half_width_north: Math.min(a.half_width_north, b.half_width_north),
    half_width_east: Math.min(a.half_width_east, b.half_width_east),
    max_altitude: Math.min(a.max_altitude, b.max_altitude),
    min_altitude: Math.max(a.min_altitude, b.min_altitude),
    max_speed: Math.min(a.max_speed, b.max_speed),
  };
}

/** A box from full width (east-west), length (north-south) and ceiling, in metres. */
export const boxOf = (width: number, length: number, height: number, speed = 1, min = 0.3): Box => ({
  half_width_east: width / 2,
  half_width_north: length / 2,
  max_altitude: height,
  min_altitude: min,
  max_speed: speed,
});

export const sameBox = (a: Box | null | undefined, b: Box | null | undefined) =>
  !!a && !!b && (Object.keys(a) as (keyof Box)[]).every((k) => Math.abs(a[k] - b[k]) < 1e-3);

export const PRESETS_FT: { label: string; w: number; l: number; h: number }[] = [
  { label: 'Practice room 12 × 40 × 12 ft', w: 12, l: 40, h: 12 },
  { label: 'Small 10 × 10 × 8 ft', w: 10, l: 10, h: 8 },
  { label: 'Competition 40 × 40 × 40 ft', w: 40, l: 40, h: 40 },
];
export const presetBox = (p: { w: number; l: number; h: number }, speed: number) => boxOf(p.w * FT, p.l * FT, p.h * FT, speed);
