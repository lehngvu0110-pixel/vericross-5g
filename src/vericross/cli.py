"""Dong lenh: vericross prove | simulate | grid | mc | deadlock | live | live-grid | edge | agv | envelope | measure | fit | report | figures | dashboard | camera | trace | chaos | clear"""
from __future__ import annotations

import argparse, json, sys
from pathlib import Path

from .model import Params, Fleet, PROFILES, evaluate, grid_check, load_profile


def _table(rows, head):
    w = [max(len(str(x)) for x in col) for col in zip(head, *rows)]
    line = lambda r: "  ".join(str(x).ljust(n) for x, n in zip(r, w))
    print(line(head)); print("  ".join("-" * n for n in w))
    for r in rows: print(line(r))


def cmd_prove(a):
    from .proofs import properties, thresholds
    props = properties(); thr = thresholds()
    if a.json:
        print(json.dumps({"properties": [p.to_dict() for p in props], "thresholds": thr}, ensure_ascii=False, indent=2))
    else:
        _table([(p.pid, "ĐẠT" if p.ok else "LỆCH", "chứng minh" if p.result == "proved" else "phản ví dụ", p.title) for p in props],
               ("ID", "Kỳ vọng", "Z3", "Tính chất"))
        print(f"\nNgưỡng (g = 100 ms): N va chạm khi trễ chiều xuống > {thr['n_min_down_delay_s']*1000:.1f} ms; "
              f"C chưa bù lệch sai khi đồng hồ lệch > {thr['c_min_clock_drift']*100:.2f}%; "
              f"bản tin cũ trễ > {thr['replay_min_staleness_s']*1000:.1f} ms gây va chạm.")
        print(f"\n{sum(p.ok for p in props)}/{len(props)} tính chất đúng kỳ vọng.")
    return 0 if all(p.ok for p in props) else 1


def _params(a):
    return Params(g=a.g / 1000)


def _fleet(a):
    return Fleet(a.agv, a.per_hour, a.hours, a.days, a.conflict / 100)


def cmd_simulate(a):
    extra = tuple(load_profile(p) for p in (a.profile or []))
    res = evaluate(_params(a), _fleet(a), seed=a.seed, n=a.samples, mc_rounds=a.mc, extra=extra)
    if a.json:
        print(json.dumps([r.to_dict() for r in res], ensure_ascii=False, indent=2)); return 0
    rows = [(r.name, f"{r.p_delay_over_g:.2e}", f"{r.n_violations_per_year:.1f}", f"{r.c_violations_per_year:.0f}", f"{r.c_stops_per_1000:.2f}",
             "" if r.mc_n_violations_per_year is None else f"{r.mc_n_violations_per_year:.1f} / {r.mc_c_violations_per_year:.0f} / {r.mc_c_stops_per_1000:.2f}")
            for r in res]
    _table(rows, ("Mạng", "P(D>g)", "N va chạm/năm", "C va chạm", "C dừng thừa/1000", "Monte Carlo (N / C / dừng)"))
    print(f"\n{_fleet(a).conflicts_per_year:,.0f} lượt có xung đột mỗi năm.")
    return 0


def cmd_grid(a):
    r = grid_check(_params(a))
    print(json.dumps(r, indent=2) if a.json else
          f"{r['states']:,} trạng thái | N vi phạm: {r['n_violations']:,} (trễ xuống nhỏ nhất {r['n_min_down_delay_s']*1000:.0f} ms) | C vi phạm: {r['c_violations']}")
    return 0 if r["c_violations"] == 0 else 1


