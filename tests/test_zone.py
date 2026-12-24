import shutil, sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "uppaal"))
pytestmark = pytest.mark.skipif(shutil.which("g++") is None, reason="can g++")


def test_engine_on_fischer_benchmark():
    import zone_check as Z
    assert not Z.fischer(True)["reach"][0]["hit"] and Z.fischer(False)["reach"][0]["hit"]


@pytest.mark.parametrize("design,budget,safe", [(0, 6, True), (0, 0, True), (1, 0, False)])
def test_continuous_time_models(design, budget, safe):
    import zone_check as Z
    r = Z.vericross(design, budget)
    hit = [x["hit"] for x in r["reach"]]
    assert r["complete"] and not r["deadlock"] and all(hit[2:])
    assert (hit[0] or hit[1]) is (not safe)
