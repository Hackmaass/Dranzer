/** Where the camera is for a place in the story, and how far the complaint has come. No three.js here, so it can be checked alone. */

/** One unit is about 18.5 km; x goes east, z goes south, and the middle of the district is 0, 0. */
export type Shot = {
  /** The place on the ground that the camera looks at, and where that place stands on the screen, as a share of its width and height. */
  look: [x: number, z: number];
  at: [number, number];
  far: number;
  /** Degrees: round the map, above the ground, and the side the light comes from. */
  turn: number;
  tilt: number;
  sun: number;
};

type Key = Omit<Shot, "at"> & { wide: [number, number]; tall: [number, number]; back?: number };

/** 0 the whole district. 1 a complaint in Kinwat. 2 at the office in Nanded. 3 on the road. 4 back in Kinwat. 5 pick a problem. 6 the end. */
export const KEYS: Key[] = [
  { look: [0, 0.15], far: 23.5, turn: -16, tilt: 47, sun: -58, wide: [0.72, 0.53], tall: [0.5, 0.635], back: 1.58 },
  { look: [3.0, -3.1], far: 7.2, turn: 14, tilt: 36, sun: -30, wide: [0.73, 0.6], tall: [0.5, 0.72] },
  { look: [-0.2, -1.2], far: 14.5, turn: 12, tilt: 42, sun: -12, wide: [0.76, 0.58], tall: [0.62, 0.72], back: 1.55 },
  { look: [1.75, -1.75], far: 8, turn: -20, tilt: 37, sun: 24, wide: [0.73, 0.6], tall: [0.5, 0.72] },
  { look: [3.0, -3.1], far: 6.6, turn: -34, tilt: 34, sun: 20, wide: [0.74, 0.62], tall: [0.5, 0.76] },
  { look: [0, 0.1], far: 23, turn: -4, tilt: 58, sun: -40, wide: [0.75, 0.54], tall: [0.5, 0.755], back: 1.9 },
  { look: [0, 0.1], far: 25.5, turn: 16, tilt: 46, sun: -50, wide: [0.73, 0.48], tall: [0.47, 0.54], back: 1.7 },
];

const ease = (t: number) => t * t * (3 - 2 * t);
export const between = (a: number, b: number, v: number) => ease(Math.min(1, Math.max(0, (v - a) / (b - a))));

export function shotAt(trip: number, aspect: number): Shot {
  const p = Math.min(KEYS.length - 1, Math.max(0, trip));
  const i = Math.min(KEYS.length - 2, Math.floor(p));
  const [a, b] = [KEYS[i], KEYS[i + 1]];
  const t = ease(p - i);
  const mix = (x: number, y: number) => x + (y - x) * t;
  const wide = Math.min(1, Math.max(0, (aspect - 0.8) / 0.6));
  const [from, to] = [a, b].map((k) => [0, 1].map((n) => k.tall[n] + (k.wide[n] - k.tall[n]) * wide));
  // On a tall screen the words stand above the map, so the camera steps back.
  const narrow = 1 + (1 - wide) * (mix(a.back ?? 1.4, b.back ?? 1.4) - 1);
  return {
    look: [mix(a.look[0], b.look[0]), mix(a.look[1], b.look[1])],
    at: [mix(from[0], to[0]), mix(from[1], to[1])],
    // Equal steps look equal only when each is a share of the distance.
    far: Math.exp(mix(Math.log(a.far), Math.log(b.far))) * narrow,
    turn: mix(a.turn, b.turn),
    tilt: mix(a.tilt, b.tilt),
    sun: mix(a.sun, b.sun),
  };
}

/** The complaint: 0 to 1 it flies to the office in Nanded, 1 to 2 the worker brings it back by road. */
export const wayAt = (trip: number) => between(1.2, 2, trip) + 0.62 * between(2.1, 3, trip) + 0.38 * between(3, 3.8, trip);

/** Days left on the complaint in each scene. */
export const daysLeft = (trip: number) => [5, 5, 4, 2, 1][Math.min(4, Math.max(0, Math.round(trip)))];

/**
 * The place in the story for a scroll position. Every scene has a stretch where it stands still, and between two of them the camera flies.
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