def cmd_mc(a):
    from .mc import run_suite
    keys = a.only.split(",") if a.only else None
    res = run_suite(keys, extended=a.all)
    if a.export:
        data = {k: {"title": v["title"], "got": v["got"], "final": v["result"].final,
                    "states": v["result"].states, "steps": v["result"].steps}
                for k, v in res.items() if v["result"].steps}
        with open(a.export, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        print(f"Đã ghi {len(data)} phản ví dụ vào {a.export}", file=sys.stderr)
    if a.json:
        print(json.dumps({k: {**{x: v[x] for x in ("title", "expect", "got", "ok")}, **v["result"].to_dict()} for k, v in res.items()},
                         ensure_ascii=False, indent=2))
        return 0 if all(v["ok"] for v in res.values()) else 1
    word = {"safe": "an toàn", "unsafe": "có vi phạm", "live": "không chờ mãi", "starve": "có vòng chờ mãi"}
    rows = [(k, "ĐẠT" if v["ok"] else "LỆCH", word[v["got"]], f"{v['result'].states:,}".replace(",", "."),
             "" if v["result"].worst_ticks is None else f"{v['result'].worst_ticks} nhịp", v["title"]) for k, v in res.items()]
    _table(rows, ("Cấu hình", "Kỳ vọng", "Kết quả", "Trạng thái", "Chờ tối đa", "Mô tả"))
    for k, v in res.items():
        if a.trace and v["result"].trace:
            print(f"\nPhản ví dụ / vòng lặp cho {k}:"); print("\n".join("  " + l for l in v["result"].trace))
    print(f"\n{sum(v['ok'] for v in res.values())}/{len(res)} cấu hình đúng kỳ vọng.")
    return 0 if all(v["ok"] for v in res.values()) else 1


def cmd_measure(a):
    from . import measure
    if a.role == "server":
        print(f"Máy chủ đo trễ đang nghe UDP cổng {a.port}. Ctrl+C để dừng.")
        try:
            measure.server(a.port)
        except KeyboardInterrupt:
            pass
        return 0
    r = measure.client(a.host, a.port, a.count, a.rate, out=a.out)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    if a.out:
        print(f"Đã ghi {a.out}. Bước tiếp: vericross fit {a.out} --name \"tên mạng\" --out ho_so.json")
    return 0


def cmd_fit(a):
    from .measure import fit
    p = fit(a.csv, a.name, a.out, a.synced)
    print(f"{p['name']}: trung vị {p['median_ms']:.2f} ms, p99,9 {p['p999_ms']:.2f} ms, mất gói {p['loss_rate']*100:.3f}% "
          f"({p['samples']} mẫu, {p['method']})")
    if a.out:
        print(f"Đã ghi {a.out}. Dùng: vericross simulate --profile {a.out}")
    return 0


def _live_cfg(a, **kw):
    from .live import LiveConfig, STRESS
    from .model import PROFILES
    d = dict(design=getattr(a, "design", "vericross"), laps=a.laps, speed=a.speed, seed=a.seed,
             rtt_budget=a.budget, retry=a.retry, rho=a.rho)
    if getattr(a, "profile", None):
        d["profile"] = a.profile if a.profile in PROFILES or a.profile.startswith("do:") else load_profile(a.profile)
    for k in ("loss", "dup"):
        if getattr(a, k, None) is not None:
            d[k] = getattr(a, k)
    if getattr(a, "stall", None):
        d["stall_p"], d["stall_s"] = a.stall
    if getattr(a, "stress", False):
        d.update(STRESS)
    if getattr(a, "forklift_every", None) is not None:
        d["fork_every"] = a.forklift_every
    if getattr(a, "drift", None):
        d["drift_fixed"] = tuple(a.drift)
    if getattr(a, "cmd", "") == "live" and a.lamp:
        d["lamp"] = True
    if getattr(a, "no_guard", False):
        d["guard"] = False
    if getattr(a, "key_file", None):
        d["key"] = Path(a.key_file).read_bytes().strip()
        if len(d["key"]) < 16:
            raise SystemExit("Khóa phải dài ít nhất 16 ký tự")
    d.update(kw)
    return LiveConfig(**d)


def cmd_live(a):
    from .live import run
    designs = ["vericross", "naive"] if a.compare else [a.design]
    res = [run(_live_cfg(a, design=d)) for d in designs]
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        r0 = res[0]
        print(f"Mạng: {r0['network']} | mất gói {r0['loss']*100:.1f}% | lặp gói {r0['dup']*100:.1f}% | "
              f"{r0['scenario_s']:.0f} s kịch bản trong {r0['wall_s']:.0f} s thực (nhanh x{r0['speed']:g})\n")
        name = {"vericross": "VeriCross", "naive": "Thiết kế N"}
        rows = [(name[r["design"]], r["laps"], r["forklifts"], r["collisions_agv_agv"], r["collisions_agv_forklift"],
                 f"{r['worst_overlap_s']:.2f}", f"{r['stops_per_100_laps']:.0f}", f"{r['mean_wait_s']:.1f}",
                 f"{r['packets']} / {r['dropped']} / {r['duplicated']} / {r['stalled']}", r["grants_rejected_stale"]) for r in res]
        _table(rows, ("Thiết kế", "Lượt", "Xe nâng", "Va chạm AGV-AGV", "AGV-xe nâng", "Chồng lấn lớn nhất (s)",
                      "Dừng/100 lượt", "Chờ TB (s)", "Gói: gửi / mất / lặp / kẹt", "Quyền cũ bị từ chối"))
        for r in res:
            for g in r["agvs"]:
                if g["rho_raised"] or g["safe_mode"]:
                    iv = g["drift_interval"]
                    what = "vào chế độ an toàn, dừng hẳn" if g["safe_mode"] else f"nâng bù lệch lên ρ = {g['rho_used']:.3f}"
                    print(f"{name[r['design']]}, AGV {g['id']}: lệch đồng hồ thật {g['clock_drift']:+.3f}, đo được chắc chắn trong "
                          f"[{iv[0]:+.4f}, {iv[1]:+.4f}] vượt ρ ban đầu: {what}.")
        print("\nTrọng tài đếm mọi cặp xe cùng ở trong giao cắt theo đồng hồ chung; mỗi bản tin là một gói UDP thật.")
    return 0 if all(r["collisions_agv_agv"] + r["collisions_agv_forklift"] == 0 for r in res if r["design"] == "vericross") else 1


def cmd_edge(a):
    import asyncio
    from .live import serve_edge
    cfg, gate, stop = _live_cfg(a), None, None
    cfg.confirm_exit = cfg.quarantine = not a.no_confirm
    if a.camera is not None:
        import threading
        from .camera import Calib, CameraGate, pump
        if not a.calib:
            raise SystemExit("--camera cần --calib FILE (tạo bằng: vericross camera calib)")
        if a.speed != 1:
            raise SystemExit("Có camera thì --speed phải bằng 1")
        c, stop = Calib.load(a.calib), threading.Event()
        gate, cfg.fork_every = CameraGate(c), 0
        threading.Thread(target=pump, args=(a.camera, c, gate, stop, a.record), daemon=True).start()
    try:
        print(json.dumps(asyncio.run(serve_edge(cfg, a.host, a.port, a.duration, gate=gate, state=a.state, lamp_port=a.lamp)), ensure_ascii=False))
    except KeyboardInterrupt:
        pass
    finally:
        if stop:
            stop.set()
    return 0


def cmd_clear(a):
    import socket
    from .live import seal
    host, _, port = a.edge.partition(":")
    data = json.dumps({"t": "clear", "agv": a.id}).encode()
    if a.key_file:
        data = seal(Path(a.key_file).read_bytes().strip(), data)
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(data, (host, int(port or 9700)))
    print(f"Đã báo máy chủ: xe {a.id} không ở trong giao cắt. Chỉ dùng lệnh này sau khi có người kiểm tra tận nơi.")
    return 0


def cmd_chaos(a):
    from .chaos import FAULTS, campaign
    names = {"none": "Không có sự cố", **FAULTS}
    rs = campaign(a.laps, a.speed, range(a.seed, a.seed + a.seeds), a.profile, a.faults or list(names), camera_blind=a.camera_blind)
    if a.json:
        print(json.dumps(rs, ensure_ascii=False, indent=2))
    else:
        _table([(names[r["fault"]], "chịu lỗi + đèn" if r["lamp"] else "chịu lỗi" if r["protected"] else "không", r["laps"], r["forklifts"], r["restarts"],
                 r["breakdowns"], r["agv_agv"], r["agv_forklift"], r["forklift_meets_dead_agv"], r["wait_per_lap_s"], r["fork_wait_max_s"]) for r in rs],
               ("Sự cố", "Lớp bảo vệ", "Lượt", "Xe nâng", "Khởi động lại", "Chết máy", "AGV-AGV", "AGV-xe nâng", "Xe nâng gặp xe chết",
                "AGV chờ/lượt (s)", "Xe nâng chờ lâu nhất (s)"))
        print("\nĐèn chỉ có tác dụng khi người lái tuân thủ. Không có đèn, giao thức không ngăn được xe nâng gặp AGV chết máy.")
    return 1 if any(r["protected"] and (r["agv_agv"] or r["agv_forklift"] and (r["lamp"] or not a.camera_blind)
                                        or r["lamp"] and r["forklift_meets_dead_agv"]) for r in rs) else 0


def cmd_trace(a):
    from .trace import GROUPS, count, replay, summary
    groups = a.group or list(GROUPS)
    rows = [{**summary(g), **count(g, a.per_sample, a.seed)} for g in groups]
    live = [{"group": g, **{d: replay(g, d, a.live, a.speed, a.seed) for d in ("vericross", "naive")}} for g in groups] if a.live else []
    if a.json:
        print(json.dumps({"groups": rows, "live": live}, ensure_ascii=False, indent=2)); return 0
    num = lambda v: f"{v:,}".replace(",", ".")
    _table([(r["name"], num(r["samples"]), r["p50_ms"], r["p99_ms"], r["p999_ms"], num(r["max_ms"]), num(r["passes"]), num(r["naive_collisions"]),
             r["vericross_collisions"], f"{r['vericross_stops_per_1000']:.1f}") for r in rows],
           ("Số đo 5G thật", "Mẫu", "p50 (ms)", "p99", "p99,9", "Lớn nhất", "Lượt thử", "N va chạm", "VeriCross va chạm", "Dừng thừa/1000"))
    print(f"\nĐộ trễ khứ hồi đo trên xe chạy thật (CICV5G, Scientific Data 13, 878, 2026, CC BY 4.0). Mỗi mẫu ghép với {a.per_sample} thời điểm "
          "xe nâng tới; trễ chia đôi cho hai chiều.")
    if live:
        print()
        _table([(GROUPS[x["group"]], "VeriCross" if d == "vericross" else "Thiết kế N", x[d]["laps"], x[d]["forklifts"], x[d]["collisions_agv_agv"],
                 x[d]["collisions_agv_forklift"], f"{x[d]['mean_wait_s']:.1f}") for x in live for d in ("vericross", "naive")],
               ("Chạy phần mềm thật trên số đo", "Thiết kế", "Lượt", "Xe nâng", "AGV-AGV", "AGV-xe nâng", "Chờ TB (s)"))
    return 1 if any(r["vericross_collisions"] for r in rows) else 0


def cmd_dashboard(a):
    import asyncio
    from .dashboard import Dashboard
    try:
        asyncio.run(Dashboard(a.grid, a.policy, a.speed, a.seed).serve(a.host, a.port, browser=a.open))
    except KeyboardInterrupt:
        pass
    return 0


def cmd_camera(a):
    from . import camera as cam
    cam._need_cv2()
    if a.what == "eval":
        r = cam.evaluate(runs=a.runs, seed=a.seed)
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=2))
        else:
            _table([(k, v["frames"], v["missed_in_range"], v["violations"], v["dist_err_p95_m"], v["first_seen_min_m"], v["ms_per_frame"])
                    for k, v in r.items()],
                   ("Điều kiện", "Khung hình", "Bỏ sót", "Báo trống sai", "Sai số p95 (m)", "Thấy từ (m)", "ms/khung"))
            print("\nCảnh do máy tính dựng, có đáp án. Chưa phải số đo ở kho thật.")
        return 1 if any(v["violations"] for v in r.values()) else 0
    if a.what == "demo":
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            print(f"Đang dựng video rồi chạy {a.seconds:g} giây theo giờ thật...", flush=True)
            r = cam.demo(d, a.seconds, a.out)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 1 if r["agv_object_conflicts"] or r["agv_agv_conflicts"] else 0
    if a.what == "studio":
        import tempfile
        from .studio import Studio
        with tempfile.TemporaryDirectory() as d:
            src, calib, out = a.source, None, a.out or "camera.json"
            if a.demo:
                src, out = f"{d}/tap_dung.mp4", a.out or "camera_demo.json"
                calib = cam.make_marks_video(src); calib.range_m = 12.0
            elif Path(out).exists():
                calib = cam.Calib.load(out)
            Studio(src, out, calib).run(a.host, a.port, a.open)
        return 0
    if a.what == "snapshot":
        cap = cam.cv2.VideoCapture(int(a.source) if str(a.source).isdigit() else str(a.source))
        for _ in range(10):
            ok, fr = cap.read()
        if not ok:
            raise SystemExit("Không đọc được camera/video")
        cam.cv2.imwrite(a.out or "khung_hinh.png", fr)
        print(f"Đã ghi {a.out or 'khung_hinh.png'}. Mở bằng Paint, ghi tọa độ pixel của 4 điểm trên sàn.")
        return 0
    pts = [[float(v) for v in p.split(",")] for p in (a.image or []) + (a.ground or [])]
    if len(a.image or []) != 4 or len(a.ground or []) != 4 or any(len(p) != 2 for p in pts):
        raise SystemExit("Cần đúng 4 điểm --image x,y và 4 điểm --ground x,y (m), cùng thứ tự")
    cam.Calib(pts[:4], pts[4:], range_m=a.range, cross_m=a.crossing, half_width=a.half_width, v_max=a.v_max).save(a.out or "camera.json")
    print(f"Đã ghi {a.out or 'camera.json'}. Chạy: vericross edge --camera 0 --calib {a.out or 'camera.json'}")
    return 0


