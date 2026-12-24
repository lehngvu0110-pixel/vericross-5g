"""Chay that giao thuc quyen di qua socket UDP (software-in-the-loop).

May chu bien va cac AGV la cac tien trinh mang that: moi ban tin la mot goi UDP JSON gui qua socket.
Chi co xe (dong hoc) va camera la mo phong. Co hai che do:

1. Mot may, co trong tai (`vericross live`): may chu bien, hai AGV, xe nang va mot "bo gay nhieu" mang
   (tre theo ho so, mat goi, lap goi, dao thu tu vi tre ngau nhien) chay tren 127.0.0.1. Trong tai doc
   lap ghi khoang thoi gian moi xe chiem giao cat theo dong ho chung va dem va cham.
2. Nhieu may (`vericross edge` tren laptop, `vericross agv` tren may khac noi qua 5G/4G/Wi-Fi):
   giao thuc chay qua mang that, khong gay nhieu nhan tao; moi AGV tu bao cao so lan dung, do tre cap quyen.

Thoi gian kich ban co the chay nhanh hon thuc (--speed): moi khoang thoi gian, ke ca do tre gay nhieu,
deu chia cho speed, nen ket qua tuong duong. Voi mang that phai de speed = 1.

Ban tin:
  AGV -> may chu: {"t": "req",   "agv": "A", "seq": 7, "eta": 2.0, "need": 2.67}
  may chu -> AGV: {"t": "grant", "agv": "A", "seq": 7, "S": 0.0, "E": 5.84}
  AGV -> may chu: {"t": "out",   "agv": "A", "sid": 123, "seq": 7}      da ra khoi giao cat, gui lai toi khi co "outk"
  nguoi  -> may chu: {"t": "clear", "agv": "A"}                         da kiem tra tan noi: xe A khong o trong giao cat
S, E tinh tu luc may chu cap (giay, dong ho may chu). AGV dung LeaseMonitor (ba quy tac da chung minh).
"""
from __future__ import annotations

import asyncio, hmac, json, math, os, secrets, time
from dataclasses import dataclass, field, asdict, replace  # noqa: F401

import numpy as np

from .model import PROFILES, Profile
from .monitor import DriftGuard, Grant, LeaseMonitor


def start_time(dist: float, v: float, a: float) -> float:
    """Tu dung yen di het dist met: tang toc deu a toi toc do v roi giu nguyen v."""
    ramp = v * v / (2 * a)
    return math.sqrt(2 * dist / a) if dist <= ramp else v / a + (dist - ramp) / v


@dataclass
class LiveConfig:
    design: str = "vericross"      # "vericross" hoac "naive" (thiet ke N: tinh han tu luc nhan, khong bu lech dong ho)
    profile: str | Profile = "wifi"
    loss: float = 0.02             # xac suat mat moi goi (moi chieu)
    dup: float = 0.02              # xac suat goi den hai lan
    stall_p: float = 0.0           # xac suat goi bi ket them (gia lap chuyen vung Wi-Fi / mat song ngan)
    stall_s: float = 2.0           # thoi gian ket toi da (giay); thuc te lay ngau nhien trong [stall_s/2, stall_s]
    laps: int = 30                 # so luot moi AGV di qua giao cat
    speed: float = 10.0            # chay nhanh gap bao nhieu lan thoi gian thuc
    seed: int = 2026
    # dong hoc (m, m/s, s)
    v: float = 1.5
    a: float = 0.75
    t_r: float = 0.10
    margin: float = 0.2
    s_req: float = 3.0
    l_cross: float = 4.0
    start: float = 8.0
    # giao thuc
    rho: float = 0.05              # can tren lech dong ho AGV ma bo giam sat bu
    drift: float = 0.04            # lech dong ho thuc cua moi AGV, lay ngau nhien trong [-drift, drift]
    drift_fixed: tuple | None = None   # ep lech dong ho tung AGV (vi du (0.09, 0.0)) de thu bo giam sat gia dinh
    guard: bool = True             # giam sat gia dinh lech dong ho luc chay (DriftGuard)
    calib_s: float = 15.0          # giay hieu chuan dong ho truoc luot dau
    rho_max: float = 0.15          # lech do duoc vuot muc nay thi AGV vao che do an toan (khong chay)
    g: float = 0.10                # khoang dem giua hai cua so
    horizon: float = 8.0           # tam camera: xe nang vao giao cat 'horizon' giay sau khi camera thay
    rtt_budget: float = 0.6        # may chu chua them mot vong khu hoi vao cua so
    retry: float = 1.0             # AGV dang dung gui lai yeu cau moi retry giay (phai > khu hoi toi da)
    fork_every: float = 25.0       # trung binh giay giua hai xe nang
    fork_occupy: float = 3.0
    pause_min: float = 5.0         # AGV di vong khac roi quay lai giao cat sau pause giay
    pause_max: float = 20.0
    # chiu loi thiet bi (vericross chaos)
    confirm_exit: bool = False     # may chu chi cap cho xe khac sau khi xe dang giu quyen bao da ra
    quarantine: bool = False       # sau khi khoi dong, may chu khong cap quyen cho toi khi moi quyen cu chac chan het han
    break_p: float = 0.0           # xac suat AGV chet may trong giao cat (moi luot)
    break_s: float = 20.0          # bao lau moi keo xe ra
    key: bytes | None = None       # khoa chung: ky moi goi bang HMAC-SHA256, goi sai chu ky bi bo
    # den giao cat cho xe nang (lamp.py)
    lamp: bool = False
    fork_clear: float = 3.5        # tu luc qua vach den luc ra khoi giao cat (fork_occupy + 0,5 s)
    lamp_max: float = 4.7          # loi hua dai nhat (fork_clear + 1,2 s); phai <= horizon + fork_occupy
    lamp_lead: float = 3.0         # camera thay xe nang con toi vach duoi chung nay giay thi goi den xanh
    lamp_poll: float = 0.25        # den hoi lai moi bao nhieu giay
    lamp_share: float = 20.0       # chi bam nut (camera khong thay ai) thi xanh lien tuc toi da chung nay khi co AGV dang cho
    obey: float = 1.0              # xac suat nguoi lai xe nang tuan thu den
    camera_blind: float = 0.0      # xac suat camera bo sot ca chiec xe nang (nguoi lai phai bam nut xin qua)

    @property
    def s_dec(self) -> float:
        return self.v ** 2 / (2 * self.a) + self.v * self.t_r + self.margin

    @property
    def t_start(self) -> float:
        return start_time(self.l_cross + self.margin, self.v, self.a)


