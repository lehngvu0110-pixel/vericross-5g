import numpy as np
import pytest
from vericross.model import PROFILES, Params, Fleet, evaluate, grid_check, monte_carlo, analytic


def test_geometry():
    p = Params()
    assert p.t_dec == pytest.approx((3 - 1.85) / 1.5)
    assert p.t_clear == pytest.approx(7 / 1.5)


def test_profile_quantiles():
    rng = np.random.default_rng(0)
    for prof in PROFILES.values():
        d = prof.sample(rng, 400_000) * 1000
        assert np.median(d) == pytest.approx(prof.median_ms, rel=0.02)
        assert np.quantile(d, 0.999) == pytest.approx(prof.p999_ms, rel=0.08)


def test_grid_design_c_never_collides():
    r = grid_check(step_ms=10, dmax_ms=800, th_step_ms=20)
    assert r["c_violations"] == 0
    assert r["n_violations"] > 0 and r["n_min_down_delay_s"] > Params().g


def test_analytic_matches_monte_carlo_lte():
    p, f, rng = Params(), Fleet(), np.random.default_rng(1)
    a = analytic(PROFILES["lte"], p, f, rng, 2_000_000)
    mn, mc, ms = np.mean([monte_carlo(PROFILES["lte"], p, rng, 2_000_000) for _ in range(3)], axis=0)
    assert mc == 0
    assert mn * f.conflicts_per_year == pytest.approx(a.n_violations_per_year, rel=0.15)
    assert ms * 1000 == pytest.approx(a.c_stops_per_1000, rel=0.05)


def test_fleet_headline_numbers():
    res = {r.key: r for r in evaluate(n=2_000_000)}
    assert all(r.c_violations_per_year == 0 for r in res.values())
    assert res["p5g"].n_violations_per_year < 0.05
    assert res["s5g"].n_violations_per_year < 1
    assert 60 < res["lte"].n_violations_per_year < 95
    assert 250 < res["wifi"].n_violations_per_year < 450
    assert 1 - res["s5g"].c_stops_per_1000 / res["lte"].c_stops_per_1000 == pytest.approx(0.46, abs=0.03)
