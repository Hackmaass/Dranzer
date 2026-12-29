/** The tour on the front page: the camera never jumps, the complaint only goes forward, the days only go down, and every scene stands still for a while. */
import assert from "node:assert/strict";
import { KEYS, daysLeft, placeAt, shotAt, wayAt } from "../src/landing/world/tour.ts";

for (const aspect of [0.46, 1.8]) {
  let before = shotAt(0, aspect);
  for (let trip = 0; trip <= KEYS.length - 1; trip += 0.01) {
    const now = shotAt(trip, aspect);
    assert(Math.abs(Math.log(now.far / before.far)) < 0.03, `The camera jumps at ${trip}`);
    assert(Math.hypot(now.look[0] - before.look[0], now.look[1] - before.look[1]) < 0.12 && Math.abs(now.turn - before.turn) < 1.5, `The view jumps at ${trip}`);
    if (trip > 0) assert(wayAt(trip) >= wayAt(trip - 0.01) && daysLeft(trip) <= daysLeft(trip - 0.01), `The complaint goes back at ${trip}`);
    before = now;
  }
}
assert.deepEqual([0, 1, 2, 3, 4].map(daysLeft), [5, 5, 4, 2, 1]);
assert.deepEqual([1, 2, 3, 4].map((scene) => Number(wayAt(scene).toFixed(2))), [0, 1, 1.62, 2], "In Kinwat, at the office, on the road, back in Kinwat");

const rests = [[0, 100], [300, 400], [600, 700]];
assert.deepEqual([-20, 0, 100, 200, 300, 350, 400, 500, 650, 900].map((y) => placeAt(y, rests)), [0, 0, 0, 0.5, 1, 1, 1, 1.5, 2, 2]);
console.log("tour: ok");
