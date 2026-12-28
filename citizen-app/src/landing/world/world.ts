import * as THREE from "three";
import { clouds, dice } from "./noise";
import { glow, letters, type Pictures } from "./paint";
import { KEYS, shotAt, sunAt, type Shot } from "./time";

const W = 0.62; // the stone, in metres
const DEPTH = 0.24;
const LAMP = { x: 1.3, z: -0.15, tall: 4.1 };

export { loadPictures } from "./paint"; // One way in, so three.js arrives only with the picture.
export type World = ReturnType<typeof createWorld>;
export type Lettering = { place: string; one: string; many: string };

const lerp = THREE.MathUtils.lerp;
const smooth = THREE.MathUtils.smoothstep;

/** Sky, light and air through one day. The sun's height decides, so evening and morning match by themselves. */
const SKY: Array<[height: number, zenith: string, horizon: string, fog: string, ambient: number]> = [
  [-1, "#03050b", "#10131c", "#0a0c12", 0.1],
  [-0.22, "#070b18", "#1d2030", "#11131c", 0.13],
  [-0.05, "#1a2440", "#8a4b34", "#3a2c30", 0.32],
  [0.08, "#41597f", "#e59a58", "#a67a5c", 0.62],
  [0.3, "#5e88b4", "#ead0a4", "#cdb894", 0.95],
  [1, "#4f86bd", "#dfe0d2", "#cfcdbc", 1.15],
];
const zenith = new THREE.Color();
const horizon = new THREE.Color();
const fogged = new THREE.Color();
const other = new THREE.Color();
function skyAt(height: number) {
  let i = 0;
  while (i < SKY.length - 2 && height > SKY[i + 1][0]) i++;
  const [a, b] = [SKY[i], SKY[i + 1]];
  const t = THREE.MathUtils.clamp((height - a[0]) / (b[0] - a[0]), 0, 1);
  zenith.set(a[1]).lerp(other.set(b[1]), t);
  horizon.set(a[2]).lerp(other.set(b[2]), t);
  fogged.set(a[3]).lerp(other.set(b[3]), t);
  return lerp(a[4], b[4], t);
}

/** Adds a few lines to three's own material, so that light, shadow and fog stay correct. */
function extend(name: string, material: THREE.Material, uniforms: Record<string, THREE.IUniform>, change: (shader: { vertexShader: string; fragmentShader: string }) => void) {
  material.customProgramCacheKey = () => change.toString() + name;
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    change(shader);
  };
}

/** How far a wide brush has come across the stone: 0 nothing, 1 all of it. */
const BRUSH = `
  uniform float uWipe;
  float brushAt(vec2 p) {
    float row = floor(p.y * 9.0);
    float r = fract(sin(row * 91.7) * 4375.5);
    float hair = fract(sin(floor(p.y * 260.0) * 12.98) * 43758.5);
    return smoothstep(0.0, 0.05, uWipe * 1.5 - p.x - r * 0.36 - hair * 0.05);
  }`;

