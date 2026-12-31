import * as THREE from "three";
import type { ProblemName } from "../../i18n/translations";
import { shotAt, between, wayAt } from "./tour";

/** How high the highest hill stands, in units. About 25 times its real height, or the district would look flat. */
const TOP = 0.46;
const BASE = -0.17;
const DEGREE = Math.PI / 180;

/** public/landing/map.json, made by scripts/landing/map.py. Lines are flat lists of x, z in thousandths of a unit. */
export type MapData = {
  half: [number, number];
  reach: number;
  metres: [low: number, high: number];
  border: number[];
  talukas: number[][];
  rivers: Array<[width: number, line: number[]]>;
  lakes: number[][];
  roads: number[][];
  route: number[];
  labels?: string[];
  towns: Record<string, { en: string; mr: string; at: [number, number] }>;
  dots: Array<[x: number, z: number, state: number, problem: ProblemName | ""]>;
};
export type Wants = { problem: ProblemName; closed: boolean };
export type World = Awaited<ReturnType<typeof createWorld>>;

const { clamp } = THREE.MathUtils;
const points = (line: number[]) => Array.from({ length: line.length / 2 }, (_, i) => new THREE.Vector2(line[i * 2] / 1000, line[i * 2 + 1] / 1000));

/** The colours of the picture are written as they are on the screen, so there is no light or colour space to set. */
const paint = (hex: string) => {
  const n = parseInt(hex.slice(1), 16);
  return new THREE.Vector3((n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255);
};

/** Height, distance to the border and slope for every point, from the picture that map.py made. */
async function readRelief(map: MapData) {
  const picture = new Image();
  picture.src = "/landing/relief.webp";
  await picture.decode();
  const [w, h] = [picture.naturalWidth, picture.naturalHeight];
  const el = document.createElement("canvas");
  Object.assign(el, { width: w, height: h });
  const c = el.getContext("2d", { willReadFrequently: true })!;
  c.drawImage(picture, 0, 0);
  const raw = c.getImageData(0, 0, w, h).data;
  const height = new Float32Array(w * h);
  for (let i = 0; i < w * h; i++) height[i] = (raw[i * 4] * 16 + raw[i * 4 + 1] / 17) / 4095;
  const half = new Uint16Array(w * h * 4);
  const pack = THREE.DataUtils.toHalfFloat;
  const [stepX, stepZ] = [(2 * map.half[0]) / (w - 1), (2 * map.half[1]) / (h - 1)];
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const i = y * w + x;
      const [l, r] = [height[y * w + Math.max(0, x - 1)], height[y * w + Math.min(w - 1, x + 1)]];
      const [u, d] = [height[Math.max(0, y - 1) * w + x], height[Math.min(h - 1, y + 1) * w + x]];
      half.set([pack(height[i]), pack(((raw[i * 4 + 2] - 128) / 127) * map.reach), pack((r - l) / 2 / stepX), pack((d - u) / 2 / stepZ)], i * 4);
    }
  const texture = new THREE.DataTexture(half, w, h, THREE.RGBAFormat, THREE.HalfFloatType);
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.generateMipmaps = true;
  texture.needsUpdate = true;
  /** The height at a place, in units. */
  const at = (x: number, z: number) => {
    const u = clamp((x / map.half[0] / 2 + 0.5) * (w - 1), 0, w - 1.001);
    const v = clamp((z / map.half[1] / 2 + 0.5) * (h - 1), 0, h - 1.001);
    const [i, j] = [Math.floor(u), Math.floor(v)];
    const [s, t] = [u - i, v - j];
    const row = (n: number) => height[n * w + i] * (1 - s) + height[n * w + i + 1] * s;
    return (row(j) * (1 - t) + row(j + 1) * t) * TOP;
  };
  return { texture, at, size: new THREE.Vector2(w, h) };
}

