"""He chay that cho CA LUOI giao cat: may chu bien + nhieu AGV trao doi goi UDP, co gay nhieu mang va trong tai.

Khac voi live.py (mot giao cat), o day moi AGV chay mot lo trinh qua nhieu giao cat (lap lai nhieu luot), va
may chu bien quan ly ca so do bang "giu cho theo nut":

  * Khi cap quyen qua giao cat X cho xe i (dang o doan S truoc X, sau X la doan S'), may chu ghi i dang giu
    {S, X, S'}. X va S' chi cap khi khong ai khac giu (giao cat suc chua 1, doan suc chua cap).
  * Xe bao "da qua X" (gui lai den khi may chu xac nhan); luc do may chu giai phong S va X, xe chi con giu S'.
    Giai phong chi xay ra khi CO BAO, nen tre hay mat goi chi lam may chu bao thu hon, khong lam mat an toan.
  * Xe gui yeu cau moi (so thu tu moi) cho cung giao cat thi quyen cu bi bo, may chu tra lai cho {S}.
  * Luat "exit": chi them dieu kien tren. Luat "banker": them dieu kien trang thai sau khi cap van an toan
    (con thu tu de tung xe lan luot mot minh chay het luot hien tai), nhu grid.py, Menh de 7.

Cua so thoi gian cua tung quyen van theo VeriCross (LeaseMonitor), nen AGV chi o trong giao cat khi dang co quyen.
Chiu loi: may chu ghi so cho xuong dia truoc moi ban tin cap quyen va xac nhan, nen mat dien roi bat lai van biet xe nao
dang giu nut nao; sau khi bat lai no cho het tam camera roi moi cap. Hai xe trung ma: xe thu hai bi tu choi.
Den giao cat (lamp.py): moi giao cat mot den cho xe nang, chi xanh khi khong AGV nao dang giu giao cat do.

Trong tai ghi khoang chiem cua moi xe tren moi giao cat va moi doan; dem chong lan; va bao "ket cung" khi ca doi xe
khong ai tien them buoc nao trong `stall_s` giay kich ban.
"""
from __future__ import annotations

import asyncio, json, math, os, secrets, tempfile, time
from dataclasses import dataclass, field, asdict

import numpy as np

from .grid import Grid, LOOP_DENSE
from .lamp import Lamp
from .live import Clock, Link, LiveConfig, _Proto, start_time
from .monitor import Grant, LeaseMonitor


@dataclass
class GridLiveConfig:
    grid: Grid = LOOP_DENSE
    policy: str = "banker"          # "exit", "banker" hoac "banker_plus"
    laps: int = 6                   # moi AGV chay lo trinh bao nhieu luot
    speed: float = 20.0
    seed: int = 2026
    profile: str = "wifi"
    loss: float = 0.02
    dup: float = 0.02
    stall_p: float = 0.0
    stall_s: float = 2.0
    v: float = 1.5
    a: float = 0.75
    t_r: float = 0.10
    margin: float = 0.2
    s_req: float = 3.0
    l_seg: float = 6.0              # m, doan giua hai giao cat (toi vach dung)
    l_cross: float = 4.0
    rho: float = 0.05
    drift: float = 0.02
    g: float = 0.10
    rtt_budget: float = 0.6
    retry: float = 1.0
    pass_retry: float = 0.5
    pause_min: float = 1.0
    pause_max: float = 4.0
    stall_after: float = 60.0       # giay kich ban khong ai tien buoc nao thi coi la ket cung
    fork_every: float = 0.0         # trung binh bao nhieu giay co mot xe nang o MOI giao cat tren lo trinh (0: tat)
    fork_occupy: float = 3.0
    horizon: float = 8.0            # camera thay xe nang truoc khi no vao giao cat bao nhieu giay
    witness_budget: int = 3000      # Banker+: so trang thai toi da khi tim chuoi chung kien
    fair: bool = True               # cong bang: nhuong cho xe cho lau hon neu xe do dang di duoc
    max_scenario: float = 3000.0
    # chiu loi va den giao cat
    journal: bool = True            # may chu ghi so cho xuong dia, mat dien van con
    restart_every: float = 0.0      # trung binh bao nhieu giay may chu mat dien mot lan (0: khong)
    down_s: float = 2.0             # moi lan mat dien bao lau
    lamp: bool = False              # den giao cat cho xe nang; nguoi lai tuan thu
    fork_clear: float = 3.5
    lamp_max: float = 4.7
    lamp_lead: float = 3.0
    lamp_poll: float = 0.25

    @property
    def s_dec(self) -> float:
        return self.v ** 2 / (2 * self.a) + self.v * self.t_r + self.margin

    @property
    def t_start(self) -> float:
        return start_time(self.l_cross + self.margin, self.v, self.a)

    def link_cfg(self) -> LiveConfig:
        return LiveConfig(profile=self.profile, loss=self.loss, dup=self.dup, stall_p=self.stall_p,
                          stall_s=self.stall_s, speed=self.speed)


