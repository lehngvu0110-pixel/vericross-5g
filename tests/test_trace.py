"""So do 5G that di kem goi: doc dung, phat lai dung, va ket qua tren so do."""
import numpy as np
import pytest

from vericross.model import load_profile
from vericross.trace import GROUPS, count, load, profile, summary


def test_dataset_is_complete():
    n = {g: len(load(g)[1]) for g in GROUPS}
    assert n == {"n78": 44658, "n8": 45066, "n8_yeu": 17407, "n8_ria": 14432}
    for g in GROUPS:
        t, r = load(g)
        assert (np.diff(t) >= 0).all() and r.min() > 0


def test_replay_returns_the_delay_of_that_moment():
    t, r = load("n8_yeu")
    p = profile("n8_yeu")
    k = int(np.argmax(r))
    assert p.at(t[k] + 1e-4)[0] == pytest.approx(r[k] / 2)
    assert p.at(t[-1] + t[k] + 1e-4)[0] == pytest.approx(r[k] / 2)     # het so do thi quay lai tu dau
    assert load_profile("do:n8_yeu").group == "n8_yeu"


def test_only_the_naive_design_collides_on_measured_delays():
    for g in GROUPS:
        c = count(g, per_sample=50)
        assert c["vericross_collisions"] == 0 and c["passes"] == 50 * len(load(g)[1])
    assert count("n8_ria", 50)["naive_collisions"] > 100


def test_weak_coverage_costs_stops_not_safety():
    s = {g: summary(g)["vericross_stops_per_1000"] for g in GROUPS}
    assert s["n78"] < 2 and s["n8"] < 2 and s["n8_ria"] > 50
