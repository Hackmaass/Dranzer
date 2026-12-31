import { useEffect, useRef, type RefObject } from "react";
import { clampView, flight, tiltFor, YEARS, type View } from "./view";
import type { World } from "./world";
import { COMPLAINTS, PLACES } from "./words";

export type Phase = "greet" | "learn" | "world";
/** What the page wants from the picture. The loop reads it; React does not draw for it. */
export type Wish = { phase: Phase; night: boolean; year: number; step: number; still: boolean; ready: () => void; count: (n: number[]) => void };
export type Village = { flyTo: (id: string | "all" | "step") => void };

const calm = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;
const GREET: View = { x: 0, z: 0, far: 1150, turn: 0.5, tilt: 1.56 };
const CLOSE: View = { x: -20, z: -30, far: 230, turn: 0.95, tilt: 0.5 };
const HOME: View = { x: -30, z: -40, far: 560, turn: 0.42, tilt: 0.66 };

/**
 * Runs the 3D village: the picture in the greeting, the way out of the ink, and then the hand of the visitor.
 * With "reduce motion" on, the camera jumps to its place and nothing travels.
 */
export function useVillage(root: RefObject<HTMLElement | null>, wish: RefObject<Wish>): RefObject<Village> {
  const village = useRef<Village>({ flyTo: () => {} });
  const mounted = useRef(0);
  useEffect(() => {
    const page = root.current!;
    const canvas = page.querySelector("canvas")!;
    const pins = [...page.querySelectorAll<HTMLElement>("[data-pin]")];
    const card = page.querySelector<HTMLElement>(".vp-carry")!;
    const ring = page.querySelector<HTMLElement>(".vp-ring")!;
    const small = innerWidth < 700 || (navigator.hardwareConcurrency ?? 8) <= 4;
    const turn = ++mounted.current;
    let world: World | undefined;
    let frame = 0, before = 0, clock = 0;
    let ratio = Math.min(devicePixelRatio, small ? 1.25 : 1.5), slow = 0, resized = true;
    let view = { ...GREET }, goal = { ...GREET };
    let fly: { from: View; to: View; t: number; long: number } | undefined;
    let reveal = 0, year = YEARS.length - 1, night = 0, lit = 0, stepAge = 0, step = -1;
    let phase: Phase = "greet";

    const start = (to: View, long = 1.9) => {
      const end = clampView(to);
      if (calm) {
        fly = undefined;
        view = { ...(goal = end) };
      } else fly = { from: { ...view }, to: end, t: 0, long };
    };
    /** The panel covers the lower part, so the place stands a little above the middle. */
    const near = ([x, z]: [number, number], far: number, turned = view.turn): View => {
      const wide = page.clientWidth > 820;
      const down = far * (wide ? 0.13 : 0.2);
      return { x: x + Math.sin(turned) * down, z: z + Math.cos(turned) * down, far: wide ? far : far * 1.35, turn: turned, tilt: tiltFor(far) };
    };
    village.current.flyTo = (id) => {
      if (!world) return;
      if (id === "all") return start(HOME);
      const place = PLACES.find((p) => p.id === id);
      start(place ? near(place.at, place.far, 0.42) : near(world.spots[id], 190));
    };

    const pinAt = (map: World, id: string): [number, number, number] => {
      const place = PLACES.find((p) => p.id === id);
      return place ? [place.at[0], 26, place.at[1]] : [map.spots[id][0], 11, map.spots[id][1]];
    };
    const label = (map: World) => {
      const [w, h] = [page.clientWidth, page.clientHeight];
      for (const pin of pins) {
        const [x, y, z] = map.onScreen(...pinAt(map, pin.dataset.pin!));
        const out = z > 1 || x < -40 || x > w + 40 || y < -40 || y > h + 40;
        pin.style.visibility = out ? "hidden" : "";
        pin.style.transform = `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0)`;
      }
      if (step === 0 || step === 1) {
        const at = map.wayAt(step ? carried() : 0);
        const [x, y] = map.onScreen(at.x, 5, at.z);
        card.style.transform = `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0)`;
      }
    };
    const ease = (t: number) => t * t * (3 - 2 * t);
    /** How far the complaint, and then the van, is on the way. */
    const carried = () => (calm ? 1 : ease(Math.min(1, Math.max(0, (stepAge - 1.4) / 7))));

    const enterStep = (map: World) => {
      step = wish.current.step;
      stepAge = 0;
      if (step === 0 || step === 3) start(near(map.lamp, step ? 170 : 125, 2.5), 2.2);
      if (step === 1 || step === 2) {
        const at = map.wayAt(step === 1 ? 0 : 1);
        start(near([at.x, at.z], step === 1 ? 300 : 260, 0.9), step === 1 ? 1.4 : 2);
      }
    };

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      const gap = (now - before) / 1000;
      const { still, ...want } = wish.current;
      if (!world || document.hidden || still || (calm && gap < 0.12)) return;
      const dt = Math.min(0.05, gap || 0.016);
      before = now;
      if (!calm) clock += dt;

      if (want.phase !== phase) {
        phase = want.phase;
        if (phase === "world") {
          view = { ...CLOSE };
          start(HOME, 5.2);
          if (calm) reveal = 1;
        }
      }
      if (phase === "greet") {
        // The strip is not in the middle of the window, so the camera looks a little beside the college.
        const [aim, right, back] = [GREET.turn + clock * 0.012, page.clientWidth > 820 ? 95 : 0, page.clientWidth > 820 ? 95 : 40];
        goal = { ...GREET, turn: aim, x: Math.cos(aim) * right + Math.sin(aim) * back, z: Math.cos(aim) * back - Math.sin(aim) * right };
      }
      if (phase === "world") reveal = Math.min(1, reveal + dt / 4.6);
      if (want.step !== step) {
        if (want.step >= 0) enterStep(world);
        else step = -1;
      }
      stepAge += dt;

      if (fly) {
        fly.t += dt / fly.long;
        view = flight(fly.from, fly.to, fly.t);
        goal = { ...view };
        if (fly.t >= 1) fly = undefined;
      } else {
        if (step === 1 || step === 2) {
          const at = world.wayAt(step === 1 ? carried() : 1 - carried());
          goal = { ...near([at.x, at.z], step === 1 ? 300 : 260, 0.9) };
        }
        const pull = calm ? 1 : 1 - Math.exp(-dt * 7);
        for (const key of ["x", "z", "far", "turn", "tilt"] as const) view[key] += (goal[key] - view[key]) * pull;
      }

      const slide = (from: number, to: number, speed: number) => (calm ? to : from + Math.min(Math.abs(to - from), dt * speed) * Math.sign(to - from));
      const dark = step < 0 ? want.night : step === 0 || step === 3;
      night = slide(night, dark ? 1 : 0, 0.8);
      year = slide(year, want.year, Math.max(1.1, Math.abs(want.year - year) * 1.4));
      lit = slide(lit, step < 0 || (step === 3 && (calm || stepAge > 2.8)) ? 1 : 0, 2.2);

      // A weak phone gets a softer picture instead of a jerky one.
      if (gap > 0.03 && gap < 0.2) slow++;
      else slow = Math.max(0, slow - 0.5);
      if (slow > 24 && ratio > 0.65) {
        ratio *= 0.82;
        slow = 0;
        resized = true;
      }
      if (resized) world.resize(page.clientWidth, page.clientHeight, ratio);
      resized = false;
      const van = step === 2 ? carried() : step === 3 ? 1 : -1;
      world.draw(view, { time: clock, year, night, lit, van, reveal: phase === "world" ? reveal : 1 });
      if (phase === "world") label(world);
      page.toggleAttribute("data-open", phase === "world" && reveal > 0.72);
      page.toggleAttribute("data-night", night > 0.5);
    };

    // The hand of the visitor: drag moves the ground, two fingers or the right button turn it, the wheel goes closer.
    const fingers = new Map<number, [number, number]>();
    let hold: [number, number] | undefined, pinch: { long: number; angle: number } | undefined;
    const free = () => phase === "world" && step < 0;
    const measure = () => {
      const [a, b] = [...fingers.values()];
      return { long: Math.hypot(a[0] - b[0], a[1] - b[1]), angle: Math.atan2(a[1] - b[1], a[0] - b[0]) };
    };
    const zoom = (by: number) => {
      fly = undefined;
      const far = clampView({ ...goal, far: goal.far * by }).far;
      goal = { ...goal, far, tilt: tiltFor(far) };
    };
    const down = (event: PointerEvent) => {
      if (!free()) return;
      canvas.setPointerCapture(event.pointerId);
      fingers.set(event.pointerId, [event.clientX, event.clientY]);
      hold = [event.clientX, event.clientY];
      if (fingers.size === 2) pinch = measure();
      fly = undefined;
      goal = { ...view };
      page.toggleAttribute("data-held", true);
    };
    const move = (event: PointerEvent) => {
      if (event.pointerType === "mouse") ring.style.transform = `translate3d(${event.clientX}px,${event.clientY}px,0)`;
      if (!fingers.has(event.pointerId) || !world || !hold || !free()) return;
      fingers.set(event.pointerId, [event.clientX, event.clientY]);
      if (fingers.size === 2 && pinch) {
        const next = measure();
        zoom(pinch.long / Math.max(1, next.long));
        goal.turn += Math.atan2(Math.sin(next.angle - pinch.angle), Math.cos(next.angle - pinch.angle));
        pinch = next;
        return;
      }
      const [dx, dy] = [event.clientX - hold[0], event.clientY - hold[1]];
      hold = [event.clientX, event.clientY];
      if (event.buttons & 2 || event.shiftKey) goal.turn -= dx * 0.005;
      else {
        // One pixel on the screen is this many metres on the ground in the middle of the picture.
        const metre = (goal.far * 0.573) / page.clientHeight;
        const [right, back] = [-dx * metre, (-dy * metre) / Math.sin(goal.tilt)];
        goal = clampView({ ...goal, x: goal.x + Math.cos(goal.turn) * right + Math.sin(goal.turn) * back, z: goal.z - Math.sin(goal.turn) * right + Math.cos(goal.turn) * back });
      }
    };
    const up = (event: PointerEvent) => {
      fingers.delete(event.pointerId);
      pinch = undefined;
      hold = [...fingers.values()][0];
      if (!fingers.size) page.toggleAttribute("data-held", false);
    };
    const wheel = (event: WheelEvent) => {
      if (!free()) return;
      event.preventDefault();
      zoom(Math.exp(Math.max(-120, Math.min(120, event.deltaY * (event.deltaMode ? 30 : 1))) * 0.0016));
    };
    const key = (event: KeyboardEvent) => {
      if (!free() || event.target !== canvas) return;
      const walk = goal.far * 0.12;
      const ways: Record<string, [number, number]> = { ArrowLeft: [-walk, 0], ArrowRight: [walk, 0], ArrowUp: [0, -walk], ArrowDown: [0, walk] };
      if (ways[event.key]) {
        const [right, back] = ways[event.key];
        fly = undefined;
        goal = clampView({ ...goal, x: goal.x + Math.cos(goal.turn) * right + Math.sin(goal.turn) * back, z: goal.z - Math.sin(goal.turn) * right + Math.cos(goal.turn) * back });
      } else if (event.key === "+" || event.key === "=") zoom(0.8);
      else if (event.key === "-") zoom(1.25);
      else if (event.key === "q" || event.key === "e") goal.turn += event.key === "q" ? 0.25 : -0.25;
      else return;
      event.preventDefault();
    };
    const menu = (event: Event) => event.preventDefault();

    const sizes = new ResizeObserver(() => (resized = true));
    sizes.observe(page);
    canvas.addEventListener("pointerdown", down);
    page.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", up);
    canvas.addEventListener("pointercancel", up);
    canvas.addEventListener("wheel", wheel, { passive: false });
    canvas.addEventListener("keydown", key);
    canvas.addEventListener("contextmenu", menu);
    frame = requestAnimationFrame(draw);

    void (async () => {
      const { createWorld } = await import("./world");
      const made = await createWorld(canvas, small);
      if (turn !== mounted.current) return made.dispose();
      world = made;
      wish.current.count(YEARS.map((_, i) => made.count(i)));
      requestAnimationFrame(() => requestAnimationFrame(() => wish.current.ready()));
    })().catch((problem) => {
      console.error(problem);
      page.dataset.flat = ""; // No WebGL or no internet: the page still takes a complaint.
    });

    return () => {
      mounted.current++;
      cancelAnimationFrame(frame);
      sizes.disconnect();
      page.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointerup", up);
      canvas.removeEventListener("pointercancel", up);
      canvas.removeEventListener("wheel", wheel);
      canvas.removeEventListener("keydown", key);
      canvas.removeEventListener("contextmenu", menu);
      world?.dispose();
    };
  }, [root, wish]);
  return village;
}

export const PIN_IDS = [...COMPLAINTS.map((c) => c.problem as string), ...PLACES.map((p) => p.id)];
