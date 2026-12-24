#!/usr/bin/env python3
"""Do tre UDP KHONG CAN CAI GI THEM (chi thu vien chuan Python 3.8+). Dung tren dien thoai (Termux),
laptop hoac Raspberry Pi. Tuong thich hoan toan voi `vericross measure` va ghi cung dinh dang CSV.

May chu (can dia chi ma may khach goi toi duoc: VPS, may phong lab co IP cong khai, hoac Tailscale):
    python3 do_tre.py server --port 9999
May khach (thiet bi dang noi 5G / 4G / Wi-Fi):
    python3 do_tre.py client --host <ip may chu> --count 20000 --rate 50 --out do_5g_ktx_2112.csv
Sau do tren laptop:
    vericross report do_5g_ktx_2112.csv do_4g_ktx_2112.csv --names "5G SA KTX" "4G KTX"
"""
import argparse, csv, socket, statistics, struct, sys, time

FMT, MAGIC = "!IqqI", 0x5643_3547
SIZE = struct.calcsize(FMT)


def server(port, host="0.0.0.0"):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((host, port))
    print(f"Dang nghe UDP {host}:{port}. Ctrl+C de dung.", flush=True)
    n = 0
    try:
        while True:
            data, addr = s.recvfrom(64)
            if len(data) < SIZE:
                continue
            seq, t_send, _, magic = struct.unpack(FMT, data[:SIZE])
            if magic == MAGIC:
                s.sendto(struct.pack(FMT, seq, t_send, time.time_ns(), MAGIC), addr)
                n += 1
                if n % 5000 == 0:
                    print(f"  da phan hoi {n} goi", flush=True)
    except KeyboardInterrupt:
        pass


def client(host, port, count, rate, out, timeout=2.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setblocking(False)
    period, sent, rtt, one_way = 1.0 / rate, {}, {}, {}
    t_next, seq, deadline = time.perf_counter(), 0, None
    print(f"Gui {count} goi toi {host}:{port}, {rate:g} goi/giay (khoang {count / rate / 60:.1f} phut)...", flush=True)
    while True:
        now = time.perf_counter()
        if seq < count and now >= t_next:
            sent[seq] = time.perf_counter_ns()
            try:
                s.sendto(struct.pack(FMT, seq, time.time_ns(), 0, MAGIC), (host, port))
            except OSError:
                pass                                   # mat song tam thoi: coi nhu mat goi
            seq += 1
            t_next += period
            if seq % 2000 == 0:
                print(f"  {seq}/{count} da gui, {len(rtt)} da ve", flush=True)
            if seq == count:
                deadline = time.perf_counter() + timeout
        try:
            while True:
                data, _ = s.recvfrom(64)
                k, t_wall, t_srv, magic = struct.unpack(FMT, data[:SIZE])
                if magic == MAGIC and k in sent and k not in rtt:
                    rtt[k] = (time.perf_counter_ns() - sent[k]) / 1e6
                    one_way[k] = (t_srv - t_wall) / 1e6
        except (BlockingIOError, InterruptedError):
            pass
        if deadline is not None and (time.perf_counter() > deadline or len(rtt) == count):
            break
        time.sleep(min(0.0005, max(0.0, t_next - time.perf_counter())))
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["seq", "rtt_ms", "one_way_ms", "lost"])
        for k in range(count):
            r = rtt.get(k)
            w.writerow([k, "" if r is None else f"{r:.4f}", "" if r is None else f"{one_way[k]:.4f}", int(r is None)])
    v = sorted(rtt.values())
    if v:
        q = lambda p: v[min(len(v) - 1, int(p * len(v)))]
        print(f"Xong: {len(v)}/{count} goi ve, mat {100 * (count - len(v)) / count:.2f}%. RTT trung vi {statistics.median(v):.1f} ms, "
              f"p99 {q(.99):.1f} ms, p99,9 {q(.999):.1f} ms, lon nhat {v[-1]:.1f} ms. Da ghi {out}")
    else:
        print("Khong goi nao quay ve: kiem tra dia chi, cong, tuong lua.")
    return 0 if v else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("role", choices=["server", "client"])
    ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=9999)
    ap.add_argument("--count", type=int, default=20000); ap.add_argument("--rate", type=float, default=50)
    ap.add_argument("--out", default="do_tre.csv")
    a = ap.parse_args()
    sys.exit(server(a.port) if a.role == "server" else client(a.host, a.port, a.count, a.rate, a.out))