def cmd_agv(a):
    import asyncio
    from .live import run_remote_agv
    host, _, port = a.edge.partition(":")
    cfg = _live_cfg(a)
    cfg.confirm_exit = not a.no_confirm
    r = asyncio.run(run_remote_agv(cfg, a.id, host, int(port or 9700)))
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0


def cmd_report(a):
    from .report import build
    names = a.names or [Path(c).stem for c in a.csv]
    r = build(a.csv, names, a.out, g_ms=a.g, synced=a.synced, samples=a.samples)
    rows = [(x["name"], f"{x['samples']:,}".replace(",", "."), f"{x['loss_rate']*100:.2f}%", f"{x['median_ms']:.1f}",
             f"{x['p999_ms']:.1f}", f"{x['p_over_g']:.1e}", f"{x['fleet_n_violations_per_year']:.1f}",
             f"{x['fleet_c_stops_per_1000']:.2f}") for x in r["networks"]]
    _table(rows, ("Mạng", "Mẫu", "Mất gói", "Trung vị (ms)", "p99,9 (ms)", "P(trễ>g)", "N va chạm/năm", "VeriCross dừng/1000"))
    print(f"\nĐã ghi báo cáo vào {r['out_dir']}/ (bao_cao.md, bao_cao.json, ccdf_tre.png, doi_xe_do_that.png)")
    return 0


