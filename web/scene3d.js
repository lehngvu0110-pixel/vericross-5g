// Mo hinh 3D dung chung: nha kho, AGV, xe nang, den giao cat, camera, tram 5G. Tat ca dung bang hinh khoi co ban, khong tai file ngoai.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
export { THREE };

export const C = { bg: 0x0e1829, floor: 0x5c6a80, line: 0xf2b933, white: 0xe9eef7, steel: 0x2f4d86, beam: 0xe06a1c, agv: 0x2b6fe8, fork: 0xf58a1f,
  ok: 0x1fd286, bad: 0xff4a5e, ink: 0x182235, tire: 0x14171d, metal: 0x98a4b8, glass: 0x9ed0ff };

export function rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
const std = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: .72, metalness: .05, ...o });
const M = { ink: std(C.ink, { roughness: .55 }), tire: std(C.tire, { roughness: .95 }), metal: std(C.metal, { roughness: .35, metalness: .7 }), steel: std(C.steel, { roughness: .5, metalness: .25 }),
  beam: std(C.beam, { roughness: .55 }), white: std(0xf4f6fa), wood: std(0xb98a55, { roughness: .95 }), fork: std(C.fork, { roughness: .42 }), agv: std(C.agv, { roughness: .4 }), dark: std(0x0d1118, { roughness: .4 }) };
const unlit = (color, o = {}) => new THREE.MeshBasicMaterial({ color, toneMapped: false, ...o });

function mesh(g, m, x = 0, y = 0, z = 0, cast = true) { const o = new THREE.Mesh(g, m); o.position.set(x, y, z); o.castShadow = cast; o.receiveShadow = true; return o; }
const bx = (w, h, d, m, x, y, z, r = 0) => mesh(r ? new RoundedBoxGeometry(w, h, d, 3, r) : new THREE.BoxGeometry(w, h, d), m, x, y, z);
const cy = (r, h, m, x, y, z, seg = 24) => mesh(new THREE.CylinderGeometry(r, r, h, seg), m, x, y, z);

let glowTex;
export function glow(color, size, opacity = .9) {
  if (!glowTex) { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(.22, 'rgba(255,255,255,.55)'); r.addColorStop(.55, 'rgba(255,255,255,.13)'); r.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = r; g.fillRect(0, 0, 128, 128); glowTex = new THREE.CanvasTexture(c); }
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false })); s.scale.setScalar(size); return s;
}

// ---------------------------------------------------------------- xe
export function makeAgv(color = C.agv, seed = 1) {
  const g = new THREE.Group(), body = std(color, { roughness: .38 }), r = rng(seed * 977 + 5);
  g.add(bx(1.5, .2, .96, M.dark, 0, .17, 0, .06), bx(1.44, .15, .9, body, 0, .33, 0, .06));
  g.add(cy(.52, .03, M.metal, 0, .42, 0, 40));
  const led = unlit(0x9cc4ff), bar = new THREE.Mesh(new THREE.BoxGeometry(.03, .05, .74), led); bar.position.set(.755, .24, 0); g.add(bar);
  const s1 = new THREE.Mesh(new THREE.BoxGeometry(1.2, .025, .012), led), s2 = s1.clone(); s1.position.set(0, .2, .485); s2.position.set(0, .2, -.485); g.add(s1, s2);
  g.add(cy(.075, .07, M.dark, .6, .44, .32), cy(.05, .035, unlit(0x66b2ff), .6, .49, .32));                      // LiDAR
  for (const x of [-.45, .45]) for (const z of [-.43, .43]) { const w = cy(.1, .07, M.tire, x, .1, z); w.rotation.x = Math.PI / 2; g.add(w); }
  const load = new THREE.Group(); load.add(bx(1.12, .12, .84, M.wood, 0, .5, 0));
  const tint = [0xd2a368, 0xc4935a, 0xdcb27c, 0xbd8a50];
  for (const [x, z, w, d, h, y] of [[-.28, -.2, .52, .4, .42, 0], [.28, -.2, .52, .4, .42, 0], [-.28, .21, .52, .38, .42, 0], [.28, .21, .52, .38, .42, 0], [-.2, 0, .6, .7, .34, .43], [.36, .02, .4, .62, .28, .43]]) {
    const b = bx(w, h, d, std(tint[Math.floor(r() * 4)], { roughness: .9 }), x, .56 + y + h / 2, z, .015); load.add(b);
    const t = bx(w + .004, .05, .07, std(0xe8d3ae, { roughness: .6 }), x, .56 + y + h - .02, z); t.castShadow = false; load.add(t);
  }
  g.add(load);
  const halo = glow(0x9cc4ff, 1.1, .55); halo.position.set(.95, .25, 0); g.add(halo);
  g.userData = { led, halo, load, body, set(c, o = .6) { led.color.set(c); halo.material.color.set(c); halo.material.opacity = o; } };
  return g;
}