STRESS = dict(rtt_budget=0.1, stall_p=0.5, stall_s=0.9, fork_every=5.0, pause_min=0.5, pause_max=2.0)
"""Kich ban khac nghiet: may chu cap cua so sat (chi chua 0,1 s), goi hay bi ket 0,45 den 0,9 s,
xe nang 5 giay mot chiec, AGV quay lai lien tuc. Dung de lam lo loi cua thiet ke N."""


def _profile(p) -> Profile:
    if isinstance(p, str) and p.startswith("do:"):               # do:n78, do:n8, do:n8_yeu, do:n8_ria: so do that
        from .trace import profile
        return profile(p[3:])
    return p if isinstance(p, Profile) else PROFILES[p]


class Clock:
    """Dong ho kich ban (giay) = dong ho may x speed. Dung chung cho tat ca thanh phan trong mot may."""

    def __init__(self, speed: float):
        self.speed, self.t0 = speed, time.monotonic()

    def now(self) -> float:
        return (time.monotonic() - self.t0) * self.speed

    async def sleep(self, dt: float):
        if dt > 0:
            await asyncio.sleep(dt / self.speed)

    async def sleep_until(self, t: float):
        await self.sleep(t - self.now())


class Link:
    """Gay nhieu mot chieu: tre theo ho so, mat goi, lap goi. Tre doc lap tung goi nen goi co the dao thu tu."""

    def __init__(self, cfg: LiveConfig, rng: np.random.Generator, impair: bool = True, clock: Clock | None = None):
        self.cfg, self.rng, self.impair, self.clock = cfg, rng, impair, clock
        self.prof = _profile(cfg.profile)
        self.sent = self.dropped = self.duplicated = self.stalled = 0

    def send(self, transport, data: bytes, addr):
        self.sent += 1
        if self.cfg.key:
            data = seal(self.cfg.key, data)
        if not self.impair:
            transport.sendto(data, addr); return
        if self.rng.random() < self.cfg.loss:
            self.dropped += 1; return
        copies = 2 if self.rng.random() < self.cfg.dup else 1
        self.duplicated += copies - 1
        loop = asyncio.get_running_loop()
        trace = self.clock and getattr(self.prof, "at", None)     # so do that: lay dung tre cua thoi diem nay
        for d in trace(self.clock.now(), copies) if trace else self.prof.sample(self.rng, copies):
            if self.cfg.stall_p and self.rng.random() < self.cfg.stall_p:
                d += self.rng.uniform(self.cfg.stall_s / 2, self.cfg.stall_s)
                self.stalled += 1
            loop.call_later(float(d) / self.cfg.speed, _safe_send, transport, data, addr)


def _safe_send(transport, data, addr):
    if not transport.is_closing():
        transport.sendto(data, addr)


TAG = 16                                                   # byte: HMAC-SHA256 cat con 128 bit


def seal(key: bytes, data: bytes) -> bytes:
    return hmac.digest(key, data, "sha256")[:TAG] + data


def unseal(key: bytes, data: bytes) -> bytes | None:
    ok = len(data) > TAG and hmac.compare_digest(hmac.digest(key, data[TAG:], "sha256")[:TAG], data[:TAG])
    return data[TAG:] if ok else None


class _Proto(asyncio.DatagramProtocol):
    def __init__(self, handler, key: bytes | None = None):
        self.handler, self.key, self.rejected = handler, key, 0

    def datagram_received(self, data, addr):
        if self.key:
            data = unseal(self.key, data)
            if data is None:
                self.rejected += 1; return
        try:
            msg = json.loads(data)
        except ValueError:
            return
        if isinstance(msg, dict):
            self.handler(msg, addr)