def cmd_envelope(a):
    from .envelope import EnvelopeParams, compute_all, figure, params_dict
    ep = EnvelopeParams(cam_range=a.camera, fork_speed=a.forklift_speed, target_per_1000=a.target, rho=a.rho, g=a.g / 1000)
    extra = tuple(load_profile(p) for p in (a.profile or []))
    res = compute_all(ep, extra)
    if a.out:
        figure(res, ep, a.out)
    if a.json:
        print(json.dumps({"params": params_dict(ep), "networks": [{k: r[k] for k in ("network", "recommended", "v_range", "rtt_p50_ms", "rtt_p999_ms")}
                                                                  for r in res]}, ensure_ascii=False, indent=2))
        return 0
    print(f"Camera nhìn {ep.cam_range:g} m, xe nâng {ep.fork_speed:g} m/s: tầm H = {ep.horizon:.2f} s. "
          f"Mục tiêu ≤ {ep.target_per_1000:g} dừng thừa / 1.000 lượt.\n")
    rows = []
    for r in res:
        rec = r["recommended"]
        if rec:
            rows.append((r["network"], f"{r['v_range'][0]:.2f} đến {r['v_range'][1]:.2f}", f"{rec['v']:.2f}", f"{rec['s_req']:.1f}",
                         f"{rec['t_dec_ms']:.0f}", f"{rec['stops_per_1000']:.2f}", f"{rec['hold_s']:.2f}", f"{rec['crossings_per_hour']:.0f}"))
        else:
            rows.append((r["network"], "không có", "", "", "", "", "", ""))
    _table(rows, ("Mạng", "Tốc độ dùng được (m/s)", "v khuyến nghị", "Gửi yêu cầu ở (m)", "Chờ quyền tối đa (ms)",
                  "Dừng thừa/1000", "Giữ chỗ (s)", "Lượt/giờ tối đa"))
    if a.out:
        print(f"\nĐã vẽ {a.out}")
    return 0


