"""Thu pha he thong (`vericross chaos`): tiem su co thiet bi trong luc may chu bien va AGV dang trao doi goi UDP.

Su co: may chu khoi dong lai va quen moi thu trong bo nho; AGV chet may giua giao cat; hai xe bi cai trung ma;
kem mat goi, lap goi, goi ket. Trong tai doc lap ghi vi tri that cua xe, khong tin bat ky bao cao nao.
So sanh hai cau hinh: chi co quyen di co thoi han, va them lop chiu loi (cho sau khi khoi dong, cho xe bao da ra,
ghi danh sach xe chua ra xuong dia).
"""
from __future__ import annotations

import asyncio, os, tempfile
from dataclasses import replace

import numpy as np

from .live import Agv, Clock, Edge, Link, LiveConfig, _forklifts, _Proto, start_lamp

FAULTS = {"restart": "Máy chủ khởi động lại", "breakdown": "AGV chết máy trong giao cắt", "sameid": "Hai xe cài trùng mã",
          "all": "Cả ba sự cố cùng lúc"}


def judge(log) -> dict:
    """(ten, vao, ra); ten co dau ! la doan xe nam chet may; F la xe nang."""
    log, agv, fork, fork_dead = sorted(log, key=lambda x: x[1]), 0, 0, 0
    for i, (a, _, e1) in enumerate(log):
        for b, s2, _ in log[i + 1:]:
            if s2 >= e1 - 1e-9:
                break
            if a.rstrip("!") == b.rstrip("!"):
                continue
            if "F" in (a, b):
                dead = "!" in a + b
                fork_dead += dead; fork += not dead
            else:
                agv += 1
    return {"agv_agv": agv, "agv_forklift": fork, "forklift_meets_dead_agv": fork_dead}


async def run_chaos(cfg: LiveConfig, fault: str, protect: bool, restart_every: float = 12.0, lamp: bool = False) -> dict:
    loop, rng = asyncio.get_running_loop(), np.random.default_rng(cfg.seed)
    cfg = replace(cfg, lamp=lamp, confirm_exit=protect, quarantine=protect, break_p=0.05 if fault in ("breakdown", "all") else 0.0)
    clock, log, alarms, boots = Clock(cfg.speed), [], [], [0]
    up, down = Link(cfg, rng, clock=clock), Link(cfg, rng, clock=clock)
    with tempfile.TemporaryDirectory() as d:
        state = os.path.join(d, "edge.json") if protect else None

        def boot():
            e = Edge(cfg, clock, down, state)
            e.on_alarm = lambda text: alarms.append((round(clock.now(), 1), text))
            return e
        box = [boot()]

        class Port:                                            # cong mang con nguyen, chuong trinh phia sau chet roi song lai
            camera_sees = staticmethod(lambda a, b: box[0] and box[0].camera_sees(a, b))
        tr, _ = await loop.create_datagram_endpoint(
            lambda: _Proto(lambda m, a: box[0] and box[0].on_msg(m, a), cfg.key), local_addr=("127.0.0.1", 0))
        box[0].transport = tr
        cars = []
        for k, ident in enumerate("AAB" if fault in ("sameid", "all") else "AB"):
            a = Agv(ident, cfg, clock, up, tr.get_extra_info("sockname"), np.random.default_rng(rng.integers(1 << 31)), log)
            a.name = f"{ident}{k}"
            a.transport, _ = await loop.create_datagram_endpoint(lambda a=a: _Proto(a.on_msg, cfg.key), local_addr=("127.0.0.1", 0))
            cars.append(a)

        async def restarts():
            r = np.random.default_rng(cfg.seed + 9)
            while True:
                await clock.sleep(float(r.uniform(.5, 1.5) * restart_every))
                box[0] = None                                  # chet: goi toi trong luc nay bi bo
                await clock.sleep(float(r.uniform(.2, 1.0)))
                box[0] = boot(); box[0].transport = tr; boots[0] += 1
        stop, tasks, waits, lm = asyncio.Event(), [], [], None
        if fault in ("restart", "all"):
            tasks.append(asyncio.create_task(restarts()))
        if lamp:
            lm, lt = await start_lamp(cfg, clock, up, tr.get_extra_info("sockname"), rng)
            tasks.append(lt)
        if cfg.fork_every > 0:
            tasks.append(asyncio.create_task(_forklifts(cfg, clock, Port, np.random.default_rng(cfg.seed + 5), log, stop, lm, waits)))
        runs = [asyncio.create_task(a.run()) for a in cars]
        await asyncio.wait(runs, timeout=cfg.laps * 60 / cfg.speed)
        end = clock.now()
        for t in (*runs, *tasks):
            t.cancel()
        await asyncio.gather(*runs, *tasks, return_exceptions=True)
        for a in cars:
            a.transport.close()
        if lm:
            lm.transport.close()
        tr.close()
    log = [x for x in log if x[1] < end]
    return {"fault": fault, "protected": protect, "lamp": lamp, "forklifts": sum(x[0] == "F" for x in log),
            "fork_wait_max_s": round(max(waits, default=0.0), 1), "laps": sum(a.stats.laps for a in cars), "scenario_s": round(end),
            "restarts": boots[0], "breakdowns": sum(a.stats.breakdowns for a in cars), "alarms": len(alarms),
            "wait_per_lap_s": round(sum(a.stats.wait_s for a in cars) / max(1, sum(a.stats.laps for a in cars)), 1), **judge(log)}


def campaign(laps=40, speed=40.0, seeds=(1, 2, 3), profile="s5g", faults=("none", *FAULTS), restart_every=60.0,
             layers=((False, False), (True, False), (True, True)), **over) -> list:
    """Moi o chay het cac hat giong roi cong lai. layers: (lop chiu loi, den giao cat)."""
    async def go():
        out = []
        for f in faults:
            for protect, lamp in layers:
                cfgs = [LiveConfig(**{**dict(laps=laps, speed=speed, seed=s, profile=profile, loss=.05, dup=.05, stall_p=.05, stall_s=1.5,
                                             pause_min=.5, pause_max=3.0, fork_every=40.0, calib_s=4.0), **over}) for s in seeds]
                rs = await asyncio.gather(*(run_chaos(c, f, protect, restart_every, lamp) for c in cfgs))
                r = {k: sum(x[k] for x in rs) if isinstance(rs[0][k], (int, float)) and not isinstance(rs[0][k], bool) else rs[0][k] for k in rs[0]}
                r["fork_wait_max_s"] = max(x["fork_wait_max_s"] for x in rs)
                r["wait_per_lap_s"] = round(sum(x["wait_per_lap_s"] * x["laps"] for x in rs) / max(1, r["laps"]), 1)
                out.append(r)
        return out
    return asyncio.run(go())