# ----------------------------------------------------------------------------------------- may chu bien
class Edge:
    """Xep lich cua so quyen di. Bat bien: cac cua so cua AGV khac nhau va cua so xe nang khong chong nhau
    (cach nhau g), va moi cua so ket thuc truoc now + horizon (xe nang chua thay chi den sau do)."""

    def __init__(self, cfg: LiveConfig, clock: Clock, link: Link, state: str | None = None):
        self.cfg, self.clock, self.link = cfg, clock, link
        self.state = state                                    # file ghi danh sach xe chua bao da ra (con sau khi mat dien)
        self.hold: dict[str, tuple[int, int, float]] = {}     # agv -> (sid, seq, gio het han): chua bao da ra
        self.done: dict[str, int] = {}                        # agv -> seq lon nhat da bao ra
        self.on_alarm = lambda text: None
        self._alarmed: set = set()
        self.boot = secrets.randbits(32)                      # dong ho may chu bat dau lai tu 0 moi lan khoi dong
        self.res: dict[str, tuple[int, float, float]] = {}    # agv -> (seq, start, end), gio may chu
        self.last_seq: dict[str, int] = {}
        self.forks: list[tuple[float, float]] = []
        self.transport = None
        self.gate = None                                      # camera.CameraGate: gioi han tu camera that
        self.requests = self.grants = self.refused = 0
        self.lamp_until = self.quiet = float("-inf")          # den co the con xanh toi luc nay; khong hua gi truoc luc nay
        self.lamp_since, self.agv_want = None, float("-inf")  # den xanh lien tuc tu luc nao; lan cuoi AGV bi tu choi
        self.lamp_want = float("-inf")                        # lan cuoi co xe nang can qua ma den phai do: AGV khong duoc chen truoc
        if cfg.quarantine:                                    # quyen cap truoc khi khoi dong lai het han muon nhat sau
            t = clock.now()                                   # horizon giay; xe nang da bao truoc do ra muon nhat sau fork_occupy nua
            self.forks.append((t, t + cfg.horizon + cfg.fork_occupy))
            self.quiet = t + cfg.horizon + cfg.fork_occupy
            assert cfg.lamp_max <= cfg.horizon + cfg.fork_occupy
        if state and os.path.exists(state):
            with open(state, encoding="utf-8") as f:
                d = json.load(f)
            self.hold = {a: (h[0], h[1], clock.now()) for a, h in d["hold"].items()}
            self.last_seq, self.done = d["last_seq"], d["done"]

    def _save(self):
        """Ghi xuong dia TRUOC khi gui quyen di, de may chu mat dien van biet con xe nao co the dang o trong."""
        if self.state:
            tmp = self.state + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"hold": {a: h[:2] for a, h in self.hold.items()}, "last_seq": self.last_seq, "done": self.done}, f)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp, self.state)

    def _alarm(self, key, text):
        if key not in self._alarmed:
            self._alarmed.add(key); self.on_alarm(text)

    def _release(self, agv):
        self.hold.pop(agv, None); self.res.pop(agv, None)
        self._alarmed = {k for k in self._alarmed if k[1] != agv}

    def _blocked(self, agv: str, sid: int, t: float) -> bool:
        """Con xe chua bao da ra (xe khac, hoac chinh ma xe nay nhung la lan khoi dong khac / xe khac trung ma)."""
        for who, (s, _, e) in self.hold.items():
            if who == agv and s == sid:
                continue
            if who == agv:
                self._alarm(("sid", agv), f"Xe {agv} vừa khởi động lại hoặc có hai xe trùng mã {agv}: kiểm tra giao cắt rồi xác nhận")
            elif t > e + 2:
                self._alarm(("late", who), f"Xe {who} quá hạn mà chưa báo đã ra: có thể chết máy trong giao cắt")
            return True
        return False

    def camera_sees(self, start: float, end: float):
        """Camera noi day toi may chu: xe nang se chiem giao cat trong [start, end]."""
        self.forks.append((start, end))

    def _slot(self, agv: str, eta: float, need: float, t: float):
        c = self.cfg
        blocks = [(s, e) for who, (_, s, e) in self.res.items() if who != agv and e > t] + \
                 [(s, e) for s, e in self.forks if e > t]
        wait = t + c.lamp_max if t - self.lamp_want < 1.0 else t
        if max(self.lamp_until, wait) > t:                    # den con xanh, hoac xe nang dang cho den: cua so AGV phai o sau
            blocks.append((t, max(self.lamp_until, wait)))
        # cua so co the bat dau truoc luc AGV toi mot khoang rtt_budget: AGV nhan quyen muon nhat sau mot vong
        # khu hoi, nen dau cua so (tinh tu luc nhan, nhan (1 + rho)) van khong muon hon luc AGV toi vach.
        s_min = t + max(0.0, (eta - c.rtt_budget) / (1 + c.rho))
        for s in sorted({s_min} | {e + c.g for _, e in blocks if e + c.g > s_min}):
            base = max(t + eta, s) + need
            e = base + c.rtt_budget + 2 * c.rho * (base - t) + c.g
            if e + (c.g if self.gate else 0) > (self.gate.limit(t) if self.gate else t + c.horizon):
                return None                              # vuot tam camera: khong cap duoc luc nay
            if all(e + c.g <= bs or s >= be + c.g for bs, be in blocks):
                return s, e
        return None

    def lamp_promise(self, call: bool) -> tuple[float, str]:
        """Loi hua cho den: trong D giay toi khong AGV nao duoc vao giao cat. Hua xong thi _slot phai ton trong."""
        t, c = self.clock.now(), self.cfg
        if t < self.quiet:
            return 0.0, "boot"
        near = self.gate.limit(t) - t <= c.lamp_lead if self.gate else any(s - c.lamp_lead <= t < e for s, e in self.forks)
        if not (call or near):
            self.lamp_since = None
            return 0.0, "idle"                                # khong ai can qua: de do, khong chiem cho cua AGV
        if not near and self.lamp_since is not None and t - self.lamp_since > c.lamp_share and t - self.agv_want < 2 * c.retry:
            return 0.0, "share"                               # nut bi ket hoac bam mai: nhuong cho AGV mot luot
        D = min([c.lamp_max] + [s - c.g - t for a, (_, s, e) in self.res.items() if e > t or a in self.hold])
        if D <= c.fork_clear or any(a not in self.res for a in self.hold):   # hold khong co res: doc tu dia sau khi khoi dong lai
            self.lamp_want, self.lamp_since = t, None
            return 0.0, "agv"
        self.lamp_until = max(self.lamp_until, t + D)
        self.lamp_since = t if self.lamp_since is None else self.lamp_since
        return D, "ok"

    def on_msg(self, msg, addr):
        if msg.get("t") == "lamp":
            D, why = self.lamp_promise(bool(msg.get("call")))
            out = json.dumps({"t": "lampk", "id": msg.get("id"), "n": msg.get("n"), "D": D, "why": why}).encode()
            self.link.send(self.transport, out, addr); return
        if msg.get("t") == "sync":                       # hieu chuan dong ho: tra ve dau thoi gian may chu
            out = json.dumps({"t": "synr", "agv": msg.get("agv"), "k": msg.get("k"), "T": self.clock.now(), "B": self.boot}).encode()
            self.link.send(self.transport, out, addr); return
        t = self.clock.now()
        if msg.get("t") in ("out", "clear"):
            agv = str(msg.get("agv"))
            if msg["t"] == "clear":
                self._release(agv); self._save(); return
            try:
                sid, seq = int(msg["sid"]), int(msg["seq"])
            except (KeyError, TypeError, ValueError):
                return
            h = self.hold.get(agv)
            if h and h[0] == sid and seq >= h[1]:
                self._release(agv)
                self.done[agv] = max(seq, self.done.get(agv, 0)); self._save()
            if not h or h[0] == sid:
                self.link.send(self.transport, json.dumps({"t": "outk", "agv": agv, "seq": seq}).encode(), addr)
            return
        if msg.get("t") != "req":
            return
        self.requests += 1
        try:
            agv, seq, eta, need = str(msg["agv"]), int(msg["seq"]), float(msg["eta"]), float(msg["need"])
            sid = int(msg.get("sid", 0))
        except (KeyError, TypeError, ValueError, OverflowError):
            return
        if not (0 <= eta <= 60 and 0 < need <= 60):      # loai ca NaN va vo cung
            return
        self.forks = [(s, e) for s, e in self.forks if e > t]
        if seq < self.last_seq.get(agv, 0):
            return                                       # yeu cau cu den muon (dao thu tu): bo qua
        if self.cfg.confirm_exit:
            if seq <= self.done.get(agv, -1):
                return                                   # ban lap cua yeu cau da dung xong
            if self._blocked(agv, sid, t):
                self.refused += 1; return                # chua ghi last_seq: neu trung ma thi khong lam xe kia bi bo doi
        self.last_seq[agv] = seq
        old = self.res.get(agv)
        if old and seq == old[0]:
            s, e = old[1], old[2]                        # yeu cau lap: gui lai dung cua so da giu
        else:
            self.res.pop(agv, None)                      # AGV da bo yeu cau cu khi gui so moi (chi gui khi con o ngoai)
            self.hold.pop(agv, None)
            slot = self._slot(agv, eta, need, t)
            if slot is None or slot[0] - t > max(eta, 0.5):
                self.agv_want = t                            # AGV phai cho (vi den, xe nang hoac xe khac)
            if slot is None:
                self.refused += 1; return
            s, e = slot
            self.res[agv] = (seq, s, e)
            if self.cfg.confirm_exit:
                self.hold[agv] = (sid, seq, e); self._save()
        self.grants += 1
        out = json.dumps({"t": "grant", "agv": agv, "seq": seq, "S": s - t, "E": e - t, "T": t, "B": self.boot}).encode()
        self.link.send(self.transport, out, addr)