def cmd_deadlock(a):
    from .deadlock import run_all
    res = run_all()
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2)); return 0
    rows = [(r["scenario_title"], r["policy_title"], f"{r['states']:,}".replace(",", "."),
             "CÓ BẾ TẮC" if r["deadlock"] else "không", "ĐẠT" if r["ok"] else "LỆCH") for r in res]
    _table(rows, ("Sơ đồ", "Luật cấp quyền", "Trạng thái", "Bế tắc", "Kỳ vọng"))
    if a.trace:
        for r in res:
            if r["deadlock"]:
                print(f"\nBế tắc: {r['scenario_title']}, luật \"{r['policy_title']}\" ({len(r['trace']) - 1} bước):")
                for k, line in enumerate(r["trace"]):
                    print(f"  bước {k:>2}: {line}")
                print("  Vì sao không xe nào đi được:")
                for line in r["stuck"]:
                    print(f"    {line}")
    from .grid import LOOP_DENSE, LOOP_LONG, POLICIES, POLICY_VN, check as gcheck, sweep as gsweep
    print("\nLưới 3 x 3 đường một chiều (nhiều vòng chồng nhau), thêm luật Banker: chỉ cho xe đi khi sau bước đó "
          "vẫn còn thứ tự để mọi xe lần lượt ra hết.\n")
    grows, gbad = [], False
    expect = {"greedy": {"dense": True, "long": False}, "exit": {"dense": True, "long": True},
              "banker": {"dense": False, "long": False}, "banker_exit": {"dense": False, "long": False},
              "banker_plus": {"dense": False, "long": False}}
    POLS = POLICIES if a.plus else tuple(p for p in POLICIES if p != "banker_plus")
    gtraces = []
    for key, title, g in (("dense", "8 xe quanh một vòng, mỗi xe qua 3 giao cắt", LOOP_DENSE),
                          ("long", "4 xe quanh một vòng, mỗi xe qua 4 giao cắt", LOOP_LONG)):
        for p in POLS:
            r = gcheck(g, p, want_trace=a.trace)
            ok = r["deadlock"] == expect[p][key] and r["mutual_exclusion"]
            gbad |= not ok
            grows.append((title, POLICY_VN[p], f"{r['states']:,}".replace(",", "."), "CÓ BẾ TẮC" if r["deadlock"] else "không",
                          "ĐẠT" if ok else "LỆCH"))
            if r["deadlock"] and a.trace:
                gtraces.append((title, POLICY_VN[p], r["trace"]))
    _table(grows, ("Sơ đồ lưới", "Luật cấp quyền", "Trạng thái", "Bế tắc", "Kỳ vọng"))
    for title, pol, tr in gtraces:
        print(f"\nBế tắc trên lưới: {title}, luật \"{pol}\" ({len(tr) - 1} bước). Trạng thái cuối:\n  {tr[-1]}")
    if a.grid_sweep:
        gs = gsweep(a.grid_sweep, policies=POLS)
        d = gs["deadlocks"]
        print(f"\nThử {gs['grids']} lưới ngẫu nhiên (4 đến 6 xe quanh hai vòng chung giao cắt): bế tắc ở "
              + ", ".join(f"{d[p]} lưới với luật {POLICY_VN[p].lower()}" for p in POLS) + ".")
        gbad |= bool(gs["banker_failures"])
    if gbad:
        return 1
    if a.sweep:
        from .deadlock import sweep
        sw = sweep(a.sweep)
        d = sw["deadlocks"]
        print(f"\nThử {sw['layouts']} sơ đồ ngẫu nhiên dày xe: bế tắc ở {d['greedy']} sơ đồ với luật chỉ loại trừ, "
              f"{d['exit']} với luật không chặn hộp, {d['admission']} với hai luật kết hợp.")
        if sw["admission_failures"]:
            return 1
    return 0 if all(r["ok"] for r in res) else 1


def cmd_live_grid(a):
    from .grid import LOOP_DENSE, LOOP_LONG, TWO_LOOPS
    from .live_grid import GridLiveConfig, run as grun
    grids = {"dense": (LOOP_DENSE, "8 xe quanh một vòng, mỗi xe qua 3 giao cắt"),
             "long": (LOOP_LONG, "4 xe quanh một vòng, mỗi xe qua 4 giao cắt"),
             "two": (TWO_LOOPS, "6 xe trên hai vòng chung giao cắt")}
    keys = list(grids) if a.grid == "all" else [a.grid]
    pols = ["exit", "banker", "banker_plus"] if a.compare else [a.policy]
    rows, res, bad = [], [], False
    for k in keys:
        g, title = grids[k]
        for p in pols:
            kw = dict(grid=g, policy=p, laps=a.laps, speed=a.speed, seed=a.seed, profile=a.profile, fork_every=a.forklift_every,
                      fair=not a.no_fair, lamp=a.lamp, restart_every=a.restart_every, journal=not a.no_journal)
            if a.stress:
                kw.update(stall_p=0.15, stall_s=1.5, loss=0.05)
            r = grun(GridLiveConfig(**kw))
            res.append(r)
            bad |= p.startswith("banker") and bool(r["gridlock"] or r["crossing_conflicts"] or r["segment_conflicts"])
            bad |= bool(r["forklift_conflicts"])
            pname = {"exit": "Không chặn hộp", "banker": "Banker", "banker_plus": "Banker+"}[p]
            rows.append((title, pname, f"{r['laps_done']}/{r['laps_planned']}",
                         "KẸT CỨNG" if r["gridlock"] else "không", r["crossing_conflicts"], r["forklift_conflicts"],
                         r["segment_conflicts"], r["forklifts"], f"{r['laps_per_hour']:.0f}", f"{r['wait_max_s']:.0f}"))
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        _table(rows, ("Sơ đồ", "Luật", "Lượt xong", "Kẹt cứng", "AGV-AGV", "AGV-xe nâng", "Chen đoạn", "Xe nâng", "Lượt/giờ",
                      "Chờ lâu nhất (s)"))
        for r in res:
            if r["gridlock"]:
                print(f"\nKẹt cứng ({r['policy']}): sau {r['scenario_s']:.0f} s không xe nào tiến thêm bước nào.")
                for line in r["stuck"]:
                    print(f"  {line}")
        print("\nMỗi bản tin là một gói UDP thật; trọng tài đếm mọi lần hai xe cùng trong một giao cắt hoặc chen cùng một đoạn.")
    return 1 if bad else 0


