import pytest
from vericross.proofs import properties, thresholds


@pytest.fixture(scope="module")
def props():
    return {p.pid: p for p in properties()}


def test_all_properties_match_expectation(props):
    bad = [f"{p.pid}: ky vong {p.expect}, Z3 {p.result}" for p in props.values() if not p.ok]
    assert not bad, bad


@pytest.mark.parametrize("pid", ["P1c", "P2b", "P3b", "P4b"])
def test_vericross_rules_are_proved(props, pid):
    assert props[pid].result == "proved"


@pytest.mark.parametrize("pid", ["P1a", "P2a", "P3a", "P4a"])
def test_naive_variants_have_counterexamples(props, pid):
    assert props[pid].result == "counterexample" and props[pid].witness


def test_thresholds():
    t = thresholds()
    assert t["n_min_down_delay_s"] == pytest.approx(0.1)
    assert t["c_min_clock_drift"] == pytest.approx(0.1 / 4.667, rel=1e-6)
    assert t["replay_min_staleness_s"] == pytest.approx(0.1)
