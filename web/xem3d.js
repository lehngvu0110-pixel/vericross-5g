// Trang 3D cua bang dieu khien: ve lai trang thai may chu bien (/state) theo thoi gian that. Keo chuot de xoay, bam vao giao cat de tha xe nang.
import { THREE, C, setup, lights, floor, stripe, hatch, pad, Racks, makeAgv, makeForklift, makeLamp, makeTower, makeServer, leaseRing } from './scene3d.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
const $ = i => document.getElementById(i), D = 11, H = 1.9, LANE = .78, vn = (v, d = 0) => v.toFixed(d).replace('.', ',');
const COL = [0x2b6fe8, 0x8b5cf6, 0x12a572, 0xd6447f, 0x17a2b8, 0xb7791f, 0x5b63e6, 0x7d8f3a], hex = c => '#' + c.toString(16).padStart(6, '0');
const cv = $('c'), { renderer, scene } = setup(cv, { fog: [60, 130] }), cam = new THREE.PerspectiveCamera(32, 1, .1, 300), L = lights(scene, 30, 2048), ctl = new OrbitControls(cam, cv);
renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); Object.assign(ctl, { enableDamping: true, maxPolarAngle: 1.3, minDistance: 10, maxDistance: 90 });
let S = null, tS = 0, world = null, runKey = '', evN = -1, clock = () => performance.now(), last = 0;
const DIRS = [[0, -1], [1, 0], [0, 1], [-1, 0]];                                 // (dx, dz): len, phai, xuong, trai
const pos = p => [p[1] * D, p[0] * D], key = p => p[0] + ',' + p[1];

function tag(text, color) {
  const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'); g.fillStyle = color; g.beginPath(); g.roundRect(8, 8, 112, 112, 30); g.fill(); g.fillStyle = '#fff'; g.font = '800 78px Inter,system-ui,sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, 64, 69);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthTest: false, toneMapped: false })); s.scale.setScalar(.95); s.renderOrder = 9; return s;
}