export function makeForklift(color = C.fork) {
  const g = new THREE.Group(), paint = std(color, { roughness: .4 });
  g.add(bx(1.5, .5, 1.05, paint, -.1, .56, 0, .1), bx(.62, .72, 1.05, M.ink, -.78, .7, 0, .14), bx(.72, .16, .9, M.ink, .28, .86, 0, .05));
  g.add(bx(.46, .13, .5, M.dark, -.22, .97, 0, .05), bx(.12, .5, .5, M.dark, -.47, 1.2, 0, .05));                 // ghe
  for (const [x, z] of [[.5, -.47], [.5, .47], [-.72, -.47], [-.72, .47]]) { const p = bx(.06, 1.35, .06, M.ink, x, 1.5, z); g.add(p); }
  for (let i = 0; i < 6; i++) g.add(bx(.06, .045, 1, M.ink, -.7 + i * .24, 2.19, 0)); g.add(bx(1.32, .06, .06, M.ink, -.11, 2.19, -.47), bx(1.32, .06, .06, M.ink, -.11, 2.19, .47));
  for (const [x, R] of [[.56, .3], [-.72, .24]]) for (const z of [-.5, .5]) { const w = cy(R, .22, M.tire, x, R, z), h = cy(R * .5, .23, M.metal, x, R, z); w.rotation.x = h.rotation.x = Math.PI / 2; g.add(w, h); }
  const mast = new THREE.Group(); for (const z of [-.33, .33]) mast.add(bx(.09, 2.15, .09, M.metal, .92, 1.16, z)); for (const y of [.35, 1.2, 2.16]) mast.add(bx(.07, .08, .7, M.metal, .92, y, 0));
  const lift = new THREE.Group(); lift.add(bx(.06, .42, .8, M.dark, 1.0, .32, 0)); for (const z of [-.24, .24]) lift.add(bx(1.05, .05, .12, M.metal, 1.52, .13, z));
  lift.add(bx(1.0, .12, .95, M.wood, 1.56, .22, 0), bx(.94, .72, .9, std(0xcf9e63, { roughness: .9 }), 1.56, .64, 0, .02), bx(.945, .05, .905, std(0xe8d3ae), 1.56, .82, 0));
  mast.add(lift); g.add(mast);
  const man = new THREE.Group(), vest = std(0xd8f03c, { roughness: .8 }), skin = std(0xc98f66);                       // nguoi lai: ao phan quang, mu bao ho
  man.add(mesh(new THREE.CapsuleGeometry(.17, .3, 6, 14), vest, -.25, 1.32, 0), mesh(new THREE.SphereGeometry(.115, 18, 14), skin, -.23, 1.7, 0), mesh(new THREE.SphereGeometry(.14, 20, 12, 0, 6.3, 0, 1.6), std(0xffffff, { roughness: .35 }), -.23, 1.73, 0));
  for (const z of [-.18, .18]) { const a = mesh(new THREE.CapsuleGeometry(.05, .34, 4, 8), vest, -.05, 1.36, z); a.rotation.z = 1.15; man.add(a); const l = mesh(new THREE.CapsuleGeometry(.07, .36, 4, 8), std(0x2a3b63), .02, 1.03, z * .7); l.rotation.z = 1.5; man.add(l); }
  const wheel = mesh(new THREE.TorusGeometry(.15, .02, 8, 24), M.dark, .2, 1.24, 0); wheel.rotation.set(0, Math.PI / 2, 0); wheel.rotation.x = .5; man.add(wheel); g.add(man);
  const led = unlit(0xffe3a8); for (const z of [-.38, .38]) { const l = new THREE.Mesh(new THREE.SphereGeometry(.06, 12, 10), led); l.position.set(.55, 1.98, z); g.add(l); }
  const halo = glow(0xffd48a, 1.2, .5); halo.position.set(.75, 1.95, 0); g.add(halo);
  g.userData = { mast, lift, man, halo };
  return g;
}

