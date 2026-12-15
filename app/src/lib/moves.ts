// Exact live moves ("forward 5 ft", "turn 90°") turned into Core goto points.

export type Point = { north: number; east: number; altitude: number };

/** Body frame (forward, right) to north/east, with yaw in degrees (0 = north, + clockwise). */
export function bodyToNed(forward: number, right: number, yawDeg: number) {
  const y = (yawDeg * Math.PI) / 180;
  return {
    north: forward * Math.cos(y) - right * Math.sin(y),
    east: forward * Math.sin(y) + right * Math.cos(y),
  };
}

export type MoveKind = 'forward' | 'back' | 'left' | 'right' | 'up' | 'down';

/** The point after an exact move from ``from``. Distances in metres. */
export function moveTarget(from: Point, kind: MoveKind, dist: number, yawDeg: number): Point {
  const f = kind === 'forward' ? dist : kind === 'back' ? -dist : 0;
  const r = kind === 'right' ? dist : kind === 'left' ? -dist : 0;
  const u = kind === 'up' ? dist : kind === 'down' ? -dist : 0;
  const d = bodyToNed(f, r, yawDeg);
  const round = (v: number) => Math.round(v * 1000) / 1000;
  return {
    north: round(from.north + d.north),
    east: round(from.east + d.east),
    altitude: round(from.altitude + u),
  };
}

/** Is a point inside a flight box (centred on the take-off spot)? */
export function insideBox(
  p: Point,
  b: { half_width_north: number; half_width_east: number; max_altitude: number; min_altitude: number },
) {
  return (
    Math.abs(p.north) <= b.half_width_north + 1e-6 &&
    Math.abs(p.east) <= b.half_width_east + 1e-6 &&
    p.altitude <= b.max_altitude + 1e-6 &&
    p.altitude >= b.min_altitude - 1e-6
  );
}

/** Calibration: how far off the drone's own idea of distance is, in percent. */
export function calibrationError(commanded: number, measured: number): number | null {
  if (!(commanded > 0) || !(measured > 0)) return null;
  return Math.round(((measured - commanded) / commanded) * 1000) / 10;
}
