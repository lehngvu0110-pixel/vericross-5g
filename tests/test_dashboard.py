import asyncio, json

import pytest

from vericross.dashboard import Dashboard


async def http(port, method, path, body=None, kind="application/json"):
    rd, wr = await asyncio.open_connection("127.0.0.1", port)
    b = b"" if body is None else json.dumps(body).encode()
    wr.write(f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Type: {kind}\r\nContent-Length: {len(b)}\r\n\r\n".encode() + b)
    raw = await rd.read(); wr.close()
    head, _, data = raw.partition(b"\r\n\r\n")
    return int(head.split()[1]), data


def session(fn, **kw):
    async def go():
        d = Dashboard(**{"speed": 10, **kw})
        ready = asyncio.get_running_loop().create_future()
        t = asyncio.create_task(d.serve(port=0, ready=ready))
        port = await ready
        try:
            for _ in range(50):
                await asyncio.sleep(.05)
                if d.state()["ready"]:
                    break
            return await fn(d, port)
        finally:
            t.cancel(); await asyncio.gather(t, return_exceptions=True)
    return asyncio.run(go())


def test_page_state_and_bad_requests():
    async def f(d, port):
        c, page = await http(port, "GET", "/")
        assert c == 200 and "<canvas" in page.decode()
        c, s = await http(port, "GET", "/state")
        assert c == 200 and len(json.loads(s)["cars"]) == 6
        assert (await http(port, "GET", "/khong"))[0] == 404
        assert (await http(port, "POST", "/ctl", {"cut": True}, kind="text/plain"))[0] == 400    # trang la gui lenh: chan
        assert not d.ctl["cut"]
        assert (await http(port, "POST", "/ctl", {"fork": [9, 9]}))[0] == 400
        assert (await http(port, "POST", "/ctl", {"policy": "x"}))[0] == 400
        assert (await http(port, "GET", "/log.csv"))[1].decode("utf-8-sig").startswith("luot_chay")
    session(f)


def test_cut_network_stops_everyone_then_recovers():
    async def f(d, port):
        await http(port, "POST", "/ctl", {"forks": 6})
        await asyncio.sleep(4)
        await http(port, "POST", "/ctl", {"cut": True})
        await asyncio.sleep(2.5)                                    # 25 giay kich ban
        a = sum(e["k"] == "grant" for e in d.events)
        q = [c["node"] for c in d.state()["cars"]]
        assert all(n[0] != "X" for n in q)
        await asyncio.sleep(1)
        assert [c["node"] for c in d.state()["cars"]] == q          # dung yen
        await http(port, "POST", "/ctl", {"cut": False})
        await asyncio.sleep(3)
        assert sum(e["k"] == "grant" for e in d.events) > a
        d.ref_t = -9
        assert not any(d.state()["referee"].values())
    session(f)


def test_exit_rule_gridlock_is_reported():
    async def f(d, port):
        for _ in range(120):
            await asyncio.sleep(.1)
            if d.state()["locked"]:
                return True
        return False
    assert session(f, grid="long", policy="exit", speed=10)