# ----------------------------------------------------------------------------------------------- AGV
@dataclass
class AgvStats:
    id: str
    laps: int = 0
    passed_moving: int = 0
    stops: int = 0
    wait_s: float = 0.0
    requests: int = 0
    grants_accepted: int = 0
    grants_rejected: int = 0
    grant_rtt_ms: list = field(default_factory=list)
    drift_interval: list | None = None   # khoang chac chan chua lech dong ho, do bo giam sat
    rho_used: float = 0.0
    rho_raised: bool = False
    safe_mode: bool = False
    breakdowns: int = 0


class Agv:
    def __init__(self, ident: str, cfg: LiveConfig, clock: Clock, link: Link, edge_addr, rng, log=None):
        self.id, self.cfg, self.clock, self.link, self.edge_addr, self.rng = ident, cfg, clock, link, edge_addr, rng
        self.eps = float(rng.uniform(-cfg.drift, cfg.drift))   # dong ho AGV chay nhanh/cham (1 + eps)
        if cfg.drift_fixed is not None:
            self.eps = float(cfg.drift_fixed["AB".index(ident) % len(cfg.drift_fixed)] if ident in "AB" else cfg.drift_fixed[0])
        self.mon = LeaseMonitor(cfg.rho if cfg.design == "vericross" else 0.0)
        self.guard = DriftGuard(cfg.rho) if cfg.guard and cfg.design == "vericross" else None
        self.stats = AgvStats(ident, rho_used=self.mon.rho)
        self._sync_sent = {}
        self.hold = False
        self.log = log if log is not None else []
        self.k0 = 0
        self.sid = secrets.randbits(48)                        # moi lan khoi dong mot so: may chu phan biet xe trung ma
        self.out_ack = -1
        self.transport = None
        self.ev = asyncio.Event()
        self._sent_at = {}

    # dong ho cuc bo: AGV do moi thu bang dong ho rieng, ke ca toc do (m / giay cuc bo)
    def local(self, t_true: float | None = None) -> float:
        return (1 + self.eps) * (self.clock.now() if t_true is None else t_true)

    def true(self, t_local: float) -> float:
        return t_local / (1 + self.eps)

    def send_req(self, eta: float, need: float):
        seq = self.mon.request(self.local())
        self.ev.clear()
        self.stats.requests += 1
        self._sent_at[seq] = time.monotonic()
        msg = json.dumps({"t": "req", "agv": self.id, "seq": seq, "sid": self.sid, "eta": eta, "need": need}).encode()
        self.link.send(self.transport, msg, self.edge_addr)

    def window(self):
        if self.stats.safe_mode or self.hold:
            return None
        if self.cfg.design == "vericross":
            return self.mon.window()
        g = self.mon.grant                               # thiet ke N: ca hai dau tinh tu luc nhan
        return None if g is None else (self.mon.t_recv + g.start, self.mon.t_recv + g.end)

    def on_msg(self, msg, addr):
        if msg.get("t") == "synr" and msg.get("agv") == self.id and self.guard:
            q = self._sync_sent.pop(msg.get("k"), None)
            if q is not None:
                self.guard.server(msg.get("B"))
                self.guard.add(q, self.local(), float(msg["T"])); self._check_guard()
            return
        if msg.get("t") == "outk" and msg.get("agv") == self.id:
            self.out_ack = max(self.out_ack, int(msg["seq"])); return
        if msg.get("t") != "grant" or msg.get("agv") != self.id:
            return
        ok = self.mon.on_grant(Grant(int(msg["seq"]), float(msg["S"]), float(msg["E"])), self.local())
        if ok and self.guard and "T" in msg:
            self.guard.server(msg.get("B"))
            self.guard.add(self.mon.t_req, self.mon.t_recv, float(msg["T"])); self._check_guard()
        if ok:
            self.stats.grants_accepted += 1
            t0 = self._sent_at.get(int(msg["seq"]))
            if t0 is not None:
                self.stats.grant_rtt_ms.append((time.monotonic() - t0) * 1000 * self.cfg.speed)
            self.ev.set()
        else:
            self.stats.grants_rejected += 1

    def _check_guard(self):
        """Gia dinh |eps| <= rho bi vi pham co bang chung: nang rho len can chac chan do duoc (neu con trong
        gioi han), nguoc lai vao che do an toan: khong di qua giao cat nua."""
        g = self.guard
        self.stats.drift_interval = [round(x, 5) for x in g.interval] if g.known else None
        self.hold = False
        if self.stats.rho_raised and g.known and g.proven_bound + 0.005 < self.mon.rho:
            self.mon.rho = g.rho = g.proven_bound + 0.005        # khoang do chat hon: giam bu, van chac chan
            self.stats.rho_used = self.mon.rho
        if not g.violated or self.stats.safe_mode:
            return
        lo, hi = g.interval
        least = min(abs(lo), abs(hi)) if lo * hi > 0 else 0.0   # |eps| it nhat la bao nhieu (chac chan)
        b = g.proven_bound                                       # |eps| nhieu nhat la bao nhieu (chac chan)
        if least > self.cfg.rho_max:
            self.stats.safe_mode = True                          # chac chan vuot gioi han: dung han
            self.mon.revoke()
        elif b + 0.005 <= self.cfg.rho_max:
            self.mon.rho = g.rho = b + 0.005                     # bu theo can chac chan vua do
            self.stats.rho_used, self.stats.rho_raised = self.mon.rho, True
        else:
            self.hold = True                                     # da sai gia dinh nhung chua do du chat: tam khong di

    def new_session(self):
        """So thu tu bat dau tu gio may (ms): goi ghi lai tu lan chay truoc khong khop yeu cau nao cua lan nay,
        va may chu khong bo qua xe vua khoi dong lai."""
        self.mon.seq = self.k0 = time.time_ns() // 1_000_000

    async def calibrate(self):
        """Truoc luot dau: trao doi ban tin dong bo de chan lech dong ho (gui moi 0,25 s trong calib_s giay)."""
        if not self.guard or self.cfg.calib_s <= 0:
            return
        k, t_end = self.k0, self.clock.now() + self.cfg.calib_s
        while self.clock.now() < t_end:
            k += 1
            self._sync_sent[k] = self.local()
            self.link.send(self.transport, json.dumps({"t": "sync", "agv": self.id, "k": k}).encode(), self.edge_addr)
            await self.clock.sleep(0.25)
        await self.clock.sleep(0.5)

    def _occupy(self, t_in: float, t_out: float) -> float:
        """Ghi khoang chiem giao cat; neu xe chet may thi o lai them break_s giay. Tra ve luc ra that."""
        who = getattr(self, "name", self.id)
        self.log.append((who, t_in, t_out))
        if self.cfg.break_p and self.rng.random() < self.cfg.break_p:
            self.log.append((who + "!", t_out, t_out + self.cfg.break_s))
            self.stats.breakdowns += 1
            t_out += self.cfg.break_s
        return t_out

    async def _report_out(self):
        """Bao da ra, gui lai toi khi may chu xac nhan hoac xe da gui yeu cau moi."""
        seq = self.mon.seq
        while self.out_ack < seq and self.mon.seq == seq and not self.transport.is_closing():
            self.link.send(self.transport, json.dumps({"t": "out", "agv": self.id, "sid": self.sid, "seq": seq}).encode(), self.edge_addr)
            await self.clock.sleep(self.cfg.retry)

    async def run(self):
        c, vt = self.cfg, self.cfg.v * (1 + self.eps)          # toc do that
        await self.calibrate()
        await self.clock.sleep(float(self.rng.uniform(0, 4)))
        for _ in range(c.laps):
            if self.stats.safe_mode:
                return                                         # che do an toan: dung han, cho nguoi xu ly
            t0 = self.clock.now()
            await self.clock.sleep_until(t0 + (c.start - c.s_req) / vt)
            self.send_req(eta=c.s_req / c.v, need=c.l_cross / c.v)
            t_dec = t0 + (c.start - c.s_dec) / vt
            await self.clock.sleep_until(t_dec)
            enter_l = self.local(t_dec) + c.s_dec / c.v
            exit_l = enter_l + c.l_cross / c.v
            w = self.window()
            if w and w[0] <= enter_l and exit_l <= w[1]:
                t_in = t_dec + c.s_dec / vt
                t_out = self._occupy(t_in, t_in + c.l_cross / vt)
                self.stats.passed_moving += 1
                await self.clock.sleep_until(t_out)
            else:
                self.stats.stops += 1
                t_stop = t_dec + (c.t_r + c.v / c.a) / (1 + self.eps)
                await self.clock.sleep_until(t_stop)
                await self._from_stop(t_stop)
            self.mon.revoke()
            if c.confirm_exit and not self.stats.safe_mode:
                rep = asyncio.create_task(self._report_out())
            self.stats.laps += 1
            await self.clock.sleep(float(self.rng.uniform(c.pause_min, c.pause_max)))
        if c.confirm_exit and c.laps:
            await rep                                          # luot cuoi: doi may chu xac nhan roi moi tat

    async def _from_stop(self, t_stop: float):
        c = self.cfg
        last_req = -1e9
        while True:
            if self.stats.safe_mode:
                return
            now_l, w = self.local(), self.window()
            if w and w[0] <= now_l and now_l + c.t_start <= w[1]:
                t_go = self.clock.now()
                t_out = t_go + c.t_start / (1 + self.eps)
                t_out = self._occupy(t_go, t_out)
                self.stats.wait_s += t_go - t_stop
                await self.clock.sleep_until(t_out)
                return
            if w and now_l < w[0] and w[0] + c.t_start <= w[1]:
                await self.clock.sleep_until(self.true(w[0]) + 1e-4)   # cua so chua mo: cho toi luc mo
                continue
            if self.local() - last_req >= c.retry * (1 + self.eps) or (w and now_l + c.t_start > w[1]):
                last_req = self.local()
                self.send_req(eta=c.rtt_budget, need=c.t_start)
            try:
                await asyncio.wait_for(self.ev.wait(), timeout=c.retry / c.speed)
            except asyncio.TimeoutError:
                pass


