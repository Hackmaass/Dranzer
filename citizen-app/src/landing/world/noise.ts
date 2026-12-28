/** The same "random" numbers every time, so the stone has the same chips on every visit. */
export function dice(seed: number) {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Soft noise that repeats at its edges. Returns 0 to 1 for u and v in 0 to 1. */
export function clouds(seed: number, cells: number, octaves: number) {
  const layers = Array.from({ length: octaves }, (_, o) => {
    const n = cells << o;
    const roll = dice(seed + o * 97);
    return { n, grid: Float32Array.from({ length: n * n }, roll) };
  });
  return (u: number, v: number) => {
    let sum = 0;
    let weight = 0.5;
    let total = 0;
    for (const { n, grid } of layers) {
      const x = (u - Math.floor(u)) * n;
      const y = (v - Math.floor(v)) * n;
      const x0 = Math.floor(x) % n;
      const y0 = Math.floor(y) % n;
      const x1 = (x0 + 1) % n;
      const y1 = (y0 + 1) % n;
      let fx = x - Math.floor(x);
      let fy = y - Math.floor(y);
      fx = fx * fx * (3 - 2 * fx);
      fy = fy * fy * (3 - 2 * fy);
      const top = grid[y0 * n + x0] * (1 - fx) + grid[y0 * n + x1] * fx;
      const bottom = grid[y1 * n + x0] * (1 - fx) + grid[y1 * n + x1] * fx;
      sum += (top * (1 - fy) + bottom * fy) * weight;
      total += weight;
      weight *= 0.5;
    }
    return sum / total;
  };
}

export const step = (from: number, to: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - from) / (to - from)));
  return t * t * (3 - 2 * t);
};
