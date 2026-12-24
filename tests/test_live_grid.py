"""He chay that nhieu giao cat qua UDP: luat khong chan hop ket cung that, luat Banker chay het."""
from vericross.grid import LOOP_DENSE, LOOP_LONG
from vericross.live_grid import GridLiveConfig, referee, run


def test_referee_counts_crossing_and_segment_overlaps():
    log = [(("X", 0, 1), "A", 0, 2), (("X", 0, 1), "B", 1, 3), (("S", 0, 1, 0, 2), "A", 2, 5), (("S", 0, 1, 0, 2), "B", 4, 6)]
    r = referee(log)
    assert r["crossing_conflicts"] == 1 and r["segment_conflicts"] == 1


def test_exit_rule_gridlocks_but_banker_finishes():
    ex = run(GridLiveConfig(grid=LOOP_LONG, policy="exit", laps=3, speed=30))
    bk = run(GridLiveConfig(grid=LOOP_LONG, policy="banker", laps=3, speed=30))
    assert ex["gridlock"] and ex["laps_done"] < ex["laps_planned"] and ex["stuck"]
    assert not bk["gridlock"] and bk["laps_done"] == bk["laps_planned"]
    for r in (ex, bk):
        assert r["crossing_conflicts"] == 0 and r["segment_conflicts"] == 0


def test_banker_dense_loop_bad_network():
    r = run(GridLiveConfig(grid=LOOP_DENSE, policy="banker", laps=3, speed=30, stall_p=0.15, stall_s=1.5, loss=0.05))
    assert not r["gridlock"] and r["laps_done"] == r["laps_planned"]
    assert r["crossing_conflicts"] == 0 and r["segment_conflicts"] == 0 and r["refused_by_banker"] > 0


def test_referee_counts_forklift_overlaps():
    from vericross.live_grid import FORK
    log = [(("X", 1, 1), "A", 0, 2), (("X", 1, 1), FORK, 1.5, 4), (("X", 1, 1), "F", 5, 6)]
    r = referee(log)
    assert r["forklift_conflicts"] == 1 and r["crossing_conflicts"] == 0


def test_forklifts_and_banker_plus_on_grid():
    from vericross.grid import TWO_LOOPS
    r = run(GridLiveConfig(grid=TWO_LOOPS, policy="banker_plus", laps=3, speed=30, fork_every=20.0,
                           stall_p=0.15, stall_s=1.5, loss=0.05))
    assert r["forklifts"] > 0 and r["refused_by_forklift"] > 0
    assert not r["gridlock"] and r["laps_done"] == r["laps_planned"]
    assert r["crossing_conflicts"] == 0 and r["forklift_conflicts"] == 0 and r["segment_conflicts"] == 0


def test_fairness_rule_yields_without_losing_progress():
    r = run(GridLiveConfig(grid=LOOP_DENSE, policy="banker_plus", laps=3, speed=30, fair=True))
    assert not r["gridlock"] and r["laps_done"] == r["laps_planned"]
    assert r["crossing_conflicts"] == 0 and r["segment_conflicts"] == 0
    assert r["refused_for_fairness"] > 0 and r["wait_max_s"] > 0


def test_banker_plus_with_zero_search_budget_still_finishes():
    # Ngan sach tim kiem bang 0: chi con thu tu tuan tu va chuoi da luu, van khong duoc ket cung.
    for g in (LOOP_DENSE, LOOP_LONG):
        r = run(GridLiveConfig(grid=g, policy="banker_plus", laps=3, speed=30, witness_budget=0, loss=0.05))
        assert not r["gridlock"] and r["laps_done"] == r["laps_planned"]
        assert r["crossing_conflicts"] == 0 and r["segment_conflicts"] == 0


def test_server_power_cuts_do_not_lose_the_book():
    """May chu mat dien trung binh 15 giay mot lan: so cho tren dia giu nguyen loai tru, xe van chay het."""
    r = run(GridLiveConfig(grid=LOOP_DENSE, policy="banker", laps=3, speed=30, restart_every=15.0, profile="s5g"))
    assert r["server_restarts"] >= 5 and not r["gridlock"] and r["laps_done"] == r["laps_planned"]
    assert r["crossing_conflicts"] == 0 and r["segment_conflicts"] == 0


def test_lamps_on_every_crossing():
    from vericross.grid import TWO_LOOPS
    r = run(GridLiveConfig(grid=TWO_LOOPS, policy="banker_plus", laps=3, speed=30, fork_every=60.0, lamp=True, restart_every=60.0, profile="s5g"))
    assert r["forklifts"] > 0 and not r["gridlock"]
    assert r["crossing_conflicts"] == r["forklift_conflicts"] == r["segment_conflicts"] == 0


def test_second_agv_with_the_same_id_is_refused_until_cleared():
    import json
    from vericross.grid import TWO_LOOPS
    from vericross.live import Clock
    from vericross.live_grid import GridEdge
    out, events = [], []
    link = type("L", (), {"send": lambda self, tr, data, addr: out.append(json.loads(data))})()
    e = GridEdge(GridLiveConfig(grid=TWO_LOOPS), Clock(1.0), link)
    e.on_event = lambda *a: events.append(a[0])
    req = lambda sid, seq, lap=0: e.on_msg({"t": "req", "agv": 0, "seq": seq, "x": 1, "lap": lap, "sid": sid, "eta": .6, "need": 3.8}, None)
    req(11, 1); assert out[-1]["t"] == "grant"
    n = len(out); req(22, 9, lap=5); assert len(out) == n and "sid" in events
    e.on_msg({"t": "clear", "agv": 0}, None); req(22, 10, lap=5); assert out[-1]["seq"] == 10