# -------------------------------------------------------------------------------------------- may chu bien
@dataclass
class _AgvView:
    lap: int = -1
    pos: int = 0                    # chi so nut "on dinh" tren lo trinh (nhanh vao hoac doan)
    holds: set = field(default_factory=set)
    last_seq: int = 0
    pend: tuple | None = None       # (seq, xi, S, E) quyen dang mo
    active: bool = False            # dang trong mot luot
    wait: tuple | None = None       # (bat dau cho, xi, eta, need) neu yeu cau dang bi tu choi
    sid: int = 0                    # lan khoi dong cua xe: xe khac trung ma, hoac xe vua khoi dong lai, co so khac


class GridEdge:
    def __init__(self, cfg: GridLiveConfig, clock: Clock, link: Link, state: str | None = None):
        self.cfg, self.clock, self.link, self.state = cfg, clock, link, state
        self.routes = cfg.grid.routes()
        self.cap = cfg.grid.cap
        self.view = [_AgvView() for _ in self.routes]
        self.transport = None
        self.down, self.boots, self.quiet = False, 0, float("-inf")
        self.lamp_until: dict = {}                          # giao cat -> luc muon nhat den con co the xanh
        self.lamp_want: dict = {}                           # giao cat -> lan cuoi xe nang can qua ma den phai do
        self.alarmed: set = set()
        self.lamp_on = True                                 # bang dieu khien tat duoc den
        self.requests = self.grants = self.refused = self.refused_banker = self.refused_fork = self.refused_fair = 0
        self.plan: list = []                                # chuoi chung minh trang thai hien tai an toan
        self.plan_used = 0
        self.on_event = lambda *a: None                     # (loai, xe, nut, ly do): cho bang dieu khien
        self.forks: dict = {}                               # giao cat -> [(vao, ra)] xe nang camera da thay

    # ---- mat dien va bat lai
    def _save(self):
        """Ghi so cho xuong dia TRUOC khi gui cap quyen / xac nhan. Sau khi bat lai, so nay la tat ca nhung gi may chu biet."""
        if self.state:
            tmp = self.state + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"view": [[v.lap, v.pos, sorted(map(list, v.holds)), v.last_seq, v.pend, v.active, v.sid] for v in self.view],
                           "plan": self.plan}, f)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp, self.state)

    def crash(self):
        """Mat dien: moi thu trong bo nho bien mat, goi toi trong luc nay bi bo."""
        self.down = True
        self.view, self.plan, self.forks = [_AgvView() for _ in self.routes], [], {}
        self.lamp_until, self.lamp_want, self.alarmed = {}, {}, set()

    def reboot(self):
        self.boots += 1
        if self.state and os.path.exists(self.state):
            with open(self.state, encoding="utf-8") as f:
                d = json.load(f)
            self.view = [_AgvView(lap, pos, {tuple(n) for n in holds}, seq, tuple(pend) if pend else None, active, None, sid)
                         for lap, pos, holds, seq, pend, active, sid in d["view"]]
            self.plan = d["plan"]
        if self.state:                                      # xe nang da thay truoc khi mat dien, va loi hua cho den, da quen het
            self.quiet = self.clock.now() + (self.cfg.horizon + self.cfg.fork_occupy if self.cfg.fork_every > 0 else self.cfg.g)
        self.down = False

    # ---- den giao cat
    def lamp_promise(self, node, call: bool) -> tuple[float, str]:
        c, t = self.cfg, self.clock.now()
        if t < self.quiet:
            return 0.0, "boot"
        if not self.lamp_on:
            return 0.0, "off"
        if not (call or any(s - c.lamp_lead <= t < e for s, e in self.forks.get(node, []))):
            return 0.0, "idle"
        if self._holders(node, None):
            self.lamp_want[node] = t
            return 0.0, "agv"
        self.lamp_until[node] = max(self.lamp_until.get(node, 0.0), t + c.lamp_max)
        return c.lamp_max, "ok"

    def camera_sees(self, node, t_in, t_out, quiet=False):
        if self.down:
            return
        fs = self.forks.setdefault(node, [])
        fs[:] = [f for f in fs if f[1] > self.clock.now() - 5]
        fs.append((t_in, t_out))
        if not quiet:
            self.on_event("fork", None, node, "")

    def _holders(self, node, exclude):
        return sum(1 for j, v in enumerate(self.view) if j != exclude and v.active and node in v.holds)

    def _normalized(self, cand_i, cand_xi):
        """Vi tri moi xe dang chay sau khi moi quyen dang mo duoc dung xong (xe da co quyen luon qua duoc ma
        khong can ai nhuong, nen co the coi nhu da qua). Tra ve {xe: chi so doan/nhanh}; xe ra het thi bo."""
        pos = {}
        for j, v in enumerate(self.view):
            if not v.active:
                continue
            xi = cand_xi if j == cand_i else (v.pend[1] if v.pend else None)
            p = xi + 1 if xi is not None else v.pos
            if self.routes[j][p][0] != "out":
                pos[j] = p
        return pos

    def _seq_ok(self, pos) -> bool:
        left, occ = set(pos), {}
        for j, p in pos.items():
            occ[self.routes[j][p]] = occ.get(self.routes[j][p], 0) + 1
        while left:
            moved = False
            for j in list(left):
                r = self.routes[j]
                if all(occ.get(m, 0) < self.cap(m) for m in r[pos[j] + 2:-1:2]):
                    occ[r[pos[j]]] -= 1; left.remove(j); moved = True
            if not moved:
                return False
        return True

    def _seq_plan(self, pos):
        """Thu tu tuan tu dua moi xe ra het, duoi dang danh sach buoc (ten xe lap lai moi buoc); None neu khong co."""
        left, occ, plan = set(pos), {}, []
        for j, p in pos.items():
            occ[self.routes[j][p]] = occ.get(self.routes[j][p], 0) + 1
        while left:
            moved = False
            for j in sorted(left):
                r = self.routes[j]
                if all(occ.get(m, 0) < self.cap(m) for m in r[pos[j] + 2:-1:2]):
                    occ[r[pos[j]]] -= 1; left.remove(j); moved = True
                    plan += [j] * len(range(pos[j] + 2, len(r), 2))
            if not moved:
                return None
        return plan

    def _find_plan(self, cand_i, cand_xi):
        """Chuoi di chuyen chung minh trang thai sau khi cap quyen la an toan (Menh de 7), hoac None.

        Banker: chi thu thu tu tuan tu. Banker+: them tim chuoi xen ke co ngan sach; het ngan sach thi dung
        chuoi da luu tu lan cap truoc neu buoc dau cua no chinh la buoc dang xin. Nho vay ngan sach nho den
        dau thi luon con it nhat mot xe duoc di: xe dung dau chuoi da luu."""
        pos = self._normalized(cand_i, cand_xi)
        plan = self._seq_plan(pos)
        if plan is not None or self.cfg.policy != "banker_plus":
            return plan
        ids = sorted(pos)
        seen, stack = set(), [(tuple(pos[j] for j in ids), ())]
        while stack and len(seen) < self.cfg.witness_budget:
            cur, path = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            live = {j: p for j, p in zip(ids, cur) if self.routes[j][p][0] != "out"}
            tail = self._seq_plan(live)
            if tail is not None:
                return list(path) + tail
            occ = {}
            for j, p in live.items():
                occ[self.routes[j][p]] = occ.get(self.routes[j][p], 0) + 1
            for k, (j, p) in enumerate(zip(ids, cur)):
                r = self.routes[j]
                if r[p][0] == "out":
                    continue
                nxt = r[p + 2]
                if nxt[0] == "out" or occ.get(nxt, 0) < self.cap(nxt):
                    stack.append((cur[:k] + (p + 2,) + cur[k + 1:], path + (j,)))
        if self.plan and self.plan[0] == cand_i:
            self.plan_used += 1
            return self.plan[1:]
        return None

    def _safe(self, cand_i, cand_xi) -> bool:
        return self._find_plan(cand_i, cand_xi) is not None

    def on_msg(self, msg, addr):
        if self.down:
            return
        t = msg.get("t")
        if t == "lamp":
            node = ("X", *map(int, str(msg["id"]).split(",")))
            D, _ = self.lamp_promise(node, bool(msg.get("call")))
            self.link.send(self.transport, json.dumps({"t": "lampk", "id": msg["id"], "n": msg["n"], "D": D}).encode(), addr); return
        i = int(msg.get("agv", -1))
        if not 0 <= i < len(self.routes):
            return
        v, r = self.view[i], self.routes[i]
        lap, sid = int(msg.get("lap", -1)), int(msg.get("sid", 0))
        if t == "clear":                                     # nguoi da kiem tra tan noi: xe i khong con tren so do
            self.view[i] = _AgvView(lap=v.lap)
            self.plan = [j for j in self.plan if j != i]
            self.alarmed.discard(i); self._save(); return
        if v.active and v.sid != sid:                        # hai xe trung ma, hoac xe khoi dong lai giua duong
            if i not in self.alarmed:
                self.alarmed.add(i); self.on_event("sid", i, r[1], "")
            return
        if t == "pass":
            xi = int(msg["x"])
            if lap == v.lap and v.active and xi > v.pos:
                nxt = r[xi + 1]
                v.pos = xi + 1
                v.holds = set() if nxt[0] == "out" else {nxt}
                v.pend, v.wait = None, None
                if nxt[0] == "out":
                    v.active = False
                self._save()
                self.on_event("pass", i, r[xi], "")
            self.link.send(self.transport, json.dumps({"t": "ack", "agv": i, "x": int(msg["x"]), "lap": lap}).encode(), addr)
            return
        if t != "req":
            return
        self.requests += 1
        seq, xi = int(msg["seq"]), int(msg["x"])
        if lap < v.lap or (lap == v.lap and seq < v.last_seq):
            return                                           # ban tin cu
        if lap > v.lap:                                      # bat dau luot moi tai nhanh vao rieng
            v.lap, v.pos, v.holds, v.pend, v.active, v.last_seq, v.wait, v.sid = lap, 0, {r[0]}, None, True, 0, None, sid
            # xe moi dung o nhanh rieng, khong chan ai: xep ca lo trinh cua no vao cuoi chuoi
            self.plan = [j for j in self.plan if j != i] + [i] * len(range(2, len(r), 2))
        if seq == v.last_seq and v.pend and v.pend[0] == seq:
            self._send_grant(i, addr); return                # yeu cau lap: gui lai
        v.last_seq = seq
        if xi > v.pos + 1:                                   # xe da qua giao cat truoc (bao "da qua" chua toi)
            v.pos = xi - 1
            v.holds = {r[xi - 1]}
        if v.pend is not None and v.pend[1] == v.pos + 1:    # bo quyen chua dung: cho phia sau vua tra lai con trong,
            self.plan = [i] + self.plan                      # nen buoc do dat lai dau chuoi van hop le
        v.pend = None
        v.holds = {r[v.pos]}                                 # bo quyen cu (neu co): chi con giu cho dang dung
        eta, need = float(msg["eta"]), float(msg["need"])
        now = self.clock.now()
        ok, why, E = self._check(i, xi, eta, need, now)
        if ok and self.cfg.fair and self._someone_older_can_go(i, xi, now):
            ok, why = False, "fair"
        if not ok:
            self.refused += 1
            self.refused_fork += why == "fork"
            self.refused_banker += why == "banker"
            self.refused_fair += why == "fair"
            self.on_event("refuse", i, r[xi], why)
            if v.wait is None or v.wait[1] != xi:
                v.wait = (now, xi, eta, need)
            else:
                v.wait = (v.wait[0], xi, eta, need)
            return
        X, after = r[xi], r[xi + 1]
        v.holds = {r[v.pos], X} | (set() if after[0] == "out" else {after})
        if self.cfg.policy in ("banker", "banker_plus"):
            self.plan = self._find_plan(i, xi)
        v.pend, v.wait = (seq, xi, 0.0, E), None
        self._save()
        self.grants += 1
        self.on_event("grant", i, X, "")
        self._send_grant(i, addr)

    def _check(self, i, xi, eta, need, now):
        """Cac dieu kien cap quyen qua giao cat xi cho xe i (khong thay doi trang thai)."""
        c, r, v = self.cfg, self.routes[i], self.view[i]
        X, after = r[xi], r[xi + 1]
        base = eta + need
        E = base + c.rtt_budget + 2 * c.rho * base + c.g
        if now < self.quiet:
            return False, "boot", E
        if self._holders(X, i) >= 1 or (after[0] != "out" and self._holders(after, i) >= self.cap(after)):
            return False, "busy", E
        if now <= self.lamp_until.get(X, -1.0) + c.g or now - self.lamp_want.get(X, -9.0) < 1.0:
            return False, "lamp", E                          # den con co the xanh, hoac xe nang dang cho den
        if c.fork_every > 0:                                 # xe nang: cua so khong duoc cham xe nang da thay,
            if E + c.g > c.horizon or any(fs < now + E + c.g and fe + c.g > now   # va phai ket thuc truoc khi xe
                                          for fs, fe in self.forks.get(X, [])):   # nang chua thay co the toi
                return False, "fork", E
        if c.policy in ("banker", "banker_plus") and not self._safe(i, xi):
            return False, "banker", E
        return True, "", E

    def _someone_older_can_go(self, i, xi, now) -> bool:
        """Cong bang: co xe j cho lau hon i, tranh cung giao cat hoac cung doan phia sau, va j di duoc ngay luc nay?
        Chi nhuong khi j di duoc, nen luat nay khong lam mat tien trien (khong gay ket cung)."""
        r, v = self.routes[i], self.view[i]
        X, after = r[xi], r[xi + 1]
        since_i = v.wait[0] if v.wait and v.wait[1] == xi else now
        for j, w in enumerate(self.view):
            if j == i or not w.active or w.wait is None or w.pend is not None or w.wait[0] >= since_i:
                continue
            rj, xj = self.routes[j], w.wait[1]
            if xj != w.pos + 1:
                continue                                     # thong tin cho cua j da cu
            if rj[xj] != X and not (after[0] != "out" and rj[xj + 1] == after):
                continue
            if self._check(j, xj, w.wait[2], w.wait[3], now)[0]:
                return True
        return False

    def _send_grant(self, i, addr):
        v = self.view[i]
        seq, xi, S, E = v.pend
        self.link.send(self.transport, json.dumps({"t": "grant", "agv": i, "seq": seq, "x": xi, "lap": v.lap,
                                                   "S": S, "E": E}).encode(), addr)


