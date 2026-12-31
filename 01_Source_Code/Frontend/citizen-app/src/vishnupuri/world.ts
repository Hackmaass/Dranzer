import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { along, clampView, YEARS, type Line, type View } from "./view";

/** public/vishnupuri/world.json, made by scripts/landing/vishnupuri.py. Metres around SGGSIE&T, in tenths: x to the east, z to the south. */
type Data = {
  reach: number;
  side: number;
  buildings: Array<[height: number, year: number, outline: Line]>;
  trees: number[];
  roads: Array<[width: number, line: Line]>;
  water: Line[];
  canals: Line[];
  track: Line[];
  towers: Line[];
  wires: Line[];
  spots: Record<string, [number, number]>;
  route: Line;
};
export type World = Awaited<ReturnType<typeof createWorld>>;

const { lerp, clamp } = THREE.MathUtils;
/** Colours are written as they are on the screen: the shaders do all the light, so no colour space is converted. */
const paint = (hex: string) => {
  const n = parseInt(hex.slice(1), 16);
  return new THREE.Color().setRGB((n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255, THREE.LinearSRGBColorSpace);
};
const WALLS = ["#f3e3bd", "#8fc0e8", "#9fd3b4", "#f0a996", "#f6cf74", "#fbf5e6", "#dd9468"].map(paint);
const ROOFS = ["#e2dccd", "#d3cabb", "#ece7da", "#cfc7c0", "#7fa3cf"].map(paint);
const LEAVES = ["#2f7d4f", "#3f8f4a", "#5b9a3c", "#1f6e57", "#7aa63a"].map(paint);
const SARIS = ["#d23b6b", "#f0b429", "#1650c8", "#7a3fb0", "#e8662c", "#0f9d7c", "#ffffff"].map(paint);
const CAMPUS = { wall: paint("#fdf3d8"), roof: paint("#c8573a") };

/** Always the same "chance", so the village looks the same on every visit. */
const chance = (n: number) => {
  const s = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return s - Math.floor(s);
};
const pick = <T>(from: T[], n: number) => from[Math.floor(chance(n) * from.length)];
/** The college grounds, between the highway, the canal and the hospital. */
const onCampus = (x: number, z: number) => x > -150 && x < 330 && z > -250 && z < 95 && z > -190 - x * 0.62 && z < 40 + x * 0.22;

const NOISE = `
float hash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }`;

/** One material draws everything: colour in the first picture; direction, part and ink in the second one, for the pencil lines. */
const VERTEX = `
in vec3 aColor; in vec4 aInfo; // aInfo: kind, part, first year, chance
#ifdef USE_INSTANCING
in vec3 iColor; in vec2 iInfo; // iInfo: first year, chance
#endif
uniform float uYear;
out vec3 vWorld, vNormal, vColor; out vec4 vInfo; out vec2 vUv;
void main(){
  vec4 at = vec4(position, 1.0); vec3 n = normal; vColor = aColor; vInfo = aInfo;
  #ifdef USE_INSTANCING
  at = instanceMatrix * at; n = mat3(instanceMatrix) * n;
  if (aColor.r < 0.0) vColor = iColor;
  vInfo.z = iInfo.x; vInfo.w = iInfo.y; vInfo.y += iInfo.y;
  #endif
  at = modelMatrix * at; n = mat3(modelMatrix) * n;
  float grown = vInfo.z < 0.5 ? 1.0 : smoothstep(vInfo.z - 1.0, vInfo.z, uYear);
  at.y = at.y * grown - (grown < 0.01 ? 50.0 : 0.0);
  vWorld = at.xyz; vNormal = normalize(n); vUv = uv;
  gl_Position = projectionMatrix * viewMatrix * at;
}`;
const FRAGMENT = `
precision highp float;
in vec3 vWorld, vNormal, vColor; in vec4 vInfo; in vec2 vUv;
layout(location = 0) out vec4 oColor; layout(location = 1) out vec4 oInk;
uniform sampler2D uGround, uShade, uGlow;
uniform vec3 uPaper; uniform vec2 uLamp;
uniform float uSide, uReach, uNight, uLines, uFill, uLit, uTime;
${NOISE}
void main(){
  float kind = vInfo.x; vec3 n = normalize(vNormal); vec3 c = vColor; float glow = 0.0;
  vec2 map = vWorld.xz / (2.0 * uSide) + 0.5; vec2 tex = vec2(map.x, 1.0 - map.y);
  float away = distance(cameraPosition, vWorld);
  vec2 stroke; // Pencil strokes lie along the walls, across the roofs and slanted on the ground.
  if (kind < 0.5) { // the ground
    c = texture(uGround, tex).rgb; c *= mix(1.0, 0.66, texture(uShade, tex).r);
    stroke = vec2(dot(vWorld.xz, vec2(0.8, 0.6)) * 0.16, dot(vWorld.xz, vec2(-0.6, 0.8)) * 1.9);
  } else if (kind < 1.5) { // a wall, with floors and windows; vUv is in metres
    vec2 cell = vec2(vUv.x / 3.1, vUv.y / 3.15); vec2 in1 = fract(cell); vec2 id = floor(cell);
    float open = step(0.3, in1.x) * step(in1.x, 0.72) * step(0.34, in1.y) * step(in1.y, 0.76);
    float detail = 1.0 - smoothstep(260.0, 520.0, away);
    float h = hash(id + vInfo.w * 91.0);
    c = mix(c, vec3(0.16, 0.24, 0.36), open * 0.82 * detail);
    c = mix(c, c * 0.72, step(0.93, in1.y) * detail);
    glow = open * step(0.52, h) * (0.75 + 0.25 * sin(uTime * 0.4 + h * 40.0));
    stroke = vec2(vUv.x * 2.2, vUv.y * 0.22);
  } else if (kind < 2.5) { // a roof
    stroke = vec2(dot(vWorld.xz, vec2(0.62, 0.78)) * 2.0, dot(vWorld.xz, vec2(-0.78, 0.62)) * 0.2);
  } else if (kind < 3.5) { // leaves
    float edge = 1.0 - abs(dot(n, normalize(cameraPosition - vWorld)));
    c *= 0.74 + 0.5 * edge + 0.28 * n.y; stroke = vWorld.xy * vec2(2.4, 0.9) + vWorld.z;
  } else if (kind < 4.5) { glow = 1.6; stroke = vWorld.xy; } // a lamp or a headlight
  else stroke = vWorld.xy * 2.0;

  float light = 0.7 + 0.36 * max(0.0, dot(n, normalize(vec3(-0.5, 0.78, 0.36))));
  if (kind > 0.5) c *= light;
  float fine = 1.0 - smoothstep(180.0, 700.0, away);
  float s = noise(stroke) * 0.6 + noise(stroke * 2.3 + 7.0) * 0.4;
  c *= 1.0 + (s - 0.52) * (0.18 + 0.28 * fine);
  c = mix(c, c * c * 1.12 + c * 0.1, 0.35);

  // Night: ink blue, with the light of the lamps on the ground, the walls and the trees.
  float lamp = texture(uGlow, tex).r * exp(-vWorld.y * 0.12);
  float own = exp(-pow(distance(vWorld.xz, uLamp) / 11.0, 2.0) - vWorld.y * 0.08) * 1.5;
  lamp += own * uLit;
  vec3 dark = c * vec3(0.23, 0.31, 0.62) + c * vec3(1.35, 0.98, 0.52) * lamp + vec3(1.0, 0.79, 0.4) * glow * 0.85;
  c = mix(c, dark, uNight);

  // The world comes out of the ink from the middle: first the lines, then the colour. Its edge dissolves into the paper.
  float r = length(vWorld.xz) + (noise(vWorld.xz * 0.022) - 0.5) * 190.0 + (noise(vWorld.xz * 0.4) - 0.5) * 40.0;
  float line = 1.0 - smoothstep(uLines - 30.0, uLines, r), fill = 1.0 - smoothstep(uFill - 130.0, uFill, r);
  float edge = smoothstep(uReach - 190.0, uReach + 10.0, length(vWorld.xz) + (noise(vWorld.xz * 0.03) - 0.5) * 120.0);
  c = mix(c, uPaper, edge);
  oColor = vec4(c, fill);
  oInk = vec4(n.x * 0.5 + 0.5, n.z * 0.5 + 0.5, fract(vInfo.y * 0.137 + kind * 0.19), line * (1.0 - edge) * (1.0 - 0.72 * smoothstep(350.0, 1300.0, away)));
}`;

const SCREEN = `
precision highp float;
uniform sampler2D tColor, tInk, tDepth; uniform vec2 uSize; uniform float uNight, uNear, uFar; uniform vec3 uBlack;
in vec2 vUv; out vec4 color;
${NOISE}
float deep(vec2 p){ float z = texture(tDepth, p).r * 2.0 - 1.0; return 2.0 * uNear * uFar / (uFar + uNear - z * (uFar - uNear)); }
float edges(vec2 p, vec2 d){
  vec4 m = texture(tInk, p), a = texture(tInk, p + vec2(d.x, 0)), b = texture(tInk, p + vec2(0, d.y));
  float z = deep(p), za = deep(p + vec2(d.x, 0)), zb = deep(p + vec2(0, d.y)), zc = deep(p - vec2(d.x, 0)), zd = deep(p - vec2(0, d.y));
  float turn = smoothstep(0.12, 0.4, distance(m.xy, a.xy) + distance(m.xy, b.xy));
  float part = smoothstep(0.02, 0.08, abs(m.z - a.z) + abs(m.z - b.z));
  float jump = smoothstep(0.004, 0.016, (abs(za + zc - 2.0 * z) + abs(zb + zd - 2.0 * z)) / z);
  return clamp(max(max(turn, part * 0.8), jump), 0.0, 1.0) * max(m.a, max(a.a, b.a));
}
void main(){
  vec2 px = 1.0 / uSize; float unit = max(1.0, uSize.y / 900.0);
  vec2 q = vUv * uSize / unit;
  vec2 shake = (vec2(noise(q * 0.035), noise(q * 0.035 + 50.0)) - 0.5) * 3.2 * px * unit; // the hand is not a ruler
  vec2 shake2 = (vec2(noise(q * 0.02 + 9.0), noise(q * 0.02 + 90.0)) - 0.5) * 6.5 * px * unit;
  vec4 c = texture(tColor, vUv);
  float ink = max(edges(vUv + shake, px * unit), edges(vUv + shake2, px * unit) * 0.45);
  ink *= 0.6 + 0.55 * noise(q * vec2(0.5, 0.42));
  float grain = noise(q * 1.7) * 0.6 + noise(q * vec2(0.6, 0.09)) * 0.4;
  vec3 day = mix(c.rgb, uBlack, ink * mix(0.84, 0.7, uNight)) * (1.0 + (grain - 0.5) * 0.11);
  vec3 before = mix(uBlack, vec3(0.84, 0.95, 0.88), ink * 0.85 * (0.4 + grain));
  vec3 done = mix(before, day, smoothstep(0.0, 1.0, c.a + (grain - 0.5) * 0.7 * c.a * (1.0 - c.a) * 4.0));
  float corner = dot(vUv - 0.5, vUv - 0.5);
  done *= 1.0 - corner * mix(0.42, 0.9, uNight);
  color = vec4(done, 1.0);
}`;

/** Gives a shape what the material needs. Without a colour it takes the colour of its copy. */
function part(shape: THREE.BufferGeometry, kind: number, id: number, tone?: THREE.Color) {
  const g = shape.index ? shape.toNonIndexed() : shape;
  const n = g.getAttribute("position").count;
  g.setAttribute("aColor", new THREE.BufferAttribute(new Float32Array(n * 3).map((_, i) => (tone ? tone.toArray()[i % 3] : -1)), 3));
  g.setAttribute("aInfo", new THREE.BufferAttribute(new Float32Array(n * 4).map((_, i) => [kind, id, 0, 0][i % 4]), 4));
  return g;
}
const box = (w: number, h: number, d: number, x: number, y: number, z: number, kind: number, id: number, tone?: THREE.Color) =>
  part(new THREE.BoxGeometry(w, h, d).translate(x, y, z), kind, id, tone);

function houses(data: Data) {
  const position: number[] = [], normal: number[] = [], uv: number[] = [], tone: number[] = [], info: number[] = [];
  const put = (p: number[], n: number[], u: number[], c: THREE.Color, i: number[]) => {
    position.push(...p); normal.push(...n); uv.push(...u); tone.push(c.r, c.g, c.b); info.push(...i);
  };
  const tanks: Array<[x: number, y: number, z: number, year: number]> = [];
  data.buildings.forEach(([tenths, year, flat], id) => {
    const h = tenths / 10;
    const outline = Array.from({ length: flat.length / 2 }, (_, i) => new THREE.Vector2(flat[i * 2] / 10, flat[i * 2 + 1] / 10));
    if (THREE.ShapeUtils.area(outline) > 0) outline.reverse();
    const mid = outline.reduce((sum, p) => sum.add(p), new THREE.Vector2()).divideScalar(outline.length);
    const campus = onCampus(mid.x, mid.y);
    const large = Math.abs(THREE.ShapeUtils.area(outline));
    const wall = campus || large > 420 ? CAMPUS.wall : pick(WALLS, id); // Only homes and shops are painted in colours.
    const roof = campus && large > 150 ? CAMPUS.roof : pick(ROOFS, id + 0.5);
    let run = 0;
    outline.forEach((a, i) => {
      const b = outline[(i + 1) % outline.length];
      const long = a.distanceTo(b);
      const n = [-(b.y - a.y) / long, 0, (b.x - a.x) / long];
      for (const [p, y] of [[a, 0], [b, 0], [b, h], [a, 0], [b, h], [a, h]] as Array<[THREE.Vector2, number]>)
        put([p.x, y, p.y], n, [run + (p === b ? long : 0), y], wall, [1, id, year, chance(id)]);
      run += long;
    });
    for (const face of THREE.ShapeUtils.triangulateShape(outline, []))
      for (const k of face) put([outline[k].x, h, outline[k].y], [0, 1, 0], [0, 0], roof, [2, id, year, chance(id)]);
    if (chance(id + 0.3) > 0.45 && large > 45) tanks.push([lerp(outline[0].x, mid.x, 0.45), h, lerp(outline[0].y, mid.y, 0.45), year]);
  });
  const g = new THREE.BufferGeometry();
  for (const [name, values, size] of [["position", position, 3], ["normal", normal, 3], ["uv", uv, 2], ["aColor", tone, 3], ["aInfo", info, 4]] as const)
    g.setAttribute(name, new THREE.Float32BufferAttribute(values, size));
  return { g, tanks };
}

const canvasOf = (size: number) => {
  const el = Object.assign(document.createElement("canvas"), { width: size, height: size });
  return [el, el.getContext("2d")!] as const;
};

export async function createWorld(canvas: HTMLCanvasElement, small: boolean) {
  const renderer = new THREE.WebGLRenderer({ canvas, powerPreference: "high-performance" });
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
  const land = Object.assign(new Image(), { src: "/vishnupuri/ground.webp" });
  const [data] = await Promise.all([fetch("/vishnupuri/world.json").then((answer) => answer.json() as Promise<Data>), land.decode()]);
  const { side, reach } = data;
  const [spotX, spotZ] = data.spots.light.map((v) => v / 10);
  const lampAt = new THREE.Vector2(spotX + 4, spotZ - 1);
  const route = data.route.map((v) => v / 10);

  const texture = (source: HTMLCanvasElement) => {
    const t = new THREE.CanvasTexture(source);
    t.anisotropy = 8;
    return t;
  };

  // The ground: the colours that the satellite saw, and on it the roads, the canal, the lake and the sports ground.
  const [ground, g] = canvasOf(small ? 2048 : 4096);
  const k = ground.width / (2 * side);
  const trace = (c: CanvasRenderingContext2D, line: Line, scale = 0.1) => {
    c.beginPath();
    for (let i = 0; i < line.length; i += 2) c.lineTo(line[i] * scale, line[i + 1] * scale);
  };
  g.filter = "saturate(1.55) brightness(1.55)";
  g.drawImage(land, 0, 0, ground.width, ground.height);
  g.filter = "none";
  g.fillStyle = "rgb(236 214 160 / 0.3)";
  g.fillRect(0, 0, ground.width, ground.height);
  g.setTransform(k, 0, 0, k, ground.width / 2, ground.height / 2);
  g.lineJoin = g.lineCap = "round";
  for (const line of data.water) {
    trace(g, line);
    g.closePath();
    Object.assign(g, { fillStyle: "#5d9ed0", strokeStyle: "#2a5c96", lineWidth: 1.6 });
    g.fill();
    g.stroke();
  }
  for (const [wide, ink] of [[15, "#8b7a56"], [10.5, "#4f97cd"]] as const)
    for (const line of data.canals) {
      trace(g, line);
      Object.assign(g, { strokeStyle: ink, lineWidth: wide });
      g.stroke();
    }
  for (const line of data.track) {
    trace(g, line);
    g.closePath();
    Object.assign(g, { fillStyle: "#8fbb5a", strokeStyle: "#c96a45", lineWidth: 7 });
    g.fill();
    g.stroke();
  }
  for (const [more, ink] of [[1.7, "#46524b"], [0.9, "#d8cfbd"], [0, "#aeb2bb"]] as const)
    for (const [wide, line] of data.roads) {
      trace(g, line);
      Object.assign(g, { strokeStyle: wide < 5 && !more ? "#c6bfb0" : ink, lineWidth: wide + more });
      g.stroke();
    }
  g.setLineDash([4, 7]);
  for (const [wide, line] of data.roads) {
    if (wide < 7) continue;
    trace(g, line);
    Object.assign(g, { strokeStyle: "#fffdf4", lineWidth: 0.35 });
    g.stroke();
  }

  // Shadows of the houses of one year. They are drawn again when the year changes.
  const [shade, s] = canvasOf(small ? 1024 : 2048);
  const shadeMap = texture(shade);
  const drawShade = (year: number) => {
    const q = shade.width / (2 * side);
    s.setTransform(1, 0, 0, 1, 0, 0);
    s.fillStyle = "#000";
    s.fillRect(0, 0, shade.width, shade.height);
    s.setTransform(q, 0, 0, q, shade.width / 2, shade.height / 2);
    s.fillStyle = s.strokeStyle = "#fff";
    for (const [tenths, born, line] of data.buildings) {
      if (born > year) continue;
      const far = tenths * 0.065;
      s.beginPath();
      for (let i = 0; i < line.length; i += 2) {
        const [ax, az, bx, bz] = [line[i], line[i + 1], line[(i + 2) % line.length], line[(i + 3) % line.length]].map((v) => v / 10);
        const quad = [[ax, az], [bx, bz], [bx + far, bz - far * 0.7], [ax + far, az - far * 0.7]];
        if ((bx - ax) * -0.7 * far - (bz - az) * far < 0) quad.reverse(); // One direction, so overlapping parts add up instead of cutting holes.
        quad.forEach(([x, z], n) => (n ? s.lineTo(x, z) : s.moveTo(x, z)));
        s.closePath();
      }
      s.fill();
    }
    for (let i = 0; i < data.trees.length; i += 3) {
      const h = data.trees[i + 2] / 10;
      s.beginPath();
      s.ellipse(data.trees[i] / 10 + h * 0.3, data.trees[i + 1] / 10 - h * 0.2, h * 0.46, h * 0.36, -0.6, 0, 7);
      s.fill();
    }
    shadeMap.needsUpdate = true;
  };

  // Lamps stand along the wider roads near the middle. They are not in the data. One of them is out: that is the complaint.
  const lamps: number[][] = [];
  data.roads.forEach(([wide, line]) => {
    if (wide < 4) return;
    const walk = along(line.map((v) => v / 10));
    for (let far = 14; far < walk.long; far += 38) {
      const { x, z, dx, dz } = walk.at(far);
      const [px, pz] = [x - dz * (wide / 2 + 1), z + dx * (wide / 2 + 1)];
      if (Math.hypot(px, pz) < 620 && Math.hypot(px - lampAt.x, pz - lampAt.y) > 30 && lamps.every(([a, b]) => Math.hypot(a - px, b - pz) > 24)) lamps.push([px, pz, Math.atan2(dx, dz)]);
    }
  });
  const [glow, l] = canvasOf(1024);
  l.fillRect(0, 0, 1024, 1024);
  l.globalCompositeOperation = "lighter";
  const q = 1024 / (2 * side);
  for (const [x, z] of lamps) {
    const [cx, cz, r] = [(x + side) * q, (z + side) * q, 17 * q];
    const light = l.createRadialGradient(cx, cz, 0, cx, cz, r);
    light.addColorStop(0, "rgb(220 220 220)");
    light.addColorStop(0.4, "rgb(110 110 110)");
    light.addColorStop(1, "rgb(0 0 0)");
    l.fillStyle = light;
    l.fillRect(cx - r, cz - r, 2 * r, 2 * r);
  }

  const uniforms = {
    uGround: { value: texture(ground) }, uShade: { value: shadeMap }, uGlow: { value: texture(glow) }, uPaper: { value: paint("#e3efe7") }, uLamp: { value: lampAt },
    uSide: { value: side }, uReach: { value: reach }, uYear: { value: YEARS.length - 1 }, uNight: { value: 0 }, uLines: { value: 4000 }, uFill: { value: 4000 }, uLit: { value: 0 }, uTime: { value: 0 },
  };
  const material = new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: VERTEX, fragmentShader: FRAGMENT, uniforms, side: THREE.DoubleSide });
  const scene = new THREE.Scene();
  const add = (shape: THREE.BufferGeometry) => {
    const mesh = new THREE.Mesh(shape, material);
    mesh.frustumCulled = false;
    scene.add(mesh);
    return mesh;
  };
  /** Many copies of one shape, each with its own colour, first year and chance. */
  const crowd = (shape: THREE.BufferGeometry, count: number, tone: (i: number) => THREE.Color, year: (i: number) => number = () => 0) => {
    shape.setAttribute("iColor", new THREE.InstancedBufferAttribute(new Float32Array(Array.from({ length: count }, (_, i) => tone(i).toArray()).flat()), 3));
    shape.setAttribute("iInfo", new THREE.InstancedBufferAttribute(new Float32Array(Array.from({ length: count }, (_, i) => [year(i), chance(i)]).flat()), 2));
    const mesh = new THREE.InstancedMesh(shape, material, count);
    mesh.frustumCulled = false;
    scene.add(mesh);
    return mesh;
  };
  const spot = new THREE.Matrix4(), turned = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), place = new THREE.Vector3(), scale = new THREE.Vector3();
  const stand = (mesh: THREE.InstancedMesh, i: number, x: number, y: number, z: number, turn: number, sx: number, sy = sx) =>
    mesh.setMatrixAt(i, spot.compose(place.set(x, y, z), turned.setFromAxisAngle(up, turn), scale.set(sx, sy, sx)));

  add(part(new THREE.CircleGeometry(4200, 64).rotateX(-Math.PI / 2), 0, 0, WALLS[0]));
  const town = houses(data);
  add(town.g);

  const tank = part(new THREE.CylinderGeometry(0.8, 0.8, 1.5, 8).translate(0, 0.75, 0), 5, 0.4, paint("#26304a"));
  const tanks = crowd(tank, town.tanks.length, () => WALLS[0], (i) => town.tanks[i][3]);
  town.tanks.forEach(([x, y, z], i) => stand(tanks, i, x, y, z, 0, 1));

  const blob = (r: number, x: number, y: number, z: number, id: number) => part(new THREE.IcosahedronGeometry(r, small || r < 0.25 ? 0 : 1).scale(1, 0.82, 1).translate(x, y, z), 3, id);
  const tree = mergeGeometries([
    part(new THREE.CylinderGeometry(0.03, 0.055, 0.5, 5).translate(0, 0.25, 0), 5, 0.1, paint("#6b4630")),
    blob(0.27, 0.02, 0.72, 0, 1.3), blob(0.21, -0.22, 0.56, 0.08, 2.9), blob(0.2, 0.2, 0.55, 0.14, 4.4), blob(0.18, 0.05, 0.54, -0.22, 6.1),
  ]);
  const trees = crowd(tree, data.trees.length / 3, (i) => pick(LEAVES, i));
  for (let i = 0; i < data.trees.length / 3; i++) {
    const h = data.trees[i * 3 + 2] / 10;
    stand(trees, i, data.trees[i * 3] / 10, 0, data.trees[i * 3 + 1] / 10, chance(i) * 6.28, Math.max(3.4, h) * (0.95 + chance(i + 0.2) * 0.25), Math.max(3.4, h));
  }

  const iron = paint("#3d4a43");
  const lampShape = (kind: number) => mergeGeometries([
    box(0.22, 7, 0.22, 0, 3.5, 0, 5, 0.2, iron), box(2.2, 0.16, 0.16, 1, 7, 0, 5, 0.2, iron), box(0.9, 0.22, 0.5, 2, 6.9, 0, kind, 0.6, paint("#f7e9c0")),
  ]);
  const posts = crowd(lampShape(4), lamps.length, () => iron);
  lamps.forEach(([x, z, turn], i) => stand(posts, i, x, 0, z, turn, 1));
  const broken = [5, 4].map((kind) => add(lampShape(kind).translate(lampAt.x, 0, lampAt.y)));

  // The high voltage line: the towers stand where they really stand.
  const legs = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([x, z]) => {
    const leg = new THREE.CylinderGeometry(0.16, 0.3, 34, 4).translate(0, 17, 0);
    const p = leg.getAttribute("position");
    for (let i = 0; i < p.count; i++) p.setXYZ(i, p.getX(i) + x * lerp(3.4, 0.5, p.getY(i) / 34), p.getY(i), p.getZ(i) + z * lerp(3.4, 0.5, p.getY(i) / 34));
    return part(leg, 5, 0.2, iron);
  });
  const arms = [22, 27, 32].map((y) => box(11, 0.5, 0.7, 0, y, 0, 5, 0.2, iron));
  const rings = [6, 13, 20].map((y) => box(lerp(7, 1.4, y / 34), 0.3, lerp(7, 1.4, y / 34), 0, y, 0, 5, 0.2, iron));
  const towers = crowd(mergeGeometries([...legs, ...arms, ...rings]), data.towers.length, () => iron);
  data.towers.forEach(([x, z], i) => stand(towers, i, x / 10, 0, z / 10, 0.4, 1));
  const wires: THREE.BufferGeometry[] = [];
  for (const line of data.wires)
    for (let i = 0; i + 3 < line.length; i += 2) {
      const [ax, az, bx, bz] = line.slice(i, i + 4).map((v) => v / 10);
      for (const y of [22, 27, 32]) {
        const sag = new THREE.QuadraticBezierCurve3(new THREE.Vector3(ax, y, az), new THREE.Vector3((ax + bx) / 2, y - 9, (az + bz) / 2), new THREE.Vector3(bx, y, bz));
        wires.push(part(new THREE.TubeGeometry(sag, 14, 0.09, 3), 5, 0.2, iron));
      }
    }
  if (wires.length) add(mergeGeometries(wires));

  // Traffic and people go along the real roads. They are drawn, not counted.
  const black = paint("#1b2338"), lampTone = paint("#fff1c4"), red = paint("#d23b2f"), glass = paint("#31476b");
  const wheels = (wide: number, front: number, back: number) => [front, back].flatMap((z) => [-1, 1].map((x) => part(new THREE.CylinderGeometry(0.33, 0.33, 0.2, 8).rotateZ(Math.PI / 2).translate((x * wide) / 2, 0.33, z), 5, 0.9, black)));
  const lights = (wide: number, front: number, y: number) => [box(wide * 0.86, 0.18, 0.1, 0, y, front, 4, 2.2, lampTone)];
  const car = mergeGeometries([box(1.7, 0.75, 4, 0, 0.75, 0, 5, 1), box(1.5, 0.62, 2.1, 0, 1.42, -0.2, 5, 1.7, glass), box(1.45, 0.08, 1.9, 0, 1.76, -0.2, 5, 2.6), ...wheels(1.7, 1.25, -1.25), ...lights(1.7, 2.02, 0.85)]);
  const auto = mergeGeometries([box(1.35, 0.7, 2.5, 0, 0.72, 0, 5, 1), box(1.35, 0.62, 1.7, 0, 1.36, -0.3, 5, 1.7, black), box(1.42, 0.14, 2.1, 0, 1.74, -0.2, 5, 2.6), ...wheels(1.3, 0.9, -0.8), ...lights(0.8, 1.27, 0.8)]);
  const bus = mergeGeometries([box(2.5, 1.15, 10, 0, 1.15, 0, 5, 1), box(2.45, 0.85, 9.8, 0, 2.15, 0, 5, 1.7, glass), box(2.5, 0.35, 10, 0, 2.75, 0, 5, 2.6), ...wheels(2.4, 3.4, -3), ...lights(2.4, 5.03, 0.95)]);
  const bike = mergeGeometries([box(0.3, 0.5, 1.7, 0, 0.65, 0, 5, 1), box(0.42, 0.75, 0.35, 0, 1.25, -0.15, 5, 2.4, pick(SARIS, 3)), part(new THREE.IcosahedronGeometry(0.2, 0).translate(0, 1.8, -0.1), 5, 3.1, paint("#8a5a3c")), box(0.14, 0.62, 0.62, 0, 0.32, 0.72, 5, 0.9, black), box(0.14, 0.62, 0.62, 0, 0.32, -0.72, 5, 0.9, black), ...lights(0.3, 0.9, 0.9)]);
  const person = mergeGeometries([part(new THREE.CylinderGeometry(0.16, 0.34, 1.35, 6).translate(0, 0.68, 0), 5, 1), part(new THREE.IcosahedronGeometry(0.19, 0).translate(0, 1.52, 0), 5, 2.3, paint("#8a5a3c"))]);

  const paths = data.roads.map(([wide, line]) => ({ wide, ...along(line.map((v) => v / 10)) })).filter((p) => p.long > 45);
  const wideOnes = paths.filter((p) => p.wide >= 7), lanes = paths.filter((p) => p.wide >= 4 && p.wide < 7 && Math.hypot(p.at(0).x, p.at(0).z) < 620);
  const big = paths.filter((p) => p.wide === 11 && p.long > 260);
  const movers = ([
    [car, small ? 22 : 44, wideOnes, 11, ["#f4f1ea", "#c5cad3", "#b3392f", "#2c5fb3", "#f4f1ea"].map(paint)],
    [auto, small ? 16 : 34, wideOnes, 7.5, ["#f0b429", "#f0b429", "#2f8f55"].map(paint)],
    [bus, 5, big, 10, [red]],
    [bike, small ? 30 : 70, [...wideOnes, ...lanes], 9, SARIS],
    [person, small ? 90 : 240, lanes, 1.1, SARIS],
  ] as Array<[THREE.BufferGeometry, number, typeof paths, number, THREE.Color[]]>).map(([shape, count, on, speed, tones], n) => {
    const total = on.reduce((sum, p) => sum + p.long, 0);
    const start = Array.from({ length: count }, (_, i) => {
      let far = chance(i * 3.7 + n * 17) * total;
      const path = on.find((p) => (far -= p.long) < 0) ?? on[0];
      return { path, far: chance(i * 1.9 + n) * path.long, speed: speed * (0.75 + chance(i + n * 5) * 0.5), back: path.wide < 11 && chance(i * 2.3 + n) > 0.5 };
    });
    return { mesh: crowd(shape, count, (i) => pick(tones, i + n * 0.1)), start, walks: speed < 2 };
  });
  const drive = (time: number) => {
    for (const { mesh, start, walks } of movers) {
      start.forEach(({ path, far, speed, back }, i) => {
        const gone = (far + time * speed) % path.long;
        const { x, z, dx, dz } = path.at(back ? path.long - gone : gone);
        const way = back ? -1 : 1;
        const left = way * (walks ? path.wide / 2 + 0.9 : path.wide < 11 ? path.wide / 4 : ((i % 3) - 1) * 3); // India drives on the left.
        const size = Math.min(1, gone / 6, (path.long - gone) / 6);
        stand(mesh, i, x + dz * left, walks ? Math.abs(Math.sin(time * 5 + i)) * 0.07 : 0, z - dx * left, Math.atan2(dx * way, dz * way), Math.max(0.001, size));
      });
      mesh.instanceMatrix.needsUpdate = true;
    }
  };

  // The van of the field worker, and the way that the complaint and the van take.
  const van = add(mergeGeometries([box(1.9, 1.5, 4.6, 0, 1.25, 0, 5, 1, paint("#0f6247")), box(1.8, 0.6, 1, 0, 1.6, 1.85, 5, 1.7, glass), box(0.5, 0.5, 4.4, 0, 2.35, 0, 5, 2.6, paint("#f0b429")), ...wheels(1.9, 1.5, -1.5), ...lights(1.8, 2.33, 0.9)]));
  const trip = along(route);

  const camera = new THREE.PerspectiveCamera(32, 1, 4, 6000);
  const target = new THREE.WebGLRenderTarget(4, 4, { count: 2, samples: small ? 0 : 4, depthTexture: new THREE.DepthTexture(4, 4, THREE.UnsignedIntType) });
  const screen = new THREE.ShaderMaterial({
    glslVersion: THREE.GLSL3, depthTest: false, depthWrite: false, fragmentShader: SCREEN,
    vertexShader: "out vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",
    uniforms: { tColor: { value: target.textures[0] }, tInk: { value: target.textures[1] }, tDepth: { value: target.depthTexture }, uSize: { value: new THREE.Vector2(1, 1) }, uNight: uniforms.uNight, uNear: { value: camera.near }, uFar: { value: camera.far }, uBlack: { value: paint("#081a13") } },
  });
  const sheet = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), screen);
  sheet.frustumCulled = false;
  const sheets = new THREE.Scene().add(sheet);

  let [w, h] = [1, 1];
  let shadeYear = -1;
  const paperDay = paint("#e3efe7"), paperNight = paint("#0c211a");
  const eye = new THREE.Vector3(), mid = new THREE.Vector3();
  const look = (view: View) => {
    const { x, z, far, turn, tilt } = view;
    camera.position.set(x + Math.sin(turn) * Math.cos(tilt) * far, Math.sin(tilt) * far, z + Math.cos(turn) * Math.cos(tilt) * far);
    camera.lookAt(x, 0, z);
    camera.updateMatrixWorld();
  };

  return {
    spots: Object.fromEntries(Object.entries(data.spots).map(([name, [x, z]]) => [name, [x / 10, z / 10]])) as Record<string, [number, number]>,
    lamp: [lampAt.x, lampAt.y] as [number, number],
    /** How many of the buildings of today stood there in that year. */
    count: (year: number) => data.buildings.filter(([, born]) => born <= year).length,
    /** Where the complaint is after this part of its way to the office, 0 to 1. */
    wayAt: (share: number) => trip.at(share * trip.long),
    resize(width: number, height: number, ratio: number) {
      [w, h] = [width, height];
      renderer.setPixelRatio(ratio);
      renderer.setSize(w, h, false);
      target.setSize(Math.round(w * ratio), Math.round(h * ratio));
      screen.uniforms.uSize.value.set(Math.round(w * ratio), Math.round(h * ratio));
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    },
    /** `reveal` goes from 0 (ink) to 1 (everything is there). `van` is the van's part of the way back, or -1 for no van. */
    draw(view: View, state: { time: number; year: number; night: number; reveal: number; lit: number; van: number }) {
      look(clampView(view));
      const { time, year, night, reveal, lit } = state;
      uniforms.uTime.value = time;
      uniforms.uYear.value = year;
      uniforms.uNight.value = night;
      uniforms.uLit.value = lit;
      uniforms.uLines.value = reveal >= 1 ? 9000 : Math.pow(clamp(reveal * 1.35, 0, 1), 1.7) * 1500;
      uniforms.uFill.value = reveal >= 1 ? 9000 : Math.pow(clamp(reveal * 1.35 - 0.35, 0, 1), 1.7) * 1850 - 200;
      uniforms.uPaper.value.lerpColors(paperDay, paperNight, night);
      broken[0].visible = lit < 0.5;
      broken[1].visible = lit >= 0.5;
      if (Math.round(year) !== shadeYear) drawShade((shadeYear = Math.round(year)));
      drive(time);
      van.visible = state.van >= 0;
      if (van.visible) {
        const { x, z, dx, dz } = trip.at((1 - state.van) * trip.long);
        van.position.set(x - dz * 1.8, 0, z + dx * 1.8);
        van.rotation.y = Math.atan2(-dx, -dz);
        van.scale.setScalar(1.25);
      }
      renderer.setRenderTarget(target);
      renderer.setClearColor(uniforms.uPaper.value, reveal);
      renderer.clear();
      renderer.render(scene, camera);
      renderer.setRenderTarget(null);
      renderer.render(sheets, camera);
    },
    /** Where a point stands on the screen, in pixels. The third number is over 1 behind the camera. */
    onScreen(x: number, y: number, z: number): [number, number, number] {
      eye.set(x, y, z).project(camera);
      return [((eye.x + 1) / 2) * w, ((1 - eye.y) / 2) * h, eye.z];
    },
    /** The point on the ground under the finger. */
    groundAt(px: number, py: number): [number, number] | undefined {
      eye.set((px / w) * 2 - 1, 1 - (py / h) * 2, 0.5).unproject(camera).sub(camera.position);
      if (eye.y > -0.02 * eye.length()) return;
      mid.copy(camera.position).addScaledVector(eye, -camera.position.y / eye.y);
      return [mid.x, mid.z];
    },
    dispose() {
      scene.traverse((o) => o instanceof THREE.Mesh && o.geometry.dispose());
      for (const t of [uniforms.uGround, uniforms.uShade, uniforms.uGlow]) t.value.dispose();
      for (const thing of [material, screen, sheet.geometry, target, renderer]) thing.dispose();
    },
  };
}