function build() {
  if (world) { scene.remove(world.g); world.g.traverse(o => o.geometry && o.geometry.dispose()); }
  const g = new THREE.Group(), w = world = { g, cars: [], forks: new Map(), lamps: new Map(), pads: new Map(), used: {} }; scene.add(g);
  const xs = S.crossings.map(p => p[1] * D), zs = S.crossings.map(p => p[0] * D), x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs); w.cx = (x0 + x1) / 2; w.cz = (z0 + z1) / 2;
  const fl = floor(160); fl.position.set(w.cx, 0, w.cz); g.add(fl);
  const seg = new Set(); S.segments.forEach(s => { const a = pos(s), b = pos([s[2], s[3]]), dx = Math.sign(b[0] - a[0]), dz = Math.sign(b[1] - a[1]); seg.add(key(s) + ':' + dx + ',' + dz); seg.add(key([s[2], s[3]]) + ':' + -dx + ',' + -dz);
    for (const k of [-1, 1]) g.add(stripe(a[0] + dx * H - dz * 1.72 * k, a[1] + dz * H + dx * 1.72 * k, b[0] - dx * H - dz * 1.72 * k, b[1] - dz * H + dx * 1.72 * k, .09, C.line));
    for (let u = .32; u < .8; u += .22) { const x = a[0] + (b[0] - a[0]) * u - dz * LANE * -1, z = a[1] + (b[1] - a[1]) * u + dx * LANE * -1; for (const k of [-1, 1]) g.add(stripe(x, z, x - dx * .42 - dz * .3 * k, z - dz * .42 + dx * .3 * k, .09, C.white, .013, .5)); } });
  const free = {}; for (const p of S.crossings) { const [x, z] = pos(p), k = key(p); free[k] = DIRS.filter(d => !seg.has(k + ':' + d[0] + ',' + d[1])); g.add(hatch(x, z, H - .06)); const q = pad(x, z, 2 * H, 2 * H, 0x2b6fe8, 0, .03); q.userData.p = p; g.add(q); w.pads.set(k, q);
    const lp = makeLamp(), d = forkDir(p, seg, k), at = H + .95; lp.position.set(x + d[0] * at + d[1] * 2.05, 0, z + d[1] * at - d[0] * 2.05); lp.rotation.y = -Math.atan2(d[1], d[0]); lp.scale.setScalar(1.15); g.add(lp); w.lamps.set(k, { o: lp, d });
    g.add(stripe(x + d[0] * (H + .5) + d[1] * .1, z + d[1] * (H + .5) - d[0] * .1, x + d[0] * (H + .5) + d[1] * 1.6, z + d[1] * (H + .5) - d[0] * 1.6, .16, 0xff5a6a));
    for (const e of free[k]) for (const s of [-1, 1]) g.add(stripe(x + e[0] * H - e[1] * 1.72 * s, z + e[1] * H + e[0] * 1.72 * s, x + e[0] * D - e[1] * 1.72 * s, z + e[1] * D + e[0] * 1.72 * s, .09, C.line, .012, .55)); }
  w.free = free;
  const rk = new Racks(21), n0 = Math.round(x0 / D) - 1, n1 = Math.round(x1 / D), m0 = Math.round(z0 / D) - 1, m1 = Math.round(z1 / D);
  for (let i = n0; i <= n1; i++) for (let j = m0; j <= m1; j++) for (const dz of [-2.45, 0, 2.45]) rk.row((i + .5) * D, (j + .5) * D + dz, D - 2 * H - 1.1, [.12, 1.4], .95, .9);
  g.add(rk.build());
  const tw = makeTower(), sv = makeServer(); tw.position.set((n0 + .5) * D - 4.6, 0, (m0 + .5) * D - 4.2); sv.position.set((n0 + .5) * D - 3.2, 0, (m0 + .5) * D - 4.2); tw.scale.setScalar(1.25); sv.scale.setScalar(1.25); g.add(tw, sv); w.tw = tw; w.sv = sv;
  S.cars.forEach((a, i) => { const o = makeAgv(COL[i % COL.length], i + 1), r = leaseRing(1.2), t = tag(a.id, hex(COL[i % COL.length])); t.position.y = 2.2; g.add(o, r, t); w.cars.push({ o, r, t, x: null, z: null, h: 0, k: 1 }); });
  const ux = {}; S.cars.forEach((a, i) => { const k = key(a.start); const n = ux[k] = (ux[k] || 0) + 1, ds = free[k].length ? free[k] : DIRS; w.cars[i].dock = [ds[(n - 1) % ds.length], Math.floor((n - 1) / ds.length)]; });
  cam.position.set(w.cx + 14, 34, w.cz + 33); ctl.target.set(w.cx, 0, w.cz + 1); L.key.position.set(w.cx - 16, 34, w.cz + 14); L.key.target.position.set(w.cx, 0, w.cz); L.fill.position.set(w.cx + 18, 14, w.cz - 16);
}
function forkDir(p, seg, k) { const f = DIRS.filter(d => !seg.has(k + ':' + d[0] + ',' + d[1])); return f.find(d => d[1]) || f[0] || [0, 1]; }

// vi tri AGV tu (nut, phan duong): trong doan thi chay lan ben phai huong di
function place(a, i) {
  const n = a.node, w = world, c = w.cars[i];
  if (n[0] === 'S') { const A = pos([n[1], n[2]]), B = pos([n[3], n[4]]), dx = Math.sign(B[0] - A[0]), dz = Math.sign(B[1] - A[1]), u = H + .2 + (D - 2 * H - 1.45) * a.f; return [A[0] + dx * u + dz * LANE, A[1] + dz * u - dx * LANE, Math.atan2(-dz, dx), 1]; }
  if (n[0] === 'X') { const [x, z] = pos([n[1], n[2]]); let e = [x, z], hd = null; if (a.next && a.next[0] === 'S') { const B = pos([a.next[3], a.next[4]]), dx = Math.sign(B[0] - x), dz = Math.sign(B[1] - z); e = [x + dx * (H + .2) + dz * LANE, z + dz * (H + .2) - dx * LANE]; } else { const d = w.free[key([n[1], n[2]])][0] || [0, 1]; e = [x + d[0] * (H + .6), z + d[1] * (H + .6)]; }
    if (c.nx !== key([n[1], n[2]])) { c.nx = key([n[1], n[2]]); c.p0 = c.x === null ? [x, z] : [c.x, c.z]; } const p = c.p0, u = a.f, q = (1 - u) * (1 - u), r = 2 * u * (1 - u), s = u * u; return [q * p[0] + r * x + s * e[0], q * p[1] + r * z + s * e[1], hd, 1]; }
  c.nx = null;
  if (n[0] === 'in') { const [x, z] = pos(a.start), [d, k] = c.dock, u = H + 1.5 + k * 2; return [x + d[0] * u, z + d[1] * u, Math.atan2(d[1], -d[0]), 1]; }
  return [c.x ?? 0, c.z ?? 0, null, Math.max(0, 1 - a.f * 2.2)];
}

