import pytest
from vericross.mc import run_suite, check, Config


@pytest.fixture(scope="module")
def suite():
    return run_suite()


def test_all_configurations_match_expectation(suite):
    assert all(v["ok"] for v in suite.values()), {k: v["got"] for k, v in suite.items()}


def test_vericross_safe_with_any_edge_policy(suite):
    for k in ("safe_generous", "safe_tight"):
        r = suite[k]["result"]
        assert r.agv_agv == 0 and r.agv_fork == 0 and r.states > 10_000


def test_buggy_variants_have_concrete_counterexamples(suite):
    for k in ("naive_tight", "noseq"):
        tr = suite[k]["result"].trace
        assert tr and "CÙNG TRONG GIAO CẮT" in tr[-1]


def test_bounded_waiting(suite):
    r = suite["live_ok"]["result"]
    assert r.cycle is False and 0 < r.worst_ticks < 100


def test_retry_shorter_than_round_trip_starves(suite):
    assert suite["live_short_retry"]["result"].cycle is True


def test_no_loss_no_dup_small_config_is_safe():
    r = check(Config("vericross", loss=False, dup=False, offsets=(0, 1)))
    assert r.safe


def test_structured_counterexamples_for_demo(suite):
    for k in ("naive_tight", "noseq"):
        r = suite[k]["result"]
        assert r.final == "agv" and len(r.steps) >= 3
        assert [a["mode"] for a in r.steps[-1]["agv"]] == ["cross", "cross"]
    cyc = suite["live_short_retry"]["result"]
    assert cyc.final == "cycle" and cyc.steps[0] == cyc.steps[-1]
