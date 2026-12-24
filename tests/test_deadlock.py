import pytest

from vericross.deadlock import run_all, sweep


@pytest.fixture(scope="module")
def results():
    return run_all()


def test_named_scenarios_match_expectation(results):
    assert all(r["ok"] for r in results), [(r["scenario"], r["policy"], r["deadlock"]) for r in results]
    assert all(r["mutual_exclusion"] for r in results)


def test_each_rule_alone_has_a_deadlock_but_combined_does_not(results):
    got = {(r["scenario"], r["policy"]): r["deadlock"] for r in results}
    assert got[("short", "greedy")] and got[("long", "exit")]
    assert not got[("short", "admission")] and not got[("long", "admission")]
    r = next(r for r in results if r["scenario"] == "long" and r["policy"] == "exit")
    assert len(r["trace"]) > 2 and len(r["stuck"]) >= 4


def test_random_dense_layouts():
    sw = sweep(30)
    assert sw["deadlocks"]["admission"] == 0 and not sw["admission_failures"]
    assert sw["deadlocks"]["greedy"] > 0 and sw["deadlocks"]["exit"] > 0     # phep thu du nhay