export function createWorld(canvas: HTMLCanvasElement, pictures: Pictures, words: Lettering, small: boolean) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1;

  const scene = new THREE.Scene();
  const fog = new THREE.FogExp2(0x000000, 0.03);
  scene.fog = fog;
  const camera = new THREE.PerspectiveCamera(40, 1, 0.05, 220);
  const time = { value: 0 };
  const roll = dice(7);

  /* The sky */
  const skyLook = { top: { value: zenith }, low: { value: horizon }, stars: { value: 1 }, warm: { value: 0 }, sun: { value: new THREE.Vector3() } };
  const sky = new THREE.Mesh(
    new THREE.SphereGeometry(180, 32, 20),
    new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
      uniforms: skyLook,
      vertexShader: "varying vec3 dir; void main(){ dir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.); }",
      fragmentShader: `
        varying vec3 dir; uniform vec3 top, low, sun; uniform float stars, warm;
        float hash(vec3 p){ p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
        float soft(vec3 x){ vec3 i = floor(x), f = fract(x); f = f*f*(3.-2.*f);
          return mix(mix(mix(hash(i),hash(i+vec3(1,0,0)),f.x),mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x),f.y),
                     mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x),mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x),f.y),f.z); }
        void main(){
          vec3 d = normalize(dir);
          float up = max(d.y, 0.);
          vec3 c = mix(low, top, pow(smoothstep(0., .75, up), .55));
          vec3 q = d / (up + .22) * 1.6;
          float cloud = smoothstep(.5, .86, soft(q * 1.3) * .6 + soft(q * 3.1) * .28 + soft(q * 7.) * .12);
          c = mix(c, mix(c * 1.12, low * 1.18, .65), cloud * .55 * smoothstep(.02, .2, up));
          c += low * warm * .55 * pow(max(dot(d, normalize(vec3(sun.x, .05, -.9))), 0.), 5.) * (1. - up);
          vec3 g = d * 120., s = floor(g);
          float seed = hash(s);
          float star = step(.988, seed) * smoothstep(.16 + .2 * hash(s + 3.), .0, length(fract(g) - .5 - (hash(s + 5.) - .5) * .4)) * (.15 + 1.1 * pow(hash(s + 9.), 3.));
          c += star * stars * smoothstep(.04, .4, up) * (1. - cloud);
          gl_FragColor = vec4(c, 1.);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    })
  );
  scene.add(sky);

  /* Light */
  const ambient = new THREE.HemisphereLight(0xffffff, 0x6b4f38, 1);
  const sun = new THREE.DirectionalLight(0xffffff, 0);
  sun.castShadow = true;
  sun.shadow.mapSize.setScalar(small ? 1024 : 2048);
  Object.assign(sun.shadow.camera, { left: -4, right: 4, top: 4.5, bottom: -2, near: 1, far: 26 });
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.012;
  sun.shadow.radius = 3;
  const moon = new THREE.DirectionalLight(0x8fa6d8, 0);
  moon.position.set(-5, 4, -5);
  const torch = new THREE.SpotLight(0xffe2b0, 0, 14, 0.3, 0.85, 1.4);
  torch.castShadow = true;
  torch.shadow.mapSize.setScalar(small ? 512 : 1024);
  torch.shadow.bias = -0.0008;
  torch.shadow.camera.near = 0.3;
  const lamp = new THREE.SpotLight(0xffc27c, 0, 16, 0.92, 0.8, 1.25);
  lamp.castShadow = true;
  lamp.shadow.mapSize.setScalar(small ? 512 : 1024);
  lamp.shadow.bias = -0.0006;
  lamp.shadow.radius = 4;
  scene.add(ambient, sun, sun.target, moon, torch, torch.target, lamp, lamp.target);

  /* The ground */
  const { soil: soilMap, "soil-relief": soilBump, tar } = pictures;
  soilMap.repeat.set(26, 26);
  soilBump.repeat.set(26, 26);
  const lumps = clouds(2, 6, 4);
  const heightAt = (x: number, z: number) => (lumps(x / 9 + 0.5, z / 9 + 0.5) - 0.5) * 0.22 * smooth(Math.hypot(x, z), 0.35, 2.4) * (1 - smooth(x, 1.9, 2.5));
  const groundShape = new THREE.PlaneGeometry(52, 52, small ? 130 : 260, small ? 130 : 260).rotateX(-Math.PI / 2);
  const spots = groundShape.attributes.position;
  for (let i = 0; i < spots.count; i++) spots.setY(i, heightAt(spots.getX(i), spots.getZ(i)));
  groundShape.computeVertexNormals();
  const ground = new THREE.Mesh(groundShape, new THREE.MeshStandardMaterial({ map: soilMap, bumpMap: soilBump, bumpScale: 5, roughness: 1 }));
  ground.receiveShadow = true;
  const far = new THREE.Mesh(new THREE.PlaneGeometry(400, 400).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ color: 0x6b5138, roughness: 1 }));
  far.position.y = -0.2;
  scene.add(ground, far);

  tar.repeat.set(3, 60);
  const roadShape = new THREE.PlaneGeometry(6.4, 160, 24, 900).rotateX(-Math.PI / 2);
  const edges = roadShape.attributes.position;
  for (let i = 0; i < edges.count; i++) {
    const x = edges.getX(i);
    if (x < -3.1) edges.setX(i, x + (lumps(0.1, edges.getZ(i) / 3) - 0.5) * 0.34);
    edges.setY(i, 0.035 - (x / 3.2) ** 2 * 0.03 - (x < -3.1 ? 0.05 : 0));
  }
  roadShape.computeVertexNormals();
  const road = new THREE.Mesh(roadShape, new THREE.MeshStandardMaterial({ map: tar, bumpMap: tar, bumpScale: 1.6, roughness: 0.82 }));
  road.position.set(5.6, 0, -60);
  road.receiveShadow = true;
  scene.add(road);
  const lineShape = new THREE.PlaneGeometry(0.11, 2.6).rotateX(-Math.PI / 2);
  const lines = new THREE.InstancedMesh(lineShape, new THREE.MeshStandardMaterial({ color: 0xb9b6a8, roughness: 0.9 }), 26);
  const at = new THREE.Object3D();
  for (let i = 0; i < 26; i++) {
    at.position.set(5.6, 0.042, 3 - i * 5.2);
    at.updateMatrix();
    lines.setMatrixAt(i, at.matrix);
  }
  scene.add(lines);

  /* Pebbles */
  const pebbleShape = new THREE.SphereGeometry(1, 11, 8);
  const corners = pebbleShape.attributes.position;
  const bent = clouds(61, 4, 2);
  for (let i = 0; i < corners.count; i++) {
    const [x, y, z] = [corners.getX(i), corners.getY(i), corners.getZ(i)];
    const k = 0.62 + bent(x * 0.35 + 0.5 + y * 0.12, z * 0.35 + y * 0.2 + 0.5) * 0.76;
    corners.setXYZ(i, x * k, y * k * 0.62, z * k);
  }
  pebbleShape.computeVertexNormals();
  const pebbleCount = small ? 900 : 2600;
  const pebbles = new THREE.InstancedMesh(pebbleShape, new THREE.MeshStandardMaterial({ roughness: 0.95, bumpMap: soilBump, bumpScale: 2 }), pebbleCount);
  const shade = new THREE.Color();
  for (let i = 0; i < pebbleCount; i++) {
    const near = roll() < 0.6;
    const x = near ? (roll() - 0.5) * 4.4 : -9 + roll() * 11;
    const z = near ? (roll() - 0.4) * 3.4 : -12 + roll() * 14;
    const size = 0.005 + roll() ** 7 * 0.05;
    at.position.set(x, heightAt(x, z) + size * 0.2, z);
    at.rotation.set(roll(), roll() * 6, roll());
    at.scale.set(size * (0.8 + roll() * 0.6), size, size);
    at.updateMatrix();
    if (Math.abs(x) < 0.5 && Math.abs(z) < 0.3) at.matrix.makeScale(0, 0, 0);
    pebbles.setMatrixAt(i, at.matrix);
    pebbles.setColorAt(i, shade.setHSL(0.07 + roll() * 0.03, 0.1 + roll() * 0.16, 0.15 + roll() * 0.2));
  }
  pebbles.castShadow = pebbles.receiveShadow = true;
  scene.add(pebbles);

  /* Dry grass */
  const blade = new THREE.PlaneGeometry(1, 1, 1, 4).translate(0, 0.5, 0);
  const tips = blade.attributes.position;
  for (let i = 0; i < tips.count; i++) {
    const y = tips.getY(i);
    tips.setXYZ(i, tips.getX(i) * (1 - y * 0.92), y, y * y * 0.42);
  }
  blade.computeVertexNormals();
  const bladeCount = small ? 4200 : 15000;
  const grassLook = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.9 });
  extend("grass", grassLook, { uTime: time }, (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nuniform float uTime;")
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        vec3 root = instanceMatrix[3].xyz;
        float gust = sin(uTime * 1.3 + root.x * 1.1 + root.z * .7) * .6 + sin(uTime * 3.1 + root.x * 5.) * .25;
        transformed.z += gust * position.y * position.y * .22;`
      );
  });
  const grass = new THREE.InstancedMesh(blade, grassLook, bladeCount);
  const closeEyes = KEYS.filter((k) => k.eye[2] < 3).flatMap((k) => [k.eye, k.eye.map((n) => n * 1.32)]);
  let tuft = { x: 0, z: 0, tall: 0.2, dry: 0.5 };
  for (let i = 0; i < bladeCount; i++) {
    if (i % 26 === 0) {
      const kind = roll();
      if (kind < 0.13) {
        // Around the foot of the stone and of the lamp, where nobody cuts it.
        const a = roll() * Math.PI * 2;
        const foot = roll() < 0.75;
        tuft = { x: (foot ? 0 : LAMP.x) + Math.cos(a) * (foot ? 0.52 : 0.16), z: (foot ? 0 : LAMP.z) + Math.sin(a) * (foot ? 0.31 : 0.16), tall: 0.08 + roll() * 0.15, dry: roll() };
      } else {
        const z = 1.9 - roll() ** 1.5 * 20;
        tuft = { x: 1.7 - roll() ** 0.8 * (5 + Math.max(0, -z) * 0.9), z, tall: 0.1 + roll() * 0.3, dry: roll() };
        if (Math.abs(tuft.x) < 0.62 && tuft.z > -0.1) tuft.tall *= 0.35;
      }
    }
    const x = tuft.x + (roll() - 0.5) * 0.16;
    const z = tuft.z + (roll() - 0.5) * 0.16;
    at.position.set(x, heightAt(x, z) - 0.01, z);
    at.rotation.set(0, roll() * 6.3, 0);
    const tall = tuft.tall * (0.5 + roll() * 0.8);
    at.scale.set(0.005 + roll() * 0.007, tall, tall);
    at.updateMatrix();
    // Nothing grows through the stone, and no blade stands right before the camera.
    const near = Math.min(...closeEyes.map((e) => Math.hypot(e[0] - x, e[2] - z)));
    if ((Math.abs(x) < 0.45 && Math.abs(z) < 0.24) || near < 1.15) at.matrix.makeScale(0, 0, 0);
    grass.setMatrixAt(i, at.matrix);
    grass.setColorAt(i, shade.setHSL(lerp(0.19, 0.115, tuft.dry), lerp(0.36, 0.42, roll()), lerp(0.2, 0.46, roll() * 0.6 + tuft.dry * 0.4)));
  }
  grass.castShadow = grass.receiveShadow = true;
  scene.add(grass);

  /* Trees and lights far away */
  const trees = [[-36, 9, 0], [-62, 15, 0.37]].map(([z, tall, turn]) => {
    const cut = pictures.trees.clone();
    cut.offset.x = turn;
    const row = new THREE.Mesh(new THREE.PlaneGeometry(150, tall), new THREE.MeshLambertMaterial({ color: 0x2c3018, alphaMap: cut, transparent: true, depthWrite: false }));
    row.position.set(-14, tall / 2 - 0.4, z);
    scene.add(row);
    return row;
  });

  const spark = glow();
  const village = new THREE.BufferGeometry();
  village.setAttribute("position", new THREE.Float32BufferAttribute(Array.from({ length: 34 }, () => [-52 + roll() * 70, 0.6 + roll() * 2.2, -33 + roll() * 2]).flat(), 3));
  const windows = new THREE.Points(village, new THREE.PointsMaterial({ map: spark, color: 0xffb867, size: 1.1, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false }));
  scene.add(windows);

  /* The stone */
  const stone = new THREE.Group();
  const outline = new THREE.Shape();
  outline.moveTo(-W / 2, 0);
  outline.lineTo(-W / 2, 1 - W / 2);
  outline.absarc(0, 1 - W / 2, W / 2, Math.PI, 0, true);
  outline.lineTo(W / 2, 0);
  const bevel = 0.022;
  const slab = new THREE.ExtrudeGeometry(outline, { depth: DEPTH - bevel * 2, bevelEnabled: true, bevelSize: bevel, bevelThickness: bevel, bevelOffset: -bevel, bevelSegments: 5, curveSegments: 48 });
  slab.translate(0, 0, -DEPTH / 2 + bevel);
  const place = slab.attributes.position;
  const facing = slab.attributes.normal;
  for (let i = 0; i < place.count; i++) {
    const side = Math.abs(facing.getZ(i)) < 0.5;
    slab.attributes.uv.setXY(i, side ? 0.5 + place.getZ(i) / W : 0.5 + place.getX(i) / W, place.getY(i));
  }
  const capLook = { uCap: { value: pictures["stone-cap"] }, uBefore: { value: new THREE.Color("#0c0b0a") }, uAfter: { value: new THREE.Color("#0c0b0a") }, uWipe: { value: 1 } };
  const stoneLook = new THREE.MeshStandardMaterial({ map: pictures.stone, bumpMap: pictures["stone-relief"], bumpScale: 2.4, roughness: 0.88 });
  extend("stone", stoneLook, capLook, (shader) => {
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>\nuniform sampler2D uCap; uniform vec3 uBefore, uAfter;${BRUSH}`)
      .replace(
        "#include <map_fragment>",
        `#include <map_fragment>
        vec3 capPaint = mix(uBefore, uAfter, brushAt(vMapUv));
        diffuseColor.rgb = mix(diffuseColor.rgb, capPaint + diffuseColor.rgb * .035, texture2D(uCap, vMapUv).r);`
      );
  });
  const body = new THREE.Mesh(slab, stoneLook);
  body.position.y = 0.05;
  const foot = new THREE.Mesh(new THREE.BoxGeometry(0.86, 0.14, 0.46, 1, 1, 1), new THREE.MeshStandardMaterial({ color: 0xb4ad9c, bumpMap: soilBump, bumpScale: 3, roughness: 1 }));
  foot.position.y = 0.0;
  for (const part of [body, foot]) part.castShadow = part.receiveShadow = true;
  stone.add(body, foot);
  stone.rotation.set(-0.012, -0.16, 0.018); // Nobody ever set one perfectly straight.
  scene.add(stone);

  const sign = (text: THREE.Texture | null, wipe: THREE.IUniform, coming: boolean) => {
    const look = new THREE.MeshStandardMaterial({ map: text, transparent: true, roughness: 0.75, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 });
    extend(coming ? "new" : "old", look, { uWipe: wipe }, (shader) => {
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", `#include <common>${BRUSH}`)
        .replace("#include <map_fragment>", `#include <map_fragment>\ndiffuseColor.a *= ${coming ? "brushAt(vMapUv)" : "1. - brushAt(vMapUv)"};`);
    });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(W, 1), look);
    mesh.position.set(0, 0.55, DEPTH / 2 + 0.0015);
    mesh.receiveShadow = true;
    stone.add(mesh);
    return look;
  };
  const font = (size: number) => `400 ${size}px Yatra, Anek, sans-serif`;
  const always = { value: 1 };
  const nameText = () =>
    letters(pictures["stone-wear"], (c, w, h) => {
      c.fillStyle = "#ece8da";
      c.textAlign = "center";
      c.font = font(118);
      c.fillText(words.place, w / 2, h * 0.232);
    });
  const nameLook = sign(nameText(), always, true);
  const faces = new Map<string, THREE.Texture>();
  const face = (n: number | "done") => {
    const key = String(n);
    let made = faces.get(key);
    if (!made) {
      made = letters(pictures["stone-wear"], (c, w, h) => {
        c.fillStyle = c.strokeStyle = "#12100e";
        c.textAlign = "center";
        if (n === "done") {
          c.lineWidth = 64;
          c.lineCap = "butt";
          c.lineJoin = "miter";
          c.beginPath();
          c.moveTo(w * 0.24, h * 0.56);
          c.lineTo(w * 0.42, h * 0.68);
          c.lineTo(w * 0.77, h * 0.41);
          c.stroke();
          return;
        }
        c.font = font(430);
        c.fillText(String(n), w / 2, h * 0.665);
        c.font = font(112);
        c.fillText(n === 1 ? words.one : words.many, w / 2, h * 0.815);
      });
      faces.set(key, made);
    }
    return made;
  };
  const wipe = { value: 1 };
  let shown: number | "done" = 5;
  const oldFace = sign(face(5), wipe, false);
  const newFace = sign(face(5), wipe, true);
  /** The same stone in another language. */
  const say = (next: Lettering) => {
    words = next;
    nameLook.map?.dispose();
    nameLook.map = nameText();
    faces.forEach((t) => t.dispose());
    faces.clear();
    oldFace.map = newFace.map = face(shown);
  };
  const paintNumber = (n: number | "done") => {
    if (n === shown) return;
    oldFace.map = face(shown);
    newFace.map = face(n);
    shown = n;
    wipe.value = 0;
  };
  const paintCap = (hex: string) => {
    other.set(hex);
    if (capLook.uAfter.value.equals(other)) return;
    capLook.uBefore.value.copy(capLook.uAfter.value);
    capLook.uAfter.value.copy(other);
    capLook.uWipe.value = 0;
  };

  /* The lamps along the road. The first one is ours. */
  const steel = new THREE.MeshStandardMaterial({ color: 0x74736c, roughness: 0.6, metalness: 0.55, bumpMap: soilBump, bumpScale: 0.6 });
  const makeLamp = () => {
    const g = new THREE.Group();
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.062, LAMP.tall, 16).translate(0, LAMP.tall / 2, 0), steel);
    const curve = new THREE.QuadraticBezierCurve3(new THREE.Vector3(0, LAMP.tall - 0.03, 0), new THREE.Vector3(-0.05, LAMP.tall + 0.32, 0.12), new THREE.Vector3(-0.72, LAMP.tall + 0.36, 0.52));
    const arm = new THREE.Mesh(new THREE.TubeGeometry(curve, 16, 0.026, 10), steel);
    const head = new THREE.Group();
    head.position.set(-0.84, LAMP.tall + 0.35, 0.59);
    head.rotation.y = Math.atan2(-0.72, 0.52) + Math.PI / 2;
    const hood = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2).scale(0.27, 0.1, 0.125), steel);
    const bulbLook = new THREE.MeshBasicMaterial({ color: 0x1a1917 });
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(1, 20, 10, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2).scale(0.23, 0.05, 0.1), bulbLook);
    head.add(hood, bulb);
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: spark, color: 0xffb060, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false }));
    halo.scale.setScalar(2.2);
    halo.position.copy(head.position).y -= 0.05;
    g.add(pole, arm, head, halo);
    for (const part of [pole, arm, hood]) part.castShadow = true;
    g.position.set(LAMP.x, 0, LAMP.z);
    scene.add(g);
    return { g, bulbLook, halo };
  };
  const ours = makeLamp();
  const others = Array.from({ length: small ? 4 : 6 }, (_, i) => {
    const one = makeLamp();
    one.g.position.z = LAMP.z - 13 * (i + 1);
    const pool = new THREE.Mesh(new THREE.PlaneGeometry(9, 9).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ map: spark, color: 0xb06a28, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
    pool.position.set(LAMP.x + 0.4, 0.09, one.g.position.z + 0.6);
    scene.add(pool);
    return { ...one, pool };
  });
  const headAt = new THREE.Vector3(LAMP.x - 0.84, LAMP.tall + 0.28, LAMP.z + 0.59);
  lamp.position.copy(headAt).z += 0.75; // A little in front of its glass, or the painted face stays dark.
  lamp.target.position.set(0.18, 0, 0.35);

  const beam = new THREE.Mesh(
    new THREE.CylinderGeometry(0.12, 2.5, LAMP.tall + 0.2, 48, 1, true).translate(0, -(LAMP.tall + 0.2) / 2, 0),
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: { power: { value: 0 }, uTime: time },
      vertexShader: "varying vec2 vUv; varying vec3 n; varying vec3 v; void main(){ vUv = uv; vec4 p = modelViewMatrix * vec4(position,1.); n = normalMatrix * normal; v = -p.xyz; gl_Position = projectionMatrix * p; }",
      fragmentShader: "varying vec2 vUv; varying vec3 n; varying vec3 v; uniform float power; void main(){ float f = abs(dot(normalize(n), normalize(v))); gl_FragColor = vec4(vec3(1., .66, .32) * pow(f, 2.6) * pow(vUv.y, 2.2) * power, 1.); }",
    })
  );
  beam.position.copy(headAt);
  scene.add(beam);

  /* The ladder of the person who came. */
  const ladder = new THREE.Group();
  const wood = new THREE.MeshStandardMaterial({ color: 0x9a7440, roughness: 0.8, bumpMap: soilBump, bumpScale: 1 });
  for (const x of [-0.17, 0.17]) ladder.add(new THREE.Mesh(new THREE.BoxGeometry(0.045, 3.9, 0.028).translate(x, 1.95, 0), wood));
  for (let i = 0; i < 12; i++) ladder.add(new THREE.Mesh(new THREE.CylinderGeometry(0.014, 0.014, 0.34, 8).rotateZ(Math.PI / 2).translate(0, 0.28 + i * 0.31, 0), wood));
  ladder.traverse((part) => (part.castShadow = true));
  ladder.position.set(LAMP.x - 0.35, 0, LAMP.z + 0.95);
  ladder.rotation.set(-0.23, 0.32, 0, "YXZ");
  scene.add(ladder);

  /* The helmet is left on the stone while the work goes on. */
  const helmet = new THREE.Group();
  const shell = new THREE.MeshStandardMaterial({ color: 0xf0a800, roughness: 0.38 });
  const dome = new THREE.SphereGeometry(1, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2);
  helmet.add(
    new THREE.Mesh(dome.clone().scale(0.115, 0.1, 0.14), shell),
    new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 0.09, 32).scale(0.135, 0.1, 0.172).translate(0, 0.004, 0.012), shell),
    ...[-0.045, 0, 0.045].map((x) => new THREE.Mesh(dome.clone().scale(0.011, 0.108 - Math.abs(x) * 0.12, 0.146).translate(x, 0, 0), shell))
  );
  helmet.traverse((part) => (part.castShadow = part.receiveShadow = true));
  helmet.position.set(0.03, 1.045, 0);
  helmet.rotation.set(0.1, 0.75, -0.09);
  stone.add(helmet);

  /* Moths under the lamp, dust in the torch. */
  const mothCount = 26;
  const mothSpots = new Float32Array(mothCount * 3);
  const moths = new THREE.Points(new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(mothSpots, 3)), new THREE.PointsMaterial({ map: spark, color: 0xffd9a0, size: 0.075, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false }));
  moths.frustumCulled = false;
  scene.add(moths);

  const eye = new THREE.Vector3();
  const look = new THREE.Vector3();
  const hand = new THREE.Vector2(0.18, 0.05);
  const toHand = new THREE.Vector2(0.18, 0.05);
  const ray = new THREE.Raycaster();
  const wall = new THREE.Plane(new THREE.Vector3(0, 0, 1), -0.15);
  const spot = new THREE.Vector3(0, 0.6, 0.15);
  let size = { w: 1, h: 1 };
  let power = 0;

  /** Draws one picture. `lit` is whether our lamp works. */
  const draw = (seconds: number, dt: number, trip: number, options: { lit: boolean; torch: boolean; hasHand: boolean }) => {
    time.value = seconds;
    const shot: Shot = shotAt(trip, size.w / size.h);
    const day = sunAt(shot.hour);
    const strength = skyAt(day.y);
    const night = 1 - smooth(day.y, -0.12, 0.12);

    ambient.color.copy(zenith).lerp(other.set("#ffffff"), 0.45);
    ambient.groundColor.set("#7a5a3c");
    ambient.intensity = strength * 1.1;
    fog.color.copy(fogged);
    fog.density = lerp(0.016, 0.03, night);
    skyLook.stars.value = night;
    skyLook.warm.value = smooth(day.y, -0.25, 0.02) * (1 - smooth(day.y, 0.1, 0.5));
    skyLook.sun.value.set(day.x, day.y, day.z);
    sun.position.set(day.x * 12, Math.max(day.y, 0.02) * 12, day.z * 12);
    sun.intensity = smooth(day.y, -0.01, 0.2) * 6;
    sun.color.set("#ff9a4d").lerp(other.set("#fff1dc"), smooth(day.y, 0.03, 0.5));
    sun.shadow.autoUpdate = sun.intensity > 0;
    moon.intensity = night * (0.55 + 2.2 * smooth(trip, 0.4, 1)); // Between two days nobody holds a torch.
    for (const row of trees) row.material.color.set("#3b421f").multiplyScalar(lerp(0.85, 0.5, night));
    windows.material.opacity = night * 0.9;

    /* The torch: a real light, held a little to the right of the eye. */
    const held = options.torch ? night * (1 - smooth(trip, 0.25, 0.8)) : 0;
    if (!options.hasHand) toHand.set(shot.at[0] * 2 - 1 + Math.sin(seconds * 0.55) * 0.16, 1 - shot.at[1] * 2 + 0.12 + Math.sin(seconds * 0.83) * 0.14);
    hand.lerp(toHand, 1 - Math.exp(-dt * 7));

    /* Lamps */
    const wanted = options.lit ? night : 0;
    power += (wanted - power) * (1 - Math.exp(-dt * 5));
    const faulty = options.lit ? 1 : 0;
    const blink = faulty ? 1 : night * (Math.sin(seconds * 2.1) + Math.sin(seconds * 5.7) > 1.72 ? 0.14 * (0.5 + 0.5 * Math.sin(seconds * 70)) : 0);
    const glowNow = Math.max(power, faulty ? 0 : blink);
    lamp.intensity = glowNow * 78;
    lamp.shadow.autoUpdate = lamp.intensity > 0;
    ours.bulbLook.color.setRGB(0.04 + glowNow * 2.6, 0.04 + glowNow * 1.9, 0.035 + glowNow * 1.05);
    ours.halo.material.opacity = glowNow * 0.85;
    beam.material.uniforms.power.value = glowNow * 0.2;
    moths.visible = glowNow > 0.3;
    for (const { bulbLook, halo, pool } of others) {
      bulbLook.color.setRGB(0.2 + night * 2.6, 0.2 + night * 1.8, 0.18 + night * 0.9);
      halo.material.opacity = night * 0.9;
      pool.material.opacity = night * 0.32;
    }
    if (moths.visible) {
      for (let i = 0; i < mothCount; i++) {
        const a = seconds * (0.9 + (i % 7) * 0.24) + i * 2.4;
        const r = 0.12 + ((i * 37) % 11) * 0.045;
        mothSpots[i * 3] = headAt.x + Math.cos(a) * r + Math.sin(a * 3.7) * 0.05;
        mothSpots[i * 3 + 1] = headAt.y - 0.12 - ((i * 13) % 17) * 0.035 + Math.sin(a * 2.3) * 0.08;
        mothSpots[i * 3 + 2] = headAt.z + Math.sin(a) * r;
      }
      moths.geometry.attributes.position.needsUpdate = true;
    }

    ladder.visible = helmet.visible = shot.ladder;
    if (wipe.value < 1) wipe.value = Math.min(1, wipe.value + dt / 0.75);
    if (capLook.uWipe.value < 1) capLook.uWipe.value = Math.min(1, capLook.uWipe.value + dt / 0.9);

    /* The camera, with the smallest breath of a person standing there. */
    eye.set(...shot.eye);
    look.set(...shot.look);
    eye.x += hand.x * 0.07 * (options.hasHand ? 1 : 0.3) + Math.sin(seconds * 0.4) * 0.006;
    eye.y += hand.y * 0.03 + Math.sin(seconds * 0.6) * 0.005;
    camera.position.copy(eye);
    camera.lookAt(look);
    camera.fov = shot.fov;
    camera.setViewOffset(size.w, size.h, (0.5 - shot.at[0]) * size.w, (0.5 - shot.at[1]) * size.h, size.w, size.h);
    camera.updateMatrixWorld();

    if (held > 0.01) {
      ray.setFromCamera(hand, camera);
      if (ray.ray.intersectPlane(wall, spot)) spot.set(THREE.MathUtils.clamp(spot.x, -4, 3), THREE.MathUtils.clamp(spot.y, -0.2, 3), 0.15);
      torch.position.set(eye.x + 0.35, eye.y + 0.25, eye.z + 0.1);
      torch.target.position.copy(spot);
    }
    torch.intensity = held * 17;
    torch.shadow.autoUpdate = held > 0.01;

    renderer.render(scene, camera);
  };

  return {
    draw,
    say,
    paintNumber,
    paintCap,
    point: (x: number, y: number) => toHand.set(x, y),
    resize: (w: number, h: number, ratio: number) => {
      size = { w, h };
      renderer.setPixelRatio(ratio);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
    },
    dispose: () => {
      scene.traverse((part) => {
        const mesh = part as THREE.Mesh;
        mesh.geometry?.dispose();
        for (const material of [mesh.material].flat()) material?.dispose();
      });
      faces.forEach((t) => t.dispose());
      renderer.dispose();
    },
  };
}
