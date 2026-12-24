"""Su co thiet bi: may chu khoi dong lai, AGV chet may trong giao cat, hai xe trung ma."""
import asyncio, json

import numpy as np
import pytest

from vericross.chaos import campaign, judge
from vericross.live import Agv, Clock, Edge, Link, LiveConfig, run_remote_agv, serve_edge, start_time
from vericross.mc import Config, check, run_suite
from vericross.monitor import DriftGuard


class Wire:
    def __init__(self): self.out = []
    def sendto(self, d, a): self.out.append(json.loads(d))
    def is_closing(self): return False


def edge(tmp=None, **kw):
    cfg = LiveConfig(speed=1000, confirm_exit=True, **kw)
    e = Edge(cfg, Clock(1000), Link(cfg, np.random.default_rng(0), impair=False), tmp); e.transport = Wire()
    return e


def req(e, agv, seq, sid=1): e.on_msg({"t": "req", "agv": agv, "seq": seq, "sid": sid, "eta": .5, "need": 2.0}, None)


def grants(e): return [(m["agv"], m["seq"]) for m in e.transport.out if m["t"] == "grant"]


def test_start_time_respects_top_speed():
    assert start_time(4.2, 1.5, .75) == pytest.approx(3.8)          # 2 s tang toc (1,5 m) + 2,7 m o 1,5 m/s
    assert start_time(1.0, 1.5, .75) == pytest.approx((2 / .75) ** .5)


def test_nobody_else_until_out_is_reported_even_after_expiry():
    e = edge(); warn = []; e.on_alarm = warn.append
    req(e, "A", 1)
    e.clock.t0 -= 0.05                                              # 50 giay kich ban sau: quyen cua A da het han tu lau
    req(e, "B", 1)
    assert grants(e) == [("A", 1)] and "A" in warn[0]
    e.on_msg({"t": "out", "agv": "A", "sid": 1, "seq": 1}, None)
    req(e, "B", 1)
    assert grants(e) == [("A", 1), ("B", 1)]


def test_late_duplicate_request_after_out_does_not_take_the_crossing():
    e = edge()
    req(e, "A", 5); e.on_msg({"t": "out", "agv": "A", "sid": 1, "seq": 5}, None); req(e, "A", 5); req(e, "B", 1)
    assert grants(e) == [("A", 5), ("B", 1)] and list(e.hold) == ["B"]


def test_same_id_from_another_unit_is_refused_until_a_person_clears_it():
    e = edge(); warn = []; e.on_alarm = warn.append
    req(e, "A", 1, sid=1); req(e, "A", 9, sid=2)
    e.on_msg({"t": "out", "agv": "A", "sid": 2, "seq": 9}, None)      # xe trung ma khong duoc nha cho ho
    assert grants(e) == [("A", 1)] and "trùng mã" in warn[0] and "A" in e.hold
    e.on_msg({"t": "clear", "agv": "A"}, None); req(e, "A", 10, sid=2)
    assert grants(e)[-1] == ("A", 10)


def test_journal_survives_power_loss(tmp_path):
    f = str(tmp_path / "edge.json")
    e = edge(f); req(e, "A", 3)
    e2 = edge(f); req(e2, "B", 1)
    assert not grants(e2) and "A" in e2.hold
    e2.on_msg({"t": "out", "agv": "A", "sid": 1, "seq": 3}, None); req(e2, "B", 1)
    assert grants(e2) == [("B", 1)]


def test_quarantine_after_boot():
    e = edge(quarantine=True); req(e, "A", 1)
    assert not grants(e)
    e.clock.t0 -= 0.0115; req(e, "A", 2)                             # qua horizon + fork_occupy = 11 s
    assert grants(e) == [("A", 2)]


def test_drift_guard_survives_server_clock_restart():
    g = DriftGuard(.05); g.server(1); g.add(0, .01, 100.0); g.add(10, 10.01, 110.0)
    assert g.known and not g.violated
    g.server(2); g.add(20, 20.01, 0.0); g.add(30, 30.01, 10.0)       # dong ho may chu ve 0
    assert not g.violated


@pytest.mark.parametrize("key", ["restart_raw", "restart_quar", "stall_raw", "stall_confirm", "confirm_forks", "confirm_live"])
def test_model_checker_faults(key):
    assert run_suite([key])[key]["ok"]


def test_quarantine_bound_is_not_vacuous():
    assert not check(Config("vericross", dmax=1, restart=True, quar=7, symmetry=True), want_trace=False).safe
    assert check(Config("vericross", dmax=1, restart=True, quar=8, symmetry=True), want_trace=False).safe


def test_judge_separates_dead_agv():
    r = judge([("A0", 0, 4), ("A0!", 4, 20), ("B1", 6, 9), ("F", 10, 13), ("F", 2, 3)])
    assert r == {"agv_agv": 1, "agv_forklift": 1, "forklift_meets_dead_agv": 1}


def test_chaos_campaign():
    raw, layer, safe = campaign(laps=12, speed=25, seeds=(1, 2), faults=("all",), restart_every=30)
    assert raw["agv_agv"] > 0
    assert layer["agv_agv"] == 0  # chi co lop chiu loi: AGV khong gap AGV, nhung xe nang van co the gap AGV chet may
    assert safe["agv_agv"] == safe["agv_forklift"] == 0  # them den giao cat: ca hai deu bang 0
    assert safe["restarts"] > 0 and safe["breakdowns"] > 0
    assert raw["laps"] == layer["laps"] == safe["laps"] == 72


def test_real_edge_restart_with_running_agv(tmp_path):
    """May chu that tat roi mo lai tren cung cong; AGV dang chay phai dung, roi chay tiep, khong tu cho la dong ho hong."""
    async def go():
        kw = dict(speed=10, fork_every=0, confirm_exit=True, quarantine=True, pause_min=.5, pause_max=1, calib_s=6)
        log, st = [], str(tmp_path / "s.json")
        agv = asyncio.create_task(run_remote_agv(LiveConfig(laps=100, **kw), "A", "127.0.0.1", 19744, log=log))
        await serve_edge(LiveConfig(**kw), "127.0.0.1", 19744, duration=60, verbose=False, state=st); a = len(log)
        await asyncio.sleep(1.0); b = len(log); await asyncio.sleep(.5); c = len(log)
        await serve_edge(LiveConfig(**kw), "127.0.0.1", 19744, duration=60, verbose=False, state=st)
        agv.cancel(); await asyncio.gather(agv, return_exceptions=True)
        return a, b, c, len(log)
    a, b, c, d = asyncio.run(go())
    assert a > 2 and b == c and b <= a + 1 and d > c + 1


def test_quarantine_covers_long_camera_windows():
    """Vat cham (v_max nho) thi camera cho cua so dai hon horizon: khoang cho sau khi khoi dong phai dai theo."""
    from vericross.camera import Calib, CameraGate
    async def go():
        q = [[0, 0], [1, 0], [1, 1], [0, 1]]
        g, ready = CameraGate(Calib(q, q, range_m=14, v_max=.5)), asyncio.Event()
        t = asyncio.create_task(serve_edge(LiveConfig(speed=1, fork_every=0, quarantine=True), "127.0.0.1", 19755, duration=.2, verbose=False, ready=ready, gate=g))
        import gc
        await ready.wait(); e = next(o for o in gc.get_objects() if isinstance(o, Edge) and o.gate is g); end = max(b for _, b in e.forks)
        await t
        return end
    assert asyncio.run(go()) >= 28