// ---------------------------------------------------------------- den, camera, tram, may chu
export function makeLamp() {
  const g = new THREE.Group(); g.add(cy(.05, 2.5, M.metal, 0, 1.25, 0), cy(.17, .06, M.ink, 0, .03, 0), bx(.2, .92, .4, M.dark, 0, 2.45, 0, .05));
  const mk = (y, c) => { const m = unlit(0x222831), l = new THREE.Mesh(new THREE.CylinderGeometry(.145, .145, .04, 28), m); l.rotation.z = Math.PI / 2; l.position.set(.11, y, 0); const h = glow(c, 1.9, 0); h.position.set(.24, y, 0); g.add(l, h); return { m, h, c }; };
  const red = mk(2.66, C.bad), green = mk(2.25, C.ok);
  g.userData = { set(s, k = 1) { const r = s === 'go' ? 0 : k, v = s === 'go' ? k : 0; red.m.color.set(r > .5 ? C.bad : 0x3a1a20); red.h.material.opacity = .85 * r; green.m.color.set(v > .5 ? C.ok : 0x12301f); green.h.material.opacity = .85 * v; } };
  g.userData.set('stop'); return g;
}

export function makeCamera(range = 9, half = .3) {
  const g = new THREE.Group(); g.add(cy(.06, 5.2, M.metal, 0, 2.6, 0), bx(1.3, .07, .07, M.metal, .6, 5.1, 0));
  const head = new THREE.Group(); head.position.set(1.2, 4.95, 0); const b = bx(.42, .2, .2, M.white, 0, 0, 0, .05); head.add(b, cy(.075, .05, M.dark, .23, 0, 0)); head.children[1].rotation.z = Math.PI / 2; g.add(head);
  const v = new Float32Array(5 * 3), geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(v, 3)); geo.setIndex([0, 1, 2, 0, 2, 3, 0, 3, 4, 0, 4, 1]);
  const beam = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: 0x4f9dff, transparent: true, opacity: .1, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
  const foot = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ color: 0x4f9dff, transparent: true, opacity: .16, depthWrite: false, blending: THREE.AdditiveBlending })); foot.rotation.x = -Math.PI / 2;
  g.userData = { head, beam, foot };
  return g;
}

export function makeTower() {
  const g = new THREE.Group(); g.add(cy(.07, 5.6, M.metal, 0, 2.8, 0), cy(.24, .08, M.ink, 0, .04, 0));
  for (let i = 0; i < 3; i++) { const p = new THREE.Group(); p.rotation.y = i * Math.PI * 2 / 3; p.add(bx(.09, 1.0, .3, M.white, .24, 5.2, 0, .03)); g.add(p); }
  const waves = []; for (let i = 0; i < 3; i++) { const w = new THREE.Mesh(new THREE.TorusGeometry(1, .012, 8, 72), new THREE.MeshBasicMaterial({ color: 0x64a8ff, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false })); w.rotation.x = Math.PI / 2; w.position.y = 5.2; waves.push(w); g.add(w); }
  const tip = glow(0x64a8ff, 1.6, .5); tip.position.y = 5.3; g.add(tip);
  g.userData = { tick(t) { waves.forEach((w, i) => { const u = (t * .45 + i / 3) % 1; w.scale.setScalar(.4 + 2.6 * u); w.material.opacity = .55 * (1 - u) * Math.min(1, u * 6); }); } };
  return g;
}

export function makeServer() {
  const g = new THREE.Group(); g.add(bx(.8, 1.7, .8, M.dark, 0, .85, 0, .04)); const leds = [];
  for (let i = 0; i < 6; i++) { g.add(bx(.68, .17, .02, M.ink, 0, .35 + i * .22, .41)); for (let k = 0; k < 4; k++) { const m = unlit(0x1fd286), l = new THREE.Mesh(new THREE.BoxGeometry(.035, .035, .01), m); l.position.set(-.24 + k * .08, .35 + i * .22, .425); g.add(l); leds.push(m); } }
  const halo = glow(0x1fd286, 1.8, .35); halo.position.set(0, .95, .7); g.add(halo);
  g.userData = { tick(t, on = true) { leds.forEach((m, i) => m.color.set(on ? (Math.sin(t * (3 + i % 5) + i * 1.7) > -.35 ? 0x1fd286 : 0x0e3b2a) : 0x3a1a20)); halo.material.color.set(on ? 0x1fd286 : 0xff4a5e); halo.material.opacity = on ? .35 : .6; } };
  return g;
}