def cmd_figures(a):
    from .figures import all_figures
    for f in all_figures(Path(a.out)): print(f)
    return 0


MENU = [("Bảng điều khiển trực tiếp, có nút Xem 3D", ["dashboard", "--open"]),
        ("Chứng minh hình thức bằng Z3 (dưới 1 giây)", ["prove"]),
        ("Chạy lại 24,3 triệu lượt trên số đo 5G thật (vài giây)", ["trace"]),
        ("Thử phá hệ thống: mất điện máy chủ, chết máy, trùng mã xe (khoảng 5 phút)", ["chaos", "--laps", "20", "--seeds", "2"]),
        ("Đèn giao cắt cho xe nâng, mở trên điện thoại", ["edge", "--lamp"]),
        ("Camera Studio, video tập sẵn", ["camera", "studio", "--demo", "--open"]),
        ("Camera Studio, webcam của máy", ["camera", "studio", "--open"])]


def cmd_menu(a):
    """Menu cho nguoi khong quen dong lenh; hai file chay-demo goi vao day."""
    import subprocess
    while True:
        print("\n  VeriCross 5G. Bấm Ctrl+C để dừng mục đang chạy.")
        for i, (t, _) in enumerate(MENU, 1):
            print(f"  {i}. {t}")
        try:
            c = input("Chọn số rồi Enter (q để thoát): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return 0
        if c == "q":
            return 0
        if c.isdigit() and 1 <= int(c) <= len(MENU):
            try:
                subprocess.run([sys.executable, "-m", "vericross", *MENU[int(c) - 1][1]])
            except KeyboardInterrupt:
                print()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="vericross", description="VeriCross 5G: kiểm chứng và mô phỏng giao thức quyền đi có thời hạn")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prove", help="chay bo chung minh Z3"); p.add_argument("--json", action="store_true"); p.set_defaults(f=cmd_prove)
    for name, f, h in [("simulate", cmd_simulate, "quy ra doi xe theo tung mang"), ("fleet", cmd_simulate, "nhu simulate"),
                       ("grid", cmd_grid, "kiem tra vet can tren luoi roi rac")]:
        s = sub.add_parser(name, help=h)
        s.add_argument("--g", type=float, default=100, help="khoang dem (ms)")
        s.add_argument("--agv", type=int, default=200); s.add_argument("--per-hour", type=float, default=40)
        s.add_argument("--hours", type=float, default=16); s.add_argument("--days", type=float, default=300)
        s.add_argument("--conflict", type=float, default=10, help="%% luot co xe nang tiep can")
        s.add_argument("--samples", type=int, default=4_000_000); s.add_argument("--mc", type=int, default=0, help="so vong Monte Carlo doi chieu")
        s.add_argument("--seed", type=int, default=2026); s.add_argument("--json", action="store_true")
        s.add_argument("--profile", action="append", help="hồ sơ mạng đo thật (JSON từ vericross fit), dùng được nhiều lần")
        s.set_defaults(f=f)
    s = sub.add_parser("mc", help="kiểm chứng mô hình nhiều tác nhân (2 AGV, xe nâng, mất gói)")
    s.add_argument("--only", help="chỉ chạy các cấu hình, ngăn bởi dấu phẩy"); s.add_argument("--trace", action="store_true", help="in phản ví dụ")
    s.add_argument("--all", action="store_true", help="chạy thêm các cấu hình lớn (3 AGV, cửa sổ sát), khoảng 2 phút")
    s.add_argument("--json", action="store_true")
    s.add_argument("--export", metavar="FILE", help="ghi phản ví dụ dạng JSON (để demo vẽ lại)"); s.set_defaults(f=cmd_mc)
    s = sub.add_parser("measure", help="đo trễ mạng thật bằng UDP")
    s.add_argument("role", choices=["server", "client"]); s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=9999)
    s.add_argument("--count", type=int, default=20000); s.add_argument("--rate", type=float, default=50); s.add_argument("--out")
    s.set_defaults(f=cmd_measure)
    s = sub.add_parser("fit", help="chuyển số đo thành hồ sơ mạng cho mô phỏng")
    s.add_argument("csv"); s.add_argument("--name", required=True); s.add_argument("--out"); s.add_argument("--synced", action="store_true", help="hai máy đã đồng bộ đồng hồ (PTP/GPS)")
    s.set_defaults(f=cmd_fit)
    def live_common(s, laps=30, speed=10.0):
        s.add_argument("--laps", type=int, default=laps, help="số lượt mỗi AGV")
        s.add_argument("--speed", type=float, default=speed, help="chạy nhanh gấp bao nhiêu lần (mạng thật: 1)")
        s.add_argument("--seed", type=int, default=2026)
        s.add_argument("--budget", type=float, default=0.6, help="máy chủ chừa thêm bao nhiêu giây cho khứ hồi")
        s.add_argument("--retry", type=float, default=1.0, help="AGV đang dừng gửi lại yêu cầu sau bao nhiêu giây")
        s.add_argument("--rho", type=float, default=0.05, help="cận lệch đồng hồ AGV")
        s.add_argument("--forklift-every", type=float, help="trung bình bao nhiêu giây có một xe nâng (0: tắt)")
        s.add_argument("--drift", type=float, nargs="+", help="ép lệch đồng hồ từng AGV, ví dụ --drift -0.12 0.0")
        s.add_argument("--key-file", help="file chứa khóa chung (từ 16 ký tự): ký mọi gói bằng HMAC, bỏ gói giả")
        s.add_argument("--no-guard", action="store_true", help="tắt bộ giám sát lệch đồng hồ")
    s = sub.add_parser("live", help="chạy thật giao thức qua UDP trên máy này, có gây nhiễu mạng và trọng tài")
    live_common(s)
    s.add_argument("--design", choices=["vericross", "naive"], default="vericross")
    s.add_argument("--compare", action="store_true", help="chạy cả VeriCross và thiết kế N trên cùng kịch bản")
    s.add_argument("--profile", default="wifi", help="p5g | s5g | lte | wifi, số đo 5G thật do:n78 | do:n8 | do:n8_yeu | do:n8_ria, hoặc file JSON từ vericross fit")
    s.add_argument("--loss", type=float, help="xác suất mất gói mỗi chiều (mặc định 0,02)")
    s.add_argument("--dup", type=float, help="xác suất lặp gói (mặc định 0,02)")
    s.add_argument("--stall", type=float, nargs=2, metavar=("P", "GIAY"), help="gói bị kẹt thêm tới GIAY giây với xác suất P")
    s.add_argument("--stress", action="store_true", help="kịch bản khắc nghiệt: máy chủ cấp cửa sổ sát, gói hay kẹt, xe nâng dày")
    s.add_argument("--lamp", action="store_true", help="có đèn giao cắt, người lái xe nâng tuân thủ đèn")
    s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_live)
    s = sub.add_parser("edge", help="máy chủ biên thật (chạy trên laptop), AGV kết nối qua mạng thật")
    live_common(s, speed=1.0); s.add_argument("--host", default="0.0.0.0"); s.add_argument("--port", type=int, default=9700)
    s.add_argument("--duration", type=float, help="tự dừng sau bao nhiêu giây"); s.set_defaults(f=cmd_edge)
    s.add_argument("--camera", metavar="NGUON", help="số camera (0, 1...) hoặc file video/RTSP; thay cho xe nâng mô phỏng")
    s.add_argument("--calib", help="file hiệu chỉnh từ vericross camera calib"); s.add_argument("--record", help="ghi video có khung nhận diện")
    s.add_argument("--state", metavar="FILE", help="ghi danh sách xe chưa báo đã ra, để còn nguyên khi máy chủ mất điện")
    s.add_argument("--no-confirm", action="store_true", help="tắt lớp chịu lỗi (chờ báo đã ra, chờ sau khởi động)")
    s.add_argument("--lamp", type=int, nargs="?", const=9780, metavar="CONG", help="mở trang đèn giao cắt cho người lái xe nâng (mặc định cổng 9780)")
    s = sub.add_parser("clear", help="báo máy chủ: đã kiểm tra tận nơi, xe này không ở trong giao cắt")
    s.add_argument("--edge", required=True, metavar="HOST[:PORT]"); s.add_argument("--id", required=True); s.add_argument("--key-file"); s.set_defaults(f=cmd_clear)
    s = sub.add_parser("chaos", help="thử phá: máy chủ khởi động lại, AGV chết máy trong giao cắt, hai xe trùng mã")
    s.add_argument("--faults", nargs="+", choices=["none", "restart", "breakdown", "sameid", "all"]); s.add_argument("--laps", type=int, default=20)
    s.add_argument("--seeds", type=int, default=2); s.add_argument("--seed", type=int, default=1); s.add_argument("--speed", type=float, default=20)
    s.add_argument("--profile", default="s5g"); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_chaos)
    s.add_argument("--camera-blind", type=float, default=0.0, metavar="P", help="xác suất camera bỏ sót cả chiếc xe nâng (1: camera mù)")
    s = sub.add_parser("trace", help="thử trên 121.563 mẫu độ trễ 5G đo thật (CICV5G, CC BY 4.0)")
    s.add_argument("--group", nargs="+", choices=["n78", "n8", "n8_yeu", "n8_ria"]); s.add_argument("--per-sample", type=int, default=200)
    s.add_argument("--live", type=int, default=0, metavar="LUOT", help="chạy thêm phần mềm thật (UDP) trên số đo, mỗi AGV bấy nhiêu lượt")
    s.add_argument("--speed", type=float, default=20); s.add_argument("--seed", type=int, default=2026)
    s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_trace)
    s = sub.add_parser("dashboard", help="bảng điều khiển trực tiếp trên trình duyệt: đổi mạng, cắt mạng, thả xe nâng, đổi luật")
    s.add_argument("--grid", choices=["two", "long", "dense"], default="two")
    s.add_argument("--policy", choices=["exit", "banker", "banker_plus"], default="banker_plus")
    s.add_argument("--speed", type=float, default=2.0); s.add_argument("--seed", type=int, default=2026)
    s.add_argument("--host", default="127.0.0.1", help="0.0.0.0 để máy khác cùng mạng xem và điều khiển được (không có mật khẩu)")
    s.add_argument("--port", type=int, default=8080); s.add_argument("--open", action="store_true", help="tự mở trình duyệt"); s.set_defaults(f=cmd_dashboard)
    s = sub.add_parser("camera", help="khối camera: chạy thử trọn chuỗi, đo bộ phát hiện, hiệu chỉnh camera thật")
    s.add_argument("what", choices=["studio", "demo", "eval", "snapshot", "calib"])
    s.add_argument("--demo", action="store_true", help="studio: dùng video tập sẵn có, không cần camera")
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8090); s.add_argument("--open", action="store_true", help="tự mở trình duyệt"); s.add_argument("--source", default="0")
    s.add_argument("--out"); s.add_argument("--seconds", type=float, default=70); s.add_argument("--runs", type=int, default=12)
    s.add_argument("--seed", type=int, default=2026); s.add_argument("--json", action="store_true")
    s.add_argument("--image", nargs="+", metavar="X,Y", help="4 điểm trên ảnh (pixel)")
    s.add_argument("--ground", nargs="+", metavar="X,Y", help="4 điểm tương ứng trên sàn (m); y = 0 là mép giao cắt")
    s.add_argument("--range", type=float, default=14.0); s.add_argument("--crossing", type=float, default=4.0)
    s.add_argument("--half-width", type=float, default=1.7); s.add_argument("--v-max", type=float, default=2.0); s.set_defaults(f=cmd_camera)
    s = sub.add_parser("agv", help="một AGV mô phỏng kết nối tới máy chủ biên thật")
    live_common(s, laps=20, speed=1.0); s.add_argument("--edge", required=True, help="địa chỉ máy chủ, ví dụ 192.168.1.10:9700")
    s.add_argument("--no-confirm", action="store_true", help="không gửi báo đã ra (dùng với vericross edge --no-confirm)")
    s.add_argument("--id", default="A"); s.set_defaults(f=cmd_agv)
    s = sub.add_parser("report", help="gộp nhiều file đo thành báo cáo so sánh các mạng")
    s.add_argument("csv", nargs="+"); s.add_argument("--names", nargs="+", help="tên từng mạng, theo thứ tự file")
    s.add_argument("--out", default="bao_cao"); s.add_argument("--g", type=float, default=100, help="khoảng đệm (ms)")
    s.add_argument("--synced", action="store_true"); s.add_argument("--samples", type=int, default=1_000_000)
    s.set_defaults(f=cmd_report)
    s = sub.add_parser("live-grid", help="chạy thật cả lưới giao cắt qua UDP: máy chủ biên giữ chỗ theo nút, luật Banker")
    s.add_argument("--grid", choices=["dense", "long", "two", "all"], default="all")
    s.add_argument("--policy", choices=["exit", "banker", "banker_plus"], default="banker_plus")
    s.add_argument("--compare", action="store_true", help="chạy cả luật không chặn hộp, Banker và Banker+")
    s.add_argument("--forklift-every", type=float, default=0.0, help="trung bình bao nhiêu giây có một xe nâng ở mỗi giao cắt (0: tắt)")
    s.add_argument("--no-fair", action="store_true", help="tắt luật công bằng (nhường xe chờ lâu hơn)")
    s.add_argument("--lamp", action="store_true", help="có đèn giao cắt cho xe nâng ở mọi giao cắt")
    s.add_argument("--restart-every", type=float, default=0.0, help="máy chủ mất điện trung bình bao nhiêu giây một lần (0: không)")
    s.add_argument("--no-journal", action="store_true", help="máy chủ không ghi sổ xuống đĩa (để đối chứng)")
    s.add_argument("--laps", type=int, default=6); s.add_argument("--speed", type=float, default=25)
    s.add_argument("--seed", type=int, default=2026); s.add_argument("--profile", default="wifi")
    s.add_argument("--stress", action="store_true", help="mất 5 %% gói, 15 %% gói bị kẹt tới 1,5 s")
    s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_live_grid)
    s = sub.add_parser("deadlock", help="nhiều giao cắt trên vòng: kiểm chứng không bế tắc với ba luật cấp quyền")
    s.add_argument("--trace", action="store_true", help="in kịch bản bế tắc"); s.add_argument("--json", action="store_true")
    s.add_argument("--sweep", type=int, default=0, metavar="N", help="thử thêm N sơ đồ vòng ngẫu nhiên dày xe")
    s.add_argument("--grid-sweep", type=int, default=0, metavar="N", help="thử thêm N lưới ngẫu nhiên nhiều vòng")
    s.add_argument("--plus", action="store_true", help="kiểm cả luật Banker+ trên lưới (chậm hơn, khoảng 3 phút)")
    s.set_defaults(f=cmd_deadlock)
    s = sub.add_parser("envelope", help="đường bao vận hành: tốc độ và khoảng cách gửi yêu cầu dùng được theo từng mạng")
    s.add_argument("--camera", type=float, default=8.0, help="tầm nhìn camera dọc lối xe nâng (m)")
    s.add_argument("--forklift-speed", type=float, default=1.5, help="tốc độ xe nâng (m/s)")
    s.add_argument("--target", type=float, default=1.0, help="mục tiêu dừng thừa trên 1.000 lượt")
    s.add_argument("--rho", type=float, default=0.05); s.add_argument("--g", type=float, default=100, help="khoảng đệm (ms)")
    s.add_argument("--profile", action="append", help="thêm hồ sơ mạng đo thật (JSON từ vericross fit)")
    s.add_argument("--out", help="ghi hình PNG"); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_envelope)
    s = sub.add_parser("menu", help="chọn nhanh các phần trình diễn"); s.set_defaults(f=cmd_menu)
    s = sub.add_parser("figures", help="ve hinh cho bao cao"); s.add_argument("--out", default="docs/figures"); s.set_defaults(f=cmd_figures)
    a = ap.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
