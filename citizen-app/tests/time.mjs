/** The time on the front page: the hours only go forward, the number only goes down, and every scene stands still for a while. */
import assert from "node:assert/strict";
import { KEYS, daysLeft, placeAt, shotAt, sunAt } from "../src/landing/world/time.ts";

let before = shotAt(0, 1.8);
for (let trip = 0; trip <= KEYS.length - 1; trip += 0.01) {
  const now = shotAt(trip, 1.8);
  assert(now.hour >= before.hour, `The clock goes back at ${trip}`);
  if (daysLeft(now.hour) !== daysLeft(before.hour)) assert(sunAt(now.hour).y < 0, `The number changes in daylight at ${trip}`);
  before = now;
}
assert.deepEqual([0, 1, 2, 3, 4].map((scene) => daysLeft(shotAt(scene, 1.8).hour)), [5, 5, 4, 2, 1]);
assert(shotAt(3, 1).ladder && !shotAt(2, 1).ladder && !shotAt(4, 1).ladder, "The ladder stands there only while somebody works");

const rests = [[0, 100], [300, 400], [600, 700]];
assert.deepEqual([-20, 0, 100, 200, 300, 350, 400, 500, 650, 900].map((y) => placeAt(y, rests)), [0, 0, 0, 0.5, 1, 1, 1, 1.5, 2, 2]);
console.log("time: ok");