# ------------------------------------------------------------------------------------------------- AGV
@dataclass
class GridAgvStats:
    id: str
    laps: int = 0
    crossings: int = 0
    passed_moving: int = 0
    stops: int = 0
    wait_s: float = 0.0
    max_wait_s: float = 0.0
    requests: int = 0
    grants_rejected: int = 0
    waits: list = field(default_factory=list)


class GridAgv:
    def __init__(self, idx, cfg: GridLiveConfig, clock: Clock, link: Link, edge_addr, rng, log, progress):
        self.i, self.cfg, self.clock, self.link, self.edge_addr, self.rng = idx, cfg, clock, link, edge_addr, rng
        self.route = cfg.grid.routes()[idx]
        self.eps = float(rng.uniform(-cfg.drift, cfg.drift))
        self.mon = LeaseMonitor(cfg.rho)
        self.stats = GridAgvStats("ABCDEFGHIJKLMNOP"[idx])
        self.log, self.progress = log, progress
        self.transport = None
        self.ev = asyncio.Event()
        self.lap = 0
        self.cur_x = None
        self.acked: set = set()
        self.stop = False
        self.sid = secrets.randbits(48)
        self.kill, self.dead, self.t_go = 0.0, None, 0.0      # kill: chet may bao nhieu giay o giao cat ke tiep
        self.motion = ("hold", 0, 0.0, 0.0, 0.0)              # chi de ve: (kieu, chi so nut, t0, t1, t2)

    def local(self, t=None):
        return (1 + self.eps) * (self.clock.now() if t is None else t)

    def true(self, tl):
        return tl / (1 + self.eps)

    def send_req(self, xi, eta, need):
        seq = self.mon.request(self.local())
        self.cur_x = xi
        self.ev.clear()
        self.stats.requests += 1
        self.link.send(self.transport, json.dumps({"t": "req", "agv": self.i, "seq": seq, "x": xi, "lap": self.lap,
                                                   "sid": self.sid, "eta": eta, "need": need}).encode(), self.edge_addr)

    def on_msg(self, msg, addr):
        if int(msg.get("agv", -1)) != self.i:
            return
        if msg.get("t") == "ack":
            self.acked.add((int(msg["lap"]), int(msg["x"])))
            return
        if msg.get("t") != "grant":
            return
        if int(msg.get("lap", -1)) != self.lap or int(msg.get("x", -1)) != self.cur_x:
            self.stats.grants_rejected += 1; return
        if self.mon.on_grant(Grant(int(msg["seq"]), float(msg["S"]), float(msg["E"])), self.local()):
            self.ev.set()
        else:
            self.stats.grants_rejected += 1

    def where(self) -> tuple[int, float]:
        """Vi tri de ve: (chi so nut tren lo trinh, phan duong 0..1 trong nut do)."""
        c, (kind, q, t0, t1, t2), t = self.cfg, self.motion, self.clock.now()
        if self.dead and t > self.dead[0]:                       # xe chet may dung giua giao cat
            t = max(self.dead[0], t - self.dead[1])
        vt, cl = c.v * (1 + self.eps), lambda x: max(0.0, min(1.0, x))
        if kind == "hold":
            return q, 1.0
        if kind == "start":
            return q, cl((t - t0) / max(t1 - t0, 1e-9)) ** 2
        if kind == "out":
            return q, cl((t - t0) * vt / c.l_seg)
        if kind == "roll" or (kind == "pass" and t < t1):
            return q, cl((t - t0) * vt / c.l_seg)
        if kind == "pass":
            return q + 1, cl((t - t1) / max(t2 - t1, 1e-9))
        u = max(0.0, (t - t0) * (1 + self.eps))
        d = c.v * min(u, c.t_r) + (lambda b: c.v * b - c.a * b * b / 2)(min(max(u - c.t_r, 0.0), c.v / c.a))
        return q, cl((c.l_seg - c.s_dec + d) / c.l_seg)

    async def _report_pass(self, lap, xi):
        while (lap, xi) not in self.acked and not self.stop:
            self.link.send(self.transport, json.dumps({"t": "pass", "agv": self.i, "x": xi, "lap": lap, "sid": self.sid}).encode(),
                           self.edge_addr)
            await self.clock.sleep(self.cfg.pass_retry)

    def _occupy(self, node, t_in, t_out):
        self.log.append((node, self.stats.id, t_in, t_out))

    def _cross(self, node, t_in, t_out) -> float:
        """Chiem giao cat; neu bi lam chet may thi nam lai them. Doan nam chet ghi ten co dau ! de trong tai tach rieng."""
        self._occupy(node, t_in, t_out)
        self.dead = None
        if self.kill:
            self.dead, self.kill = (t_in + .68 * (t_out - t_in), self.kill), 0.0
            self.log.append((node, self.stats.id + "!", t_out, t_out + self.dead[1]))
            return t_out + self.dead[1]
        return t_out

    def _moved(self):
        self.progress[0] = self.clock.now()

    async def _from_stop(self, xi, t_stop) -> float:
        c = self.cfg
        last = -1e9
        while not self.stop:
            now_l, w = self.local(), self.mon.window()
            if w and w[0] <= now_l and now_l + c.t_start <= w[1]:
                t_go = self.clock.now()
                t_out = t_go + c.t_start / (1 + self.eps)
                self.t_go, self.motion = t_go, ("start", xi, t_go, t_out, 0.0)
                t_out = self._cross(self.route[xi], t_go, t_out)
                self.stats.wait_s += t_go - t_stop
                self.stats.max_wait_s = max(self.stats.max_wait_s, t_go - t_stop)
                self.stats.waits.append(t_go - t_stop)
                self._moved()
                await self.clock.sleep_until(t_out)
                return t_out
            if w and now_l < w[0] and w[0] + c.t_start <= w[1]:
                await self.clock.sleep_until(self.true(w[0]) + 1e-4); continue
            if self.local() - last >= c.retry * (1 + self.eps) or (w and now_l + c.t_start > w[1]):
                last = self.local()
                self.send_req(xi, c.rtt_budget, c.t_start)
            try:
                await asyncio.wait_for(self.ev.wait(), timeout=c.retry / c.speed)
            except asyncio.TimeoutError:
                pass
        return self.clock.now()

    async def run(self):
        c, vt = self.cfg, self.cfg.v * (1 + self.eps)
        await self.clock.sleep(float(self.rng.uniform(0, 3)))
        reporters = []
        for lap in range(c.laps):
            if self.stop:
                break
            self.lap = lap
            self.mon.revoke()
            self.motion = ("hold", 0, 0.0, 0.0, 0.0)
            xi = 1
            t_seg_in = self.clock.now()
            t_exit = await self._from_stop(xi, self.clock.now())     # xuat phat tu vach dung cua nhanh vao
            while not self.stop:
                self.stats.crossings += 1
                self.mon.revoke()
                reporters.append(asyncio.create_task(self._report_pass(lap, xi)))
                nxt = self.route[xi + 1]
                if nxt[0] == "out":
                    self.motion = ("out", xi + 1, t_exit, 0.0, 0.0)
                    break
                xi2 = xi + 2
                self.motion = ("roll", xi + 1, t_exit, 0.0, 0.0)
                t0 = t_exit                                          # vao doan nxt
                await self.clock.sleep_until(t0 + (c.l_seg - c.s_req) / vt)
                self.send_req(xi2, c.s_req / c.v, c.l_cross / c.v)
                t_dec = t0 + (c.l_seg - c.s_dec) / vt
                await self.clock.sleep_until(t_dec)
                enter_l = self.local(t_dec) + c.s_dec / c.v
                w = self.mon.window()
                if w and w[0] <= enter_l and enter_l + c.l_cross / c.v <= w[1]:
                    t_in = t_dec + c.s_dec / vt
                    t_out = t_in + c.l_cross / vt
                    self._occupy(nxt, t0, t_in)
                    self.motion = ("pass", xi + 1, t0, t_in, t_out)
                    t_out = self._cross(self.route[xi2], t_in, t_out)
                    self.stats.passed_moving += 1
                    self._moved()
                    await self.clock.sleep_until(t_out)
                    t_exit = t_out
                else:
                    self.stats.stops += 1
                    self.motion = ("brake", xi + 1, t_dec, 0.0, 0.0)
                    t_stop = t_dec + (c.t_r + c.v / c.a) / (1 + self.eps)
                    await self.clock.sleep_until(t_stop)
                    t_exit = await self._from_stop(xi2, t_stop)
                    self._occupy(nxt, t0, self.t_go)
                xi = xi2
            if self.stop:
                break
            self.stats.laps += 1
            self._moved()
            await self.clock.sleep(float(self.rng.uniform(c.pause_min, c.pause_max)))
        if reporters:                       # luot cuoi: doi may chu xac nhan da ra roi moi tat may
            await asyncio.gather(*reporters, return_exceptions=True)
        self.stop = True
        for t in reporters:
            t.cancel()


