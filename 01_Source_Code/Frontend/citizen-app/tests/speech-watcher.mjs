/** When has a person finished speaking? Checked with made-up loudness curves: `npm test` */
import assert from "node:assert/strict";
import { speechWatcher } from "../src/chat/speechWatcher.ts";

/** Feeds ten values a second. The room is never perfectly even, so each value moves a little. */
function hear(loudness) {
  const watch = speechWatcher();
  for (let i = 1; i <= 400; i++) {
    const now = i / 10;
    const verdict = watch(loudness(now) + Math.sin(i * 7) * 2, now);
    if (verdict !== "wait") return [verdict, now];
  }
}
const during = (from, to) => (now) => now > from && now < to;

const QUIET = -60;
const cases = {
  "nobody speaks": [() => QUIET, "nothing", 8],
  "speaks for three seconds": [(now) => (during(1, 4)(now) ? -22 : QUIET), "finished", 5.5],
  "speaks at once": [(now) => (now < 3 ? -22 : QUIET), "finished", 4.5],
  "thinks for a second in between": [(now) => (during(1, 3)(now) || during(4.2, 6)(now) ? -22 : QUIET), "finished", 7.6],
  "a soft voice": [(now) => (during(1, 4)(now) ? -44 : -65), "finished", 5.5],
  "a fan is running, nobody speaks": [() => -42, "nothing", 8],
  "speaks next to a fan": [(now) => (during(1, 4)(now) ? -20 : -42), "finished", 5.5],
  "only a knock": [(now) => (during(2, 2.15)(now) ? -15 : QUIET), "nothing", 8],
  "never stops": [(now) => -20 - 15 * Math.abs(Math.sin(now * 5)), "finished", 29],
};
for (const [name, [loudness, verdict, at]] of Object.entries(cases)) {
  const [said, when] = hear(loudness);
  assert.equal(said, verdict, name);
  assert.ok(Math.abs(when - at) <= 0.4, `${name}: after ${when} s instead of ${at} s`);
}
console.log(`${Object.keys(cases).length} listening checks passed`);
