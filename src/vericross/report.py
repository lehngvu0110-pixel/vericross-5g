"""Gop nhieu file do (CSV cua `vericross measure client`) thanh mot bao cao so sanh cac mang.

    vericross report do_5g.csv do_4g.csv do_wifi.csv --names "5G SA" "4G" "Wi-Fi" --out bao_cao

Ket qua trong thu muc bao_cao/: bao_cao.md (bang + nhan xet tu dong), bao_cao.json, ccdf_tre.png
(phan bo duoi do tre mot chieu, truc log) va doi_xe_do_that.png (quy ra doi xe tu chinh mau do).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .measure import fit
from .model import Fleet, Params, Profile, evaluate


def _row(prof: dict, g_ms: float) -> dict:
    ow = np.asarray(prof["empirical_ms"], dtype=float)
    q = lambda p: float(np.quantile(ow, p)) if len(ow) else float("nan")
    return {"name": prof["name"], "samples": prof["samples"], "loss_rate": prof["loss_rate"], "method": prof["method"],
            "median_ms": q(.5), "p95_ms": q(.95), "p99_ms": q(.99), "p999_ms": q(.999), "max_ms": float(ow.max()) if len(ow) else float("nan"),
            "p_over_g": float((ow > g_ms).mean()) if len(ow) else float("nan")}


def build(csvs: list[str], names: list[str], out_dir: str = "bao_cao", g_ms: float = 100.0, synced: bool = False,
          samples: int = 1_000_000, seed: int = 2026) -> dict:
    if len(csvs) != len(names):
        raise ValueError("so file CSV va so ten mang phai bang nhau")
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    profs = [fit(c, n, synced_clocks=synced) for c, n in zip(csvs, names)]
    rows = [_row(p, g_ms) for p in profs]
    extra = tuple(Profile(p["name"], max(p["median_ms"], 1e-3), max(p["p999_ms"], 1e-3), "do thuc te", p["name"],
                          tuple(p["empirical_ms"])) for p in profs)
    fleet, params = Fleet(), Params(g=g_ms / 1000)
    sim = evaluate(params, fleet, seed=seed, n=samples, extra=extra, only_extra=True)
    for r, s in zip(rows, sim):
        r["fleet_n_violations_per_year"] = s.n_violations_per_year
        r["fleet_c_violations_per_year"] = s.c_violations_per_year
        r["fleet_c_stops_per_1000"] = s.c_stops_per_1000
    _figures(profs, rows, out, g_ms)
    (out / "bao_cao.json").write_text(json.dumps({"g_ms": g_ms, "conflicts_per_year": fleet.conflicts_per_year,
                                                  "networks": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "bao_cao.md").write_text(_markdown(rows, g_ms, fleet), encoding="utf-8")
    return {"out_dir": str(out), "networks": rows}


def _vn(x: float, d: int = 1) -> str:
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _markdown(rows, g_ms, fleet) -> str:
    L = ["# Báo cáo đo trễ mạng thực địa", "",
         f"Khoảng đệm g = {g_ms:.0f} ms. Đội xe quy ước: {fleet.n_agv} AGV, {_vn(fleet.conflicts_per_year, 0)} lượt có xung đột mỗi năm.", "",
         "| Mạng | Mẫu | Mất gói | Trung vị (ms) | p99 (ms) | p99,9 (ms) | Lớn nhất (ms) | P(trễ > g) | Thiết kế N: va chạm/năm | VeriCross: va chạm/năm | VeriCross: dừng thừa/1.000 lượt |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['name']} | {_vn(r['samples'], 0)} | {_vn(100 * r['loss_rate'], 2)} % | {_vn(r['median_ms'])} | {_vn(r['p99_ms'])} | "
                 f"{_vn(r['p999_ms'])} | {_vn(r['max_ms'])} | {_vn(100 * r['p_over_g'], 3)} % | {_vn(r['fleet_n_violations_per_year'])} | "
                 f"{r['fleet_c_violations_per_year']:.0f} | {_vn(r['fleet_c_stops_per_1000'], 2)} |")
    L += ["", "## Nhận xét tự động", ""]
    best = min(rows, key=lambda r: r["fleet_c_stops_per_1000"])
    L.append(f"- Ít dừng thừa nhất: **{best['name']}** ({_vn(best['fleet_c_stops_per_1000'], 2)} lần/1.000 lượt).")
    for r in rows:
        if r["fleet_c_stops_per_1000"] > best["fleet_c_stops_per_1000"] and best["fleet_c_stops_per_1000"] > 0:
            ratio = 100 * (1 - best["fleet_c_stops_per_1000"] / r["fleet_c_stops_per_1000"])
            L.append(f"- So với {r['name']}, {best['name']} giảm {_vn(ratio, 0)} % số lần dừng thừa.")
    if all(r["fleet_c_violations_per_year"] == 0 for r in rows):
        L.append("- VeriCross không có va chạm trên mọi mạng đã đo; mạng chỉ ảnh hưởng tới số lần dừng thừa.")
    L += ["- Thiết kế N (tính hạn từ lúc nhận) chỉ an toàn khi trễ chiều xuống không vượt g; cột P(trễ > g) cho biết mạng nào vi phạm giả định đó.",
          "", "## Lưu ý phương pháp", "",
          f"- Trễ một chiều: {rows[0]['method']}. Mạng di động thường lệch chiều (uplink chậm hơn), nên đây là ước lượng.",
          "- p99,9 cần ít nhất vài nghìn mẫu mới tin cậy; nên đo ít nhất 20.000 gói mỗi mạng, ở nhiều thời điểm trong ngày.",
          "- Ghi kèm: vị trí, thời gian, thiết bị, nhà mạng, cường độ tín hiệu (RSRP/SINR), tốc độ gửi.", "",
          "![Phân bố đuôi độ trễ](ccdf_tre.png)", "", "![Quy ra đội xe](doi_xe_do_that.png)", ""]
    return "\n".join(L)


def _figures(profs, rows, out: Path, g_ms: float):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=160)
    for p in profs:
        x = np.sort(np.asarray(p["empirical_ms"], dtype=float))
        if not len(x):
            continue
        ccdf = 1 - np.arange(1, len(x) + 1) / len(x)
        ax.step(x[:-1], ccdf[:-1], where="post", label=p["name"], lw=1.8)
    ax.axvline(g_ms, color="#e0115f", ls="--", lw=1.2)
    ax.text(g_ms, 0.5, f" g = {g_ms:.0f} ms", color="#e0115f", va="center", ha="left",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none"))
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("Độ trễ một chiều (ms)"); ax.set_ylabel("Tỷ lệ gói trễ hơn mức này")
    ax.set_title("Phân bố đuôi độ trễ đo thực tế", loc="left", fontweight="bold")
    ax.legend(frameon=False, loc="lower left"); ax.grid(alpha=.25, which="both")
    fig.tight_layout(); fig.savefig(out / "ccdf_tre.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.2, 3.6), dpi=160)
    names = [r["name"] for r in rows]
    y = np.arange(len(rows))
    stops = [r["fleet_c_stops_per_1000"] for r in rows]
    ax.barh(y, stops, color="#1f5fd6", height=.55)
    for i, (s, r) in enumerate(zip(stops, rows)):
        ax.text(s, i, f"  {_vn(s, 2)} dừng thừa / 1.000 lượt; N: {_vn(r['fleet_n_violations_per_year'])} va chạm/năm",
                va="center", ha="left", fontsize=9.5)
    ax.set_yticks(y, names); ax.invert_yaxis()
    ax.set_xlim(0, max(stops + [1e-9]) * 2.4)
    ax.set_xlabel("VeriCross: số lần dừng thừa trên 1.000 lượt (0 va chạm trên mọi mạng)")
    ax.set_title("Quy ra đội xe từ chính số đo", loc="left", fontweight="bold")
    fig.tight_layout(); fig.savefig(out / "doi_xe_do_that.png"); plt.close(fig)
