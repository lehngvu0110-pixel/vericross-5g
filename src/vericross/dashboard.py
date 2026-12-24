"""Bang dieu khien truc tiep: `vericross dashboard` roi mo http://127.0.0.1:8080

Cung mot vong lap asyncio chay may chu bien, cac AGV (goi UDP qua 127.0.0.1) va mot may chu HTTP nho (thu vien
chuan). Nguoi xem doi mang, cat mang, tha xe nang, doi luat trong luc he dang chay; trong tai dem va cham lien tuc.
Mac dinh chi nghe tren may nay. Dong hoc xe va xe nang la mo phong.
"""
from __future__ import annotations

import asyncio, csv, io, json, time
from collections import deque
from importlib import resources

import numpy as np

from .grid import LOOP_DENSE, LOOP_LONG, TWO_LOOPS
from .live import _profile
from .live_grid import GridLiveConfig, drive_forklift, referee, run_live_grid
from .model import PROFILES
from .trace import GROUPS

GRIDS = {"dense": LOOP_DENSE, "long": LOOP_LONG, "two": TWO_LOOPS}
POLICIES = ("exit", "banker", "banker_plus")
NETS = {**{k: v.label for k, v in PROFILES.items()}, **{"do:" + k: "Đo thật: " + v for k, v in GROUPS.items()}}
WHY = {"busy": "phía trước còn xe", "fork": "có xe nâng", "banker": "sẽ dẫn tới bế tắc", "fair": "nhường xe chờ lâu hơn",
       "lamp": "nhường xe nâng", "boot": "máy chủ vừa bật lại"}
FILES = {"/": "dashboard.html", "/3d": "xem3d.html", "/xem3d.js": "xem3d.js"}


