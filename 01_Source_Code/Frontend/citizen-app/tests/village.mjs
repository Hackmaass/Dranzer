/** The front page: the camera never jumps or leaves the world, and the map has everything that the page names. */
import assert from "node:assert/strict";
import fs from "node:fs";
import { along, clampView, FARTHEST, flight, NEAREST, tiltFor, YEARS } from "../src/vishnupuri/view.ts";

const home = { x: -30, z: -40, far: 560, turn: 0.4, tilt: 0.66 };
const away = { x: 500, z: 300, far: 130, turn: 6.2, tilt: 0.5 };
for (const [from, to] of [[home, away], [away, home]]) {
  let before = from;
  for (let t = 0; t <= 1.0001; t += 0.01) {
    const now = flight(from, to, t);
    assert(Math.hypot(now.x - before.x, now.z - before.z) < 25 && Math.abs(now.turn - before.turn) < 0.1, `The camera jumps at ${t}`);
    before = now;
  }
  for (const key of ["x", "z", "far", "tilt"]) assert(Math.abs(before[key] - to[key]) < 1e-6, `The flight misses its ${key}`);
  assert(Math.abs(Math.sin((before.turn - to.turn) / 2)) < 1e-6, "The flight ends turned");
}
const far = clampView({ x: 9000, z: 0, far: 1, turn: 0, tilt: -1 });
assert(far.x <= 640 && far.far === NEAREST && far.tilt > 0, "The camera leaves the world");
assert(tiltFor(FARTHEST) > tiltFor(NEAREST));

const walk = along([0, 0, 10, 0, 10, 10]);
assert.equal(walk.long, 20);
assert.deepEqual([walk.at(-5), walk.at(15), walk.at(99)].map(({ x, z }) => [x, z]), [[0, 0], [10, 5], [10, 10]]);

const map = JSON.parse(fs.readFileSync(new URL("../public/vishnupuri/world.json", import.meta.url)));
for (const problem of ["light", "road", "garbage", "drain", "water", "power"]) assert.equal(map.spots[problem]?.length, 2, `${problem} has no place`);
assert(map.buildings.every(([height, year, line]) => height > 0 && year >= 0 && year < YEARS.length && line.length >= 6));
assert(along(map.route.map((v) => v / 10)).long > 300, "The complaint has no way to go");
console.log("village: ok");