function frame() { requestAnimationFrame(frame); draw(false); }
function draw(skip) {                                                          // skip: chi tinh vi tri, khong ve (de tua nhanh khi quay phim)
  const ms = clock(), t = ms / 1000, dt = Math.min(1, Math.max(0, t - last)), k1 = 1 - Math.exp(-dt / .09), k2 = 1 - Math.exp(-dt / .11); last = t; const W = cv.clientWidth, Hh = cv.clientHeight; if (cv._w !== W || cv._h !== Hh) { cv._w = W; cv._h = Hh; renderer.setSize(W, Hh, false); cam.aspect = W / Hh; cam.updateProjectionMatrix(); }
  if (!S || !world) return; const w = world, e = (ms - tS) / 1000 * S.ctl.speed; ctl.update(); w.tw.userData.tick(S.ctl.cut ? 0 : t); w.sv.userData.tick(t, !S.down);
  const hold = {}; S.cars.forEach((a, i) => a.holds.forEach(n => { if (n[0] === 'X') hold[n[1] + ',' + n[2]] = i; }));
  w.pads.forEach((q, k) => { q.material.color.set(k in hold ? COL[hold[k] % COL.length] : 0xffffff); q.material.opacity += ((k in hold ? .34 : 0) - q.material.opacity) * k2; });
  const ls = {}; S.lamps.forEach(l => { ls[key(l.x)] = l.s; }); w.lamps.forEach((l, k) => { l.o.visible = k in ls; l.o.userData.set(ls[k] === 'go' ? 'go' : 'stop', ls[k] === 'lost' ? (Math.sin(t * 9) > 0 ? 1 : .15) : 1); });
  S.cars.forEach((a, i) => { const c = w.cars[i], [x, z, h, k] = place(a, i), far = c.x === null || Math.hypot(x - c.x, z - c.z) > D * .75; const nx = far ? x : c.x + (x - c.x) * k1, nz = far ? z : c.z + (z - c.z) * k1, mv = far ? 0 : Math.hypot(nx - c.x, nz - c.z);
    let H1 = h; if (H1 === null) H1 = mv > .15 * dt ? Math.atan2(-(nz - c.z), nx - c.x) : c.h; let dh = Math.atan2(Math.sin(H1 - c.h), Math.cos(H1 - c.h)); c.h += far ? dh : dh * k2; c.x = nx; c.z = nz; c.k += (k - c.k) * k2;
    c.o.position.set(nx, 0, nz); c.o.rotation.y = c.h; c.o.scale.setScalar(Math.max(.001, c.k)); c.t.position.set(nx, 2.25, nz); c.t.visible = c.k > .5; c.r.position.set(nx, 0, nz); c.r.userData.set(a.dead ? 1 : a.lease / 7, a.dead ? C.bad : C.ok); c.o.userData.set(a.dead ? (Math.sin(t * 10) > 0 ? C.bad : 0x401018) : a.lease > 0 ? C.ok : a.wait ? 0xffb020 : 0x9cc4ff, a.dead ? .9 : .6); });
  const seen = new Set(); for (const f of S.forks) { seen.add(f.id); let o = w.forks.get(f.id); const [x, z] = pos(f.x), d = w.lamps.get(key(f.x)).d; if (!o) { o = makeForklift(); w.g.add(o); w.forks.set(f.id, o); }
    const line = H + .5 + 2.15, inn = f.wait ? 0 : f.in - (f.wait ? 0 : e), u = f.wait ? line : inn > 0 ? line + inn * 1.05 : line + inn * (2 * line / 3.4), s = Math.min(1, Math.max(.001, inn > 7 ? 8 - inn : u < -9 ? 11 + u : 1)); const lx = d[1] * .85, lz = -d[0] * .85;
    o.position.set(x + d[0] * u + lx, 0, z + d[1] * u + lz); o.rotation.y = Math.atan2(d[1], -d[0]); o.scale.setScalar(s); }
  w.forks.forEach((o, id) => { if (!seen.has(id)) { w.g.remove(o); w.forks.delete(id); } });
  if (skip !== true) renderer.render(scene, cam);
}

