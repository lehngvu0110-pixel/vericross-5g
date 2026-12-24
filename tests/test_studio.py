import json, threading, time, urllib.error, urllib.request

import pytest

pytest.importorskip("cv2")
import numpy as np
from vericross.camera import Calib, DualDetector, ObjectNet, Scene, make_marks_video
from vericross.studio import Studio, suggest


def test_suggested_margin_covers_the_dangerous_side():
    rows = [(2, 2.5), (6, 5.4), (10, 11.0)]
    s = suggest(rows)
    assert all(m - s["err_m"] - .04 * m <= t for t, m in rows) and s["max_far"] == 1.0 and s["max_near"] == .6
    assert suggest([]) is None


def test_net_only_adds_and_refuses_to_learn_with_people():
    class Net:                                                # thay mang that: nguoi o giua loi di
        on = True
        def __call__(self, fr): return [(300.0, 100.0, 20.0, 60.0, "person", .9)] if self.on else []
    sc, net = Scene(seed=1), Net()
    d = DualDetector(sc.calib(), net)
    for _ in range(60):
        r = d(sc.frame())
    assert r == ([], "có vật trong lối đi lúc học nền") and d.base.bg is None
    net.on = False
    for _ in range(30):
        r = d(sc.frame())
    assert r == ([], "ok")
    net.on = True
    a, _ = d(sc.frame([("người", 0, 3.0)]))
    assert len(a) == 2 and d.names == ["", "person"]             # khong bao gio bot vat cua lop so nen


def test_real_network_loads_and_is_quiet_on_empty_floor():
    assert ObjectNet()(Scene(seed=1).frame()) == []


def test_studio_full_session(tmp_path):
    c = make_marks_video(tmp_path / "v.mp4", marks=(8, 4), hold=3.0)
    st = Studio(tmp_path / "v.mp4", out=tmp_path / "camera.json"); srv = st.server(port=0); base = f"http://127.0.0.1:{srv.server_address[1]}"
    for t in (srv.serve_forever, st.loop):
        threading.Thread(target=t, daemon=True).start()

    def post(u, d=None, kind="application/json"):
        q = urllib.request.Request(base + u, json.dumps(d or {}).encode(), {"Content-Type": kind})
        try:
            return urllib.request.urlopen(q).status
        except urllib.error.HTTPError as e:
            return e.code
    get = lambda u: urllib.request.urlopen(base + u).read()
    try:
        while not st.size:
            time.sleep(.05)
        assert b"Camera Studio" in get("/") and get("/frame.jpg")[:2] == b"\xff\xd8"
        assert post("/learn") == 400                                        # chua hieu chuan
        assert post("/calib", {"image": [[0, 0], [1, 1], [2, 2], [3, 3]], "ground": c.ground}) == 400
        assert post("/calib", {"image": c.image, "ground": c.ground, "range_m": 12}, "text/plain") == 400
        assert post("/calib", {"image": c.image, "ground": c.ground, "range_m": 12}) == 200 and post("/learn") == 200
        done, t0 = set(), time.time()
        while len(done) < 2 and time.time() - t0 < 60:
            r = list(st.recent)
            if len(r) == 9 and None not in r and max(r) - min(r) < .05:
                m = min((8, 4), key=lambda q: abs(q - r[-1]))
                if m not in done and post("/mark", {"m": m}) == 200:
                    done.add(m)
            time.sleep(.05)
        s = json.loads(get("/state"))
        assert len(s["rows"]) == 2 and s["stats"]["p95_abs"] < .8 and not s["warnings"]
        assert post("/save", {"fix": True}) == 200
        k = Calib.load(tmp_path / "camera.json")
        assert k.width == 640 and k.err_m >= .2 and np.allclose(k.image, c.image)
        assert get("/report.csv").decode("utf-8-sig").startswith("that_m")
    finally:
        st.stop.set(); srv.shutdown(); srv.server_close()
