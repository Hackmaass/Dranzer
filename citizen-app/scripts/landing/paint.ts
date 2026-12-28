import { clouds, dice, step } from "../../src/landing/world/noise";

/** Paints the pictures in public/landing: the stone, the soil, the tar and the far trees. Run with bake.mjs. */

const canvas = (w: number, h: number) => {
  const el = document.createElement("canvas");
  el.width = w;
  el.height = h;
  return el;
};

const mix = (a: number, b: number, t: number) => a + (b - a) * t;
/** Where the painter stopped the cap, as a share of the height. */
export const CAP = 0.7;

/** Whitewashed concrete: brush marks, rain streaks, mud from the road, and chips down to the grey. */
export function stonePaint(w: number, h: number) {
  const [colour, height, cap, wear] = [0, 0, 0, 0].map(() => canvas(w, h));
  const [c1, c2, c3, c4] = [colour, height, cap, wear].map((el) => el.getContext("2d")!);
  const [d1, d2, d3, d4] = [c1, c2, c3, c4].map((c) => c.createImageData(w, h));
  const dry = clouds(77, 34, 3);
  const broad = clouds(3, 3, 5);
  const fine = clouds(11, 24, 4);
  const chip = clouds(29, 7, 5);
  const streak = clouds(41, 40, 3);
  for (let y = 0; y < h; y++) {
    const v = 1 - y / h;
    for (let x = 0; x < w; x++) {
      const u = x / w;
      const i = (y * w + x) * 4;
      const b = broad(u, v);
      const f = fine(u, v);
      const brush = streak(u, v * 0.06 + b * 0.05); // long marks of a wide brush
      const rain = step(0.62, 0.86, streak(u * 0.6 + 0.2, v * 0.035)) * step(0.02, 0.5, CAP - v) * step(1, 0.25, CAP - v);
      const mud = step(0.34, 0, v + (b - 0.5) * 0.34);
      const spots = step(0.4, 0, v) * step(0.68, 0.74, f);
      const worn = chip(u, v) + (f - 0.5) * 0.16 + step(0.2, 0, v) * 0.08;
      const chipped = step(0.69, 0.705, worn);
      const rim = step(0.655, 0.69, worn) - chipped;

      let r = 226 + brush * 20 - b * 16;
      let g = 223 + brush * 19 - b * 17;
      let l = 211 + brush * 18 - b * 22;
      const dirt = rain * 0.34;
      r = mix(r, 96, dirt); g = mix(g, 88, dirt); l = mix(l, 74, dirt);
      const soil = Math.min(0.86, mud * 0.8 + spots * 0.5);
      r = mix(r, 122, soil); g = mix(g, 86, soil); l = mix(l, 58, soil);
      r = mix(r, 134 + f * 40, chipped); g = mix(g, 127 + f * 38, chipped); l = mix(l, 116 + f * 34, chipped);
      r *= 1 - rim * 0.12; g *= 1 - rim * 0.13; l *= 1 - rim * 0.15;
      d1.data.set([r, g, l, 255], i);

      const relief = 150 + brush * 34 + f * 22 - chipped * 95 - rim * -14 + (chipped ? f * 60 : 0);
      d2.data.set([relief, relief, relief, 255], i);

      const edge = CAP + (streak(u * 0.5, 0.3) - 0.5) * 0.022 + Math.sin(u * 5) * 0.003;
      const thin = step(0.6, 0.85, streak(u * 0.7, v * 0.09)) * 0.1; // where the black is worn thin
      const painted = step(edge - 0.004, edge + 0.004, v) * (1 - chipped) * (1 - thin) * 255;
      d3.data.set([painted, painted, painted, 255], i);

      // What is left of letters painted on this wall.
      d4.data.set([255, 255, 255, 255 * (1 - step(0.66, 0.7, worn)) * (1 - step(0.62, 0.88, dry(u * 0.4, v)) * 0.4)], i);
    }
  }
  c1.putImageData(d1, 0, 0);
  c2.putImageData(d2, 0, 0);
  c3.putImageData(d3, 0, 0);
  c4.putImageData(d4, 0, 0);
  return { stone: colour, "stone-relief": height, "stone-cap": cap, "stone-wear": wear };
}

/** Red-brown road shoulder: murum, dust and small stones. */
export function soil(size: number) {
  const [colour, height] = [canvas(size, size), canvas(size, size)];
  const [c1, c2] = [colour, height].map((el) => el.getContext("2d")!);
  const [d1, d2] = [c1, c2].map((c) => c.createImageData(size, size));
  const broad = clouds(5, 4, 6);
  const grit = clouds(17, 64, 3);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const i = (y * size + x) * 4;
      const b = broad(x / size, y / size);
      const g = grit(x / size, y / size);
      const stone = step(0.64, 0.7, g);
      const light = 0.62 + b * 0.5 + (g - 0.5) * 0.5;
      d1.data.set([mix(128 * light, 152 * light, stone), mix(103 * light, 136 * light, stone), mix(79 * light, 116 * light, stone), 255], i);
      const relief = 70 + b * 80 + g * 60 + stone * 45;
      d2.data.set([relief, relief, relief, 255], i);
    }
  }
  c1.putImageData(d1, 0, 0);
  c2.putImageData(d2, 0, 0);
  return { soil: colour, "soil-relief": height };
}