# ------------------------------------------------------------------------------------------ trong tai
def referee(log) -> dict:
    """Dem cap khoang chiem giao cat chong nhau (dong ho chung)."""
    agv_agv = agv_fork = 0
    worst = 0.0
    items = sorted(log, key=lambda x: x[1])
    for i, (a, s1, e1) in enumerate(items):
        for b, s2, e2 in items[i + 1:]:
            if s2 >= e1:
                break
            if a == b:
                continue
            ov = min(e1, e2) - s2
            if ov <= 1e-9:
                continue
            worst = max(worst, ov)
            if "F" in (a, b):
                agv_fork += a != b and (a == "F" or b == "F")
            else:
                agv_agv += 1
    return {"agv_agv": agv_agv, "agv_forklift": agv_fork, "worst_overlap_s": round(worst, 3)}


async def _forklifts(cfg: LiveConfig, clock: Clock, edge: Edge, rng, log, stop: asyncio.Event, lamp=None, waits=None):
    drivers = set()
    try:
        while not stop.is_set():
            await clock.sleep(float(rng.exponential(cfg.fork_every)))
            if stop.is_set():
                break
            seen = cfg.camera_blind <= 0 or rng.random() >= cfg.camera_blind
            t_in = clock.now() + cfg.horizon
            if seen:
                edge.camera_sees(t_in, t_in + cfg.fork_occupy)
            if lamp is None:
                log.append(("F", t_in, t_in + cfg.fork_occupy)); continue
            d = asyncio.create_task(_driver(cfg, clock, edge, rng.random() < cfg.obey, seen, t_in, log, lamp, waits))
            drivers.add(d); d.add_done_callback(drivers.discard)
    finally:
        for d in list(drivers):
            d.cancel()


