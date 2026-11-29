// The 3D background: lanes of candlesticks streaming toward the camera over a neon grid,
// a price line drawing itself across the horizon, and drifting data particles.
// Decorative only: the candles are a random walk and show no figures. Real prices appear
// only in the ticker strip, from /api/tape.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

const canvas = document.getElementById('bg');
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

const UP = new THREE.Color('#19e3a1');
const DOWN = new THREE.Color('#ff3d71');
const CYAN = new THREE.Color('#38bdf8');
const VIOLET = new THREE.Color('#8b5cf6');

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
} catch (e) {
  document.documentElement.classList.add('no-webgl');
  throw e;
}
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
renderer.setClearColor('#03050b');

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2('#03050b', 0.0115);
const camera = new THREE.PerspectiveCamera(58, 1, 0.1, 400);
camera.position.set(0, 7, 24);
const lookTarget = new THREE.Vector3(0, 4, -30);

// ---------------------------------------------------------------- grid floor
const gridMat = new THREE.ShaderMaterial({
  transparent: true,
  depthWrite: false,
  uniforms: { uTime: { value: 0 }, uA: { value: CYAN }, uB: { value: VIOLET } },
  vertexShader: `varying vec3 vW; void main(){ vec4 w = modelMatrix*vec4(position,1.); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }`,
  fragmentShader: `
    uniform float uTime; uniform vec3 uA; uniform vec3 uB; varying vec3 vW;
    float line(float c, float w){ float d = abs(fract(c-.5)-.5)/fwidth(c); return 1.-min(d/w,1.); }
    void main(){
      vec2 p = vec2(vW.x, vW.z + uTime*6.);
      float g = max(line(p.x/4., 1.2), line(p.y/4., 1.2));
      float g2 = max(line(p.x/20., 1.6), line(p.y/20., 1.6));
      float dist = length(vW.xz - vec2(0., 10.));
      float fade = exp(-dist*.018);
      vec3 col = mix(uA, uB, smoothstep(-20., 40., vW.x));
      float a = (g*.35 + g2*.65) * fade;
      gl_FragColor = vec4(col*1.4, a);
    }`,
  extensions: { derivatives: true },
});
const floor = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), gridMat);
floor.rotation.x = -Math.PI / 2;
floor.position.y = -0.01;
scene.add(floor);

// ---------------------------------------------------------------- candlestick lanes
const LANES = [-30, -21, -13, 13, 21, 30];
const PER_LANE = 70;
const SPACING = 2.4;
const NEAR_Z = 26;
const FAR_Z = NEAR_Z - PER_LANE * SPACING;
const COUNT = LANES.length * PER_LANE;

const bodyMesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1.15, 1, 1.15),
  new THREE.MeshBasicMaterial({ toneMapped: false }), COUNT);
const wickMesh = new THREE.InstancedMesh(new THREE.BoxGeometry(0.14, 1, 0.14),
  new THREE.MeshBasicMaterial({ toneMapped: false }), COUNT);
bodyMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
wickMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
scene.add(bodyMesh, wickMesh);

const lanes = LANES.map((x, i) => ({ x, price: 6 + Math.random() * 6, drift: (i % 2 ? 1 : -1) * 0.02 }));
const candles = [];
function nextCandle(lane) {
  const open = lane.price;
  const vol = 0.9;
  let close = open + (Math.random() - 0.5) * 2 * vol + lane.drift;
  // keep each lane inside a band so it never sinks into the floor or flies off
  if (close < 2.5) close += 1.2;
  if (close > 16) close -= 1.2;
  const high = Math.max(open, close) + Math.random() * 0.9;
  const low = Math.max(0.3, Math.min(open, close) - Math.random() * 0.9);
  lane.price = close;
  return { open, close, high, low };
}
for (let l = 0; l < LANES.length; l++) {
  for (let k = 0; k < PER_LANE; k++) {
    // oldest candle nearest the camera, so the chart reads left-to-right as it streams in
    candles.push({ lane: l, z: NEAR_Z - (PER_LANE - 1 - k) * SPACING, ...nextCandle(lanes[l]) });
  }
}