# --------------------------------------------------------------------------------------------- trong tai
FORK = "xe nâng"


def referee(log, seg_cap: int = 1) -> dict:
    """Dem chong lan tren cung mot nut: giao cat toi da 1 xe (ke ca xe nang), doan toi da seg_cap xe."""
    by_node = {}
    for node, who, a, b in log:
        by_node.setdefault(node, []).append((a, b, who))
    cross = seg = fork = dead = 0
    for node, items in by_node.items():
        cap = 1 if node[0] == "X" else seg_cap
        items.sort()
        for k, (a1, b1, w1) in enumerate(items):
            over = [w2 for a2, b2, w2 in items[k + 1:] if a2 < b1 - 1e-9 and w2.rstrip("!") != w1.rstrip("!")]
            if node[0] == "X":
                for w2 in over:
                    if FORK in (w1, w2):
                        dead += "!" in w1 + w2; fork += "!" not in w1 + w2
                    else:
                        cross += 1
        if node[0] != "X":                                   # doan: quet theo thoi gian, dem lan vuot suc chua
            n = 0
            for _, d in sorted([(a_, 1) for a_, _, _ in items] + [(b_, -1) for _, b_, _ in items], key=lambda x: (x[0], x[1])):
                n += d
                seg += n > cap and d == 1
    return {"crossing_conflicts": cross, "forklift_conflicts": fork, "segment_conflicts": seg,
            "forklift_meets_dead_agv": dead}


