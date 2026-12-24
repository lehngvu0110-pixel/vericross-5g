"""Duong bao van hanh an toan: voi moi mang, toc do AGV va khoang cach gui yeu cau nao thi dung duoc.

VeriCross an toan voi moi do tre (Dinh ly 1), nen duong bao khong phai ranh gioi an toan ma la ranh gioi
VAN HANH: diem nao kha thi, va o diem kha thi thi phai tra bao nhieu lan dung thua do mang.

Voi toc do v va khoang cach gui yeu cau s_req (tinh toi vach dung):
  * diem quyet dinh: s_dec(v) = v^2 / (2a) + v t_r + margin; can s_req > s_dec, thoi gian cho quyen
    t_dec = (s_req - s_dec) / v
  * cua so phai phu het luc qua giao cat: T_clear = (s_req + L) / v; may chu chi cap duoc cua so ket thuc
    truoc tam camera H = R_cam / v_xe_nang, va AGV quy doi ket thuc bang (1 - rho), nen can
        (T_clear + g) / (1 - rho) <= H
  * dung thua (giao cat dang trong ma van phai dung) khi khu hoi D_len + d_bien + D_xuong > t_dec:
        P_dung = P(RTT > t_dec)
Moi luot giao cat bi giu cho (T_clear + g) / (1 - rho) giay, nen cong suat giao cat <= 3600 / giu_cho luot/gio.
Diem van hanh khuyen nghi: diem kha thi, dung thua <= muc tieu, co thoi gian giu cho ngan nhat (cong suat lon nhat).
Mang co duoi tre dai buoc AGV gui yeu cau som hon, tuc giu cho lau hon: do la cai gia cua mang, tinh bang luot/gio.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np

from .model import PROFILES, Profile


@dataclass(frozen=True)
class EnvelopeParams:
    a: float = 0.75            # m/s^2 gia toc phanh
    t_r: float = 0.10          # s tre phan ung
    margin: float = 0.2        # m du phong quang dung
    l_cross: float = 4.0       # m vung giao cat + chieu dai AGV
    g: float = 0.10            # s khoang dem
    rho: float = 0.05
    d_edge: float = 0.005      # s xu ly tai may chu bien
    cam_range: float = 8.0     # m tam nhin camera doc loi xe nang
    fork_speed: float = 1.5    # m/s toc do xe nang
    target_per_1000: float = 1.0
    v_grid: tuple = tuple(np.round(np.arange(0.5, 2.001, 0.05), 3))      # AGV trong kho thuong <= 2 m/s
    s_grid: tuple = tuple(np.round(np.arange(1.0, 8.001, 0.1), 3))

    @property
    def horizon(self) -> float:
        return self.cam_range / self.fork_speed


def rtt_samples(profile: Profile, n: int = 400_000, seed: int = 2026) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.sort(profile.sample(rng, n) + profile.sample(rng, n))


def compute(profile: Profile, ep: EnvelopeParams = EnvelopeParams(), n: int = 400_000, seed: int = 2026) -> dict:
    rtt = rtt_samples(profile, n, seed) + ep.d_edge
    V, S = np.meshgrid(np.array(ep.v_grid), np.array(ep.s_grid), indexing="ij")
    s_dec = V ** 2 / (2 * ep.a) + V * ep.t_r + ep.margin
    t_dec = (S - s_dec) / V
    t_clear = (S + ep.l_cross) / V
    physical = t_dec > 0
    horizon_ok = (t_clear + ep.g) / (1 - ep.rho) <= ep.horizon
    feasible = physical & horizon_ok
    p_stop = np.where(physical, 1 - np.searchsorted(rtt, np.where(physical, t_dec, 0), side="right") / len(rtt), 1.0)
    per_1000 = np.where(feasible, p_stop * 1000, np.nan)
    hold = (t_clear + ep.g) / (1 - ep.rho)          # thoi gian giao cat bi giu cho moi luot (gioi han cong suat)
    ok = feasible & (p_stop * 1000 <= ep.target_per_1000)
    rec = None
    if ok.any():
        i, j = np.unravel_index(np.argmin(np.where(ok, hold, np.inf)), hold.shape)
        rec = {"v": float(ep.v_grid[i]), "s_req": float(ep.s_grid[j]), "stops_per_1000": float(p_stop[i, j] * 1000),
               "t_dec_ms": float(t_dec[i, j] * 1000), "hold_s": float(hold[i, j]), "crossings_per_hour": float(3600 / hold[i, j])}
    v_ok = [float(ep.v_grid[i]) for i in range(len(ep.v_grid)) if ok[i].any()]
    return {"network": profile.label or profile.name, "horizon_s": ep.horizon, "v": list(ep.v_grid), "s_req": list(ep.s_grid),
            "feasible": feasible.tolist(), "physical": physical.tolist(), "stops_per_1000": np.round(np.nan_to_num(per_1000, nan=-1), 4).tolist(),
            "recommended": rec, "v_range": [min(v_ok), max(v_ok)] if v_ok else None, "rtt_p50_ms": float(np.quantile(rtt, .5) * 1000), "rtt_p999_ms": float(np.quantile(rtt, .999) * 1000)}


def compute_all(ep: EnvelopeParams = EnvelopeParams(), extra: tuple = (), n: int = 400_000) -> list[dict]:
    profs = list(PROFILES.values()) + list(extra)
    return [compute(p, ep, n) for p in profs]


def figure(results: list[dict], ep: EnvelopeParams, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import cm
    from matplotlib.colors import LogNorm, to_rgba
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    k = len(results)
    cols = 2 if k > 1 else 1
    rows = (k + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(5.4 * cols, 4.1 * rows + 0.9), dpi=160, squeeze=False,
                             layout="constrained")
    v, s = np.array(results[0]["v"]), np.array(results[0]["s_req"])
    dv, ds = (v[1] - v[0]) / 2, (s[1] - s[0]) / 2
    ext = (v[0] - dv, v[-1] + dv, s[0] - ds, s[-1] + ds)
    norm, cmap = LogNorm(vmin=1e-2, vmax=1e3), plt.get_cmap("viridis_r")
    grey, pink = np.array(to_rgba("#d9dfec")), np.array(to_rgba("#f6dbe5"))
    for ax, r in zip(axes.flat, results):
        z = np.array(r["stops_per_1000"], dtype=float)            # [v, s]
        phys, feas = np.array(r["physical"]), np.array(r["feasible"])
        img = cmap(norm(np.clip(z, 1e-2, 1e3)))
        img[~phys] = grey
        img[phys & ~feas] = pink
        ax.imshow(np.transpose(img, (1, 0, 2)), origin="lower", extent=ext, aspect="auto", interpolation="nearest")
        zz = np.ma.masked_where(~feas.T, np.clip(z, 1e-3, None).T)
        if (zz <= ep.target_per_1000).any() and (zz > ep.target_per_1000).any():
            ax.contour(v, s, zz, levels=[ep.target_per_1000], colors="white", linewidths=1.6)
        rec = r["recommended"]
        title = r["network"]
        if rec:
            ax.plot(rec["v"], rec["s_req"], marker="*", ms=15, color="#e0115f", mec="white", mew=1.2, zorder=5)
            ax.annotate(f"{_vn(rec['v'], 2)} m/s, gửi ở {_vn(rec['s_req'])} m", (rec["v"], rec["s_req"]),
                        xytext=(-10, 14), textcoords="offset points", ha="right", fontsize=9,
                        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=.92))
            title += f": tối đa {rec['crossings_per_hour']:.0f} lượt/giờ"
        ax.set_title(title, loc="left", fontweight="bold", fontsize=10.5)
        ax.set_xlabel("Tốc độ AGV (m/s)"); ax.set_ylabel("Gửi yêu cầu cách vạch dừng (m)")
        ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3])
    for ax in list(axes.flat)[k:]:
        ax.axis("off")
    cb = fig.colorbar(cm.ScalarMappable(norm=norm, cmap=cmap), ax=axes, shrink=.8, pad=.02)
    cb.set_label("Dừng thừa trên 1.000 lượt (giao cắt trống)")
    fig.suptitle(f"Đường bao vận hành: camera nhìn {_vn(ep.cam_range, 0)} m (H = {_vn(ep.horizon)} s), "
                 f"mục tiêu ≤ {_vn(ep.target_per_1000, 0)} dừng thừa/1.000 lượt", x=0.01, ha="left", fontsize=12, fontweight="bold")
    fig.text(0.01, -0.01, "Xám: gửi yêu cầu sau điểm phải phanh.  Hồng: cửa sổ vượt tầm camera.  "
             "Đường trắng: đúng mức mục tiêu.  Sao: điểm giữ chỗ ngắn nhất (công suất lớn nhất).", fontsize=8.5, color="#55607a")
    fig.savefig(path, bbox_inches="tight"); plt.close(fig)
    return path


def _vn(x: float, d: int = 1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def params_dict(ep: EnvelopeParams) -> dict:
    d = asdict(ep); d.pop("v_grid"); d.pop("s_grid"); d["horizon_s"] = ep.horizon
    return d
