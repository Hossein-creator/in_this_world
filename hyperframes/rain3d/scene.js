// 3D-Welt für "In this town, every lie makes it rain" – three.js-Port von tools/render3d.py.
// Koordinaten wie in Blender (Z oben): alles hängt in `W`, das um -90° um X gedreht ist.
import * as THREE from "three";
import { RoundedBoxGeometry } from "./lib/RoundedBoxGeometry.js";
import { EffectComposer } from "./lib/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "./lib/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "./lib/jsm/postprocessing/UnrealBloomPass.js";
import { GTAOPass } from "./lib/jsm/postprocessing/GTAOPass.js";
import { ShaderPass } from "./lib/jsm/postprocessing/ShaderPass.js";
import { OutputPass } from "./lib/jsm/postprocessing/OutputPass.js";
import { RoomEnvironment } from "./lib/jsm/environments/RoomEnvironment.js";

const SEGS = window.SEGS;
const PI = Math.PI;
const WIDTH = 720, HEIGHT = 1280;

// ---------------------------------------------------------------- Renderer
const renderer = new THREE.WebGLRenderer({ canvas: document.getElementById("gl"), antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(WIDTH, HEIGHT, false);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.25;
const scene = new THREE.Scene();
scene.fog = new THREE.Fog(0xb0c8e8, 40, 140);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.35;
const W = new THREE.Group(); W.rotation.x = -PI / 2; scene.add(W);
const cam = new THREE.PerspectiveCamera(40, WIDTH / HEIGHT, 0.1, 600);
const toThree = (v) => new THREE.Vector3(v[0], v[2], -v[1]);

// Himmel: Verlauf als Hintergrund-Textur
const skyCanvas = document.createElement("canvas"); skyCanvas.width = 2; skyCanvas.height = 256;
const skyTex = new THREE.CanvasTexture(skyCanvas); skyTex.colorSpace = THREE.SRGBColorSpace;
scene.background = skyTex;
let skyKey = "";
function setSky(low, high) {
  const key = low.map(Math.round).join() + high.map(Math.round).join();
  if (key === skyKey) return; skyKey = key;
  const g = skyCanvas.getContext("2d"); const gr = g.createLinearGradient(0, 0, 0, 256);
  gr.addColorStop(0, `rgb(${high.join(",")})`); gr.addColorStop(1, `rgb(${low.join(",")})`);
  g.fillStyle = gr; g.fillRect(0, 0, 2, 256); skyTex.needsUpdate = true;
}

const hemi = new THREE.HemisphereLight(0xffffff, 0x556644, 1.0); scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffffff, 2.5); sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096); sun.shadow.bias = -0.0005; sun.shadow.normalBias = 0.03;
Object.assign(sun.shadow.camera, { left: -22, right: 22, top: 22, bottom: -22, near: 1, far: 120 });
scene.add(sun); scene.add(sun.target);
const boltLight = new THREE.PointLight(0xc8d8ff, 0, 60, 1.2); scene.add(boltLight);

