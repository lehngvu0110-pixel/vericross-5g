"""Mo hinh giao thuc "quyen di co thoi han" (lease) tai giao cat khuat.

Moi thoi gian tinh bang giay, goc t = 0 la luc AGV gui yeu cau.

Dinh nghia (xem docs/technical-note.md):
    t_issue = Du + De            may chu bien cap quyen
    t_recv  = t_issue + Dd       AGV nhan ban tin
    T_L     = th - g - t_issue   thoi han cap cho AGV (th: luc som nhat xe nang toi)
    Thiet ke N: AGV di neu t_recv + T_L >= T_clear
    Thiet ke C: AGV di neu 0      + T_L >= T_clear
Va cham khi AGV di qua va T_clear > th.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
import numpy as np

Z999 = 3.0902  # phan vi chuan 99,9 %


@dataclass(frozen=True)
class Profile:
    """Do tre MOT CHIEU dang lognormal, khop trung vi va phan vi 99,9 % (ms)."""
    name: str
    median_ms: float
    p999_ms: float
    source: str
    label: str = ""
    empirical_ms: tuple = ()      # mau do thuc te (ms); neu co, mo phong lay mau lai tu day

    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        if self.empirical_ms:
            return rng.choice(np.asarray(self.empirical_ms, dtype=float), n) / 1000
        mu = np.log(self.median_ms / 1000)
        sigma = np.log(self.p999_ms / self.median_ms) / Z999
        return rng.lognormal(mu, sigma, n)


def load_profile(path: str) -> Profile:
    """Doc ho so mang do bang `vericross fit`, hoac so do 5G that di kem goi (do:n78, do:n8, do:n8_yeu, do:n8_ria)."""
    import json
    if path.startswith("do:"):
        from .trace import profile
        return profile(path[3:])
    d = json.loads(open(path, encoding="utf-8").read())
    return Profile(d["name"], d["median_ms"], d["p999_ms"], f"do thuc te: {d.get('source', path)} ({d.get('method', '')})",
                   d["name"], tuple(d.get("empirical_ms", ())))


PROFILES: dict[str, Profile] = {
    "p5g": Profile("5G dung rieng", 5, 15, "muc tieu URLLC (gia dinh)", "5G dùng riêng"),
    "s5g": Profile("5G SA cong cong", 12, 60, "trung vi suy tu ping ~25 ms (VNNIC i-Speed 01/2026); p99,9 gia dinh", "5G SA công cộng"),
    "lte": Profile("4G LTE", 25, 150, "gia dinh", "4G LTE"),
    "wifi": Profile("Wi-Fi 6 co chuyen vung", 5, 297, "p99,9 theo do dac Aalborg University; trung vi gia dinh", "Wi-Fi 6 có chuyển vùng"),
}


@dataclass(frozen=True)
class Params:
    v: float = 1.5            # m/s toc do AGV
    a: float = 0.75           # m/s^2 gia toc phanh
    t_r: float = 0.10         # s tre phan ung
    s_req: float = 3.0        # m khoang cach toi vach dung khi gui yeu cau
    l_cross: float = 4.0      # m vung giao cat (3 m) + chieu dai AGV (1 m)
    margin: float = 0.2       # m du phong quang dung
    g: float = 0.10           # s khoang dem
    window: float = 10.0      # s thoi diem xe nang toi phan bo deu tren [0, window]
    d_edge: float = 0.005     # s xu ly tai may chu bien

    @property
    def s_dec(self) -> float:
        return self.v**2 / (2 * self.a) + self.v * self.t_r + self.margin

    @property
    def t_dec(self) -> float:
        return (self.s_req - self.s_dec) / self.v

    @property
    def t_clear(self) -> float:
        return (self.s_req + self.l_cross) / self.v


@dataclass(frozen=True)
class Fleet:
    n_agv: int = 200
    crossings_per_hour: float = 40
    hours_per_day: float = 16
    days_per_year: float = 300
    conflict_share: float = 0.10

    @property
    def conflicts_per_year(self) -> float:
        return self.n_agv * self.crossings_per_hour * self.hours_per_day * self.days_per_year * self.conflict_share


@dataclass
class ProfileResult:
    key: str
    name: str
    p_delay_over_g: float
    n_violations_per_year: float
    c_violations_per_year: float
    c_stops_per_1000: float
    mc_n_violations_per_year: float | None = None
    mc_c_violations_per_year: float | None = None
    mc_c_stops_per_1000: float | None = None

    def to_dict(self):
        return asdict(self)


def analytic(profile: Profile, p: Params, fleet: Fleet, rng: np.random.Generator, n: int = 4_000_000, key: str | None = None) -> ProfileResult:
    """Cong thuc dong; ky vong tinh bang mau lon cua phan bo tre."""
    dd, du = profile.sample(rng, n), profile.sample(rng, n)
    p_viol_n = np.mean(np.clip(dd - p.g, 0, None)) / p.window      # E[(Dd - g)+] / W
    p_ideal = (p.window - (p.t_clear + p.g)) / p.window
    p_late = np.mean(du + p.d_edge + dd > p.t_dec)
    p_stop_c = np.mean(du + p.d_edge) / p.window + p_late * p_ideal
    key = key or next((k for k, v in PROFILES.items() if v == profile), profile.name)
    return ProfileResult(key, profile.label or profile.name, float(np.mean(dd > p.g)), float(p_viol_n * fleet.conflicts_per_year),
                         0.0, float(p_stop_c * 1000))


def monte_carlo(profile: Profile, p: Params, rng: np.random.Generator, n: int = 4_000_000):
    """Mo phong truc tiep tung luot; tra ve (ty le va cham N, ty le va cham C, ty le dung thua C)."""
    t_h = rng.uniform(0, p.window, n)
    du, dd = profile.sample(rng, n), profile.sample(rng, n)
    t_issue = du + p.d_edge
    t_recv = t_issue + dd
    t_l = t_h - p.g - t_issue
    ok = (t_l > 0) & (t_recv <= p.t_dec)
    cross_n = ok & (t_recv + t_l >= p.t_clear)
    cross_c = ok & (t_l >= p.t_clear)
    collide = lambda cross: cross & (p.t_clear > t_h)
    ideal = t_h - p.g >= p.t_clear
    return float(collide(cross_n).mean()), float(collide(cross_c).mean()), float((ideal & ~cross_c).mean())


def evaluate(p: Params = Params(), fleet: Fleet = Fleet(), seed: int = 2026, n: int = 4_000_000,
             mc_rounds: int = 0, extra: tuple = (), only_extra: bool = False) -> list[ProfileResult]:
    rng = np.random.default_rng(seed)
    out = []
    items = ([] if only_extra else list(PROFILES.items())) + [(f"do:{e.name}", e) for e in extra]
    for key, prof in items:
        r = analytic(prof, p, fleet, rng, n, key)
        if mc_rounds:
            acc = np.zeros(3)
            for _ in range(mc_rounds):
                acc += monte_carlo(prof, p, rng, n)
            acc /= mc_rounds
            r.mc_n_violations_per_year = float(acc[0] * fleet.conflicts_per_year)
            r.mc_c_violations_per_year = float(acc[1] * fleet.conflicts_per_year)
            r.mc_c_stops_per_1000 = float(acc[2] * 1000)
        out.append(r)
    return out


def grid_check(p: Params = Params(), step_ms: int = 5, dmax_ms: int = 1000, th_step_ms: int = 10):
    """Kiem tra vet can tren luoi roi rac moi (D_up, D_down, t_h).

    Tra ve dict: so trang thai, so vi pham cua N va C, D_down nho nhat lam N vi pham (s).
    """
    d = np.arange(0, dmax_ms + 1, step_ms) / 1000
    th = np.arange(0, p.window * 1000 + 1, th_step_ms) / 1000
    du, dd, t_h = np.meshgrid(d, d, th, indexing="ij")
    t_issue = du + p.d_edge
    t_recv = t_issue + dd
    t_l = t_h - p.g - t_issue
    ok = (t_l > 0) & (t_recv <= p.t_dec)
    col_n = ok & (t_recv + t_l >= p.t_clear) & (p.t_clear > t_h)
    col_c = ok & (t_l >= p.t_clear) & (p.t_clear > t_h)
    return {"states": int(du.size), "n_violations": int(col_n.sum()), "c_violations": int(col_c.sum()),
            "n_min_down_delay_s": float(dd[col_n].min()) if col_n.any() else None}
