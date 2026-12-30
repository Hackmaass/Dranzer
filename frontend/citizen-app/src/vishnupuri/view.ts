/** Flat list: x, z, x, z ... */
export type Line = number[];
/** Where the camera looks at, how far away it is, and how it is turned and tilted (in radians). */
export type View = { x: number; z: number; far: number; turn: number; tilt: number };

/** The years that Google's building history covers. The last one is what the page calls the present. */
export const YEARS = [2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023];

export const NEAREST = 110;
export const FARTHEST = 1150;

/** Nobody can leave the world, fly into a wall or see under the ground. */
export const clampView = (view: View): View => {
  const out = Math.max(1, Math.hypot(view.x, view.z) / 640);
  return { x: view.x / out, z: view.z / out, turn: view.turn, far: Math.min(FARTHEST, Math.max(NEAREST, view.far)), tilt: Math.min(1.56, Math.max(0.3, view.tilt)) };
};

/** The closer the camera, the flatter it looks, like somebody who comes down to the street. */
export const tiltFor = (far: number) => 0.44 + 0.36 * Math.min(1, Math.max(0, Math.log(far / NEAREST) / Math.log(FARTHEST / NEAREST)));

const smooth = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
/** A flight from one view to another. On a long way the camera rises first, so that it never races over the roofs. */
export function flight(from: View, to: View, t: number): View {
  const s = smooth(Math.min(1, Math.max(0, t)));
  const mix = (a: number, b: number) => a + (b - a) * s;
  const lift = Math.min(260, Math.hypot(to.x - from.x, to.z - from.z) * 0.45) * Math.sin(Math.PI * s);
  const turn = ((((to.turn - from.turn) % (2 * Math.PI)) + 3 * Math.PI) % (2 * Math.PI)) - Math.PI; // the short way round
  return { x: mix(from.x, to.x), z: mix(from.z, to.z), far: Math.exp(mix(Math.log(from.far), Math.log(to.far))) + lift, turn: from.turn + turn * s, tilt: mix(from.tilt, to.tilt) };
}

/** A line as a way to walk: its length, and the place and the direction after some metres. */
export function along(line: Line) {
  const ends = [0];
  for (let i = 2; i < line.length; i += 2) ends.push(ends[ends.length - 1] + Math.hypot(line[i] - line[i - 2], line[i + 1] - line[i - 1]));
  const long = ends[ends.length - 1];
  return {
    long,
    at(far: number) {
      const on = Math.min(long, Math.max(0, far));
      let i = 1;
      while (i < ends.length - 1 && ends[i] < on) i++;
      const [ax, az, bx, bz] = line.slice(i * 2 - 2, i * 2 + 2);
      const step = ends[i] - ends[i - 1] || 1;
      const t = (on - ends[i - 1]) / step;
      return { x: ax + (bx - ax) * t, z: az + (bz - az) * t, dx: (bx - ax) / step, dz: (bz - az) / step };
    },
  };
}
