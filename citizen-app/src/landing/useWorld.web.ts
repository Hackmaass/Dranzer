import { useEffect, useRef, type RefObject } from "react";
import type { AppLanguage, ProblemName } from "../i18n/translations";
import { daysLeft, placeAt } from "./world/tour";
import type { World } from "./world/world";

/** The towns with a name on the map, the most important first. A small screen has room for four. */
const NAMED = ["Nanded", "Kinwat", "Degloor", "Hadgaon", "Mahur", "Bhokar", "Mukhed", "Loha", "Biloli", "Himayatnagar"];

export type Answer = "open" | "yes" | "no";
/** What the page wants from the picture right now. The loop reads it; React does not draw for it. */
export type Wish = { answer: Answer; problem: ProblemName; paused: boolean };

const calm = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Runs the map behind the page: scroll flies the camera, and the view leans a little with the mouse.
 * With "reduce motion" on, every scene is one still picture. Without WebGL the page shows a still picture of the map.
 */
export function useWorld(root: RefObject<HTMLElement | null>, language: AppLanguage, wish: RefObject<Wish>, onDays: (days: number) => void) {
  const mounted = useRef(0);
  const spoken = useRef(language);
  spoken.current = language;
  useEffect(() => {
    const page = root.current!;
    const canvas = page.querySelector("canvas")!;
    const scenes = [...page.querySelectorAll<HTMLElement>("[data-scene]")];
    const texts = scenes.map((scene) => scene.querySelector<HTMLElement>(".ld-text"));
    const wall = page.querySelector<HTMLElement>(".ld-wall")!;
    const names = page.querySelector<HTMLElement>(".ld-towns")!;
    const pin = page.querySelector<HTMLElement>(".ld-pin")!;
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
    let resized = true;
    let days = 0;

    /** The names of the towns and the card of the complaint, over the picture. */
    const label = (map: World) => {
      const [w, h] = [page.clientWidth, page.clientHeight];
      const wide = w > 820;
      const [x, y] = map.onScreen(map.complaint);
      const story = Math.min(1, Math.max(0, (trip - 0.6) * 4)) * Math.min(1, Math.max(0, (4.4 - trip) * 5));
      const card = pin.firstElementChild as HTMLElement;
      const half = card.offsetWidth / 2 + 12;
      const shift = Math.min(w - half, Math.max(half + (wide ? w * 0.47 : 0), x)) - x;
      pin.style.opacity = String(story);
      pin.style.transform = `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0)`;
      pin.style.setProperty("--shift", `${shift.toFixed(1)}px`);
      map.towns.forEach((town, i) => {
        const el = names.children[i] as HTMLElement;
        const rank = NAMED.indexOf(town.id);
        const [tx, ty] = map.onScreen(town.at);
        const room = wide ? (tx / w - 0.44) * 12 : (ty / h - 0.37) * 14;
        const behind = story > 0.1 && Math.abs(tx - x - shift) < half + 20 && ty + 30 > y - card.offsetHeight - 60 && ty < y - 6;
        const shown = rank < 0 || rank >= (wide ? 10 : 4) || behind ? 0 : Math.min(1, Math.max(0, room), Math.max(0, (h - ty - 40) / 40));
        el.textContent = spoken.current === "en" ? town.en : town.mr;
        el.style.opacity = shown.toFixed(2);
        el.style.transform = `translate3d(${tx.toFixed(1)}px,${ty.toFixed(1)}px,0)`;
      });
    };

    const measure = () => {
      const tall = page.clientHeight;
      const wallTop = wall.offsetTop;
      rests = scenes.map((scene) => [scene.offsetTop, scene.offsetTop + scene.offsetHeight - tall]);
      covered = [wallTop, wallTop + wall.offsetHeight - tall];
      rests[rests.length - 1][0] = covered[1] - 1; // The picture is ready before the page above it is gone.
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

      const { answer, problem } = wish.current;
      world.draw(calm ? 1 : dt, trip, { problem, closed: answer === "yes" && trip > 3.5 && trip < 4.6 }, calm);
      label(world);
      const left = daysLeft(trip);
      if (left !== days) onDays((days = left));
      page.dataset.ready = "";
    };

    const point = (event: PointerEvent) => {
      if (calm || event.pointerType !== "mouse") return;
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
      const { createWorld } = await import("./world/world");
      const map = await createWorld(canvas, small);
      if (turn !== mounted.current) return map.dispose();
      names.replaceChildren(...map.towns.map(({ id }) => Object.assign(document.createElement("span"), { className: id === "Nanded" ? "ld-main" : "" })));
      world = map;
      measure();
    })().catch(() => (page.dataset.flat = "")); // No WebGL or no internet.

    return () => {
      mounted.current++;
      cancelAnimationFrame(frame);
      sizes.disconnect();
      page.removeEventListener("pointermove", point);
      world?.dispose();
    };
  }, [root, wish, onDays]);
}
