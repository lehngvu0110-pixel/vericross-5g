import json, socket, threading
from vericross import measure
from vericross.model import load_profile, Params, Fleet, evaluate


def _free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def test_loopback_measure_fit_and_simulate(tmp_path):
    port, ready = _free_port(), threading.Event()
    th = threading.Thread(target=measure.server, kwargs={"port": port, "host": "127.0.0.1", "max_packets": 400, "ready": ready}, daemon=True)
    th.start(); ready.wait(2)
    csv_path = tmp_path / "do.csv"
    summ = measure.client("127.0.0.1", port, count=400, rate=400, timeout=1.0, out=str(csv_path))
    assert summ["received"] >= 390 and summ["rtt_median_ms"] < 50
    prof_path = tmp_path / "p.json"
    prof = measure.fit(str(csv_path), "loopback", str(prof_path))
    assert prof["samples"] >= 390 and prof["median_ms"] > 0
    p = load_profile(str(prof_path))
    res = evaluate(Params(), Fleet(), n=200_000, extra=(p,), only_extra=True)
    assert len(res) == 1 and res[0].c_violations_per_year == 0