async def _driver(cfg, clock, edge, obey, seen, t_in, log, lamp, waits):
    """Mot xe nang khi co den. Camera thay thi may chu tu bat xanh; camera bo sot thi nguoi lai dung o vach va bam nut."""
    await clock.sleep_until(t_in)
    if obey:
        lamp.calls += not seen
        try:
            while not lamp.green():
                if seen:                                     # dang dung truoc vach: camera van thay
                    edge.camera_sees(clock.now(), clock.now() + cfg.fork_occupy)
                await clock.sleep(0.1)
        finally:
            lamp.calls -= not seen
    t = clock.now()
    log.append(("F", t, t + cfg.fork_occupy))
    if seen:
        edge.camera_sees(t, t + cfg.fork_occupy)
    if waits is not None:
        waits.append(t - t_in)


async def run_live(cfg: LiveConfig, agvs: tuple = ("A", "B")) -> dict:
    loop = asyncio.get_running_loop()
    rng = np.random.default_rng(cfg.seed)
    clock = Clock(cfg.speed)
    log: list = []
    down, up = Link(cfg, rng, clock=clock), Link(cfg, rng, clock=clock)
    edge = Edge(cfg, clock, down)
    edge.transport, _ = await loop.create_datagram_endpoint(lambda: _Proto(edge.on_msg, cfg.key), local_addr=("127.0.0.1", 0))
    addr = edge.transport.get_extra_info("sockname")
    cars = []
    for ident in agvs:
        a = Agv(ident, cfg, clock, up, addr, np.random.default_rng(rng.integers(1 << 31)), log)
        a.transport, _ = await loop.create_datagram_endpoint(lambda a=a: _Proto(a.on_msg, cfg.key), local_addr=("127.0.0.1", 0))
        cars.append(a)
    stop, waits, lamp = asyncio.Event(), [], None
    frng = np.random.default_rng(rng.integers(1 << 31))
    if cfg.lamp:
        lamp, lamp_task = await start_lamp(cfg, clock, up, addr, rng)
    fk = asyncio.create_task(_forklifts(cfg, clock, edge, frng, log, stop, lamp, waits))
    t_start = time.monotonic()
    try:
        await asyncio.gather(*(a.run() for a in cars))
    finally:
        stop.set(); fk.cancel()
        if lamp:
            lamp_task.cancel(); lamp.transport.close()
        for a in cars:
            a.transport.close()
        edge.transport.close()
    # bo cac xe nang bat dau sau khi AGV cuoi cung da xong (khong the va cham)
    t_end = max((e for who, _, e in log if who != "F"), default=0)
    log = [x for x in log if x[0] != "F" or x[1] < t_end]
    ref = referee(log)
    rtts = [r for a in cars for r in a.stats.grant_rtt_ms]
    laps = sum(a.stats.laps for a in cars)
    stops = sum(a.stats.stops for a in cars)
    return {
        "design": cfg.design, "network": _profile(cfg.profile).name, "loss": cfg.loss, "dup": cfg.dup,
        "speed": cfg.speed, "scenario_s": round(clock.now(), 1), "wall_s": round(time.monotonic() - t_start, 1),
        "laps": laps, "forklifts": sum(1 for x in log if x[0] == "F"),
        "collisions_agv_agv": ref["agv_agv"], "collisions_agv_forklift": ref["agv_forklift"],
        "worst_overlap_s": ref["worst_overlap_s"],
        "stops": stops, "stops_per_100_laps": round(100 * stops / max(laps, 1), 1),
        "mean_wait_s": round(sum(a.stats.wait_s for a in cars) / max(stops, 1), 2),
        "packets": up.sent + down.sent, "dropped": up.dropped + down.dropped, "duplicated": up.duplicated + down.duplicated,
        "stalled": up.stalled + down.stalled,
        "edge_requests": edge.requests, "edge_grants": edge.grants, "edge_refused": edge.refused,
        "grants_rejected_stale": sum(a.stats.grants_rejected for a in cars),
        "grant_rtt_ms_p50": round(float(np.percentile(rtts, 50)), 1) if rtts else None,
        "grant_rtt_ms_p99": round(float(np.percentile(rtts, 99)), 1) if rtts else None,
        "agvs": [{**{k: v for k, v in asdict(a.stats).items() if k != "grant_rtt_ms"}, "clock_drift": round(a.eps, 4)} for a in cars],
        "rho_raised": [a.id for a in cars if a.stats.rho_raised], "safe_mode": [a.id for a in cars if a.stats.safe_mode],
        **({"forklift_wait_mean_s": round(float(np.mean(waits)), 2), "forklift_wait_max_s": round(max(waits), 1),
            "forklifts_stopped": sum(w > 0.2 for w in waits)} if waits else {}),
    }