class Lamps:
    """Mot den cho moi giao cat, dung chung mot cong UDP."""

    def __init__(self, cfg, clock, link, addr, nodes):
        self.by = {n: Lamp(cfg, clock, link, addr, f"{n[1]},{n[2]}") for n in nodes}
        self.tasks, self.transport = [], None

    async def start(self):
        self.transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: _Proto(lambda m, a: [x.on_msg(m) for x in self.by.values()]), local_addr=("127.0.0.1", 0))
        for x in self.by.values():
            x.transport = self.transport
            self.tasks.append(asyncio.create_task(x.run()))

    def close(self):
        for t in self.tasks:
            t.cancel()
        if self.transport:
            self.transport.close()


async def drive_forklift(cfg, clock, edge, node, log, lamps=None, obey=True, view=None):
    """Mot xe nang: camera thay truoc `horizon` giay. Co den thi nguoi lai dung truoc vach cho den khi den xanh."""
    t_in = clock.now() + cfg.horizon
    edge.camera_sees(node, t_in, t_in + cfg.fork_occupy)
    me = {"node": node, "in": t_in, "wait": False, "go": None}
    if view is not None:
        view.append(me)
    if lamps is None:
        me["go"] = t_in
        log.append((node, FORK, t_in, t_in + cfg.fork_occupy)); return
    await clock.sleep_until(t_in)
    while obey and not lamps.by[node].green():
        me["wait"] = True
        edge.camera_sees(node, clock.now(), clock.now() + cfg.fork_occupy, quiet=True)
        await clock.sleep(0.2)
    t = clock.now()
    me["wait"], me["go"] = False, t
    log.append((node, FORK, t, t + cfg.fork_occupy))
    edge.camera_sees(node, t, t + cfg.fork_occupy, quiet=True)


