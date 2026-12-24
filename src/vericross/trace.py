"""Do tre 5G DO THAT, phat lai dung theo thu tu thoi gian (`vericross trace`).

Cac ho so trong model.PROFILES la gia dinh (chi khop trung vi va p99,9, moi goi doc lap). O day dung 121.563 mau khu hoi
do tren xe chay that qua mang 5G cong cong va 5G rieng (CICV5G, Scientific Data 2026, CC BY 4.0; xem data/NGUON.txt).
Tre that den theo cum: ca chuoi goi lien tiep cung cham, nen phai phat lai theo thoi gian chu khong rut ngau nhien.

Bo du lieu chi co tre KHU HOI. Ta chia doi cho hai chieu; day la gia dinh, chi anh huong toi so va cham cua thiet ke N
va so lan dung, khong anh huong toi tinh an toan cua VeriCross (dung voi moi cach chia, Dinh ly 1).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from .model import Fleet, Params, Profile

GROUPS = {
    "n78": "5G công cộng, đường đô thị",
    "n8": "5G riêng, đường đô thị",
    "n8_yeu": "5G riêng, qua vùng sóng yếu",
    "n8_ria": "5G riêng, rìa vùng phủ",
}


@lru_cache
def load(group: str) -> tuple[np.ndarray, np.ndarray]:
    """(thoi diem gui (s), tre khu hoi (s)) cua ca nhom, cac doan do noi tiep nhau."""
    if group not in GROUPS:
        raise SystemExit(f"Không có nhóm đo {group}; chọn: {', '.join(GROUPS)}")
    with np.load(Path(__file__).with_name("data") / "cicv5g.npz") as z:
        runs = [z[k] for k in sorted((k for k in z.files if k.rsplit("/", 1)[0] == group), key=lambda k: int(k.rsplit("/", 1)[1]))]
    dt = np.concatenate([np.r_[50, r[0][1:]] for r in runs]).astype(float)
    return np.cumsum(dt) / 1000, np.concatenate([r[1] for r in runs]) / 1000.0


@dataclass(frozen=True)
class TraceProfile(Profile):
    """Ho so mang phat lai so do: goi gui o giay t chiu dung do tre do duoc o giay t (chia doi khu hoi)."""
    group: str = "n78"
    t0: float = 0.0

    def at(self, t: float, n: int = 1) -> np.ndarray:
        T, rtt = load(self.group)
        k = max(0, int(np.searchsorted(T, (t + self.t0) % T[-1], side="right")) - 1)
        return np.full(n, rtt[k] / 2)


def profile(group: str, t0: float = 0.0) -> TraceProfile:
    _, rtt = load(group)
    one = rtt * 500
    return TraceProfile(GROUPS[group], float(np.median(one)), float(np.percentile(one, 99.9)), "CICV5G, Scientific Data 2026, CC BY 4.0",
                        GROUPS[group], tuple(one), group, t0)


def summary(group: str, p: Params = Params(), fleet: Fleet = Fleet()) -> dict:
    """Thong ke so do va ket qua tung luot AGV: moi mau do la mot luot gui yeu cau dung luc do."""
    T, rtt = load(group)
    d = rtt / 2
    in_time = rtt + p.d_edge <= p.t_dec
    ideal = (p.window - (p.t_clear + p.g)) / p.window
    naive = np.mean(np.clip(d - p.g, 0, None) * in_time) / p.window
    return {"group": group, "name": GROUPS[group], "samples": len(rtt), "minutes": round(float(T[-1]) / 60, 1),
            "p50_ms": round(float(np.percentile(rtt, 50)) * 1000), "p99_ms": round(float(np.percentile(rtt, 99)) * 1000),
            "p999_ms": round(float(np.percentile(rtt, 99.9)) * 1000), "max_ms": round(float(rtt.max()) * 1000),
            "late_share": float(np.mean(~in_time)), "naive_violations_per_year": float(naive * fleet.conflicts_per_year),
            "vericross_stops_per_1000": float(1000 * (np.mean((d + p.d_edge) * in_time) / p.window + np.mean(~in_time) * ideal))}


def count(group: str, per_sample: int = 200, seed: int = 2026, p: Params = Params()) -> dict:
    """Dem va cham tung luot: moi mau do ghep voi `per_sample` thoi diem xe nang toi (nhu model.monte_carlo)."""
    _, rtt = load(group)
    rng, d = np.random.default_rng(seed), (rtt / 2)[:, None]
    issue, recv = d + p.d_edge, 2 * d + p.d_edge
    out = {"passes": 0, "naive_collisions": 0, "vericross_collisions": 0}
    for _ in range(max(1, per_sample // 50)):
        t_h = rng.uniform(0, p.window, (len(rtt), min(50, per_sample)))
        t_l = t_h - p.g - issue
        ok, hit = (t_l > 0) & (recv <= p.t_dec), p.t_clear > t_h
        out["passes"] += t_h.size
        out["naive_collisions"] += int((ok & (recv + t_l >= p.t_clear) & hit).sum())
        out["vericross_collisions"] += int((ok & (t_l >= p.t_clear) & hit).sum())
    return out


def replay(group: str, design: str, laps: int = 100, speed: float = 10.0, seed: int = 2026, t0: float = 0.0, stress: bool = True) -> dict:
    """Chay phan mem that (goi UDP that, dong ho rieng, trong tai) voi do tre do that. May chu cap cua so sat va xe nang day
    nhu kich ban khac nghiet, nhung KHONG gay ket goi nhan tao: moi cu tre deu lay tu so do."""
    from .live import STRESS, LiveConfig, run
    kw = {**STRESS, "stall_p": 0.0} if stress else {}
    return run(LiveConfig(design=design, profile=profile(group, t0), laps=laps, speed=speed, seed=seed, calib_s=4.0, **kw))