// ---------------------------------------------------------------- ke hang: tat ca thung dung mot InstancedMesh
export class Racks {
  constructor(seed = 7) { this.r = rng(seed); this.posts = []; this.beams = []; this.boxes = []; }
  // mot day ke dai L theo truc x, tam (x, z); levels: do cao cac tang
  row(x, z, L, levels = [.12, 1.55, 3], depth = 1.05, fill = .92) {
    const n = Math.max(1, Math.round(L / 2.6)), w = L / n, top = levels[levels.length - 1] + 1.25, r = this.r;
    for (let i = 0; i <= n; i++) for (const dz of [-depth / 2, depth / 2]) this.posts.push([x - L / 2 + i * w, top / 2, z + dz, .09, top, .09]);
    for (let i = 0; i < n; i++) for (const y of levels) {
      for (const dz of [-depth / 2, depth / 2]) if (y > .2) this.beams.push([x - L / 2 + (i + .5) * w, y - .06, z + dz, w - .06, .11, .05]);
      for (let k = 0; k < 2; k++) { if (r() > fill) continue; const bw = w / 2 - .16 - r() * .16, bh = .62 + r() * .5, bd = depth * (.8 + r() * .15); this.boxes.push([x - L / 2 + (i + .25 + k * .5) * w, y + .1 + bh / 2, z + (r() - .5) * .06, bw, bh, bd, r()]); }
    }
  }
  build() {
    const g = new THREE.Group(), geo = new THREE.BoxGeometry(1, 1, 1), m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3();
    const inst = (list, mat, tint) => { const im = new THREE.InstancedMesh(geo, mat, list.length); list.forEach((b, i) => { im.setMatrixAt(i, m4.compose(p.set(b[0], b[1], b[2]), q, s.set(b[3], b[4], b[5]))); if (tint) im.setColorAt(i, tint(b[6])); }); im.castShadow = im.receiveShadow = true; g.add(im); return im; };
    const pal = [0xc9985d, 0xb98549, 0xd6ab74, 0xa97a45, 0xcfa26a, 0xe0bd8c, 0x8fa3bd, 0x4e78b8, 0xdfe5ee].map(c => new THREE.Color(c));
    inst(this.posts, M.steel); inst(this.beams, M.beam); inst(this.boxes, std(0xffffff, { roughness: .92 }), u => pal[Math.floor(u * pal.length)]);
    const tape = this.boxes.map(b => [b[0], b[1] + b[4] / 2 - .012, b[2], b[3] * .16, .03, b[5] + .012]); inst(tape, std(0xe9d9b8, { roughness: .6 }));
    const pallets = this.boxes.map(b => [b[0], b[1] - b[4] / 2 - .05, b[2], b[3] + .06, .1, b[5] + .06]); inst(pallets, M.wood);
    return g;
  }
}

