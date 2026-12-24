import random
import shutil, subprocess, sys
from pathlib import Path
import pytest
from vericross.monitor import LeaseMonitor, Grant


def test_rejects_stale_and_duplicate_grants():
    m = LeaseMonitor()
    q1 = m.request(0.0)
    q2 = m.request(1.0)
    assert not m.on_grant(Grant(q1, 0, 5), 1.2)        # ban tin cua yeu cau cu
    assert m.on_grant(Grant(q2, 0, 5), 1.3)
    assert not m.on_grant(Grant(q2, 0, 9), 1.4)        # ban lap


def test_random_safety_against_true_window():
    """Moi lan cho di, khoang chiem giao cat (thoi gian that) nam tron trong cua so may chu danh rieng."""
    rnd = random.Random(7); rho = 0.05; crossed = 0
    for _ in range(100_000):
        r = 1 + rnd.uniform(-rho, rho)
        t0 = rnd.uniform(0, 100); issue = t0 + rnd.uniform(0, .5); recv = issue + rnd.uniform(0, .5)
        S = rnd.uniform(0, 2); E = S + rnd.uniform(.1, 6)
        enter = recv + rnd.uniform(0, 7); dur = rnd.uniform(.1, 5); off = rnd.uniform(0, 1e3)
        loc = lambda t: off + t * r
        m = LeaseMonitor(rho)
        q = m.request(loc(t0)); m.on_grant(Grant(q, S, E), loc(recv))
        if m.may_cross(loc(enter), loc(enter + dur)):
            crossed += 1
            assert issue + S - 1e-9 <= enter and enter + dur <= issue + E + 1e-9
    assert crossed > 5_000


@pytest.mark.skipif(shutil.which("gcc") is None, reason="can gcc")
def test_c_header_randomized(tmp_path):
    c = Path(__file__).resolve().parents[1] / "c"
    exe = tmp_path / "t"
    subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(c / "test_lease.c"), "-lm"], check=True)
    out = subprocess.run([str(exe)], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout
    assert " 0 vi pham" in out.stdout


def test_drift_guard_detects_violation_and_bounds_it():
    import random
    from vericross.monitor import DriftGuard
    rnd = random.Random(3)
    for eps, should in ((0.08, True), (-0.07, True), (0.04, False), (-0.045, False)):
        g, t = DriftGuard(0.05), 0.0
        for _ in range(300):
            t += 0.2
            up, dn = rnd.uniform(0.005, 0.3), rnd.uniform(0.005, 0.3)
            g.add((1 + eps) * t, (1 + eps) * (t + up + dn), t + up)
        lo, hi = g.interval
        assert lo <= eps <= hi                    # khoang luon chua gia tri that
        assert g.violated is should
        assert g.proven_bound >= abs(eps)