async def _forklifts(cfg, clock, edge, rng, log, stop, lamps=None):
    """Moi giao cat tren lo trinh co xe nang toi ngau nhien."""
    nodes = sorted({n for r in edge.routes for n in r if n[0] == "X"})
    nxt, tasks = {n: float(rng.exponential(cfg.fork_every)) for n in nodes}, set()
    try:
        while not stop.is_set():
            await clock.sleep(0.5)
            now = clock.now()
            for n in nodes:
                if now >= nxt[n]:
                    d = asyncio.create_task(drive_forklift(cfg, clock, edge, n, log, lamps))
                    tasks.add(d); d.add_done_callback(tasks.discard)
                    nxt[n] = now + cfg.fork_occupy + float(rng.exponential(cfg.fork_every))
    finally:
        for d in list(tasks):
            d.cancel()


async def _outages(cfg, clock, edge, rng):
    """May chu mat dien roi bat lai, lap di lap lai."""
    while True:
        await clock.sleep(float(rng.uniform(.5, 1.5) * cfg.restart_every))
        edge.crash()
        await clock.sleep(cfg.down_s)
        edge.reboot()


async def run_live_grid(cfg: GridLiveConfig, hook=None) -> dict:
    loop = asyncio.get_running_loop()
    rng = np.random.default_rng(cfg.seed)
    clock = Clock(cfg.speed)
    lc = cfg.link_cfg()
    up, down = Link(lc, rng, clock=clock), Link(lc, rng, clock=clock)
    tmp = tempfile.TemporaryDirectory() if cfg.journal else None
    edge = GridEdge(cfg, clock, down, os.path.join(tmp.name, "so_cho.json") if tmp else None)
    edge.transport, _ = await loop.create_datagram_endpoint(lambda: _Proto(edge.on_msg), local_addr=("127.0.0.1", 0))
    addr = edge.transport.get_extra_info("sockname")
    log, progress = [], [0.0]
    cars = []
    for i in range(len(edge.routes)):
        a = GridAgv(i, cfg, clock, up, addr, np.random.default_rng(rng.integers(1 << 31)), log, progress)
        a.transport, _ = await loop.create_datagram_endpoint(lambda a=a: _Proto(a.on_msg), local_addr=("127.0.0.1", 0))
        cars.append(a)
    tasks = [asyncio.create_task(a.run()) for a in cars]
    fstop, lamps = asyncio.Event(), None
    if cfg.lamp:
        lamps = Lamps(cfg, clock, up, addr, sorted({n for r in edge.routes for n in r if n[0] == "X"}))
        await lamps.start()
    ftask = asyncio.create_task(_forklifts(cfg, clock, edge, np.random.default_rng(rng.integers(1 << 31)), log, fstop, lamps)) \
        if cfg.fork_every > 0 else None
    otask = asyncio.create_task(_outages(cfg, clock, edge, np.random.default_rng(cfg.seed + 77))) if cfg.restart_every > 0 else None
    if hook:
        hook({"edge": edge, "cars": cars, "clock": clock, "links": (up, down), "net": lc, "log": log, "progress": progress,
              "lamps": lamps})
    t_wall = time.monotonic()
    gridlock = False
    try:
        while not all(t.done() for t in tasks):
            await clock.sleep(2.0)
            now = clock.now()
            if now - progress[0] > cfg.stall_after or now > cfg.max_scenario:
                gridlock = now - progress[0] > cfg.stall_after
                for a in cars:
                    a.stop = True
                await asyncio.sleep(0.05)
                for t in tasks:
                    t.cancel()
                break
        await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        for t in tasks:
            t.cancel()
        fstop.set()
        for t in (ftask, otask):
            if t:
                t.cancel()
        if lamps:
            lamps.close()
        for a in cars:
            a.transport.close()
        edge.transport.close()
        if tmp:
            tmp.cleanup()
    t_end = max((b for n, w, a_, b in log if w != FORK), default=0)
    log = [x for x in log if x[1] != FORK or x[2] < t_end]      # bo xe nang den sau khi AGV cuoi cung xong
    ref = referee(log, cfg.grid.seg_cap)
    waits = [w for a in cars for w in a.stats.waits]
    laps = sum(a.stats.laps for a in cars)
    stuck = []
    if gridlock:
        for j, v in enumerate(edge.view):
            if v.active:
                stuck.append(f"{cars[j].stats.id}: máy chủ thấy đang giữ " + ", ".join(sorted(_node_vn(n) for n in v.holds)))
    return {"policy": cfg.policy, "agvs": len(cars), "laps_planned": cfg.laps * len(cars), "laps_done": laps,
            "gridlock": gridlock, "scenario_s": round(clock.now(), 1), "wall_s": round(time.monotonic() - t_wall, 1),
            "crossings": sum(a.stats.crossings for a in cars), **ref,
            "stops": sum(a.stats.stops for a in cars), "passed_moving": sum(a.stats.passed_moving for a in cars),
            "laps_per_hour": round(3600 * laps / max(clock.now(), 1e-9), 1),
            "edge_grants": edge.grants, "edge_refused": edge.refused, "refused_by_banker": edge.refused_banker,
            "refused_by_forklift": edge.refused_fork, "forklifts": sum(1 for x in log if x[1] == FORK),
            "refused_for_fairness": edge.refused_fair, "saved_plan_used": edge.plan_used,
            "wait_p95_s": round(float(np.percentile(waits, 95)), 1) if waits else 0.0,
            "wait_max_s": round(max(waits), 1) if waits else 0.0,
            "packets": up.sent + down.sent, "dropped": up.dropped + down.dropped,
            "server_restarts": edge.boots, "stuck": stuck, "agvs_detail": [{k: v for k, v in asdict(a.stats).items() if k != "waits"} for a in cars]}


def _node_vn(n):
    if n[0] == "X":
        return f"giao cắt ({n[1]},{n[2]})"
    if n[0] == "S":
        return f"đoạn ({n[1]},{n[2]})→({n[3]},{n[4]})"
    return "nhánh vào"


def run(cfg: GridLiveConfig) -> dict:
    return asyncio.run(run_live_grid(cfg))