const m4 = new THREE.Matrix4();
const pos = new THREE.Vector3();
const quat = new THREE.Quaternion();
const scl = new THREE.Vector3();
const tmpColor = new THREE.Color();
function writeCandle(i) {
  const c = candles[i];
  const x = LANES[c.lane];
  const top = Math.max(c.open, c.close);
  const bot = Math.min(c.open, c.close);
  const h = Math.max(0.12, top - bot);
  const nearness = THREE.MathUtils.clamp((c.z - FAR_Z) / (NEAR_Z - FAR_Z), 0, 1);
  const glow = 0.35 + nearness * 0.75;
  tmpColor.copy(c.close >= c.open ? UP : DOWN).multiplyScalar(glow);

  pos.set(x, bot + h / 2, c.z); scl.set(1, h, 1);
  bodyMesh.setMatrixAt(i, m4.compose(pos, quat, scl));
  bodyMesh.setColorAt(i, tmpColor);

  pos.set(x, (c.high + c.low) / 2, c.z); scl.set(1, c.high - c.low, 1);
  wickMesh.setMatrixAt(i, m4.compose(pos, quat, scl));
  wickMesh.setColorAt(i, tmpColor.multiplyScalar(0.8));
}
for (let i = 0; i < COUNT; i++) writeCandle(i);

// ---------------------------------------------------------------- horizon price line
const LINE_PTS = 240;
const LINE_W = 190;
const LINE_Z = -95;
const series = [];
let walk = 0;
for (let i = 0; i < LINE_PTS; i++) { walk = stepWalk(walk); series.push(walk); }
function stepWalk(v) {
  const n = v + (Math.random() - 0.47) * 1.1;
  return THREE.MathUtils.clamp(n * 0.985, -14, 14);
}
const linePos = new Float32Array(LINE_PTS * 3);
const lineGeo = new THREE.BufferGeometry();
lineGeo.setAttribute('position', new THREE.BufferAttribute(linePos, 3));
const priceLine = new THREE.Line(lineGeo, new THREE.LineBasicMaterial({ color: new THREE.Color('#5eead4').multiplyScalar(2.2), toneMapped: false }));
scene.add(priceLine);