export function asphalt(size: number) {
  const el = canvas(size, size);
  const c = el.getContext("2d")!;
  const d = c.createImageData(size, size);
  const broad = clouds(8, 3, 5);
  const grit = clouds(23, 96, 2);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const l = 44 + broad(x / size, y / size) * 26 + step(0.55, 0.8, grit(x / size, y / size)) * 44;
      d.data.set([l * 1.02, l, l * 0.96, 255], (y * size + x) * 4);
    }
  }
  c.putImageData(d, 0, 0);
  return { tar: el };
}

/** A far row of neem and babul trees, as a cut-out. */
export function treeLine() {
  const [w, h] = [4096, 512];
  const el = canvas(w, h);
  const c = el.getContext("2d")!;
  const roll = dice(4);
  c.fillStyle = "#000";
  c.fillRect(0, 0, w, h);
  c.fillStyle = "#fff";
  for (let x = 0; x < w; x += 5) c.fillRect(x, h - 34 - roll() * 22, 7, 60);
  for (let x = 0; x < w; x += 30 + roll() * 130) {
    const tall = 80 + roll() * roll() * 380;
    const wide = tall * (0.45 + roll() * 0.6);
    c.fillRect(x - 3, h - tall * 0.8, 3 + tall * 0.022, tall);
    const crowns = Array.from({ length: 7 + roll() * 6 }, () => [x + (roll() - 0.5) * wide, h - tall * (0.55 + roll() * 0.4), tall * (0.07 + roll() * 0.1)]);
    for (const [cx, cy, r] of crowns)
      for (let i = 0; i < 260; i++) {
        const a = roll() * Math.PI * 2;
        const d = r * (0.2 + Math.sqrt(roll()) * 1.05);
        c.beginPath();
        c.ellipse(cx + Math.cos(a) * d * 1.25, cy + Math.sin(a) * d * 0.8, 2 + roll() * 6, 1.5 + roll() * 3.5, roll() * 3, 0, 7);
        c.fill();
      }
  }
  return { trees: el };
}

/** A whitewashed wall that repeats: the ground of the page below the road. */
export function wall(size: number) {
  const el = canvas(size, size);
  const c = el.getContext("2d")!;
  const d = c.createImageData(size, size);
  const broad = clouds(3, 3, 5);
  const brush = clouds(41, 20, 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const [u, v] = [x / size, y / size];
      const b = broad(u, v);
      const l = 226 + brush(u + Math.sin(v * Math.PI * 2) * 0.02, Math.sin(v * Math.PI * 2) * 0.03) * 14 - b * 16 + (Math.random() - 0.5) * 3;
      d.data.set([l + 3, l, l - 11, 255], (y * size + x) * 4);
    }
  }
  c.putImageData(d, 0, 0);
  return { wall: el };
}

/** The small stones of the app, one for each colour of the cap, without letters. */
export function stones(w = 246, h = 330) {
  const { stone, "stone-cap": mask } = stonePaint(512, 826);
  const paint = (cap: string) => {
    const el = canvas(w, h);
    const c = el.getContext("2d")!;
    const foot = h * 0.045;
    c.fillStyle = "#8d8676";
    c.fillRect(0, h - foot, w, foot);
    c.beginPath();
    c.moveTo(w * 0.05, h - foot);
    c.lineTo(w * 0.05, h * 0.34);
    c.bezierCurveTo(w * 0.07, -h * 0.045, w * 0.93, -h * 0.045, w * 0.95, h * 0.34);
    c.lineTo(w * 0.95, h - foot);
    c.closePath();
    c.save();
    c.clip();
    c.drawImage(stone, 0, 0, stone.width, stone.height * 0.84, 0, 0, w, h);
    const black = canvas(w, h);
    const b = black.getContext("2d")!;
    b.drawImage(mask, 0, 0, mask.width, mask.height * 0.84, 0, 0, w, h); // The chips in the paint and in the wall are the same ones.
    const data = b.getImageData(0, 0, w, h);
    for (let i = 0; i < data.data.length; i += 4) data.data[i + 3] = data.data[i];
    b.putImageData(data, 0, 0);
    b.globalCompositeOperation = "source-in";
    b.fillStyle = cap;
    b.fillRect(0, 0, w, h);
    c.drawImage(black, 0, 0);
    const side = c.createLinearGradient(0, 0, w, 0);
    side.addColorStop(0.05, "rgba(20,14,6,.42)");
    side.addColorStop(0.16, "rgba(20,14,6,0)");
    side.addColorStop(0.86, "rgba(20,14,6,0)");
    side.addColorStop(0.95, "rgba(20,14,6,.2)");
    c.fillStyle = side;
    c.fillRect(0, 0, w, h);
    c.restore();
    return el;
  };
  return { black: paint("#14110d"), yellow: paint("#ffb400"), red: paint("#b3201e"), green: paint("#1f7a45") };
}
