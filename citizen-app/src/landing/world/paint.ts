import * as THREE from "three";

const NAMES = ["stone", "stone-relief", "stone-cap", "stone-wear", "soil", "soil-relief", "tar", "trees"] as const;
export type Pictures = Record<(typeof NAMES)[number], THREE.Texture>;

/** The painted surfaces. scripts/landing makes them; nothing here comes from a photo library. */
export async function loadPictures(): Promise<Pictures> {
  const loader = new THREE.TextureLoader();
  const all = await Promise.all(
    NAMES.map(async (name) => {
      const picture = await loader.loadAsync(`/landing/${name}.webp`);
      if (name === "stone" || name === "soil" || name === "tar") picture.colorSpace = THREE.SRGBColorSpace;
      picture.wrapS = picture.wrapT = THREE.RepeatWrapping;
      picture.anisotropy = 8;
      return [name, picture];
    })
  );
  return Object.fromEntries(all);
}

const canvas = (w: number, h: number) => {
  const el = document.createElement("canvas");
  el.width = w;
  el.height = h;
  return el;
};

/** Letters as a sign painter leaves them: solid, a little dry, and gone where the wall has chipped. */
export function letters(wear: THREE.Texture, draw: (c: CanvasRenderingContext2D, w: number, h: number) => void, w = 620, h = 1000) {
  const el = canvas(w, h);
  const c = el.getContext("2d")!;
  draw(c, w, h);
  c.globalCompositeOperation = "destination-in";
  c.drawImage(wear.image as HTMLImageElement, 0, 0, w, h);
  const t = new THREE.CanvasTexture(el);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

export function glow() {
  const el = canvas(256, 256);
  const c = el.getContext("2d")!;
  const g = c.createRadialGradient(128, 128, 0, 128, 128, 128);
  for (const [at, power] of [[0, 1], [0.08, 0.75], [0.25, 0.2], [0.55, 0.05], [1, 0]]) g.addColorStop(at, `rgba(255,255,255,${power})`);
  c.fillStyle = g;
  c.fillRect(0, 0, 256, 256);
  const t = new THREE.CanvasTexture(el);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