// ---------------------------------------------------------------- Post-Processing
const rt = new THREE.WebGLRenderTarget(WIDTH, HEIGHT, { type: THREE.HalfFloatType, samples: 4 });
const composer = new EffectComposer(renderer, rt);
composer.setPixelRatio(1); composer.setSize(WIDTH, HEIGHT);
composer.addPass(new RenderPass(scene, cam));
const gtao = new GTAOPass(scene, cam, WIDTH, HEIGHT);
gtao.updateGtaoMaterial({ radius: 0.9, distanceExponent: 1.5, thickness: 1.5, scale: 1.2, samples: 12 });
gtao.blendIntensity = 0.85;
composer.addPass(gtao);
const bloom = new UnrealBloomPass(new THREE.Vector2(WIDTH / 2, HEIGHT / 2), 0.5, 0.55, 1.0);
composer.addPass(bloom);
composer.addPass(new OutputPass());
const grade = new ShaderPass({
  uniforms: { tDiffuse: { value: null }, time: { value: 0 }, flash: { value: 0 }, whoosh: { value: 0 }, ca: { value: 0 },
    sat: { value: 1.15 }, contrast: { value: 1.08 }, vig: { value: 0.35 }, tint: { value: new THREE.Vector3(1, 1, 1) } },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform float time, flash, whoosh, ca, sat, contrast, vig; uniform vec3 tint;
    varying vec2 vUv;
    float hash(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233)) + time * 37.17) * 43758.5453); }
    void main(){
      vec2 c = vUv - 0.5;
      vec3 col;
      if (whoosh + ca > 0.002) {
        col = vec3(0.0);
        float k = ca * 0.012 + whoosh * 0.006;
        for (int i = 0; i < 8; i++) {
          float s = 1.0 - whoosh * 0.09 * float(i) / 7.0;
          col.r += texture2D(tDiffuse, 0.5 + c * s * (1.0 + k)).r;
          col.g += texture2D(tDiffuse, 0.5 + c * s).g;
          col.b += texture2D(tDiffuse, 0.5 + c * s * (1.0 - k)).b;
        }
        col /= 8.0;
      } else col = texture2D(tDiffuse, vUv).rgb;
      float l = dot(col, vec3(0.299, 0.587, 0.114));
      col = mix(vec3(l), col, sat) * tint;
      col = (col - 0.5) * contrast + 0.5;
      col += flash * vec3(0.55, 0.6, 0.7);
      float v = smoothstep(0.85, 0.25, length(c * vec2(0.85, 1.0)));
      col *= mix(1.0 - vig, 1.0, v);
      col += (hash(vUv * 731.0) - 0.5) * 0.045;
      gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
    }`,
});
composer.addPass(grade);
// Wörter mit Betonung -> Kamera-"Punch"
const PUNCH = [...document.querySelectorAll(".cap.big")].map((d) => +d.dataset.start);

// ---------------------------------------------------------------- Helfer
let seed = 3;
const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
const uni = (a, b) => a + (b - a) * rnd();
const col = (c) => new THREE.Color(`rgb(${c[0]},${c[1]},${c[2]})`);
const MATS = new Map();
function mat(c, rough = 0.6, emit = 0, flat = false) {
  const k = c.join() + rough + emit + flat;
  if (!MATS.has(k)) {
    const m = new THREE.MeshStandardMaterial({ color: col(c), roughness: rough, metalness: 0, flatShading: flat });
    if (emit) { m.emissive = col(c); m.emissiveIntensity = emit; }
    MATS.set(k, m);
  }
  return MATS.get(k);
}
function add(mesh, parent, loc, rot) {
  mesh.rotation.order = "ZYX";
  if (loc) mesh.position.set(...loc);
  if (rot) mesh.rotation.set(...rot);
  mesh.castShadow = true; mesh.receiveShadow = true;
  (parent || W).add(mesh);
  return mesh;
}
function box(d, loc, c, parent, bevel = 0, opt = {}) {
  const g = bevel ? new RoundedBoxGeometry(d[0], d[1], d[2], 2, Math.min(bevel, Math.min(...d) / 2 - 0.001)) : new THREE.BoxGeometry(...d);
  if (opt.pivotTop) g.translate(0, 0, -d[2] / 2);
  const m = c instanceof THREE.Material ? c : mat(c, opt.rough ?? 0.6, opt.emit ?? 0);
  return add(new THREE.Mesh(g, m), parent, loc);
}
function sphere(r, loc, c, parent, detail = 2, flat = false, emit = 0) {
  const m = c instanceof THREE.Material ? c : mat(c, 0.75, emit, flat);
  return add(new THREE.Mesh(new THREE.IcosahedronGeometry(r, detail), m), parent, loc);
}
function cyl(r, depth, loc, c, segs = 16, parent) {
  const g = new THREE.CylinderGeometry(r, r, depth, segs); g.rotateX(PI / 2); // Achse = Z
  return add(new THREE.Mesh(g, c instanceof THREE.Material ? c : mat(c)), parent, loc);
}
function cone(r, depth, loc, c, segs, parent, rot) {
  const g = new THREE.ConeGeometry(r, depth, segs); g.rotateX(PI / 2);
  return add(new THREE.Mesh(g, c instanceof THREE.Material ? c : mat(c, 0.45)), parent, loc, rot);
}
function prism(w, d, h, c, loc) {
  const s = new THREE.Shape(); s.moveTo(-w / 2, 0); s.lineTo(w / 2, 0); s.lineTo(0, h); s.closePath();
  const g = new THREE.ExtrudeGeometry(s, { depth: d, bevelEnabled: false });
  g.rotateX(PI / 2); g.translate(0, d / 2, 0);   // Shape-Ebene XY -> XZ, Tiefe entlang Y
  return add(new THREE.Mesh(g, mat(c, 0.7)), null, loc);
}
const group = (loc, parent) => { const g = new THREE.Group(); g.rotation.order = "ZYX"; if (loc) g.position.set(...loc); (parent || W).add(g); return g; };

const loader = new THREE.TextureLoader();
const TEX = {};
const texNames = ["face_smile", "face_big", "face_frown", "face_shock", "face_nervous", "face_crumbs", "face_angry", "board", "hall", "cookies"];
const ready = Promise.all(texNames.map((n) => new Promise((res, rej) => loader.load(`assets/${n}.png`, (t) => { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; TEX[n] = t; res(); }, undefined, rej))));

function imgPlane(w, h, loc, tex, parent, rot = [PI / 2, 0, PI], emit = 0) {
  const m = new THREE.MeshStandardMaterial({ map: tex, transparent: true, alphaTest: 0.5, roughness: 0.8 });
  if (emit) { m.emissiveMap = tex; m.emissive = new THREE.Color(1, 1, 1); m.emissiveIntensity = emit; }
  const p = add(new THREE.Mesh(new THREE.PlaneGeometry(w, h), m), parent, loc, rot);
  p.castShadow = false;
  return p;
}

// ---------------------------------------------------------------- Figur
const SKIN = [255, 204, 150];
const FACE = {};
class Char {
  constructor(loc, rotZ, shirt, pants, o = {}) {
    this.root = group(loc); this.root.rotation.z = rotZ; this.base = new THREE.Vector3(...loc);
    const r = this.root;
    this.legs = [-0.26, 0.26].map((x) => box([0.48, 0.5, 1.05], [x, 0, 1.05], pants, r, 0.04, { pivotTop: true }));
    this.torso = box([1.05, 0.55, 1.05], [0, 0, 1.58], shirt, r, 0.06);
    this.arms = [-0.76, 0.76].map((x) => box([0.44, 0.48, 1.0], [x, 0, 2.08], shirt, r, 0.04, { pivotTop: true }));
    this.arms.forEach((a) => box([0.42, 0.46, 0.25], [0, 0, -1.1], SKIN, a, 0.04));
    this.headG = group([0, 0, 2.62], r);
    box([0.95, 0.9, 0.9], [0, 0, 0], SKIN, this.headG, 0.12);
    this.face = imgPlane(0.84, 0.84, [0, -0.456, -0.02], TEX["face_" + (o.face || "smile")], this.headG, [PI / 2, 0, 0]);
    const hg = this.headG;
    if (o.hair) {
      box([1.0, 0.95, 0.3], [0, 0.02, 0.41], o.hair, hg, 0.08);
      box([1.0, 0.25, 0.55], [0, 0.38, 0.2], o.hair, hg, 0.06);
      if (o.bun) sphere(0.3, [0, 0.25, 0.63], o.hair, hg);
    }
    if (o.hat === "cap") {
      box([1.02, 0.97, 0.32], [0, 0, 0.46], [40, 110, 230], hg, 0.1);
      box([0.9, 0.5, 0.07], [0, -0.62, 0.34], [30, 85, 190], hg, 0.03);
    }
    if (o.hat === "top") {
      cyl(0.75, 0.06, [0, 0, 0.48], [25, 25, 30], 24, hg);
      cyl(0.48, 0.8, [0, 0, 0.88], [25, 25, 30], 24, hg);
      cyl(0.49, 0.14, [0, 0, 0.58], [200, 30, 40], 24, hg);
    }
    if (o.glasses) {
      for (const x of [-0.2, 0.2]) {
        const t = new THREE.Mesh(new THREE.TorusGeometry(0.15, 0.025, 8, 24), mat([20, 20, 20]));
        add(t, hg, [x, -0.48, 0.08], [PI / 2, 0, 0]);
      }
    }
    this.umb = null;
    if (o.umbrella) {
      this.umb = group([-0.45, 0, 0], this.arms[1]);
      cyl(0.04, 2.3, [0, 0, 0.4], [60, 60, 60], 8, this.umb);
      cone(1.5, 0.7, [0, 0, 1.75], o.umbrella, 10, this.umb);
    }
    this.seed = o.seed || 0;
  }
  setFace(e) { this.face.material.map = TEX["face_" + e]; }
  anim(T, { walk = 0, armsUp = false } = {}) {
    const s = this.seed, ph = T * 7 + s;
    this.root.position.set(this.base.x, this.base.y, this.base.z + Math.abs(Math.sin(T * 3 + s)) * 0.05);
    const sw = Math.sin(ph) * 0.6 * walk;
    this.legs[0].rotation.x = sw; this.legs[1].rotation.x = -sw;
    if (armsUp) {
      this.arms.forEach((a, i) => a.rotation.set(0, (2.6 + 0.15 * Math.sin(T * 8 + i)) * (i ? 1 : -1), 0));
    } else {
      this.arms[0].rotation.set(-sw * 0.8 + 0.05 * Math.sin(T * 2 + s), 0, 0);
      this.arms[1].rotation.set(this.umb ? 0.25 : sw * 0.8 + 0.05 * Math.sin(T * 2.3 + s), 0, 0);
    }
    this.headG.rotation.set(0, 0.05 * Math.sin(T * 1.7 + s), 0.08 * Math.sin(T * 1.1 + s));
  }
  head() { const v = new THREE.Vector3(); this.headG.getWorldPosition(v); return [v.x, -v.z, v.y]; } // zurück in Z-oben
}

// ---------------------------------------------------------------- Wolken, Regen, Blitz
const dropMat = new THREE.MeshStandardMaterial({ color: col([170, 205, 255]), roughness: 0.1, emissive: col([120, 170, 255]), emissiveIntensity: 0.35, transparent: true, opacity: 0.55, depthWrite: false });
class RainCloud {
  constructor(n = 34, c = [150, 155, 172]) {
    this.root = group([0, 0, -100]);
    const top = mat(c, 1.0, c[0] > 100 ? 0.3 : 0.1), bot = mat(c.map((v) => v * 0.62), 1.0, 0.05);
    this.puffs = [];
    for (const [x, y, z, r] of [[-0.9, 0, 0, 0.7], [-0.2, 0.1, 0.3, 0.95], [0.7, 0, 0.15, 0.8], [1.3, 0.1, -0.1, 0.55], [0.1, -0.2, -0.2, 0.75], [-1.4, 0.05, -0.15, 0.5],
      [-0.5, 0.35, 0.45, 0.6], [0.4, 0.3, 0.55, 0.65], [1.0, -0.25, 0.25, 0.5], [-1.1, -0.25, 0.2, 0.45], [-0.4, -0.15, -0.35, 0.6], [0.8, 0.15, -0.3, 0.55]]) {
      const p = sphere(r, [x, y, z], z < -0.05 ? bot : top, this.root, 3);
      p.castShadow = false; this.puffs.push([p, r, rnd() * 6]);
    }
    this.drops = []; this.off = [];
    for (let i = 0; i < n; i++) {
      const d = box([0.018, 0.018, 0.5], [0, 0, -100], dropMat); d.castShadow = false; d.userData.noAO = true;
      this.drops.push(d); this.off.push([uni(-1.3, 1.3), uni(-0.6, 0.6), rnd()]);
    }
  }
  place(pos, T, { s = 1, fall = 3.2, on = true, heavy = 1 } = {}) {
    if (!on) { this.root.position.set(0, 0, -100); this.drops.forEach((d) => d.position.set(0, 0, -100)); return; }
    this.root.position.set(...pos); this.root.scale.setScalar(s);
    this.puffs.forEach(([p, r, ph]) => p.scale.setScalar(1 + 0.07 * Math.sin(T * 2.2 + ph)));
    const act = Math.floor(this.drops.length * Math.min(1, heavy));
    this.drops.forEach((d, i) => {
      if (i >= act) { d.position.set(0, 0, -100); return; }
      const [ox, oy, ph] = this.off[i];
      const k = (T * 2.2 * (1 + ph * 0.3) + ph) % 1;
      d.position.set(pos[0] + ox * s, pos[1] + oy * s, pos[2] - 0.4 * s - k * fall * s);
      d.scale.set(s ** 0.3, s ** 0.3, s ** 0.5);
    });
  }
}
function bolt(sd, start, length) {
  let st = sd * 7919;
  const r = () => { st = (st * 1103515245 + 12345) % 2147483648; return st / 2147483648; };
  const pts = [new THREE.Vector3(...start)];
  while (start[2] - pts[pts.length - 1].z < length) {
    const p = pts[pts.length - 1];
    pts.push(new THREE.Vector3(p.x + (r() * 3.2 - 1.6), p.y + (r() - 0.5), p.z - (1.4 + r() * 1.2)));
  }
  const m = new THREE.MeshBasicMaterial({ color: new THREE.Color(6, 6.5, 8), fog: false });   // HDR -> Bloom
  const o = group();
  const tube = (ps, w) => {
    const path = new THREE.CurvePath(); for (let i = 1; i < ps.length; i++) path.add(new THREE.LineCurve3(ps[i - 1], ps[i]));
    const t = add(new THREE.Mesh(new THREE.TubeGeometry(path, ps.length * 6, w, 6, false), m), o); t.castShadow = false; t.receiveShadow = false; t.userData.noAO = true;
  };
  tube(pts, 0.14);
  for (let b = 0; b < 4; b++) {               // Äste
    const k = 1 + Math.floor(r() * (pts.length - 3)); const br = [pts[k].clone()];
    const dir = r() > 0.5 ? 1 : -1, n = 2 + Math.floor(r() * 3);
    for (let j = 0; j < n; j++) { const p = br[br.length - 1]; br.push(new THREE.Vector3(p.x + dir * (0.8 + r() * 1.6), p.y + (r() - 0.5), p.z - (0.8 + r()))); }
    tube(br, 0.06);
  }
  o.visible = false; o.tip = pts[pts.length - 1];
  return o;
}

// Regenfeld um die Kamera (additiv: dunklere Farbe = schwächer)
const RAIN_N = 900, SPLASH_N = 120;
const rainMesh = new THREE.InstancedMesh(new THREE.BoxGeometry(0.012, 0.012, 0.9),
  new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false }), RAIN_N);
rainMesh.frustumCulled = false; rainMesh.userData.noAO = true; W.add(rainMesh);
const splashMesh = new THREE.InstancedMesh(new THREE.RingGeometry(0.7, 1.0, 20),
  new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }), SPLASH_N);
splashMesh.frustumCulled = false; splashMesh.userData.noAO = true; W.add(splashMesh);
const RAIN = Array.from({ length: RAIN_N }, () => [rnd(), rnd(), rnd(), 0.6 + rnd() * 0.4]);
const SPL = Array.from({ length: SPLASH_N }, () => [rnd(), rnd(), rnd()]);
const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _s = new THREE.Vector3(), _p = new THREE.Vector3(), _c = new THREE.Color();
const _e = new THREE.Euler(0, 0.18, 0);
function rainField(center, T, amt) {
  const R = 14, H = 16;
  for (let i = 0; i < RAIN_N; i++) {
    const [a, b, ph, br] = RAIN[i];
    if (amt <= 0 || i > RAIN_N * amt) { _s.set(0, 0, 0); _m.compose(_p.set(0, 0, -100), _q, _s); rainMesh.setMatrixAt(i, _m); continue; }
    const k = (T * 1.6 * (0.8 + br * 0.4) + ph) % 1;
    const z = H * (1 - k);
    _p.set(center[0] + (a - 0.5) * 2 * R + z * 0.18, center[1] + (b - 0.5) * 2 * R, z);
    _q.setFromEuler(_e); _s.set(1, 1, 1);
    _m.compose(_p, _q, _s); rainMesh.setMatrixAt(i, _m);
    rainMesh.setColorAt(i, _c.setRGB(0.35 * br, 0.42 * br, 0.55 * br));
  }
  for (let i = 0; i < SPLASH_N; i++) {
    const [a, b, ph] = SPL[i];
    const k = (T * 2.5 + ph) % 1;
    const on = amt > 0 && i < SPLASH_N * amt;
    _p.set(center[0] + (a - 0.5) * 16, center[1] + (b - 0.5) * 16, on ? 0.2 : -100);
    _s.setScalar(on ? 0.05 + k * 0.35 : 0); _q.identity();
    _m.compose(_p, _q, _s); splashMesh.setMatrixAt(i, _m);
    splashMesh.setColorAt(i, _c.setScalar(0.5 * (1 - k)));
  }
  rainMesh.instanceMatrix.needsUpdate = true; splashMesh.instanceMatrix.needsUpdate = true;
  if (rainMesh.instanceColor) rainMesh.instanceColor.needsUpdate = true;
  if (splashMesh.instanceColor) splashMesh.instanceColor.needsUpdate = true;
}

// ---------------------------------------------------------------- Welt
const WET = [], GLOW = [];
function buildTown() {
  box([400, 400, 0.1], [0, 0, -0.05], [110, 190, 95], null, 0, { rough: 0.95 });
  const road = new THREE.MeshStandardMaterial({ color: col([62, 62, 72]), roughness: 0.85 }); WET.push(road);
  box([200, 7, 0.06], [0, 7, 0], road);
  for (let x = -100; x < 100; x += 6) box([2.5, 0.22, 0.02], [x, 7, 0.04], [245, 245, 245]);
  const walk = new THREE.MeshStandardMaterial({ color: col([200, 200, 205]), roughness: 0.85 }); WET.push(walk);
  box([200, 4, 0.2], [0, 1.5, 0.05], walk);
  box([200, 4, 0.2], [0, 12.5, 0.05], walk);
  for (let x = -100; x < 100; x += 2) box([0.04, 4, 0.01], [x, 1.5, 0.155], [170, 170, 178]);
  // Straßenlaternen hinter dem Gehweg
  const pole = mat([45, 50, 60], 0.4);
  const bulb = new THREE.MeshStandardMaterial({ color: col([255, 220, 150]), emissive: col([255, 200, 120]), emissiveIntensity: 1 }); GLOW.push([bulb, 0.5, 3.2]);
  for (const lx of [-57, -39, -21, -3, 15, 33, 99]) {
    cyl(0.09, 4.6, [lx, -1.0, 2.3], pole, 10);
    box([0.1, 0.9, 0.1], [lx, -0.6, 4.55], pole);
    sphere(0.22, [lx, -0.15, 4.4], bulb, null, 2).castShadow = false;
    cone(0.32, 0.25, [lx, -0.15, 4.62], pole, 12);
  }
  const cols = [[235, 120, 110], [130, 175, 235], [250, 210, 120], [175, 135, 215], [130, 210, 170], [245, 160, 90]];
  const roofs = [[95, 70, 80], [70, 70, 95], [130, 60, 50]];
  const win = new THREE.MeshStandardMaterial({ color: col([255, 240, 190]), roughness: 0.3, emissive: col([255, 220, 150]), emissiveIntensity: 0.5 });
  GLOW.push([win, 0.35, 0.8]);
  let i = 0;
  for (let x = -60; x <= 60; x += 9, i++) {
    if (x >= 52 && x <= 88) continue;
    const hy = -6.5, h = [4.5, 5.2, 6.0][Math.floor(rnd() * 3)], c = cols[i % 6];
    box([7, 6, h], [x, hy, h / 2], c, null, 0, { rough: 0.75 });
    prism(7.6, 6.6, 2.8, roofs[i % 3], [x, hy, h]);
    box([1.3, 0.2, 2.2], [x, hy + 3.05, 1.1], [120, 80, 50]);
    for (const wx of [-2.2, 2.2]) {
      box([1.3, 0.15, 1.3], [x + wx, hy + 3.05, h - 1.6], win);
      box([1.6, 0.1, 1.6], [x + wx, hy + 3.0, h - 1.6], [255, 255, 255]);
    }
    const tx = x + 4.5;
    cyl(0.22, 2.2, [tx, -2.2, 1.1], [120, 80, 50], 8);
    sphere(1.3, [tx, -2.2, 2.9], [80, 170, 80], null, 1, true).scale.set(1, 1, 1.15);
  }
  i = 0;
  for (let x = -60; x <= 60; x += 11, i++) {
    box([7, 6, 5], [x, 21, 2.5], cols[(i + 3) % 6], null, 0, { rough: 0.75 });
    prism(7.6, 6.6, 2.6, roofs[(i + 1) % 3], [x, 21, 5]);
  }
  const wm = mat([255, 255, 255], 0.95, 0.35);
  for (const [x, z, s] of [[-30, 28, 3], [-8, 34, 4], [15, 26, 3.4], [40, 32, 4.2], [70, 28, 3.6], [95, 33, 4], [200, 30, 4], [300, 30, 4]]) {
    const e = group([x, -60, z]);
    for (const [dx, dz, r] of [[-1, 0, 1], [0, 0.4, 1.3], [1.1, 0.1, 1.05], [2, -0.1, 0.7]]) sphere(r * s, [dx * s, 0, dz * s], wm, e).castShadow = false;
  }
}
function buildHall() {
  const X = 70;
  box([22, 12, 10], [X, -9, 5], [238, 232, 218]);
  prism(24, 2, 3.5, [215, 205, 185], [X, -2.6, 10]);
  box([24, 2, 0.6], [X, -2.6, 9.7], [225, 218, 200]);
  for (let cx = -9; cx < 10; cx += 3) cyl(0.45, 9.4, [X + cx, -2.6, 4.7], [250, 250, 245], 16);
  box([22, 3, 0.4], [X, -2.6, 0.2], [220, 215, 205]);
  imgPlane(9, 1.6, [X, -1.5, 8.4], TEX.hall, null, undefined, 0.3);
  box([2.4, 1.4, 1.6], [X, 0.2, 1.2], [130, 80, 50], null, 0.05);
  box([0.6, 0.1, 0.6], [X, -0.55, 1.4], [255, 210, 60], null, 0, { emit: 0.3 });
  for (let k = 0; k < 14; k++)
    cone(0.35, 0.7, [X - 9.5 + k * 1.45, -1.0, 7.2 - 0.4 * Math.sin((k / 13) * PI)], [[240, 70, 70], [250, 200, 50], [80, 160, 240]][k % 3], 3, null, [PI, 0, 0]);
}
function room(X, wall, side, floor) {
  box([14, 12, 0.2], [X, 0, -0.1], floor);
  box([14, 0.3, 8], [X, -4, 4], wall, null, 0, { rough: 0.9 });
  box([0.3, 12, 8], [X - 7, 2, 4], side, null, 0, { rough: 0.9 });
  box([0.3, 12, 8], [X + 7, 2, 4], side, null, 0, { rough: 0.9 });
}
function buildKitchen() {
  const X = 200;
  room(X, [250, 222, 180], [245, 215, 170], [175, 125, 85]);
  box([3.6, 0.1, 2.6], [X + 3.2, -3.8, 4.6], [150, 210, 255], null, 0, { emit: 0.9 });
  box([4.0, 0.15, 3.0], [X + 3.2, -3.85, 4.6], [255, 255, 255]);
  box([14, 1.6, 2.1], [X, -3.0, 1.05], [205, 150, 110], null, 0.05);
  box([14, 1.8, 0.15], [X, -2.95, 2.15], [240, 240, 240]);
  box([5, 0.8, 1.6], [X - 3.5, -3.6, 5.6], [205, 150, 110], null, 0.05);
  const jar = new THREE.MeshStandardMaterial({ color: col([200, 230, 255]), roughness: 0.1, transparent: true, opacity: 0.55 });
  cyl(0.55, 1.1, [X - 3.6, -2.7, 2.8], jar, 24).castShadow = false;
  cyl(0.6, 0.15, [X - 3.6, -2.7, 3.42], [230, 120, 120], 24);
  imgPlane(0.9, 0.28, [X - 3.6, -2.13, 2.9], TEX.cookies);
  cyl(0.32, 0.08, [X - 3.6, -2.7, 2.32], [190, 130, 70], 16);
  cyl(0.5, 0.05, [X - 1.5, -2.6, 2.25], [250, 250, 250], 24);
}
function buildClass() {
  const X = 300;
  room(X, [205, 228, 250], [195, 220, 245], [160, 115, 80]);
  box([8.4, 0.2, 4.4], [X, -3.85, 4.6], [140, 100, 60]);
  imgPlane(8, 4, [X, -3.7, 4.6], TEX.board, null, undefined, 0.15);
  for (const dx of [-4, 0, 4]) {
    box([2.6, 1.6, 0.15], [X + dx, 4.5, 1.6], [205, 160, 110]);
    for (const lx of [-1.1, 1.1]) box([0.12, 0.12, 1.5], [X + dx + lx, 4.5, 0.8], [90, 90, 100]);
  }
  box([3, 1.4, 1.5], [X + 3.5, -1.5, 0.75], [180, 130, 90], null, 0.05);
  sphere(0.3, [X + 3.0, -1.5, 1.8], [230, 40, 40]);
}

// ---------------------------------------------------------------- Umgebung
const lerp = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
const ease = (p) => { p = Math.max(0, Math.min(1, p)); return p * p * (3 - 2 * p); };
// night: 0..1 (Lampen/Fenster), wet: 0..1 (nasse Straße), tint: Farbstich
const DAY = { low: [185, 220, 255], high: [60, 130, 245], hemi: 0.9, sun: 3.0, sunCol: [255, 238, 210], night: 0, wet: 0, tint: [1.03, 1.0, 0.96], fog: 150 };
const GLOOMY = { low: [160, 168, 186], high: [100, 115, 140], hemi: 0.85, sun: 0.9, sunCol: [225, 235, 255], night: 0.3, wet: 0.5, tint: [0.96, 0.99, 1.05], fog: 80 };
const DUSK = { low: [150, 95, 120], high: [40, 40, 85], hemi: 0.4, sun: 0.8, sunCol: [255, 160, 110], night: 0.7, wet: 0, tint: [1.05, 0.95, 1.0], fog: 90 };
const STORM = { low: [70, 72, 98], high: [18, 20, 38], hemi: 0.3, sun: 0.12, sunCol: [180, 195, 255], night: 1, wet: 1, tint: [0.9, 0.97, 1.1], fog: 55 };
const mixEnv = (a, b, k) => Object.fromEntries(Object.keys(a).map((n) => [n, Array.isArray(a[n]) ? lerp(a[n], b[n], k) : a[n] + (b[n] - a[n]) * k]));

// ---------------------------------------------------------------- Aufbau
let S = null;
function build() {
  buildTown(); buildHall(); buildKitchen(); buildClass();
  const shirts = [[60, 170, 90], [250, 170, 40], [90, 120, 230], [200, 80, 160], [240, 110, 60], [60, 190, 200]];
  const pants = [50, 55, 75];
  const C = {};
  C.street = [-6, -2, 2, 6].map((x, i) => new Char([x, 1.5, 0.15], PI + uni(-0.3, 0.3), shirts[i], pants,
    { hair: [[70, 50, 30], null, [30, 30, 30], [200, 150, 60]][i], face: ["frown", "smile", "frown", "smile"][i], seed: i }));
  C.liar = new Char([-30, 1.5, 0.15], PI, shirts[0], pants, { hair: [70, 50, 30], face: "frown", seed: 1 });
  C.umb = [-48, -44.5, -41, -37.5, -34].map((x, i) => new Char([x, 1.5 + (i % 2) * 1.6, 0.15], PI + uni(-0.25, 0.25), shirts[(i + 2) % 6], pants,
    { umbrella: [[230, 60, 60], [60, 140, 230], [250, 200, 40], [120, 200, 90], [200, 90, 200]][i],
      hair: [null, [70, 50, 30], [30, 30, 30], null, [200, 150, 60]][i], seed: i * 1.7 }));
  C.hero = new Char([25, 1.5, 0.15], PI, [220, 40, 50], [40, 60, 120], { hat: "cap", face: "big", seed: 6 });
  C.mayor = new Char([70, -0.9, 0.35], PI, [30, 30, 50], [30, 30, 40], { hat: "top", face: "big", seed: 3 });
  C.crowd = [-7, -4.8, -2.6, 2.6, 4.8, 7].map((x, i) => new Char([70 + x, 4.2 + (i % 2) * 1.4, 0.15], uni(-0.3, 0.3), shirts[i % 6], pants,
    { hair: [[70, 50, 30], [30, 30, 30], null, [200, 150, 60], [120, 70, 40], null][i], seed: i * 2.3 }));
  C.mom = new Char([200, -0.6, 0], PI, [240, 120, 170], [80, 60, 120], { hair: [120, 70, 40], bun: true, face: "big", seed: 2 });
  C.heroK = new Char([202.8, 1.4, 0], PI + 0.35, [220, 40, 50], [40, 60, 120], { hat: "cap", face: "crumbs", seed: 5 });
  C.teacher = new Char([299, -1.2, 0], PI, [130, 90, 200], [50, 50, 60], { hair: [60, 40, 30], glasses: true, seed: 4 });
  const clouds = [new RainCloud(), new RainCloud(), new RainCloud()];
  const storm = new RainCloud(90, [75, 75, 92]);
  const bolts = [bolt(1, [64, -6, 26], 24), bolt(2, [77, -4, 26], 24), bolt(3, [21, -3, 30], 28), bolt(4, [30, -8, 30], 28)];
  const sparks = Array.from({ length: 14 }, () => { const s = sphere(0.07, [0, 0, -100], [255, 225, 60], null, 0, true, 1.5); s.castShadow = false; return s; });
  const sweat = sphere(0.1, [0, 0, -100], [120, 200, 255], null, 2, false, 0.4);
  S = { C, clouds, storm, bolts, sparks, sweat };
}

// ---------------------------------------------------------------- Shots
function shot(name, p, T, lt) {
  const { C, clouds, storm, bolts, sparks, sweat } = S;
  clouds.forEach((c) => c.place(null, T, { on: false })); storm.place(null, T, { on: false });
  bolts.forEach((b) => (b.visible = false));
  sparks.forEach((s) => s.position.set(0, 0, -100)); sweat.position.set(0, 0, -100);
  const e = ease(p);
  let env = DAY, flash = 0, lens = 32, camL, tgtL, rain = 0, boltTip = null;
  const strike = (t0, w, b) => {           // Blitz mit Doppel-Flackern
    const q = (p - t0) / w; if (q < 0 || q > 1) return;
    const f = Math.max(0, 1 - q * 3.5) + 0.8 * Math.max(0, 1 - Math.abs(q - 0.45) * 7);
    if (f > flash) flash = f;
    if (q < 0.3 || (q > 0.35 && q < 0.6)) { bolts[b].visible = true; boltTip = bolts[b].tip; }
  };
  C.street.forEach((c) => c.anim(T)); C.umb.forEach((c) => c.anim(T)); C.crowd.forEach((c) => c.anim(T));
  C.teacher.anim(T); C.heroK.anim(T);
  W.updateMatrixWorld(true);

  if (name === "town_rain") {
    camL = lerp([6, 30, 16], [2, 17, 5.5], e); tgtL = lerp([0, 0, 0.5], [0, 0, 2.6], e);
    [0, 2].forEach((i, k) => { const h = C.street[i].head(); clouds[k].place([h[0], h[1], h[2] + 2.4], T, { s: 0.9 }); });
    lens = 30;
  } else if (name === "close_rain") {
    const L = C.liar; L.anim(T); W.updateMatrixWorld(true); const h = L.head();
    camL = lerp([-28.6, 6.5, 1.6], [-29.2, 5.2, 2.0], e); tgtL = [h[0], h[1], h[2] + 0.5];
    clouds[0].place([h[0], h[1], h[2] + 2.3], T); lens = 35;
  } else if (name === "mom" || name === "mom_rain" || name === "mom_cookie") {
    const M = C.mom; M.setFace({ mom: "big", mom_rain: "shock", mom_cookie: "angry" }[name]);
    M.anim(T, { armsUp: name === "mom" }); W.updateMatrixWorld(true); const h = M.head();
    if (name === "mom") { camL = lerp([197.5, 8, 2.6], [199, 5.2, 3.0], e); tgtL = [h[0], h[1], h[2] - 0.4]; }
    else if (name === "mom_rain") {
      camL = lerp([199.2, 5.6, 2.4], [199.6, 4.8, 2.6], e); tgtL = [h[0], h[1], h[2] + 0.6];
      const drop = 1 - ease(Math.min(1, lt / 0.35));
      clouds[0].place([h[0], h[1], h[2] + 2.3 + drop * 5], T, { heavy: 0.2 + 0.8 * (1 - drop) });
    } else {
      const k = ease(p * 1.6);
      camL = lerp([195.5, 1.2, 3.0], [198.4, 5.2, 3.2], k); tgtL = lerp([196.4, -2.7, 2.8], [h[0], h[1], h[2] - 0.2], k);
    }
  } else if (name === "teacher" || name === "teacher_rain") {
    const Tc = C.teacher; Tc.setFace(name === "teacher" ? "smile" : "shock"); const h = Tc.head();
    if (name === "teacher") { camL = lerp([303, 8, 3.0], [300.5, 5.0, 3.0], e); tgtL = [h[0] + 0.6, h[1], h[2] - 0.2]; }
    else {
      camL = lerp([299.5, 5.0, 2.4], [299.4, 4.4, 2.6], e); tgtL = [h[0], h[1], h[2] + 0.6];
      const drop = 1 - ease(Math.min(1, lt / 0.35));
      clouds[0].place([h[0], h[1], h[2] + 2.3 + drop * 5], T, { heavy: 0.2 + 0.8 * (1 - drop) });
    }
  } else if (name === "mayor" || name === "mayor_storm") {
    const st = name === "mayor_storm", Mm = C.mayor;
    Mm.setFace(st ? "shock" : "big"); Mm.anim(T, { armsUp: !st }); W.updateMatrixWorld(true); const h = Mm.head();
    C.crowd.forEach((c) => c.setFace(st ? "shock" : "smile"));
    if (!st) { camL = lerp([66, 15, 6.5], [69.3, 10, 5.2], e); tgtL = [70, -1, 3.0]; }
    else {
      camL = lerp([70, 5.5, 1.6], [70, 4.4, 1.4], e); tgtL = [h[0], h[1], h[2] + 1.8];
      storm.place([h[0], h[1], h[2] + 3.4], T, { s: 2.0, fall: 2.4, heavy: 0.8 });
      env = mixEnv(GLOOMY, STORM, ease(lt / 0.25)); rain = ease(lt / 0.3);
      strike(0.08, 0.3, 0); strike(0.6, 0.25, 1);
    }
  } else if (name === "umbrellas") {
    camL = lerp([-44, 17, 6.5], [-40, 14, 5.0], e); tgtL = lerp([-42, 1.5, 3.0], [-40.5, 1.5, 3.2], e);
    [1, 3].forEach((i, k) => { const h = C.umb[i].head(); clouds[k].place([h[0] + 0.6, h[1], h[2] + 3.6], T, { s: 0.8 }); });
    env = GLOOMY; lens = 26;
  } else if (name === "hero" || name === "hero_dark") {
    const H = C.hero; H.setFace(name === "hero" ? "big" : "frown");
    H.anim(T, { armsUp: name === "hero" && p > 0.4 }); W.updateMatrixWorld(true); const h = H.head();
    if (name === "hero") {
      camL = lerp([27.5, 8.5, 1.3], [25.6, 5.2, 2.0], e); tgtL = [h[0], h[1], h[2] - 0.3];
      sparks.forEach((s, i) => { const a = T * 1.6 + (i * 2 * PI) / sparks.length;
        s.position.set(h[0] + Math.cos(a) * 1.6, h[1] + Math.sin(a) * 0.8, h[2] - 0.6 + Math.sin(a * 2 + T * 3) * 0.6); });
    } else { camL = lerp([25.0, 4.8, 2.4], [25.0, 4.0, 2.5], e); tgtL = [h[0], h[1], h[2] + 0.3]; env = mixEnv(DAY, DUSK, e); rain = 0.12 * e; }
  } else if (name === "hero_no") {
    const h = C.heroK.head();
    camL = lerp([203.8, 4.6, 2.5], [203.5, 3.9, 2.6], e); tgtL = h;
    const k = (T * 1.2) % 1; sweat.position.set(h[0] + 0.55, h[1] - 0.3, h[2] + 0.25 - k * 0.6);
  } else if (name === "final") {
    const H = C.hero; H.setFace("shock"); H.anim(T); W.updateMatrixWorld(true); const h = H.head();
    camL = lerp([25, 7.0, 2.2], [25, 17, 3.2], e); tgtL = lerp([h[0], h[1], h[2] + 0.8], [h[0], h[1], h[2] + 2.6], e);
    storm.place([h[0], h[1], h[2] + 3.4 + e * 1.6], T, { s: 1.6 + e * 1.8, fall: 2.6 });
    env = STORM; lens = 28; rain = 1;
    strike(0.06, 0.18, 2); strike(0.48, 0.16, 3);
  }

  // Licht
  setSky(env.low, env.high);
  scene.fog.color.setRGB(...env.low.map((v) => v / 255)).convertSRGBToLinear();
  scene.fog.near = env.fog * 0.3; scene.fog.far = env.fog;
  hemi.intensity = env.hemi + 0.7 * flash;
  hemi.color.setRGB(1, 1, 1).lerp(new THREE.Color(0.75, 0.82, 1.0), env.night);
  sun.intensity = env.sun + 1.4 * flash;
  sun.color = col(env.sunCol.map(Math.round));
  scene.environmentIntensity = 0.2 + 0.25 * (1 - env.night);
  WET.forEach((m) => (m.roughness = 0.85 - 0.62 * env.wet));
  WET[1].color.copy(col([200, 200, 205]).multiplyScalar(1 - 0.35 * env.wet));
  WET[0].color.copy(col([62, 62, 72]).multiplyScalar(1 - 0.4 * env.wet));
  GLOW.forEach(([m, lo, hi]) => (m.emissiveIntensity = lo + (hi - lo) * env.night));
  bloom.strength = 0.3 + 0.35 * env.night + 0.25 * flash;
  boltLight.intensity = boltTip ? 70 * flash : 0;
  if (boltTip) boltLight.position.copy(toThree([boltTip.x, boltTip.y, boltTip.z + 2]));
  rainField(tgtL, T, rain);
  rainMesh.visible = splashMesh.visible = rain > 0;

  // Kamera: Handkamera-Wackeln, Blitz-Schütteln, Punch auf betonten Wörtern
  let punch = 0;
  for (const ws of PUNCH) { const d = T - ws; if (d >= 0 && d < 0.6) punch = Math.max(punch, Math.exp(-d / 0.16)); }
  lens *= 1 + 0.14 * punch;
  const n1 = (f, o) => Math.sin(T * f + o) * 0.6 + Math.sin(T * f * 2.31 + o * 1.7) * 0.4;
  const hand = 0.035, shake = 0.22 * flash;
  const off = [n1(1.3, 1) * hand + n1(23, 2) * shake, n1(1.1, 4) * hand * 0.5, n1(1.7, 7) * hand + n1(27, 5) * shake];
  const tg = toThree(tgtL);
  cam.position.copy(toThree(camL.map((v, i) => v + off[i]))); cam.lookAt(tg);
  cam.rotateZ(n1(0.9, 3) * 0.012 + n1(31, 9) * 0.03 * flash);
  cam.fov = (2 * Math.atan(12 / lens) * 180) / PI; cam.updateProjectionMatrix();
  sun.target.position.copy(tg); sun.position.copy(tg).add(new THREE.Vector3(18, 30, 14));

  // Grading
  const U = grade.uniforms;
  U.time.value = T; U.flash.value = flash * 0.3; U.ca.value = 0.6 * flash + 0.25 * punch;
  U.whoosh.value = Math.max(0, 1 - lt / 0.14) * (name === "town_rain" ? 0 : 1);
  U.tint.value.set(...env.tint);
  U.vig.value = 0.3 + 0.25 * env.night;
  document.getElementById("flash").style.opacity = 0;
}

function segAt(t) {
  for (const s of SEGS) if (t >= s.t0 && t < s.t0 + s.dur) return s;
  return t < SEGS[0].t0 ? SEGS[0] : SEGS[SEGS.length - 1];
}
function render(t) {
  if (!S) return;
  const sg = segAt(t), lt = Math.max(0, t - sg.t0);
  shot(sg.sc, lt / sg.dur, t, lt);
  composer.render();
}
window.__hf = window.__hf || {};
window.__hf.buildReady = window.__hf.buildReady || {};
window.__hf.buildReady.world = ready.then(() => { build(); render(0); });
window.addEventListener("hf-seek", (e) => render(e.detail.time));
