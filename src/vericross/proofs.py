"""Chung minh hinh thuc giao thuc lease bang SMT (Z3).

Moi tinh chat duoc kiem tra bang cach hoi Z3 "co ton tai kich ban vi pham khong?":
    unsat -> khong ton tai -> tinh chat DUNG voi moi gia tri thuc (chung minh)
    sat   -> Z3 dua ra phan vi du cu the
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from z3 import Real, RealVal, Solver, Optimize, And, sat, unsat


@dataclass
class Property:
    pid: str
    title: str
    expect: str              # "proved" hoac "counterexample"
    result: str = ""
    witness: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.result == self.expect

    def to_dict(self):
        d = asdict(self); d["ok"] = self.ok; return d


def _num(v) -> float:
    try:
        return float(v.as_fraction())
    except Exception:
        return float(str(v.as_decimal(8)).rstrip("?"))


def _solve(prop: Property, constraints) -> Property:
    s = Solver(); s.add(*constraints)
    res = s.check()
    prop.result = "proved" if res == unsat else "counterexample" if res == sat else str(res)
    if res == sat:
        m = s.model()
        prop.witness = {d.name(): round(_num(m[d]), 6) for d in sorted(m.decls(), key=lambda d: d.name())}
    return prop


def _lease(suffix: str = ""):
    v = {k: Real(k + suffix) for k in ["t_req", "Du", "De", "Dd", "th", "g", "T_dec", "T_clear"]}
    v["t_issue"] = v["t_req"] + v["Du"] + v["De"]
    v["t_recv"] = v["t_issue"] + v["Dd"]
    v["T_L"] = v["th"] - v["g"] - v["t_issue"]
    dom = And(v["t_req"] == 0, v["Du"] >= 0, v["De"] >= 0, v["Dd"] >= 0, v["g"] >= 0,
              v["T_dec"] > 0, v["T_clear"] > v["T_dec"])
    got = And(v["T_L"] > 0, v["t_recv"] <= v["T_dec"])
    return v, dom, got


def properties() -> list[Property]:
    out: list[Property] = []

    # P1: moc tinh thoi han
    v, dom, got = _lease()
    collide = v["T_clear"] > v["th"]
    cross_n = And(got, v["t_recv"] + v["T_L"] >= v["T_clear"])
    cross_c = And(got, v["t_req"] + v["T_L"] >= v["T_clear"])
    out.append(_solve(Property("P1a", "Thiết kế N (tính từ lúc nhận) có thể gây va chạm", "counterexample"), [dom, cross_n, collide]))
    out.append(_solve(Property("P1b", "N an toàn nếu trễ chiều xuống ≤ g", "proved"), [dom, cross_n, collide, v["Dd"] <= v["g"]]))
    out.append(_solve(Property("P1c", "Thiết kế C (tính từ lúc gửi) an toàn với mọi độ trễ và hình học", "proved"), [dom, cross_c, collide]))

    # P2: dong ho AGV lech nhip
    v, dom, got = _lease()
    rate, rho = Real("rate"), Real("rho")
    drift = And(rho >= 0, rho <= 0.05, rate >= 1 - rho, rate <= 1 + rho)
    cross_cd = And(got, rate * (v["T_clear"] - v["t_req"]) <= v["T_L"])
    cross_cp = And(got, rate * (v["T_clear"] - v["t_req"]) <= (1 - rho) * v["T_L"])
    out.append(_solve(Property("P2a", "C không bù lệch đồng hồ có thể gây va chạm", "counterexample"), [dom, drift, cross_cd, v["T_clear"] > v["th"]]))
    out.append(_solve(Property("P2b", "C+ (nhân thời hạn với 1 − ρ) an toàn với mọi độ lệch ≤ 5%", "proved"), [dom, drift, cross_cp, v["T_clear"] > v["th"]]))

    # P3: ban tin cu den tre
    out += [_solve(p, c) for p, c in _replay()]

    # P4: hai AGV cung giao cat
    out += [_solve(p, c) for p, c in _two_agv()]

    # P5: den giao cat cho xe nang
    out += [_solve(p, c) for p, c in _lamp()]
    return out


def _lamp():
    """Den hoi luc 0, may chu nhan luc Du va hua "D giay toi khong AGV nao vao", den nhan luc Du + Dd. Xe nang qua vach
    luc x (den dang xanh) va can `clear` giay de ra. Sai neu xe con o trong khi AGV co the da duoc vao (Du + D)."""
    du, dd, d, clear, x, rate, rho = (Real(k) for k in ["Du", "Dd", "D", "clear", "x", "rate", "rho"])
    dom = And(du >= 0, dd >= 0, clear > 0, d > clear, rho >= 0, rho <= 0.05, rate >= 1 - rho, rate <= 1 + rho, x >= du + dd)
    bad = x + clear > du + d
    return [
        (Property("P5a", "Đèn đếm hạn từ lúc nhận câu trả lời: xe nâng có thể gặp AGV", "counterexample"),
         [dom, rate * (x - du - dd) <= (1 - rho) * (d - clear), bad]),
        (Property("P5b", "Đèn không bù lệch đồng hồ: xe nâng có thể gặp AGV", "counterexample"),
         [dom, rate * x <= d - clear, bad]),
        (Property("P5c", "Đèn đếm từ lúc hỏi, bù (1 − ρ), trừ thời gian ra: loại trừ với mọi độ trễ", "proved"),
         [dom, rate * x <= (1 - rho) * (d - clear), bad]),
    ]


def _replay():
    t1, t2, du1, du2, de, dd1, th, g, t_dec, t_clear = (Real(x) for x in
        ["t1", "t2", "Du1", "Du2", "De", "Dd1", "th", "g", "T_dec", "T_clear"])
    issue1 = t1 + du1 + de
    recv1 = issue1 + dd1
    t_l1 = th - g - issue1
    dom = And(t1 == 0, t2 > t1, du1 >= 0, du2 >= 0, de >= 0, dd1 >= 0, g >= 0, recv1 >= t2,
              t_dec >= recv1, t_clear > t_dec, t_l1 > 0)
    return [
        (Property("P3a", "Không gắn số thứ tự: bản tin cũ ghép với yêu cầu mới gây va chạm", "counterexample"), [dom, t2 + t_l1 >= t_clear, t_clear > th]),
        (Property("P3b", "Gắn số thứ tự, tính từ đúng yêu cầu gốc: an toàn", "proved"), [dom, t1 + t_l1 >= t_clear, t_clear > th]),
    ]


def _two_agv():
    def agv(n):
        q = {k: Real(k + n) for k in ["req", "Du", "De", "Dd", "S", "E", "in", "out"]}
        q["issue"] = q["req"] + q["Du"] + q["De"]
        q["recv"] = q["issue"] + q["Dd"]
        q["dom"] = And(q["req"] >= 0, q["Du"] >= 0, q["De"] >= 0, q["Dd"] >= 0, q["S"] >= 0, q["E"] > q["S"], q["in"] <= q["out"])
        return q
    a, b = agv("_A"), agv("_B")
    rule = a["issue"] + a["E"] <= b["issue"] + b["S"]
    overlap = And(b["in"] < a["out"], a["in"] < b["out"])
    obey = lambda q, s0, e0: And(q["in"] >= s0 + q["S"], q["out"] <= e0 + q["E"])
    return [
        (Property("P4a", "Hai AGV, bắt đầu từ lúc gửi, kết thúc từ lúc nhận: chồng lấn", "counterexample"),
         [a["dom"], b["dom"], rule, obey(a, a["req"], a["recv"]), obey(b, b["req"], b["recv"]), overlap]),
        (Property("P4b", "Hai AGV, bắt đầu từ lúc nhận, kết thúc từ lúc gửi: loại trừ tuyệt đối", "proved"),
         [a["dom"], b["dom"], rule, obey(a, a["recv"], a["req"]), obey(b, b["recv"], b["req"]), overlap]),
    ]


def _lower(constraints, target) -> float:
    o = Optimize(); o.add(*constraints); h = o.minimize(target)
    if o.check() != sat:
        raise RuntimeError("khong tim duoc can duoi")
    txt = str(o.lower(h))
    m = re.match(r"\s*(\d+)(?:/(\d+))?", txt)
    return int(m.group(1)) / int(m.group(2) or 1)


def thresholds(g: str = "0.1", t_dec: str = "0.767", t_clear: str = "4.667") -> dict:
    """Can duoi (infimum) cua tham so gay va cham voi thong so thuc te."""
    real = lambda v: And(v["g"] == RealVal(g), v["T_dec"] == RealVal(t_dec), v["T_clear"] == RealVal(t_clear))
    v, dom, got = _lease()
    cross_n = And(got, v["t_recv"] + v["T_L"] >= v["T_clear"])
    rate, rho = Real("rate"), Real("rho")
    cross_cd = And(got, rate * v["T_clear"] <= v["T_L"])
    t1, t2, du1, du2, de, dd1, th, gg, td, tc = (Real(x) for x in ["t1", "t2", "Du1", "Du2", "De", "Dd1", "th", "g", "T_dec", "T_clear"])
    issue1 = t1 + du1 + de
    rep_dom = And(t1 == 0, t2 > t1, du1 >= 0, du2 >= 0, de >= 0, dd1 >= 0, gg == RealVal(g), issue1 + dd1 >= t2,
                  td == RealVal(t_dec), td >= issue1 + dd1, tc == RealVal(t_clear), th - gg - issue1 > 0)
    return {
        "n_min_down_delay_s": _lower([dom, real(v), cross_n, v["T_clear"] > v["th"]], v["Dd"]),
        "c_min_clock_drift": _lower([dom, real(v), rho >= 0, rate >= 1 - rho, rate <= 1 + rho, cross_cd, v["T_clear"] > v["th"]], rho),
        "replay_min_staleness_s": _lower([rep_dom, t2 + th - gg - issue1 >= tc, tc > th], t2 - issue1),
    }