async def start_lamp(cfg, clock, link, addr, rng):
    from .lamp import Lamp
    lamp = Lamp(cfg, clock, link, addr, eps=float(rng.uniform(-cfg.drift, cfg.drift)))
    lamp.transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: _Proto(lamp.on_msg, cfg.key), local_addr=("127.0.0.1", 0))
    return lamp, asyncio.create_task(lamp.run())


def run(cfg: LiveConfig) -> dict:
    return asyncio.run(run_live(cfg))


# ------------------------------------------------------------------------------- che do nhieu may
async def serve_edge(cfg: LiveConfig, host: str = "0.0.0.0", port: int = 9700, duration: float | None = None,
                     verbose: bool = True, ready: asyncio.Event | None = None, gate=None, state: str | None = None, lamp_port: int | None = None):
    """May chu bien that. Xe nang mo phong (camera ao) neu cfg.fork_every > 0. lamp_port: mo trang den cho dien thoai."""
    loop = asyncio.get_running_loop()
    clock = Clock(cfg.speed)
    edge = Edge(cfg, clock, Link(cfg, np.random.default_rng(cfg.seed), impair=False), state)
    edge.on_alarm = lambda text: print(f"[{clock.now():8.1f} s] CẢNH BÁO: {text}", flush=True)
    edge.transport, _ = await loop.create_datagram_endpoint(lambda: _Proto(edge.on_msg, cfg.key), local_addr=(host, port))
    if gate is not None:
        edge.gate = gate
        gate.attach(clock)
        if cfg.quarantine:                                    # camera co the cho cua so dai hon horizon (tam nhin / v_max)
            t = clock.now()
            edge.quiet = t + gate.c.range_m / gate.c.v_max + cfg.fork_occupy
            edge.forks.append((t, edge.quiet))
    lamp_srv = None
    if lamp_port:
        from .lamp import serve
        lamp_srv = await serve(edge, host, lamp_port)
    if ready is not None:
        ready.set()
    stop, log = asyncio.Event(), []
    fk = asyncio.create_task(_forklifts(cfg, clock, edge, np.random.default_rng(cfg.seed + 1), log, stop)) if cfg.fork_every > 0 else None
    if verbose:
        print(f"Máy chủ biên đang nghe UDP {host}:{port} (Ctrl+C để dừng)", flush=True)
        if lamp_srv:
            from .lamp import lan_ip
            print(f"Đèn giao cắt: mở http://{lan_ip()}:{lamp_port} trên điện thoại cùng mạng, đặt ở góc khuất", flush=True)
    try:
        await (clock.sleep(duration) if duration else asyncio.Event().wait())
    finally:
        stop.set()
        if fk:
            fk.cancel()
        if lamp_srv:
            lamp_srv.close()
        edge.transport.close()
    return {"requests": edge.requests, "grants": edge.grants, "refused": edge.refused, "forklifts": len(log),
            "bad_signature": edge.transport.get_protocol().rejected}


async def run_remote_agv(cfg: LiveConfig, ident: str, host: str, port: int = 9700, log=None, clock=None) -> dict:
    """Mot AGV mo phong noi toi may chu bien that qua mang that (khong gay nhieu nhan tao)."""
    loop = asyncio.get_running_loop()
    clock = clock or Clock(cfg.speed)                    # dong ho rieng, khong dong bo voi may chu
    rng = np.random.default_rng(cfg.seed)
    a = Agv(ident, cfg, clock, Link(cfg, rng, impair=False), (host, port), rng, log)
    a.transport, _ = await loop.create_datagram_endpoint(lambda: _Proto(a.on_msg, cfg.key), remote_addr=(host, port))
    a.new_session()
    a.edge_addr = None                                    # socket da connect: sendto(data, None)
    try:
        await a.run()
    finally:
        a.transport.close()
    r = a.stats.grant_rtt_ms
    return {**{k: v for k, v in asdict(a.stats).items() if k != "grant_rtt_ms"},
            "grant_rtt_ms_p50": round(float(np.percentile(r, 50)), 1) if r else None,
            "grant_rtt_ms_p99": round(float(np.percentile(r, 99)), 1) if r else None}
