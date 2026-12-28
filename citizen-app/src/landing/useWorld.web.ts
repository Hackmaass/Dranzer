import { useEffect, useRef, type RefObject } from "react";
import type { AppLanguage } from "../i18n/translations";
import { LANDING } from "./copy";
import { daysLeft, placeAt, shotAt, sunAt } from "./world/time";
import type { World } from "./world/world";

const wordsOf = (language: AppLanguage) => ({ place: LANDING[language].place, one: LANDING[language].day, many: LANDING[language].days });
const lettersReady = (w: ReturnType<typeof wordsOf>) => document.fonts.load("400 100px Yatra", `${w.place} ${w.one} ${w.many} 5`).catch(() => []);

export type Answer = "open" | "yes" | "no";
/** What the page wants from the picture right now. The loop reads it; React does not draw for it. */
export type Wish = { answer: Answer; days: number; paused: boolean };

const calm = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Runs the picture behind the page: scroll moves the time, the hand holds the torch.
 * With "reduce motion" on, every scene is one still picture. Without WebGL the night photo in the page stays.
 */
export function useWorld(root: RefObject<HTMLElement | null>, language: AppLanguage, wish: RefObject<Wish>) {
  const mounted = useRef(0);
  const made = useRef<World | undefined>(undefined);
  const words = useRef(wordsOf(language));
  useEffect(() => {
    words.current = wordsOf(language);
    void lettersReady(words.current).then(() => made.current?.say(words.current));
  }, [language]);
  useEffect(() => {
    const page = root.current!;
    const canvas = page.querySelector("canvas")!;
    const scenes = [...page.querySelectorAll<HTMLElement>("[data-scene]")];
    const texts = scenes.map((scene) => scene.querySelector<HTMLElement>(".ld-text"));
    const wall = page.querySelector<HTMLElement>(".ld-wall")!;
    const small = innerWidth < 700 || (navigator.hardwareConcurrency ?? 8) <= 4;
    const turn = ++mounted.current;
    let world: World | undefined;
    let frame = 0;
    let before = 0;
    let trip = -1;
    let rests: Array<[number, number]> = [];
    let covered: [number, number] = [0, 0];
    let ratio = Math.min(devicePixelRatio, small ? 1.5 : 1.75);
    let slow = 0;
    let usual = 0.016;
    let settled = false;
    let tried: { usual: number; ratio: number } | undefined;
    let hasHand = false;
    let ink = "";
    let resized = true;

    const measure = () => {
      const tall = page.clientHeight;
      const wallTop = wall.offsetTop;
      rests = scenes.map((scene) => [scene.offsetTop, scene.offsetTop + scene.offsetHeight - tall]);
      covered = [wallTop, wallTop + wall.offsetHeight - tall];
      rests[rests.length - 1][0] = covered[1] - 1; // The last night has fallen before the wall is gone.
      resized = true;
    };

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      const gap = (now - before) / 1000;
      if (calm && gap < 0.2) return;
      const dt = Math.min(0.05, gap || 0.016);
      before = now;
      const at = page.scrollTop;
      const goal = placeAt(at, rests);
      trip = trip < 0 ? goal : calm ? Math.round(goal) : trip + (goal - trip) * (1 - Math.exp(-dt * 5.5));

      texts.forEach((text, i) => {
        if (!text) return;
        // Gone before it could slide under the bar.
        const past = (at - rests[i][1]) / page.clientHeight;
        const ahead = (rests[i][0] - at) / page.clientHeight;
        const away = Math.min(1, Math.max(0, (past - 0.01) / 0.08, (ahead - 0.03) / 0.3));
        text.style.opacity = String(1 - away);
        text.style.visibility = away === 1 ? "hidden" : "";
        if (!calm) text.style.transform = `translate3d(0,${((i - trip) * 90).toFixed(1)}px,0)`;
      });
      const near = Math.round(trip);
      const onWall = at + 40 > covered[0] && at + 40 < covered[1] + page.clientHeight;
      const { hour } = shotAt(trip, 1);
      const next = onWall || sunAt(hour).y > 0.1 ? "dark" : "light";
      if (next !== ink) page.dataset.ink = ink = next;
      page.toggleAttribute("data-past", at > page.clientHeight * 0.6);
      page.toggleAttribute("data-wall", onWall);
      if (page.dataset.at !== String(near)) page.dataset.at = String(near);

      if (!world || document.hidden || wish.current.paused || (at >= covered[0] && at <= covered[1])) return;
      // A weak phone gets a softer picture instead of a jerky one. On a low battery the browser itself allows only
      // 30 pictures a second; then softer is not faster, and the sharp picture comes back for good.
      if (gap < 0.2) usual += (gap - usual) * 0.1;
      if (gap > 0.026 && gap < 0.2) slow++;
      else slow = Math.max(0, slow - 0.5);
      if (slow > 24 && ratio > 0.7 && !settled) {
        if (tried && usual > tried.usual * 0.85) {
          ratio = tried.ratio;
          settled = true;
        } else {
          tried = { usual, ratio };
          ratio *= 0.8;
        }
        slow = 0;
        resized = true;
      }
      // A new size empties the canvas, so it is set right before the next picture.
      if (resized) world.resize(page.clientWidth, page.clientHeight, ratio);
      resized = false;

      const { answer, days } = wish.current;
      const closed = answer === "yes" && trip > 3.5 && trip < 4.5;
      world.paintNumber(closed || trip > 5.5 ? "done" : trip > 4.5 ? days : daysLeft(hour));
      world.paintCap(closed || trip > 5.5 ? "#1f7a45" : "#0c0b0a");
      world.draw(calm ? 1 : now / 1000, calm ? 1 : dt, trip, { lit: trip > 5.5 || (hour > 96 + 19 && answer !== "no"), torch: true, hasHand });
      page.dataset.ready = "";
    };

    const point = (event: PointerEvent) => {
      if (calm || event.pointerType !== "mouse") return;
      hasHand = true;
      world?.point((event.clientX / page.clientWidth) * 2 - 1, 1 - (event.clientY / page.clientHeight) * 2);
    };

    const sizes = new ResizeObserver(measure);
    for (const part of [page, wall, ...scenes]) sizes.observe(part);
    page.addEventListener("pointermove", point, { passive: true });
    // The page scrolls inside this box, so the arrow keys and Space work only once it has the focus.
    if (document.activeElement === document.body) page.focus({ preventScroll: true });
    measure();
    frame = requestAnimationFrame(draw);

    void (async () => {
      const { createWorld, loadPictures } = await import("./world/world");
      const [pictures] = await Promise.all([loadPictures(), lettersReady(words.current)]);
      if (turn !== mounted.current) return;
      world = made.current = createWorld(canvas, pictures, words.current, small);
      measure();
    })().catch(() => {}); // No WebGL or no internet: the still picture is already there.

    return () => {
      mounted.current++;
      cancelAnimationFrame(frame);
      sizes.disconnect();
      page.removeEventListener("pointermove", point);
      made.current = undefined;
      world?.dispose();
    };
  }, [root, wish]);
}
