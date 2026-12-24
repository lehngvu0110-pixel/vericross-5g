"""Ma C cua AGV (dung chung cho ESP32) noi that voi may chu bien Python."""
import asyncio, hashlib, hmac, shutil, signal, subprocess, sys
from pathlib import Path

import pytest

from vericross.live import LiveConfig, serve_edge

ROOT = Path(__file__).parents[1]
KEY = "khoa-chung-cua-kho-01"
pytestmark = pytest.mark.skipif(not shutil.which("gcc") or sys.platform == "win32", reason="can gcc va POSIX")


@pytest.fixture(scope="module")
def agv(tmp_path_factory):
    exe = tmp_path_factory.mktemp("c") / "host_agv"
    subprocess.run(["gcc", "-std=gnu99", "-O2", "-Wall", "-Wextra", "-Werror", "-o", exe, ROOT / "c/host_agv.c", "-lm"], check=True)
    return str(exe)


def test_firmware_headers_are_the_tested_ones():
    for h in ("vericross_lease.h", "vericross_client.h"):
        for d in ("esp32_agv", "esp32_lamp"):
            assert (ROOT / "c" / h).read_bytes() == (ROOT / "firmware" / d / h).read_bytes()


def test_c_hmac_matches_python(tmp_path):
    (tmp_path / "h.c").write_text('#include "vericross_client.h"\nint main(int c, char **v) { uint8_t o[32]; (void)c;'
                                  'vc_hmac((uint8_t *)v[1], strlen(v[1]), (uint8_t *)v[2], strlen(v[2]), o); for (int i = 0; i < 32; i++) printf("%02x", o[i]); return 0; }')
    subprocess.run(["gcc", "-I", ROOT / "c", "-o", tmp_path / "h", tmp_path / "h.c", "-lm"], check=True)
    for k, m in (("k", "x"), (KEY, "a" * 55), (KEY, "b" * 56), ("z" * 100, "c" * 200)):
        out = subprocess.run([tmp_path / "h", k, m], capture_output=True, text=True).stdout
        assert out == hmac.new(k.encode(), m.encode(), hashlib.sha256).hexdigest()


@pytest.mark.skipif(not shutil.which("g++"), reason="can g++")
@pytest.mark.parametrize("d", ["esp32_agv", "esp32_lamp"])
def test_sketch_syntax(d):
    subprocess.run(["g++", "-std=gnu++17", "-Wall", "-Wextra", "-Werror", "-fsyntax-only", "-I", ROOT / "firmware/stub", "-I", ROOT / "firmware" / d,
                    "-include", "Arduino.h", "-x", "c++", ROOT / "firmware" / d / f"{d}.ino"], check=True)


def cfg(**kw):
    return LiveConfig(speed=1, rtt_budget=.3, fork_every=0, confirm_exit=True, quarantine=True, horizon=6, fork_occupy=0, key=KEY.encode(), **kw)


def parse(text):
    occ = [(p[1], float(p[2]), float(p[3])) for p in map(str.split, text.splitlines()) if p[:1] == ["OCC"]]
    return occ, next((l for l in text.splitlines() if l.startswith("END")), "")


def start(exe, who, port, sec, drift="0", dead="0", key=KEY):
    return subprocess.Popen([exe, who, "127.0.0.1", str(port), str(sec), key, drift, dead], stdout=subprocess.PIPE, text=True)


def clash(occ):
    return [(a, b) for i, a in enumerate(occ) for b in occ[i + 1:] if a[0] != b[0] and a[1] < b[2] and b[1] < a[2]]


def test_two_c_agvs_share_the_crossing_with_a_breakdown(agv):
    p = [start(agv, "A", 19811, 32, "0.03"), start(agv, "B", 19811, 32, "-0.03", "5")]
    asyncio.run(serve_edge(cfg(), "127.0.0.1", 19811, duration=33, verbose=False))
    occ = []
    for x in p:
        o, end = parse(x.communicate()[0]); occ += o
        assert len(o) >= 2 and "bad_sig 0 hold 0" in end
    assert max(b - a for _, a, b in occ) > 5 and not clash(occ)


def test_killed_agv_keeps_the_crossing_until_someone_clears_it(agv):
    """kill -9 giua giao cat roi bat lai: xe moi khong biet minh o dau, may chu phai giu cho toi khi co nguoi xac nhan."""
    async def go():
        e = asyncio.create_task(serve_edge(cfg(), "127.0.0.1", 19812, duration=30, verbose=False))
        a = start(agv, "A", 19812, 60, dead="50")                          # vong 2 nam im trong giao cat
        await asyncio.sleep(17); a.send_signal(signal.SIGKILL)
        b = start(agv, "A", 19812, 12)
        await asyncio.sleep(6); b.send_signal(signal.SIGUSR1)              # bam nut: da kiem tra, xe o ngoai
        await e
        return parse(b.communicate()[0])[0], a.communicate()[0]
    t0 = __import__("time").monotonic()
    occ, first = asyncio.run(go())
    assert "OCC A" in first                                                # vong 1 da qua binh thuong
    assert occ and occ[0][1] > t0 + 17 + 6 - .1


def test_wrong_key_never_enters(agv):
    p = start(agv, "A", 19813, 12, key="khoa-sai-khoa-sai-01")
    r = asyncio.run(serve_edge(cfg(), "127.0.0.1", 19813, duration=12.5, verbose=False))
    occ, end = parse(p.communicate()[0])
    assert not occ and r["grants"] == 0 and r["bad_signature"] > 0 and "laps 0" in end


def test_c_lamp_is_never_green_while_the_c_agv_is_inside(tmp_path, agv):
    """Den va xe deu chay ma C cua ESP32; xe chet may 5 giay trong giao cat. Xe nang qua vach o nhip xanh cuoi van kip ra."""
    exe, clear = tmp_path / "host_lamp", 1.5
    subprocess.run(["gcc", "-std=gnu99", "-O2", "-Wall", "-Wextra", "-Werror", "-o", exe, ROOT / "c/host_lamp.c", "-lm"], check=True)
    a = start(agv, "A", 19814, 38, "0.03", "5")
    l = subprocess.Popen([exe, "L", "127.0.0.1", "19814", "38", KEY, "-0.03", "4", "5", str(clear)], stdout=subprocess.PIPE, text=True)
    asyncio.run(serve_edge(cfg(lamp_max=2.7, fork_clear=clear), "127.0.0.1", 19814, duration=39, verbose=False))
    occ, end = parse(a.communicate()[0])
    out = l.communicate()[0]
    go = [(float(p[2]), float(p[3]) + clear) for p in map(str.split, out.splitlines()) if p[0] == "GO"]
    assert len(occ) >= 2 and max(y - x for _, x, y in occ) > 5 and len(go) >= 2 and "bad_sig 0" in out
    assert not [(g, o) for g in go for o in occ if g[0] < o[2] and o[1] < g[1]]
