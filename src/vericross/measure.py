"""Do tre mang that bang UDP co dau thoi gian, va chuyen so do thanh ho so mang cho mo phong.

May chu (dat o phia may chu bien / laptop noi day):
    vericross measure server --port 9999
May khach (dat tren thiet bi noi 5G / 4G / Wi-Fi, vi du laptop dung modem 5G hoac dien thoai Termux):
    vericross measure client --host <ip may chu> --count 20000 --rate 50 --out do_5g.csv
Chuyen thanh ho so:
    vericross fit do_5g.csv --name "5G SA, HCMUT, 12/2026" --out 5g_hcmut.json
Dung trong mo phong:
    vericross simulate --profile 5g_hcmut.json

Ghi chu trung thuc: khong dong bo dong ho thi chi do duoc thoi gian khu hoi (RTT). Tre mot chieu
duoc uoc luong bang RTT/2, gia dinh hai chieu doi xung. Mang di dong thuong lech chieu (uplink cham hon),
nen ket qua nay la uoc luong; neu hai may dong bo PTP/GPS, dung cot one_way_ms de co so do mot chieu.
"""
from __future__ import annotations

import csv, json, socket, struct, time
from pathlib import Path
import numpy as np

FMT = "!IqqI"          # seq, t_send_ns (khach), t_server_ns (chu), magic
MAGIC = 0x5643_3547    # "VC5G"
SIZE = struct.calcsize(FMT)


def server(port: int = 9999, host: str = "0.0.0.0", max_packets: int | None = None, ready=None):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    if ready is not None:
        ready.set()
    n = 0
    try:
        while max_packets is None or n < max_packets:
            data, addr = sock.recvfrom(64)
            if len(data) < SIZE:
                continue
            seq, t_send, _, magic = struct.unpack(FMT, data[:SIZE])
            if magic != MAGIC:
                continue
            sock.sendto(struct.pack(FMT, seq, t_send, time.time_ns(), MAGIC), addr)
            n += 1
    finally:
        sock.close()


def client(host: str, port: int = 9999, count: int = 1000, rate: float = 50.0, timeout: float = 2.0,
           out: str | None = None) -> dict:
    """Gui count goi voi toc do rate goi/giay; ghi CSV seq, rtt_ms, one_way_ms (neu dong ho dong bo), lost."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    period = 1.0 / rate
    sent, rtt, one_way = {}, {}, {}
    t_next = time.perf_counter()
    deadline = None
    seq = 0
    while True:
        now = time.perf_counter()
        if seq < count and now >= t_next:
            sent[seq] = time.perf_counter_ns()
            sock.sendto(struct.pack(FMT, seq, time.time_ns(), 0, MAGIC), (host, port))
            seq += 1
            t_next += period
            if seq == count:
                deadline = time.perf_counter() + timeout
        try:
            while True:
                data, _ = sock.recvfrom(64)
                s, t_send_wall, t_srv, magic = struct.unpack(FMT, data[:SIZE])
                if magic == MAGIC and s in sent and s not in rtt:
                    rtt[s] = (time.perf_counter_ns() - sent[s]) / 1e6
                    one_way[s] = (t_srv - t_send_wall) / 1e6
        except BlockingIOError:
            pass
        if deadline is not None and (time.perf_counter() > deadline or len(rtt) == count):
            break
        time.sleep(min(0.0005, max(0.0, t_next - time.perf_counter())))
    sock.close()
    rows = [(s, rtt.get(s), one_way.get(s), int(s not in rtt)) for s in range(count)]
    if out:
        with open(out, "w", newline="") as f:
            w = csv.writer(f); w.writerow(["seq", "rtt_ms", "one_way_ms", "lost"])
            for r_ in rows:
                w.writerow([r_[0], "" if r_[1] is None else f"{r_[1]:.4f}", "" if r_[2] is None else f"{r_[2]:.4f}", r_[3]])
    return summarize(np.array([r_[1] for r_ in rows if r_[1] is not None]), sum(r_[3] for r_ in rows), count)


def summarize(rtt_ms: np.ndarray, lost: int, count: int) -> dict:
    if len(rtt_ms) == 0:
        return {"count": count, "lost": lost, "loss_rate": 1.0}
    q = lambda p: float(np.quantile(rtt_ms, p))
    return {"count": count, "received": int(len(rtt_ms)), "lost": int(lost), "loss_rate": lost / count,
            "rtt_median_ms": q(.5), "rtt_p99_ms": q(.99), "rtt_p999_ms": q(.999), "rtt_max_ms": float(rtt_ms.max()),
            "one_way_median_ms_est": q(.5) / 2, "one_way_p999_ms_est": q(.999) / 2}


def fit(csv_path: str, name: str, out: str | None = None, synced_clocks: bool = False) -> dict:
    """Doc CSV cua client, tao ho so mang: trung vi, p99,9 tre mot chieu va mau thuc nghiem (de mo phong bootstrap)."""
    rtt, ow, lost, n = [], [], 0, 0
    with open(csv_path) as f:
        for row in csv.DictReader(f):
            n += 1
            if row["lost"] == "1" or not row.get("rtt_ms"):
                lost += 1; continue                      # mat goi (hoac dong thieu so do)
            rtt.append(float(row["rtt_ms"]))
            if row.get("one_way_ms"):
                ow.append(float(row["one_way_ms"]))
    one_way = np.array(ow) if synced_clocks and ow else np.array(rtt) / 2
    if len(one_way) < 1000:
        print(f"Canh bao: chi co {len(one_way)} mau; p99,9 can it nhat vai nghin mau moi tin cay.")
    prof = {"name": name, "median_ms": float(np.median(one_way)), "p999_ms": float(np.quantile(one_way, .999)),
            "loss_rate": lost / max(1, n), "samples": int(len(one_way)),
            "method": "dong ho dong bo (mot chieu)" if synced_clocks and ow else "RTT/2 (gia dinh doi xung)",
            "source": str(Path(csv_path).name),
            "empirical_ms": [round(float(x), 4) for x in np.sort(one_way)]}
    if out:
        Path(out).write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")
    return prof
