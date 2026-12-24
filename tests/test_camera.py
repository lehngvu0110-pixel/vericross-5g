import time

import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np
from vericross.camera import Calib, CameraGate, PresenceDetector, Scene, demo, evaluate


def ready(**kw):
    sc = Scene(seed=3, **kw); c = sc.calib(); det = PresenceDetector(c)
    for _ in range(det.learn):
        det(sc.frame())
    return sc, c, det, CameraGate(c)


def test_never_says_clear_before_true_arrival():
    for v in evaluate(runs=2, seed=11).values():
        assert v["violations"] == 0 and v["missed_in_range"] == 0


def test_empty_aisle_gives_time_and_object_takes_it_away():
    sc, c, det, g = ready()
    g.update(*det(sc.frame()), 0.0)
    assert g.limit(0.0) == pytest.approx((14 - .4 - .56) / 2, abs=.01)
    d, st = det(sc.frame([("người", 0, 3.0)]))
    g.update(d, st, 0.1)
    assert abs(min(d) - 3) < .5 and g.limit(0.1) < 0.1 + 3 / c.v_max


def test_object_inside_crossing_blocks():
    sc, c, det, g = ready()
    g.update(*det(sc.frame([("xe nâng", 0, -2.0)])), 1.0)
    assert g.limit(1.0) == 1.0


@pytest.mark.parametrize("bad", ["toi", "dung", "cu", "lat"])
def test_camera_faults_close_the_gate(bad):
    sc, c, det, g = ready()
    f, t = sc.frame(), 5.0
    if bad == "toi":
        f = np.zeros_like(f)
    if bad == "lat":
        f = np.random.default_rng(0).integers(0, 255, f.shape, np.uint8)
    for _ in range(8 if bad == "dung" else 1):
        r = det(f)
    g.update(*r, t)
    if bad == "cu":
        t += 1.0
    assert g.limit(t) == t


def test_vanished_object_is_remembered():
    c = Calib([[0, 0], [1, 0], [1, 1], [0, 1]], [[0, 0], [1, 0], [1, 1], [0, 1]])
    g = CameraGate(c)
    g.update([4.0], "ok", 0.0); before = g.limit(0.0)
    g.update([], "ok", 0.1)
    assert g.limit(0.1) == before
    g.update([], "ok", 2.5)
    assert g.limit(2.5) > before


def test_whole_chain_and_blind_camera(tmp_path, monkeypatch):
    import threading, vericross.camera as cam
    from vericross.live import Clock

    class Slow(PresenceDetector):                                        # may qua tai: xu ly cham gap 5 lan toc do khung hinh
        def __call__(self, frame):
            time.sleep(5 / 15); return [], "ok"

    with monkeypatch.context() as m:
        m.setattr(cam, "DualDetector", Slow)
        c, _ = cam.make_video(tmp_path / "cham.mp4", 4.0)
        g, ages = CameraGate(c), []
        g.attach(Clock(1.0)); keep = g.update
        g.update = lambda d, st, t: (ages.append(g.clock.now() - t), keep(d, st, t))
        n = cam.pump(tmp_path / "cham.mp4", c, g, threading.Event())
        assert n >= 55 and len(ages) < 20 and .3 < max(ages) < .8       # bo khung cu, va tuoi khung hinh duoc ghi dung
    r = demo(tmp_path, seconds=40, blind_at=22)
    assert r["agv_passes"] > 0 and r["agv_object_conflicts"] == r["agv_agv_conflicts"] == 0
    assert r["passes_after_blind"] == 0


def test_small_camera_shake_is_not_an_object_but_big_shift_locks():
    sc, c, det, g = ready()
    move = lambda f, dx, dy: cv2.warpAffine(f, np.float32([[1, 0, dx], [0, 1, dy]]), (f.shape[1], f.shape[0]), borderMode=cv2.BORDER_REPLICATE)
    for dx, dy in ((2, 1), (-3, 2), (5, -4)):
        assert det(move(sc.frame(), dx, dy)) == ([], "ok")
        d, st = det(move(sc.frame([("người", 0, 5.0)]), dx, dy))          # khoang cach van tinh theo vi tri da khop
        assert st == "ok" and abs(min(d) - 5) < .7
    assert det(move(sc.frame(), 25, 0))[1] == "camera bị xê dịch"
