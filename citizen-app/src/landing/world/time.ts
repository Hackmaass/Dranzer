/** What hour it is and where the camera stands for a place in the story. No three.js here, so it can be checked alone. */

export type Shot = {
  hour: number;
  eye: [number, number, number];
  look: [number, number, number];
  fov: number;
  /** Where the stone stands on the screen, as a share of its width and height. */
  at: [number, number];
  ladder: boolean;
};

type Key = { hour: number; eye: [number, number, number]; look: [number, number, number]; fov: number; wide: [number, number]; tall: [number, number]; back?: number };

/**
 * 0 night, the torch. 1 the first morning. 2 noon, a day later. 3 an afternoon, two days later. 4 the last evening.
 * 5 a morning, to pick a problem. 6 night, all lamps on. The hours never go back, so the sun really crosses the sky in between.
 */
export const KEYS: Key[] = [
  { hour: 3.5, eye: [-0.35, 0.62, 2.15], look: [0, 0.62, 0], fov: 38, wide: [0.7, 0.5], tall: [0.5, 0.7], back: 1.5 },
  { hour: 7.4, eye: [-0.95, 0.27, 1.95], look: [0, 0.62, 0], fov: 40, wide: [0.68, 0.52], tall: [0.5, 0.64] },
  { hour: 24 + 12.4, eye: [0.95, 0.34, 1.95], look: [0, 0.62, 0], fov: 38, wide: [0.7, 0.54], tall: [0.5, 0.64] },
  { hour: 72 + 16.4, eye: [-1.7, 0.5, 4.6], look: [0.5, 2.0, 0], fov: 52, wide: [0.6, 0.55], tall: [0.5, 0.6], back: 1.65 },
  { hour: 96 + 20.6, eye: [-1.0, 0.8, 5.0], look: [0.35, 1.95, 0], fov: 54, wide: [0.6, 0.55], tall: [0.46, 0.68] },
  { hour: 120 + 8.6, eye: [-0.3, 0.24, 2.3], look: [0, 0.6, 0], fov: 38, wide: [0.74, 0.6], tall: [0.5, 0.74] },
  { hour: 144 + 21, eye: [-0.2, 1.35, 7.4], look: [0.3, 1.9, 0], fov: 46, wide: [0.5, 0.56], tall: [0.5, 0.64] },
];

const ease = (t: number) => t * t * (3 - 2 * t);

export function shotAt(trip: number, aspect: number): Shot {
  const p = Math.min(KEYS.length - 1, Math.max(0, trip));
  const i = Math.min(KEYS.length - 2, Math.floor(p));
  const [a, b] = [KEYS[i], KEYS[i + 1]];
  const t = ease(p - i);
  const mix = (x: number, y: number) => x + (y - x) * t;
  const wide = Math.min(1, Math.max(0, (aspect - 0.8) / 0.6));
  const [from, to] = [a, b].map((k) => [0, 1].map((n) => k.tall[n] + (k.wide[n] - k.tall[n]) * wide));
  // A tall screen sees less to the sides, so the camera steps back, further where the lamp would stand behind the words.
  const narrow = 1 + (1 - wide) * (mix(a.back ?? 1.32, b.back ?? 1.32) - 1);
  const short = Math.min(1, Math.max(0, (aspect - 0.48) / 0.08)) * (1 - wide) * (p > 5 ? 6 - p : 1) * 0.08; // On a short phone the words reach further down.
  const hour = mix(a.hour, b.hour);
  return {
    hour,
    eye: [mix(a.eye[0], b.eye[0]) * narrow, mix(a.eye[1], b.eye[1]), mix(a.eye[2], b.eye[2]) * narrow],
    look: [mix(a.look[0], b.look[0]), mix(a.look[1], b.look[1]), mix(a.look[2], b.look[2])],
    fov: mix(a.fov, b.fov),
    at: [mix(from[0], to[0]), mix(from[1], to[1]) + short],
    ladder: hour > 72 + 7 && hour < 96 + 4,
  };
}

/** Days left on the stone. It changes at midnight, in the dark. */
export const daysLeft = (hour: number) => Math.max(1, 5 - Math.floor(hour / 24));

/** Where the sun is. It rises on the right, passes in front of the stone, and sets on the left. */
export function sunAt(hour: number) {
  const a = (((hour % 24) - 6) / 12) * Math.PI;
  return { x: Math.cos(a), y: Math.sin(a) * 0.86, z: 0.62 };
}

/**
 * The place in the story for a scroll position. Every scene has a stretch where it stands still, and between two of them the time runs.
 * The page scrolls as always; only the picture follows.
 */
export function placeAt(scrolled: number, rests: Array<[from: number, to: number]>) {
  for (let i = 0; i < rests.length; i++) {
    if (scrolled <= rests[i][1]) {
      if (i === 0 || scrolled >= rests[i][0]) return i;
      const from = rests[i - 1][1];
      return i - 1 + (scrolled - from) / Math.max(1, rests[i][0] - from);
    }
  }
  return rests.length - 1;
}
