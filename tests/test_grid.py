import random

from vericross.grid import LOOP_LONG, POLICIES, Grid, _safe, check, cycle_grid


def test_long_loop_each_policy():
    got = {p: check(LOOP_LONG, p) for p in POLICIES}
    assert got["exit"]["deadlock"] and len(got["exit"]["trace"]) > 2
    assert not got["banker"]["deadlock"] and not got["banker_exit"]["deadlock"]
    assert all(r["mutual_exclusion"] and r["complete"] for r in got.values())


def test_banker_never_deadlocks_on_random_grids():
    rnd = random.Random(5)
    for _ in range(6):
        g = cycle_grid(rnd, n_agv=4)
        for p in ("banker", "banker_exit"):
            r = check(g, p, want_trace=False)
            assert not r["deadlock"] and r["mutual_exclusion"], (p, g.routes_xy)


def test_safety_check_is_sound():
    # Hai xe doi dau tren mot vong nho: trang thai ban dau an toan, trang thai ket cung thi khong.
    g = LOOP_LONG
    routes = g.routes()
    st = tuple(0 for _ in routes)
    occ = {}
    for i, p in enumerate(st):
        occ[routes[i][p]] = occ.get(routes[i][p], 0) + 1
    assert _safe(routes, g.cap, st, occ)
    dead = tuple(2 for _ in routes)               # moi xe tren doan vong dau tien cua minh: vong day kin
    occ = {}
    for i, p in enumerate(dead):
        occ[routes[i][p]] = occ.get(routes[i][p], 0) + 1
    assert not _safe(routes, g.cap, dead, occ)


def test_routes_follow_one_way_streets():
    g = Grid(3, 1, (((0, 0), (0, 1), (0, 2)),))
    assert g.routes()[0][-1] == ("out",)
    try:
        Grid(3, 1, (((0, 2), (0, 1)),)).routes()       # hang 0 chi chay sang dong
        assert False
    except AssertionError as e:
        assert "sai chieu" in str(e)


def test_banker_plus_is_safe_and_less_conservative():
    plus = check(LOOP_LONG, "banker_plus", want_trace=False)
    base = check(LOOP_LONG, "banker", want_trace=False)
    greedy = check(LOOP_LONG, "greedy", want_trace=False)
    assert not plus["deadlock"] and plus["mutual_exclusion"]
    assert base["states"] < plus["states"] <= greedy["states"]     # cho nhieu trang thai hon Banker, khong vuot luat loai tru
    rnd = random.Random(9)
    for _ in range(4):
        g = cycle_grid(rnd, n_agv=4)
        assert not check(g, "banker_plus", want_trace=False)["deadlock"]