// ---------------------------------------------------------------- san va vach ke
export function floor(size = 90) {
  const c = document.createElement('canvas'); c.width = c.height = 512; const g = c.getContext('2d'), r = rng(3), im = g.createImageData(512, 512);
  for (let i = 0; i < 512 * 512; i++) { const v = 236 + r() * 14 | 0; im.data[i * 4] = v; im.data[i * 4 + 1] = v; im.data[i * 4 + 2] = v; im.data[i * 4 + 3] = 255; } g.putImageData(im, 0, 0);
  for (let i = 0; i < 46; i++) { const x = r() * 512, y = r() * 512, R = 30 + r() * 90, q = g.createRadialGradient(x, y, 0, x, y, R), a = .05 * r(); q.addColorStop(0, `rgba(${r() > .5 ? '255,255,255' : '60,70,90'},${a})`); q.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = q; g.fillRect(0, 0, 512, 512); }
  g.strokeStyle = 'rgba(40,50,70,.28)'; g.lineWidth = 1.5; g.strokeRect(0, 0, 512, 512);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(size / 6, size / 6); t.anisotropy = 8; t.colorSpace = THREE.SRGBColorSpace;
  const f = new THREE.Mesh(new THREE.PlaneGeometry(size, size), std(C.floor, { map: t, roughness: .82, metalness: .08 })); f.rotation.x = -Math.PI / 2; f.receiveShadow = true; return f;
}
export function stripe(x0, z0, x1, z1, w, color, y = .012, opacity = 1) {
  const L = Math.hypot(x1 - x0, z1 - z0), m = new THREE.Mesh(new THREE.PlaneGeometry(L, w), new THREE.MeshStandardMaterial({ color, roughness: .8, transparent: opacity < 1, opacity, polygonOffset: true, polygonOffsetFactor: -2 }));
  m.rotation.set(-Math.PI / 2, 0, -Math.atan2(z1 - z0, x1 - x0)); m.position.set((x0 + x1) / 2, y, (z0 + z1) / 2); m.receiveShadow = true; return m;
}
export function pad(x, z, w, d, color, opacity, y = .02) {      // o mau phat sang nhe tren san
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false, toneMapped: false })); m.rotation.x = -Math.PI / 2; m.position.set(x, y, z); return m;
}
export function hatch(x, z, half) {                               // o giao cat ke soc
  const c = document.createElement('canvas'); c.width = c.height = 512; const g = c.getContext('2d'); g.strokeStyle = '#f2b933'; g.lineWidth = 15; for (let i = -512; i < 1024; i += 64) { g.beginPath(); g.moveTo(i, 0); g.lineTo(i + 512, 512); g.stroke(); } g.lineWidth = 26; g.strokeRect(0, 0, 512, 512);
  const t = new THREE.CanvasTexture(c); t.anisotropy = 8; t.colorSpace = THREE.SRGBColorSpace; const m = new THREE.Mesh(new THREE.PlaneGeometry(2 * half, 2 * half), new THREE.MeshStandardMaterial({ map: t, transparent: true, opacity: .8, roughness: .8, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 })); m.rotation.x = -Math.PI / 2; m.position.set(x, .014, z); m.receiveShadow = true; return m;
}

// vong thoi han quyen di quanh xe: u = 0..1 phan con lai
export function leaseRing(R = 1.25) {
  const g = new THREE.Group(), track = new THREE.Mesh(new THREE.RingGeometry(R - .055, R + .055, 96), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: .16, depthWrite: false })), m = new THREE.MeshBasicMaterial({ color: C.ok, transparent: true, opacity: 1, depthWrite: false, toneMapped: false });
  const arc = new THREE.Mesh(new THREE.BufferGeometry(), m); track.rotation.x = arc.rotation.x = -Math.PI / 2; track.position.y = .03; arc.position.y = .035; g.add(track, arc); let last = -1;
  g.userData = { set(u, color = C.ok) { u = Math.max(0, Math.min(1, u)); g.visible = u > 0; m.color.set(color); const k = Math.round(u * 180); if (k !== last && k) { last = k; arc.geometry.dispose(); arc.geometry = new THREE.RingGeometry(R - .1, R + .1, Math.max(4, k), 1, Math.PI / 2, u * Math.PI * 2); } } };
  g.visible = false; return g;
}

export function lights(scene, span = 22, shadow = 2048) {
  scene.add(new THREE.HemisphereLight(0xb9ceff, 0x2a3245, 1.15));
  const k = new THREE.DirectionalLight(0xffe0b5, 3.1); k.position.set(-14, 26, 12); k.castShadow = true; k.shadow.mapSize.set(shadow, shadow); Object.assign(k.shadow.camera, { left: -span, right: span, top: span, bottom: -span, near: 5, far: 70 }); k.shadow.bias = -.0004; k.shadow.normalBias = .03; k.shadow.radius = 4; scene.add(k, k.target);
  const f = new THREE.DirectionalLight(0x7ea9ff, 1.0); f.position.set(16, 12, -14); scene.add(f); return { key: k, fill: f };
}
export function setup(canvas, { shadow = true, fog = [34, 85], alpha = false } = {}) {
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true, alpha }); r.shadowMap.enabled = shadow; r.shadowMap.type = THREE.PCFShadowMap; r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 1.02;
  const s = new THREE.Scene(); s.background = new THREE.Color(C.bg); s.fog = new THREE.Fog(C.bg, ...fog); return { renderer: r, scene: s };
}
