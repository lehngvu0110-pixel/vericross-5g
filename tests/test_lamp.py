"""Den giao cat cho xe nang: logic, may chu, kiem chung mo hinh, trang web."""
import asyncio, json, urllib.request

import pytest

from vericross.chaos import campaign
from vericross.lamp import GO, LOST, STOP, LampClient
from vericross.live import Clock, Edge, LiveConfig, serve_edge
from vericross.mc import run_suite


def test_green_counts_from_the_question_and_leaves_time_to_clear():
    c = LampClient(clear=3.0, rho=0.05)
    n = c.ask(10.0)
    c.reply(n, 5.0, 11.0)                                    # tra loi mat 1 giay moi toi
    assert c.until == pytest.approx(10.0 + 0.95 * 2.0)       # khong phai 11 + 2
    assert c.state(11.5) == GO and c.state(12.0) == STOP and c.state(14.0) == LOST


def test_answers_that_are_late_unknown_or_out_of_order_are_ignored():
    c = LampClient(clear=1.0, rho=0.0)
    a, b = c.ask(0.0), c.ask(0.2)
    c.reply(b, 0.0, 0.4)                                     # cau moi nhat noi do
    c.reply(a, 9.0, 0.5)                                     # cau cu toi muon noi xanh
    assert c.state(0.6) == STOP
    c.reply(b, 9.0, 0.6); c.reply(77, 9.0, 0.6)              # lap lai, va so la
    assert c.state(0.7) == STOP


class Wire:
    def __init__(self): self.out = []
    def send(self, tr, data, addr): self.out.append(json.loads(data))


def edge(**kw):
    e = Edge(LiveConfig(confirm_exit=True, speed=1000.0, **kw), Clock(1.0), Wire())
    return e


def ask(e, agv="A", seq=1, sid=1, eta=2.0):
    e.link.out.clear()
    e.on_msg({"t": "req", "agv": agv, "seq": seq, "sid": sid, "eta": eta, "need": 2.67}, None)
    return next((m for m in e.link.out if m["t"] == "grant"), None)


def test_promise_and_agv_windows_never_overlap():
    e = edge(horizon=12.0)                                   # camera nhin du xa de xep AGV sau loi hua
    D, why = e.lamp_promise(True)
    assert why == "ok" and D == e.cfg.lamp_max
    g = ask(e)
    assert g and g["S"] >= D                                 # AGV chi duoc vao sau khi loi hua het han
    D2, _ = e.lamp_promise(True)
    assert D2 <= g["S"] - e.cfg.g + 0.01                     # loi hua sau khong lan vao cua so da cap


def test_red_while_an_agv_has_not_reported_out():
    e = edge()
    g = ask(e, eta=0.0)
    e.clock.t0 -= g["E"] + 60                                # mot phut sau khi quyen het han, xe van chua bao ra (chet may)
    assert e.lamp_promise(True) == (0.0, "agv")
    e.on_msg({"t": "clear", "agv": "A"}, None)               # nguoi kiem tra xong
    assert e.lamp_promise(True)[1] == "ok"


def test_red_after_reboot_and_when_nobody_needs_it():
    e = edge(quarantine=True)
    assert e.lamp_promise(True) == (0.0, "boot")
    e.clock.t0 -= e.cfg.horizon + e.cfg.fork_occupy + 1
    assert e.lamp_promise(False) == (0.0, "idle")
    assert e.lamp_promise(True)[1] == "ok"


def test_waiting_forklift_goes_before_the_next_agv():
    e = edge()
    ask(e, "A", eta=0.0)
    assert e.lamp_promise(True) == (0.0, "agv")
    e.on_msg({"t": "out", "agv": "A", "sid": 1, "seq": 1}, None)
    g = ask(e, "B")
    assert g is None or g["S"] >= e.cfg.lamp_max             # B khong duoc chen truoc xe nang dang cho


def test_stuck_button_cannot_starve_agvs():
    e = edge(lamp_share=5.0)
    e.lamp_promise(True)
    for _ in range(8):
        e.clock.t0 -= 1
        ask(e, eta=0.0, seq=e.requests + 1)
        e._release("A")
        last = e.lamp_promise(True)
    assert last == (0.0, "share")


def test_model_checker_agrees():
    r = run_suite(["lamp", "lamp_recv", "lamp_noconfirm"])
    assert all(v["ok"] for v in r.values())


def test_lamp_saves_forklifts_from_a_dead_agv_and_from_a_blind_camera():
    rs = campaign(laps=12, speed=25, seeds=(3, 4), faults=("breakdown",), layers=((True, False), (True, True)), camera_blind=1.0)
    off, on = rs
    assert off["agv_forklift"] + off["forklift_meets_dead_agv"] > 0
    assert on["agv_forklift"] == on["forklift_meets_dead_agv"] == on["agv_agv"] == 0 and on["forklifts"] > 0


def test_web_page_and_api():
    async def go():
        cfg = LiveConfig(speed=1, fork_every=0, confirm_exit=True)
        t = asyncio.create_task(serve_edge(cfg, "127.0.0.1", 19821, duration=2, verbose=False, lamp_port=19822))
        await asyncio.sleep(.4)
        get = lambda p: urllib.request.urlopen("http://127.0.0.1:19822" + p, timeout=3).read().decode()
        page = await asyncio.to_thread(get, "/")
        a = json.loads(await asyncio.to_thread(get, "/den?n=5&call=0"))
        b = json.loads(await asyncio.to_thread(get, "/den?n=6&call=1"))
        await t
        return page, a, b
    page, a, b = asyncio.run(go())
    assert "Xin qua" in page and a["D"] == 0 and a["why"] == "idle" and b["D"] > b["clear"] and b["n"] == 6
