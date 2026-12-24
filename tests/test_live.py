"""He thong chay that qua UDP (127.0.0.1): may chu bien, AGV, gay nhieu mang, trong tai."""
import asyncio, csv

import numpy as np

from vericross.live import LiveConfig, STRESS, referee, run, run_remote_agv, serve_edge


def test_referee_detects_overlaps():
    log = [("A", 0, 2), ("B", 1.5, 3), ("F", 2.9, 4), ("A", 5, 6), ("B", 6, 7)]
    r = referee(log)
    assert r["agv_agv"] == 1 and r["agv_forklift"] == 1 and abs(r["worst_overlap_s"] - 0.5) < 1e-9


def test_vericross_live_normal_network():
    r = run(LiveConfig(profile="wifi", laps=10, speed=25))
    assert r["laps"] == 20 and r["packets"] > 40
    assert r["collisions_agv_agv"] == 0 and r["collisions_agv_forklift"] == 0


def test_vericross_live_stress_is_safe():
    r = run(LiveConfig(laps=15, speed=30, **STRESS))
    assert r["stalled"] > 0 and r["grants_rejected_stale"] >= 0
    assert r["collisions_agv_agv"] == 0 and r["collisions_agv_forklift"] == 0


def test_naive_design_collides_under_stress():
    # Thiet ke N an toan chi khi tre chieu xuong nho hon phan du cua cua so; kich ban khac nghiet lam lo loi.
    # Moi luot chi va cham voi xac suat khoang 40 %, nen thu toi khi gap (toi da 30 luot, truot ca 30 luot: duoi 1 phan trieu).
    total = 0
    for seed in range(1, 31):
        r = run(LiveConfig(design="naive", laps=25, speed=30, seed=seed, **STRESS))
        total += r["collisions_agv_agv"] + r["collisions_agv_forklift"]
        if total:
            break
    assert total > 0


def test_edge_and_agv_over_sockets_without_shared_clock():
    async def main():
        cfg = LiveConfig(speed=20, laps=3, pause_min=1, pause_max=2, fork_every=0)
        ready = asyncio.Event()
        t = asyncio.create_task(serve_edge(cfg, "127.0.0.1", 9733, duration=500, verbose=False, ready=ready))
        await ready.wait()
        try:
            return await asyncio.gather(run_remote_agv(cfg, "A", "127.0.0.1", 9733),
                                        run_remote_agv(LiveConfig(**{**cfg.__dict__, "seed": 9}), "B", "127.0.0.1", 9733))
        finally:
            t.cancel()
    for r in asyncio.run(main()):
        assert r["laps"] == 3 and r["grants_accepted"] >= 3


def test_field_report(tmp_path):
    from vericross.report import build
    rng = np.random.default_rng(0)
    files = []
    for name, med, sig in (("a", 20, 0.4), ("b", 50, 0.9)):
        p = tmp_path / f"{name}.csv"
        with open(p, "w", newline="") as f:
            w = csv.writer(f); w.writerow(["seq", "rtt_ms", "one_way_ms", "lost"])
            for i, x in enumerate(rng.lognormal(np.log(med), sig, 3000)):
                w.writerow([i, f"{x:.3f}", "", 0])
            w.writerow([3000, "", "", 1])
        files.append(str(p))
    r = build(files, ["Mạng A", "Mạng B"], str(tmp_path / "out"), samples=200_000)
    assert (tmp_path / "out" / "bao_cao.md").exists() and (tmp_path / "out" / "ccdf_tre.png").exists()
    a, b = r["networks"]
    assert a["fleet_c_violations_per_year"] == 0 and b["fleet_c_violations_per_year"] == 0
    assert b["p_over_g"] > a["p_over_g"] and a["loss_rate"] > 0


def test_drift_guard_keeps_live_system_safe_when_assumption_is_wrong():
    # Dong ho ca hai AGV cham 12 % trong khi bo giam sat chi bu 5 %: bo giam sat phai phat hien va nang bu.
    r = run(LiveConfig(laps=10, speed=30, drift_fixed=(-0.12, -0.12), **STRESS))
    assert set(r["rho_raised"]) == {"A", "B"} and not r["safe_mode"]
    for a in r["agvs"]:
        lo, hi = a["drift_interval"]
        assert lo <= -0.12 <= hi and a["rho_used"] >= 0.12
    assert r["collisions_agv_agv"] == 0 and r["collisions_agv_forklift"] == 0


def test_drift_beyond_limit_enters_safe_mode():
    r = run(LiveConfig(laps=3, speed=30, drift_fixed=(0.25, 0.0)))
    assert r["safe_mode"] == ["A"]
    a = next(x for x in r["agvs"] if x["id"] == "A")
    assert a["laps"] == 0 and a["drift_interval"][0] > 0.15