const areaPos = new Float32Array(LINE_PTS * 2 * 3);
const areaAlpha = new Float32Array(LINE_PTS * 2);
const areaIdx = [];
for (let i = 0; i < LINE_PTS - 1; i++) {
  const a = i * 2, b = a + 1, c = a + 2, d = a + 3;
  areaIdx.push(a, b, c, b, d, c);
}
for (let i = 0; i < LINE_PTS; i++) { areaAlpha[i * 2] = 0.38; areaAlpha[i * 2 + 1] = 0; }
const areaGeo = new THREE.BufferGeometry();
areaGeo.setAttribute('position', new THREE.BufferAttribute(areaPos, 3));
areaGeo.setAttribute('alpha', new THREE.BufferAttribute(areaAlpha, 1));
areaGeo.setIndex(areaIdx);
const area = new THREE.Mesh(areaGeo, new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
  uniforms: { uColor: { value: new THREE.Color('#14b8a6') } },
  vertexShader: `attribute float alpha; varying float vA; void main(){ vA=alpha; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
  fragmentShader: `uniform vec3 uColor; varying float vA; void main(){ gl_FragColor=vec4(uColor, vA*.55); }`,
}));
scene.add(area);

const LINE_BASE = 24;
function writeLine(shift) {
  for (let i = 0; i < LINE_PTS; i++) {
    const x = -LINE_W / 2 + (i - shift) * (LINE_W / (LINE_PTS - 1));
    const y = LINE_BASE + series[i];
    linePos.set([x, y, LINE_Z], i * 3);
    areaPos.set([x, y, LINE_Z], i * 6);
    areaPos.set([x, 2, LINE_Z], i * 6 + 3);
  }
  lineGeo.attributes.position.needsUpdate = true;
  areaGeo.attributes.position.needsUpdate = true;
  lineGeo.computeBoundingSphere();
  areaGeo.computeBoundingSphere();
}
writeLine(0);

// ---------------------------------------------------------------- particles
const P = 1400;
const pPos = new Float32Array(P * 3);
const pCol = new Float32Array(P * 3);
for (let i = 0; i < P; i++) {
  pPos.set([(Math.random() - 0.5) * 160, Math.random() * 60, NEAR_Z - Math.random() * 180], i * 3);
  const c = CYAN.clone().lerp(VIOLET, Math.random()).multiplyScalar(1.6);
  pCol.set([c.r, c.g, c.b], i * 3);
}
const pGeo = new THREE.BufferGeometry();
pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
pGeo.setAttribute('color', new THREE.BufferAttribute(pCol, 3));
const particles = new THREE.Points(pGeo, new THREE.PointsMaterial({
  size: 0.22, vertexColors: true, transparent: true, opacity: 0.75,
  blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
}));
scene.add(particles);

// ---------------------------------------------------------------- post-processing
const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), 0.55, 0.35, 0.42);
composer.addPass(bloom);
composer.addPass(new OutputPass());

function resize() {
  const w = innerWidth, h = innerHeight;
  renderer.setSize(w, h, false);
  composer.setSize(w, h);
  camera.aspect = w / h;
  // narrow screens: pull back so the lanes stay in frame
  camera.fov = w < 700 ? 72 : 58;
  camera.updateProjectionMatrix();
  if (reduceMotion && typeof frame === 'function') requestAnimationFrame(() => composer.render());
}
addEventListener('resize', resize);
resize();

// ---------------------------------------------------------------- interaction & loop
const mouse = { x: 0, y: 0 };
addEventListener('pointermove', (e) => {
  mouse.x = e.clientX / innerWidth * 2 - 1;
  mouse.y = e.clientY / innerHeight * 2 - 1;
});

// The page can ask the scene to rush (a report is being built) or settle.
let speedTarget = 1, speed = 1;
window.addEventListener('scene:mode', (e) => { speedTarget = e.detail === 'busy' ? 3.2 : 1; });

const clock = new THREE.Clock();
let lineShift = 0;
function frame() {
  const dt = Math.min(clock.getDelta(), 0.05);
  const t = clock.elapsedTime;
  speed += (speedTarget - speed) * 0.03;
  const v = reduceMotion ? 0 : speed;

  gridMat.uniforms.uTime.value += dt * v;

  for (let i = 0; i < COUNT; i++) {
    const c = candles[i];
    c.z += dt * 6 * v;
    if (c.z > NEAR_Z) {
      c.z -= PER_LANE * SPACING;
      Object.assign(c, nextCandle(lanes[c.lane]));
    }
    writeCandle(i);
  }
  bodyMesh.instanceMatrix.needsUpdate = true;
  wickMesh.instanceMatrix.needsUpdate = true;
  bodyMesh.instanceColor.needsUpdate = true;
  wickMesh.instanceColor.needsUpdate = true;

  lineShift += dt * 7 * v;
  while (lineShift >= 1) { series.shift(); walk = stepWalk(walk); series.push(walk); lineShift -= 1; }
  writeLine(lineShift);

  const pa = pGeo.attributes.position.array;
  for (let i = 0; i < P; i++) {
    pa[i * 3 + 1] += dt * 0.6 * v;
    pa[i * 3 + 2] += dt * 2.5 * v;
    if (pa[i * 3 + 1] > 60) pa[i * 3 + 1] = 0;
    if (pa[i * 3 + 2] > NEAR_Z) pa[i * 3 + 2] -= 180;
  }
  pGeo.attributes.position.needsUpdate = true;

  const sway = reduceMotion ? 0 : Math.sin(t * 0.15) * 1.2;
  camera.position.x += ((mouse.x * 3.2 + sway) - camera.position.x) * 0.04;
  camera.position.y += ((7 - mouse.y * 1.6) - camera.position.y) * 0.04;
  camera.lookAt(lookTarget);

  composer.render();
  if (!reduceMotion) requestAnimationFrame(frame);
}
frame();
document.documentElement.classList.add('webgl-ready');
