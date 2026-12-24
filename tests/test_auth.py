import asyncio, json, math

import numpy as np

from vericross.live import Clock, Edge, Link, LiveConfig, _Proto, run, run_remote_agv, seal, serve_edge, unseal

KEY = b"khoa-chung-cua-kho-01"


def test_seal_roundtrip_and_tamper():
    p = seal(KEY, b'{"t":"grant","E":3}')
    assert unseal(KEY, p) == b'{"t":"grant","E":3}'
    assert unseal(b"khoa khac hoan toan", p) is None and unseal(KEY, p[:-1] + b"]") is None and unseal(KEY, b"") is None


def test_forged_and_unsigned_packets_never_reach_handler():
    got = []
    p = _Proto(lambda m, a: got.append(m), KEY)
    p.datagram_received(b'{"t":"grant"}', None)
    p.datagram_received(seal(b"x" * 16, b'{"t":"grant"}'), None)
    assert not got and p.rejected == 2
    p.datagram_received(seal(KEY, b'{"t":"grant"}'), None)
    assert len(got) == 1


def test_signed_system_still_works():
    r = run(LiveConfig(key=KEY, laps=4, speed=30))
    assert r["laps"] == 8 and r["collisions_agv_agv"] == r["collisions_agv_forklift"] == 0


def test_agv_without_key_gets_nothing_and_stays_put():
    async def go():
        ready = asyncio.Event()
        kw = dict(speed=20, fork_every=0, laps=1)
        e = asyncio.create_task(serve_edge(LiveConfig(key=KEY, **kw), "127.0.0.1", 19733, duration=60, verbose=False, ready=ready))
        await ready.wait()
        log = []
        bad = asyncio.create_task(run_remote_agv(LiveConfig(**kw), "X", "127.0.0.1", 19733, log=log))
        res = await e
        bad.cancel(); await asyncio.gather(bad, return_exceptions=True)
        return res, log
    res, log = asyncio.run(go())
    assert res["grants"] == 0 and res["bad_signature"] > 0 and not log


def test_malformed_numbers_are_ignored():
    cfg = LiveConfig(); e = Edge(cfg, Clock(1), Link(cfg, np.random.default_rng(0), impair=False))
    for bad in ({"eta": math.nan}, {"need": -1}, {"eta": math.inf}, {"seq": None}, {"need": "x"}):
        e.on_msg({"t": "req", "agv": "A", "seq": 1, "eta": 1.0, "need": 2.0, **bad}, None)
    e.on_msg({"t": "req"}, None)
    assert not e.res and e.grants == 0