function ui() {
  const c = S.ctl, dead = S.cars.filter(a => a.dead), al = $('alarm'), wait = S.forks.filter(f => f.wait).length;
  al.textContent = S.down ? 'Máy chủ mất điện. AGV còn hạn thì đi nốt, hết hạn thì dừng trước vạch; đèn tự về đỏ.' : S.quiet > 0 ? 'Máy chủ bật lại, đã đọc sổ trên đĩa. Chờ ' + vn(S.quiet) + ' giây rồi mới cấp quyền.' : c.cut ? 'Mất mạng: xe chỉ đi nốt khi quyền còn hạn, sau đó dừng trước vạch.' : dead.length ? dead.map(a => 'AGV ' + a.id + ' chết máy trong giao cắt.').join(' ') + (S.lamps.length ? ' Đèn giữ đỏ' + (wait ? ', xe nâng đang chờ.' : '.') : '') : '';
  al.className = al.textContent ? 'on' : ''; $('cut').textContent = c.cut ? 'Nối lại mạng' : 'Cắt mạng'; $('cut').classList.toggle('on', c.cut); $('lamp').textContent = c.lamp ? 'Tắt đèn giao cắt' : 'Bật đèn giao cắt';
  const r = S.referee; $('kpi').innerHTML = [[r.crossing_conflicts + r.forklift_conflicts + r.segment_conflicts + r.forklift_meets_dead_agv, 'va chạm', 1], [S.laps, 'lượt xong'], [S.grants, 'quyền đã cấp'], [S.boots, 'lần máy chủ mất điện'], [S.dropped + '/' + S.sent, 'gói mất']].map(([v, l, z]) => `<div><b class="${z ? (v ? 'bad' : 'good') : ''}">${v}</b><span>${l}</span></div>`).join('');
  const E = S.events; if (E.length && E[E.length - 1].n !== evN) { evN = E[E.length - 1].n; $('ev').innerHTML = E.slice(-7).reverse().map(x => `<li class="${x.k}"><b>${x.who}</b> ${x.text}</li>`).join(''); }
}
const send = d => fetch('/ctl', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) }).catch(() => {});
export function feed(r) { if (!r.ready) return; S = r; tS = clock(); const k = r.run + '|' + JSON.stringify(r.crossings); if (k !== runKey) { runKey = k; build(); } ui(); }
async function poll() { try { feed(await (await fetch('/state')).json()); } catch (e) { $('alarm').textContent = 'Mất kết nối với chương trình'; $('alarm').className = 'on'; } setTimeout(poll, 150); }
$('cut').onclick = () => send({ cut: !S.ctl.cut }); $('kill').onclick = () => send({ kill: true }); $('out').onclick = () => send({ outage: true }); $('lamp').onclick = () => send({ lamp: !S.ctl.lamp });
$('fork').onclick = () => { const p = S.crossings[Math.floor(Math.random() * S.crossings.length)]; send({ fork: p }); };
let dn = null; cv.addEventListener('pointerdown', e => { dn = [e.clientX, e.clientY]; }); cv.addEventListener('pointerup', e => { if (!dn || Math.hypot(e.clientX - dn[0], e.clientY - dn[1]) > 5 || !world) return; const b = cv.getBoundingClientRect(), rc = new THREE.Raycaster(); rc.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), cam); const h = rc.intersectObjects([...world.pads.values()])[0]; if (h) send({ fork: h.object.userData.p }); });
window.vx = { cam, ctl, feed, draw, renderer, scene, get world() { return world; }, set clock(f) { clock = f; } };   // de quay phim: dong ho va trang thai do ben ngoai dua vao
if (!window.NOPOLL) { poll(); frame(); }