class Dashboard:
    def __init__(self, grid="two", policy="banker_plus", speed=2.0, seed=2026):
        self.ctl = {"grid": grid, "policy": policy, "speed": speed, "profile": "s5g", "loss": 0.02, "stall": 0.0,
                    "cut": False, "forks": 0.0, "lamp": True}
        self.seed, self.world, self.task = seed, None, None
        self.events: deque = deque(maxlen=5000)
        self.rng = np.random.default_rng(seed)
        self.run_id = 0

    # ---- vong doi
    async def restart(self):
        if self.task:
            for t in list(getattr(self, "jobs", ())):
                t.cancel()
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self.run_id += 1
        self.world, self.base = None, {"crossing_conflicts": 0, "forklift_conflicts": 0, "segment_conflicts": 0, "forklift_meets_dead_agv": 0}
        self.last, self.hist, self.cut_at = {}, deque(maxlen=600), None
        self.ref_t, self.ref, self.drivers = -9.0, dict(self.base), []
        for t in getattr(self, "jobs", ()):
            t.cancel()
        self.jobs: set = set()
        cfg = GridLiveConfig(grid=GRIDS[self.ctl["grid"]], policy=self.ctl["policy"], laps=10 ** 9, speed=self.ctl["speed"],
                             seed=self.seed + self.run_id, fork_every=1e12, stall_after=1e12, max_scenario=1e12, lamp=True)
        self.cfg = cfg
        self.task = asyncio.create_task(run_live_grid(cfg, hook=self._hook))
        self.next_fork = 0.0

    def _hook(self, w):
        self.world = w
        w["edge"].on_event = self._event
        self._apply_net()
        self._say("sys", "", f"Bắt đầu lượt chạy {self.run_id}")

    def _apply_net(self):
        n, c = self.world["net"], self.ctl
        n.loss, n.stall_p, n.stall_s = (1.0 if c["cut"] else c["loss"]), c["stall"], 2.0
        for link in self.world["links"]:
            link.prof = _profile(c["profile"])
        self.world["edge"].lamp_on = c["lamp"]

    def _job(self, coro):
        t = asyncio.create_task(coro)
        self.jobs.add(t); t.add_done_callback(self.jobs.discard)

    def _say(self, kind, who, text):
        t = self.world["clock"].now() if self.world else 0.0
        self.events.append({"n": (self.events[-1]["n"] + 1) if self.events else 1, "run": self.run_id, "t": round(t, 1),
                            "k": kind, "who": who, "text": text})

    def _event(self, kind, i, node, why):
        who = self.world["cars"][i].stats.id if i is not None else ""
        if kind == "sid":
            self._say("alarm", who, f"Hai xe trùng mã {who}, hoặc xe {who} vừa khởi động lại: kiểm tra tận nơi rồi xác nhận"); return
        at = f"({node[1]},{node[2]})"
        if self.last.get(i) == (kind, node, why) and kind == "refuse":
            return                                             # xe gui lai yeu cau, ly do khong doi: khong ghi lap
        if i is not None:
            self.last[i] = (kind, node, why)
        self._say(kind, who, {"grant": f"Cấp quyền qua {at}", "pass": f"Đã qua {at}", "fork": f"Camera thấy xe nâng tới {at}",
                              "refuse": f"Chưa cấp {at}: {WHY.get(why, why)}"}[kind])

    # ---- dieu khien
    def nodes(self):
        return sorted({n for r in self.world["edge"].routes for n in r if n[0] == "X"})

    def drop_forklift(self, r, c):
        """Xe nang vao giao cat sau `horizon` giay: dung gia thiet camera thay truoc H giay."""
        node, w = ("X", int(r), int(c)), self.world
        if node not in self.nodes():
            raise ValueError("khong co giao cat nay")
        self._job(drive_forklift(self.cfg, w["clock"], w["edge"], node, w["log"], w["lamps"] if self.ctl["lamp"] else None, view=self.drivers))

    async def _outage(self, sec=4.0):
        w = self.world
        if w["edge"].down:
            return
        w["edge"].crash()
        self._say("alarm", "", "Máy chủ mất điện: mọi thứ trong bộ nhớ biến mất")
        await w["clock"].sleep(sec)
        w["edge"].reboot()
        held = sum(v.active and any(n[0] == "X" for n in v.holds) for v in w["edge"].view)
        self._say("sys", "", f"Máy chủ bật lại, đọc sổ trên đĩa: {held} xe đang giữ giao cắt. Chờ hết tầm camera rồi mới cấp quyền")

    async def control(self, d: dict):
        c, restart = self.ctl, False
        if "fork" in d:
            self.drop_forklift(*d["fork"])
        for k, ok in (("grid", GRIDS), ("policy", POLICIES), ("profile", NETS)):
            if k in d:
                if d[k] not in ok:
                    raise ValueError(k)
                restart |= k != "profile" and c[k] != d[k]
                c[k] = d[k]
        for k, lo, hi in (("loss", 0, 0.6), ("stall", 0, 0.6), ("forks", 0, 6), ("speed", 1, 10)):
            if k in d:
                v = min(hi, max(lo, float(d[k])))
                restart |= k == "speed" and v != c[k]
                c[k] = v
        if "lamp" in d and bool(d["lamp"]) != c["lamp"]:
            c["lamp"] = bool(d["lamp"])
            self._say("sys", "", "Bật đèn giao cắt cho xe nâng" if c["lamp"] else "Tắt đèn giao cắt: xe nâng không dừng lại vì ai")
        if d.get("outage"):
            self._job(self._outage())
        if "cut" in d and bool(d["cut"]) != c["cut"]:
            c["cut"] = bool(d["cut"])
            self.cut_at = self.world["clock"].now() if c["cut"] else None
            self._say("alarm" if c["cut"] else "sys", "", "Mất toàn bộ kết nối" if c["cut"] else "Có mạng trở lại")
        if "kill" in d:
            cars = self.world["cars"]
            k = int(d["kill"]) if d["kill"] is not True else max(range(len(cars)), key=lambda i: cars[i].stats.crossings - 1e6 * bool(cars[i].kill or cars[i].dead))
            if not 0 <= k < len(cars):
                raise ValueError("khong co xe nay")
            cars[k].kill = 40.0
            self._say("alarm", cars[k].stats.id, "Sẽ chết máy ở giao cắt kế tiếp, 40 giây")
        if restart or d.get("restart"):
            await self.restart()
        elif self.world:
            self._apply_net()

    # ---- trang thai
    def _referee(self, now):
        if now - self.ref_t < 1.0:
            return self.ref
        self.ref_t, log = now, self.world["log"]
        old = [x for x in log if x[3] < now - 900]
        if len(old) > 400:
            for k, v in referee(old, self.cfg.grid.seg_cap).items():
                self.base[k] += v
            log[:] = [x for x in log if x[3] >= now - 900]
        self.ref = {k: v + self.base[k] for k, v in referee(log, self.cfg.grid.seg_cap).items()}
        return self.ref

    def state(self) -> dict:
        if not self.world:
            return {"ready": False}
        w, e = self.world, self.world["edge"]
        now = w["clock"].now()
        if self.ctl["forks"] > 0 and now >= self.next_fork:
            if self.next_fork:
                self.drop_forklift(*self.nodes()[int(self.rng.integers(len(self.nodes())))][1:])
            self.next_fork = now + float(self.rng.exponential(60 / self.ctl["forks"]))
        cars = []
        for i, a in enumerate(w["cars"]):
            q, f = a.where()
            v, win = e.view[i], a.mon.window()
            left = max(0.0, win[1] - a.local()) if win else 0.0
            cars.append({"id": a.stats.id, "q": q, "f": round(f, 3), "lease": round(left, 1), "laps": a.stats.laps,
                         "start": list(a.route[1][1:]),
                         "dead": round(max(0.0, sum(a.dead) - now), 1) if a.dead and now > a.dead[0] else 0.0,
                         "node": list(a.route[q]), "next": list(a.route[q + 1]) if q + 1 < len(a.route) else None,
                         "wait": round(now - v.wait[0], 1) if v.wait else 0.0,
                         "why": WHY.get(self.last.get(i, ("", 0, ""))[2], "") if v.wait else "",
                         "holds": [list(n) for n in v.holds]})
        idle = now - w["progress"][0]
        locked = idle > 25 and not self.ctl["cut"] and all(c["node"][0] != "X" for c in cars) and self.ctl["policy"] == "exit"
        laps = sum(c["laps"] for c in cars)
        if not self.hist or now - self.hist[-1][0] >= 5:
            self.hist.append((now, laps))
        h0 = next((h for h in self.hist if h[0] >= now - 300), self.hist[0])
        waits = [x for a in w["cars"] for x in a.stats.waits]
        up, dn = w["links"]
        return {"ready": True, "run": self.run_id, "t": round(now, 1), "ctl": self.ctl, "cars": cars, "idle": round(idle, 1),
                "locked": locked, "horizon": self.cfg.horizon,
                "crossings": [list(n[1:]) for n in self.nodes()],
                "segments": sorted({tuple(n[1:]) for r in e.routes for n in r if n[0] == "S"}),
                "forks": self._forks(now), "down": e.down, "quiet": round(max(0.0, e.quiet - now), 1), "boots": e.boots, "nets": NETS,
                "lamps": [{"x": list(n[1:]), "s": x.c.state(x.local())} for n, x in w["lamps"].by.items()] if self.ctl["lamp"] else [],
                "referee": self._referee(now), "laps": laps,
                "lph": round(3600 * (laps - h0[1]) / max(now - h0[0], 1)) if now - h0[0] > 30 else None,
                "wait_p95": round(float(np.percentile(waits, 95)), 1) if waits else 0.0,
                "sent": up.sent + dn.sent, "dropped": up.dropped + dn.dropped, "grants": e.grants,
                "refused": {"banker": e.refused_banker, "fork": e.refused_fork, "fair": e.refused_fair},
                "events": list(self.events)[-60:]}

    def _forks(self, now):
        """Xe nang de ve: in = con bao lau toi vach (<= 0: da toi), wait = dang dung cho den, out = con bao lau thi ra khoi giao cat."""
        self.drivers[:] = [d for d in self.drivers if d["go"] is None or d["go"] + self.cfg.fork_occupy > now - 2]
        return [{"x": list(d["node"][1:]), "id": id(d) % 100003, "in": round((d["go"] if d["go"] is not None else d["in"]) - now, 2) if not d["wait"] else 0.0,
                 "wait": d["wait"], "out": round(d["go"] + self.cfg.fork_occupy - now, 2) if d["go"] is not None else None} for d in self.drivers]

    def log_csv(self) -> str:
        b = io.StringIO()
        w = csv.writer(b)
        w.writerow(["luot_chay", "giay", "loai", "xe", "noi_dung"])
        w.writerows([x["run"], x["t"], x["k"], x["who"], x["text"]] for x in self.events)
        return "\ufeff" + b.getvalue()

    # ---- HTTP
    async def handle(self, rd: asyncio.StreamReader, wr: asyncio.StreamWriter):
        code, kind, body = 404, "text/plain; charset=utf-8", b"404"
        try:
            head = (await asyncio.wait_for(rd.readuntil(b"\r\n\r\n"), 5)).decode("latin1").split("\r\n")
            method, path, _ = head[0].split(" ", 2)
            hd = {k.strip().lower(): v.strip() for k, _, v in (h.partition(":") for h in head[1:] if h)}
            if method == "GET" and path in FILES:
                code, kind = 200, "text/javascript; charset=utf-8" if path.endswith(".js") else "text/html; charset=utf-8"
                body = resources.files("vericross").joinpath(FILES[path]).read_bytes()
            elif method == "GET" and path == "/state":
                code, kind, body = 200, "application/json", json.dumps(self.state(), ensure_ascii=False).encode()
            elif method == "GET" and path == "/log.csv":
                code, kind, body = 200, "text/csv; charset=utf-8", self.log_csv().encode()
            elif method == "POST" and path == "/ctl":
                n = int(hd.get("content-length", 0))
                if hd.get("content-type") != "application/json" or not 0 < n < 4096:   # chan trang khac gui lenh toi
                    code, body = 400, b"400"
                else:
                    await self.control(json.loads(await asyncio.wait_for(rd.readexactly(n), 5)))
                    code, kind, body = 200, "application/json", b"{}"
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            code, body = 400, b"400"
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
            wr.close(); return
        try:
            wr.write(f"HTTP/1.1 {code} X\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n"
                     "Cache-Control: no-store\r\nConnection: close\r\n\r\n".encode() + body)
            await wr.drain()
        except ConnectionError:
            pass
        wr.close()

    async def serve(self, host="127.0.0.1", port=8080, ready=None, browser=False):
        await self.restart()
        srv = await asyncio.start_server(self.handle, host, port)
        if ready is not None:
            ready.set_result(srv.sockets[0].getsockname()[1])
        else:
            print(f"Bảng điều khiển: http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}  (Ctrl+C để dừng)", flush=True)
            if browser:
                import webbrowser
                webbrowser.open(f"http://127.0.0.1:{port}")
        try:
            await asyncio.Event().wait()
        finally:
            srv.close()
            for t in list(getattr(self, "jobs", ())):
                t.cancel()
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