const GROUND = /* glsl */ `
  uniform sampler2D uMap; uniform vec2 uSize, uHalf; uniform vec3 uSun; uniform float uRise;
  /* Smooth between the measured points, also from very near. */
  vec4 relief(vec2 at) {
    vec2 p = (at / uHalf * 0.5 + 0.5) * (uSize - 1.0);
    vec2 f = fract(p), i = floor(p) + 0.5;
    vec2 w0 = (1.0 - f) * (1.0 - f) * (1.0 - f) / 6.0, w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0;
    vec2 w3 = f * f * f / 6.0, w2 = 1.0 - w0 - w1 - w3;
    vec2 a = w0 + w1, b = w2 + w3, s = (i - 1.0 + w1 / a) / uSize, t = (i + 1.0 + w3 / b) / uSize;
    return (texture2D(uMap, s) * a.x + texture2D(uMap, vec2(t.x, s.y)) * b.x) * a.y + (texture2D(uMap, vec2(s.x, t.y)) * a.x + texture2D(uMap, t) * b.x) * b.y;
  }`;

/** The district as a relief model on the page. The page is the background; only the model and its shadow are drawn. */
export async function createWorld(canvas: HTMLCanvasElement, small: boolean) {
  const map: MapData = await (await fetch("/landing/map.json")).json();
  const relief = await readRelief(map);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(26, 1, 0.5, 80);

  const shared = {
    uMap: { value: relief.texture },
    uSize: { value: relief.size },
    uHalf: { value: new THREE.Vector2(...map.half) },
    uSun: { value: new THREE.Vector3() },
    uRise: { value: 0 },
    uTime: { value: 0 },
    /** Lines keep about the same width on the screen, near and far. */
    uWide: { value: 1 },
    uPixel: { value: 1 },
  };
  type Uniforms = Record<string, THREE.IUniform>;
  const look = (vertexShader: string, fragmentShader: string, own: Uniforms = {}, more: THREE.ShaderMaterialParameters = {}) =>
    new THREE.ShaderMaterial({ vertexShader, fragmentShader, uniforms: { ...shared, ...own }, ...more });
  const over = { transparent: true, depthWrite: false } as const;

  /* The land */
  const heat = Array.from({ length: 32 }, () => new THREE.Vector2(99, 99));
  const land = {
    uHeat: { value: heat },
    uWarm: { value: 0 },
    uWave: { value: new THREE.Vector3(0, 0, -1) },
    uMetres: { value: new THREE.Vector2(...map.metres) },
  };
  const [w, h] = map.half.map((v) => v * 2);
  const ground = new THREE.PlaneGeometry(w, h, small ? 200 : 320, small ? 240 : 384).rotateX(-Math.PI / 2);
  const spot = ground.attributes.position;
  for (let i = 0; i < spot.count; i++) spot.setY(i, relief.at(spot.getX(i), spot.getZ(i)));
  scene.add(
    new THREE.Mesh(
      ground,
      look(
        /* glsl */ `varying vec2 vAt; uniform float uRise; void main() { vAt = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position.x, position.y * uRise, position.z, 1.0); }`,
        /* glsl */ `${GROUND}
        varying vec2 vAt; uniform vec2 uHeat[32]; uniform float uWarm; uniform vec3 uWave; uniform vec2 uMetres;
        /* "climb" is how many metres one pixel climbs. */
        float contour(float metres, float climb, float every) { float v = metres / every, wide = max(climb / every, 1e-4); return (1.0 - smoothstep(0.5, 1.3, abs(fract(v - 0.5) - 0.5) / wide)) * smoothstep(0.42, 0.12, wide) * smoothstep(0.0012, 0.006, wide); }
        void main() {
          vec4 here = relief(vAt);
          float edge = fwidth(here.y), whole = smoothstep(-0.003 - edge, -0.003 + edge, here.y);
          if (whole < 0.02) discard;
          float high = here.x;
          vec3 normal = normalize(vec3(-here.z * ${TOP} * uRise, 1.0, -here.w * ${TOP} * uRise));
          /* Greens in the river plain, warm on the hills */
          vec3 tone = mix(vec3(0.835, 0.905, 0.868), vec3(0.945, 0.946, 0.895), smoothstep(0.1, 0.42, high));
          tone = mix(tone, vec3(0.976, 0.900, 0.815), smoothstep(0.42, 0.72, high));
          tone = mix(tone, vec3(0.953, 0.815, 0.745), smoothstep(0.72, 1.0, high));
          float lit = dot(normal, uSun) / uSun.y;
          /* Hills throw a soft shadow */
          float free = 1.0;
          for (int i = 1; i <= ${small ? 7 : 14}; i++) {
            float far = float(i) * ${small ? "0.055" : "0.028"};
            float there = texture2D(uMap, ((vAt + uSun.xz / uSun.y * far) / uHalf * 0.5 + 0.5)).x;
            free = min(free, 1.0 - smoothstep(0.0, 0.05, (there - high) * ${TOP} * uRise - far * 0.62));
          }
          float deep = clamp((textureLod(uMap, vAt / uHalf * 0.5 + 0.5, 4.5).x - high) * 3.4 * uRise, -0.5, 0.6);
          float shade = clamp((1.0 - lit) * 0.95 + (1.0 - free) * 0.32 + deep * 0.42, 0.0, 1.0);
          vec3 color = mix(tone, tone * vec3(0.56, 0.68, 0.66), shade);
          color += vec3(1.0, 0.965, 0.90) * clamp(lit - 1.0, 0.0, 0.6) * 0.22;
          float metres = mix(uMetres.x, uMetres.y, high);
          float climb = (abs(dot(here.zw, dFdx(vAt))) + abs(dot(here.zw, dFdy(vAt)))) * (uMetres.y - uMetres.x);
          color = mix(color, vec3(0.34, 0.46, 0.40), (contour(metres, climb, 20.0) * 0.17 + contour(metres, climb, 100.0) * 0.2) * uRise);
          /* Where the complaints of one kind are */
          float warm = 0.0;
          for (int i = 0; i < 32; i++) { vec2 d = vAt - uHeat[i]; warm += exp(-dot(d, d) * 5.5); }
          warm = 1.0 - exp(-warm * 0.85);
          vec3 glow = mix(vec3(1.0, 0.86, 0.50), vec3(0.98, 0.55, 0.30), smoothstep(0.35, 0.95, warm));
          color = mix(color, glow * mix(1.0, 0.74, shade), smoothstep(0.12, 0.8, warm) * 0.82 * uWarm);
          /* The good news travels */
          float from = distance(vAt, uWave.xy);
          float ring = exp(-pow((from - uWave.z) / 0.16, 2.0)) + 0.35 * smoothstep(1.6, 0.0, uWave.z - from) * step(from, uWave.z);
          color = mix(color, vec3(0.42, 0.78, 0.56), clamp(ring, 0.0, 1.0) * 0.75 * smoothstep(10.0, 5.0, uWave.z) * step(0.0, uWave.z));
          gl_FragColor = vec4(color, whole);
        }`,
        land,
        { alphaToCoverage: true }
      )
    )
  );

  /* The cut side of the model, and its shadow on the page */
  const rim = points(map.border);
  const wall = new THREE.BufferGeometry();
  const sides: number[] = [];
  const faces: number[] = [];
  rim.forEach((p, i) => {
    sides.push(p.x, relief.at(p.x, p.y), p.y, p.x, BASE, p.y);
    if (i) faces.push(i * 2 - 2, i * 2 - 1, i * 2, i * 2, i * 2 - 1, i * 2 + 1);
  });
  wall.setAttribute("position", new THREE.Float32BufferAttribute(sides, 3)).setIndex(faces);
  scene.add(
    new THREE.Mesh(
      wall,
      look(
        /* glsl */ `varying vec3 vAt; uniform float uRise; void main() { vAt = vec3(position.x, position.y > 0.0 ? position.y * uRise : position.y, position.z); gl_Position = projectionMatrix * modelViewMatrix * vec4(vAt, 1.0); }`,
        /* glsl */ `varying vec3 vAt;
        void main() {
          vec3 n = normalize(cross(dFdx(vAt), dFdy(vAt)));
          float light = 0.5 + 0.5 * dot(n.xz, normalize(vec2(-0.75, 0.65)));
          vec3 color = mix(vec3(0.60, 0.70, 0.64), vec3(0.87, 0.92, 0.885), light);
          gl_FragColor = vec4(mix(color, vec3(0.94, 0.965, 0.945), smoothstep(0.22, ${BASE}, vAt.y) * 0.6), 1.0);
        }`,
        {},
        { side: THREE.DoubleSide }
      )
    )
  );
  const under = new THREE.Mesh(
    new THREE.PlaneGeometry(w + 2, h + 2).rotateX(-Math.PI / 2).translate(0, BASE - 0.01, 0),
    look(
      /* glsl */ `varying vec2 vAt; void main() { vAt = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      /* glsl */ `uniform sampler2D uMap; uniform vec2 uHalf; varying vec2 vAt;
      float near(vec2 at) { return texture2D(uMap, at / uHalf * 0.5 + 0.5, 2.0).y; }
      void main() {
        float wide = smoothstep(-0.58, 0.25, near(vAt - vec2(0.14, 0.16))), tight = smoothstep(-0.16, 0.06, near(vAt - vec2(0.03, 0.04)));
        gl_FragColor = vec4(0.03, 0.13, 0.09, wide * wide * 0.26 + tight * 0.16);
      }`,
      {},
      over
    )
  );
  under.renderOrder = -1;
  scene.add(under);

  /** A flat band along a line on the ground. "along" is the way from its start, "side" goes from -1 to 1 across it. */
  const band = (all: Array<[width: number, line: THREE.Vector2[]]>, lift: number, own: Uniforms, fragment: string, order: number) => {
    const [place, out, along, index]: number[][] = [[], [], [], []];
    for (const [width, raw] of all) {
      // Short steps, so the band follows the hills.
      const line = raw.flatMap((p, i) => {
        if (!i) return [p];
        const steps = Math.max(1, Math.ceil(p.distanceTo(raw[i - 1]) / 0.035));
        return Array.from({ length: steps }, (_, n) => raw[i - 1].clone().lerp(p, (n + 1) / steps));
      });
      let gone = 0;
      line.forEach((p, i) => {
        const [a, b] = [line[Math.max(0, i - 1)], line[Math.min(line.length - 1, i + 1)]];
        const across = new THREE.Vector2(-(b.y - a.y), b.x - a.x).normalize();
        if (i) gone += p.distanceTo(line[i - 1]);
        for (const side of [-1, 1]) {
          const n = place.length / 3;
          place.push(p.x, relief.at(p.x, p.y), p.y);
          out.push(across.x * width * side, across.y * width * side, side);
          along.push(gone);
          if (i && side === 1) index.push(n - 3, n - 1, n - 2, n - 2, n - 1, n);
        }
      });
    }
    const shape = new THREE.BufferGeometry();
    shape.setAttribute("position", new THREE.Float32BufferAttribute(place, 3)).setAttribute("out3", new THREE.Float32BufferAttribute(out, 3)).setAttribute("along", new THREE.Float32BufferAttribute(along, 1)).setIndex(index);
    const mesh = new THREE.Mesh(
      shape,
      look(
        /* glsl */ `attribute vec3 out3; attribute float along; uniform float uRise, uWide; varying float vAlong, vSide;
        void main() { vAlong = along; vSide = out3.z; vec4 at = modelViewMatrix * vec4(position.x + out3.x * uWide, position.y * uRise + ${lift.toFixed(4)}, position.z + out3.y * uWide, 1.0); at.xyz *= 0.995; gl_Position = projectionMatrix * at; }`,
        `varying float vAlong, vSide; uniform float uTime; float soft() { float wide = fwidth(vSide); return 1.0 - smoothstep(1.0 - 1.5 * wide, 1.0, abs(vSide)); }\n${fragment}`,
        own,
        { ...over, side: THREE.DoubleSide }
      )
    );
    mesh.renderOrder = order;
    scene.add(mesh);
    return mesh;
  };
  const flow = { uDrawn: { value: 0 } };
  const wet = /* glsl */ `uniform float uDrawn;
    void main() {
      float run = fract(vAlong * 0.55 - uTime * 0.16);
      float light = smoothstep(0.0, 0.5, run) * smoothstep(1.0, 0.86, run);
      gl_FragColor = vec4(mix(vec3(0.16, 0.42, 0.76), vec3(0.52, 0.78, 0.97), light * 0.85), soft() * smoothstep(uDrawn, uDrawn - 0.4, vAlong));
    }`;
  band(map.talukas.map((line) => [0.0095, points(line)]), 0.004, {}, `void main() { gl_FragColor = vec4(1.0, 1.0, 1.0, soft() * 0.92); }`, 1);
  band([[0.0085, rim]], 0.006, {}, `void main() { gl_FragColor = vec4(1.0, 1.0, 1.0, soft()); }`, 4);
  const quiet = { uShow: { value: 0 } };
  band(map.roads.map((line) => [0.007, points(line)]), 0.004, quiet, `uniform float uShow; void main() { gl_FragColor = vec4(0.42, 0.50, 0.45, soft() * 0.5 * uShow); }`, 2);
  band(map.rivers.map(([width, line]) => [0.006 + width * 0.0042, points(line)]), 0.005, flow, wet, 3);
  const lakes = map.lakes.map((line) => {
    const flat = new THREE.ShapeGeometry(new THREE.Shape(points(line)));
    const p = flat.attributes.position;
    for (let i = 0; i < p.count; i++) p.setXYZ(i, p.getX(i), relief.at(p.getX(i), p.getY(i)), p.getY(i));
    return flat;
  });
  const lake = look(
    /* glsl */ `uniform float uRise; void main() { vec4 at = modelViewMatrix * vec4(position.x, position.y * uRise + 0.004, position.z, 1.0); at.xyz *= 0.995; gl_Position = projectionMatrix * at; }`,
    /* glsl */ `uniform float uDrawn; void main() { gl_FragColor = vec4(0.24, 0.52, 0.84, min(1.0, uDrawn)); }`,
    flow,
    { ...over, side: THREE.DoubleSide }
  );
  for (const shape of lakes) scene.add(Object.assign(new THREE.Mesh(shape, lake), { renderOrder: 3 }));

  /* The way of the complaint: through the air to the office, and back by road */
  const place = (town: string) => new THREE.Vector2(...map.towns[town].at).divideScalar(1000);
  const [office, home] = [place("Nanded"), place("Kinwat")];
  const road = points(map.route);
  road[0].copy(office);
  road[road.length - 1].copy(home);
  const miles = [0];
  for (let i = 1; i < road.length; i++) miles.push(miles[i - 1] + road[i].distanceTo(road[i - 1]));
  const length = miles[miles.length - 1];
  const onRoad = (share: number) => {
    const way = clamp(share, 0, 1) * length;
    const i = Math.max(1, miles.findIndex((m) => m >= way));
    return road[i - 1].clone().lerp(road[i], (way - miles[i - 1]) / Math.max(1e-6, miles[i] - miles[i - 1]));
  };
  const air = (share: number) => {
    const p = home.clone().lerp(office, share);
    const foot = relief.at(home.x, home.y) * (1 - share) + relief.at(office.x, office.y) * share;
    return new THREE.Vector3(p.x, foot + Math.sin(share * Math.PI) * 1.25, p.y);
  };
  const drive = { uGone: { value: 0 }, uShow: { value: 0 } };
  band([[0.021, road]], 0.008, drive, `uniform float uGone, uShow; void main() { float gone = step(vAlong, uGone); float core = 1.0 - smoothstep(0.5, 0.62, abs(vSide)); gl_FragColor = vec4(mix(vec3(1.0), mix(vec3(0.62, 0.74, 0.67), vec3(0.06, 0.36, 0.26), gone), core), soft() * uShow); }`, 4);
  const flight = { uGone: { value: 0 }, uShow: { value: 0 } };
  const line = new THREE.Mesh(
    new THREE.TubeGeometry(new THREE.CatmullRomCurve3(Array.from({ length: 40 }, (_, i) => air(i / 39))), 120, 0.014, 8),
    look(
      /* glsl */ `varying float vAlong; uniform float uWide; void main() { vAlong = uv.x; gl_Position = projectionMatrix * modelViewMatrix * vec4(position + normal * 0.014 * (uWide - 1.0), 1.0); }`,
      /* glsl */ `varying float vAlong; uniform float uGone, uShow; void main() { if (vAlong > uGone) discard; gl_FragColor = vec4(mix(vec3(0.06, 0.36, 0.26), vec3(0.94, 0.70, 0.16), smoothstep(uGone - 0.35, uGone, vAlong)), uShow * smoothstep(-0.05, 0.25, vAlong)); }`,
      flight,
      over
    )
  );
  line.renderOrder = 6;
  scene.add(line);

  /* Rings on the ground where the complaint is */
  const ring = { uTint: { value: paint("#0f5c43") }, uShow: { value: 0 } };
  const rings = new THREE.Mesh(
    new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2),
    look(
      /* glsl */ `varying vec2 vAt; uniform float uWide; void main() { vAt = position.xz; vec4 at = modelViewMatrix * vec4(position * uWide * 0.34, 1.0); at.xyz *= 0.97; gl_Position = projectionMatrix * at; }`,
      /* glsl */ `varying vec2 vAt; uniform float uTime, uShow; uniform vec3 uTint;
      void main() {
        float far = length(vAt), edge = fwidth(far), all = 0.0;
        for (int i = 0; i < 3; i++) { float wide = fract(uTime * 0.28 + float(i) / 3.0); all += (1.0 - smoothstep(0.012, 0.012 + 1.5 * edge, abs(far - wide * 0.95))) * (1.0 - wide) * smoothstep(0.08, 0.2, wide); }
        float white = 1.0 - smoothstep(0.13, 0.13 + 1.5 * edge, far), core = 1.0 - smoothstep(0.085, 0.085 + 1.5 * edge, far), fill = 0.16 * smoothstep(0.95, 0.1, far);
        float alpha = max(max(all, fill), white);
        gl_FragColor = vec4(mix(uTint, vec3(1.0), white * (1.0 - core)), alpha * uShow);
      }`,
      ring,
      over
    )
  );
  rings.renderOrder = 7;
  scene.add(rings);

  /* Every sample complaint is a point: waiting, being fixed, or fixed */
  const kinds: Array<ProblemName | ""> = ["", "water", "light", "road", "garbage", "drain", "power"];
  const dots = new THREE.BufferGeometry();
  dots.setAttribute("position", new THREE.Float32BufferAttribute(map.dots.flatMap(([x, z]) => [x / 1000, relief.at(x / 1000, z / 1000), z / 1000]), 3));
  dots.setAttribute("info", new THREE.Float32BufferAttribute(map.dots.flatMap(([, , state, kind], i) => [state, kinds.indexOf(kind), (i * 0.61803) % 1]), 3));
  const field = { uShow: { value: 0 }, uKind: { value: 0 }, uOnly: { value: 0 }, uGood: { value: -1 }, uFrom: { value: office } };
  const crowd = new THREE.Points(
    dots,
    look(
      /* glsl */ `attribute vec3 info; varying vec3 vTint; varying float vRing, vAlpha; uniform float uRise, uTime, uShow, uKind, uOnly, uGood, uPixel; uniform vec2 uFrom;
      void main() {
        float mine = step(abs(info.y - uKind), 0.1);
        float good = max(step(1.5, info.x), step(distance(position.xz, uFrom), uGood));
        vTint = mix(info.x < 0.5 ? vec3(1.0, 0.69, 0.0) : vec3(0.13, 0.19, 0.16), vec3(0.20, 0.60, 0.26), good);
        vTint = mix(vTint, vec3(0.86, 0.36, 0.10), uOnly);
        float turn = fract(uTime * 0.09 + info.z * 7.0);
        vRing = turn < 0.16 && (good < 0.5 || uOnly > 0.5) ? turn / 0.16 : 0.0;
        float born = smoothstep(info.z, info.z + 0.12, uShow * 1.12);
        vAlpha = born * mix(good > 0.5 ? 0.85 : 1.0, mine, uOnly);
        vec4 at = modelViewMatrix * vec4(position.x, position.y * uRise + 0.012, position.z, 1.0);
        at.xyz *= 0.985;
        gl_Position = projectionMatrix * at;
        gl_PointSize = vAlpha < 0.01 ? 0.0 : uPixel * mix(good > 0.5 ? 0.62 : 0.8, 1.0, uOnly) * mix(2.2, 1.0, born);
      }`,
      /* glsl */ `varying vec3 vTint; varying float vRing, vAlpha;
      void main() {
        float far = length(gl_PointCoord - 0.5) * 2.0, edge = fwidth(far);
        float white = 1.0 - smoothstep(0.27, 0.27 + edge, far), core = 1.0 - smoothstep(0.19, 0.19 + edge, far);
        float wave = vRing > 0.0 ? (1.0 - smoothstep(0.03, 0.03 + edge * 1.5, abs(far - 0.2 - vRing * 0.72))) * (1.0 - vRing) : 0.0;
        gl_FragColor = vec4(mix(vTint, vec3(1.0), white * (1.0 - core) * 0.9), max(white, wave) * vAlpha);
      }`,
      field,
      over
    )
  );
  crowd.renderOrder = 5;
  scene.add(crowd);

  const hand = new THREE.Vector2();
  const toHand = new THREE.Vector2();
  const goal = new THREE.Vector3();
  const seen = new THREE.Vector3();
  const complaint = new THREE.Vector3();
  let size = { w: 1, h: 1 };
  let clock = 0;
  let shown: ProblemName | undefined;
  let waved = -1;
  let last = 0;

  const draw = (dt: number, trip: number, wants: Wants, calm: boolean) => {
    clock += dt;
    const shot = shotAt(trip, size.w / size.h);
    // The land rises once, then the rivers run, then the complaints come in.
    const grown = calm ? 1 : between(0.1, 1.9, clock);
    shared.uRise.value = grown;
    shared.uTime.value = calm ? 1.2 : clock;
    flow.uDrawn.value = calm ? 99 : between(0.7, 3.2, clock) * 9;
    const whole = 1 - between(0.25, 0.8, trip) + between(4.3, 5, trip);
    field.uShow.value = (calm ? 1 : between(1.4, 3.6, clock)) * clamp(whole, 0, 1);
    quiet.uShow.value = 1 - clamp(whole, 0, 1);

    // One kind of problem: the old warmth goes, then the new one comes.
    const asking = between(4.55, 4.95, trip) * (1 - between(5.05, 5.6, trip));
    if (shown !== wants.problem && land.uWarm.value < 0.03) {
      shown = wants.problem;
      const found = map.dots.filter((dot) => dot[3] === shown);
      heat.forEach((spot, i) => (found[i] ? spot.set(found[i][0] / 1000, found[i][1] / 1000) : spot.set(99, 99)));
      field.uKind.value = kinds.indexOf(shown);
    }
    const warmth = shown === wants.problem ? asking : 0;
    land.uWarm.value += (warmth - land.uWarm.value) * (calm ? 1 : 1 - Math.exp(-dt * 9));
    field.uOnly.value = asking;

    // When the citizen says yes, the news goes out from Kinwat. At the end the whole map is done.
    const ending = trip > 5.55;
    if (ending !== last > 5.55 || (wants.closed && waved < 0)) waved = wants.closed || ending ? 0 : -1;
    if (!wants.closed && !ending) waved = -1;
    if (waved >= 0) waved += dt * (ending ? 2.4 : 1.5);
    const source = ending ? office : home;
    land.uWave.value.set(source.x, source.y, calm ? -1 : waved);
    field.uGood.value = ending ? (calm ? 99 : waved) : -1;
    last = trip;

    const way = wayAt(trip);
    const story = between(0.45, 0.95, trip) * (1 - between(4.15, 4.5, trip));
    flight.uGone.value = Math.min(1, way);
    flight.uShow.value = story * (1 - between(1.05, 1.4, way));
    drive.uGone.value = clamp(way - 1, 0, 1) * length;
    drive.uShow.value = story * between(0.9, 1, way);
    if (way < 1) complaint.copy(air(way));
    else {
      const p = onRoad(way - 1);
      complaint.set(p.x, relief.at(p.x, p.y), p.y);
    }
    ring.uShow.value = story;
    ring.uTint.value.copy(wants.closed ? GREEN : START);
    rings.position.set(complaint.x, (way < 1 ? complaint.y : complaint.y * grown) + 0.01, complaint.z);

    hand.lerp(toHand, 1 - Math.exp(-dt * 3.5));
    const drift = calm ? 0 : Math.sin(clock * 0.22) * 1.6;
    const [turn, tilt] = [(shot.turn + drift + hand.x * 4) * DEGREE, (shot.tilt + hand.y * 2.5) * DEGREE];
    const [x, z] = shot.look;
    goal.set(x, relief.at(x, z) * 0.6 * (1 - between(9, 15, shot.far)), z);
    camera.position.set(goal.x + Math.sin(turn) * Math.cos(tilt) * shot.far, goal.y + Math.sin(tilt) * shot.far, goal.z + Math.cos(turn) * Math.cos(tilt) * shot.far);
    camera.lookAt(goal);
    camera.setViewOffset(size.w, size.h, (0.5 - shot.at[0]) * size.w, (0.5 - shot.at[1]) * size.h, size.w, size.h);
    camera.updateMatrixWorld();
    const sun = shot.sun * DEGREE;
    shared.uSun.value.set(Math.sin(sun) * 0.72, 0.69, -Math.cos(sun) * 0.72).normalize();
    shared.uWide.value = Math.pow(shot.far / 21, 0.72);
    shared.uPixel.value = renderer.getPixelRatio() * clamp(size.h / 40, 13, 26);
    renderer.render(scene, camera);
  };
  const [START, GREEN] = [paint("#0f5c43"), paint("#2a8038")];

  /** Where a place of the map is on the screen now, in CSS pixels. */
  const onScreen = (at: THREE.Vector3): [number, number] => {
    seen.copy(at).project(camera);
    return [(seen.x * 0.5 + 0.5) * size.w, (0.5 - seen.y * 0.5) * size.h];
  };
  const towns = Object.entries(map.towns).map(([id, { en, mr }]) => {
    const p = place(id);
    return { id, en, mr, rank: (map.labels ?? Object.keys(map.towns)).indexOf(id), at: new THREE.Vector3(p.x, relief.at(p.x, p.y), p.y) };
  });

  return {
    draw,
    towns,
    onScreen,
    complaint,
    point: (x: number, y: number) => toHand.set(x, y),
    resize: (width: number, height: number, ratio: number) => {
      size = { w: width, h: height };
      renderer.setPixelRatio(ratio);
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
    },
    dispose: () => {
      scene.traverse((part) => {
        const mesh = part as THREE.Mesh<THREE.BufferGeometry, THREE.Material>;
        mesh.geometry?.dispose();
        mesh.material?.dispose();
      });
      relief.texture.dispose();
      renderer.dispose();
    },
  };
}
