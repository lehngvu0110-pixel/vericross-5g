"""Nhieu giao cat noi tiep: kiem chung KHONG BE TAC (deadlock) cho ca mang duong trong kho.

Tach hai tang (kiem chung tung phan, compositional):
  * Tang thoi gian, tung giao cat: da chung minh (Z3, vericross mc, he chay that). Ket qua: cua so quyen
    di la loai tru tuyet doi, AGV chi o trong giao cat khi dang giu quyen.
  * Tang mang duong (file nay): coi moi quyen di la mot "khoa" loai tru tren giao cat, va hoi: voi so do kho
    va luat cap quyen nao thi doi xe khong bao gio ket cung (moi AGV con lai deu khong nhuc nhich duoc)?

So do mau: mot vong mot chieu bon giao cat X0..X3 (vi du duong vong quanh cum ke hang); doan vong R_i nam
giua X_i va X_{i+1}, moi doan chua duoc `cap` AGV. Moi giao cat co them luong cat ngang (xe vao tu nhanh,
qua giao cat, ra ngoai). AGV di vong vao tu nhanh truoc X_i, chay qua mot so giao cat roi re ra.

Ba luat cap quyen:
  "greedy"   : cap khi giao cat trong (chi loai tru). AGV co the dung ket GIUA giao cat vi doan phia
               truoc day.
  "exit"     : chi cap khi doan phia sau giao cat con cho, va giu cho do cho AGV ("khong chan hop").
  "admission": nhu "exit", them: AGV chi duoc VAO vong khi so AGV dang tren vong nho hon suc chua vong.

Kiem tra vet can moi thu tu di chuyen co the cua doi xe; tra ve so trang thai, co be tac khong, va
phan vi du ngan nhat (duyet theo chieu rong) neu co.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Layout:
    n_cross: int = 4                 # so giao cat tren vong
    cap: int = 1                     # suc chua moi doan vong (so AGV)
    ring: tuple = ((0, 3), (1, 3), (2, 3), (3, 3))   # AGV di vong: (vao truoc giao cat nao, qua bao nhieu giao cat)
    cross: tuple = (0, 2)            # AGV cat ngang: qua giao cat nao

    def routes(self) -> list[tuple]:
        """Lo trinh moi AGV la day nut. Nut: ("in", k) nhanh vao, ("X", i) giao cat, ("R", i) doan vong, ("out",) ra."""
        out = []
        for start, hops in self.ring:
            r = [("in", len(out)), ("X", start)]
            for h in range(1, hops):
                r += [("R", (start + h - 1) % self.n_cross), ("X", (start + h) % self.n_cross)]
            out.append(tuple(r + [("out",)]))
        for x in self.cross:
            out.append((("in", len(out)), ("X", x), ("out",)))
        return out


def _cap(layout: Layout, node) -> float:
    return {"X": 1, "R": layout.cap, "in": 1}.get(node[0], float("inf"))


def check(layout: Layout = Layout(), policy: str = "admission", want_trace: bool = True) -> dict:
    routes = layout.routes()
    n = len(routes)
    ring_cap = layout.n_cross * layout.cap
    init = tuple(0 for _ in range(n))              # vi tri tren lo trinh; len(route)-1 = da ra
    parent = {init: None}
    q = deque([init])
    states = 0
    dead = None
    max_cross = 0

    def occupancy(st):
        occ, booked = {}, {}
        for i, p in enumerate(st):
            node = routes[i][p]
            occ[node] = occ.get(node, 0) + 1
            if node[0] == "X" and policy != "greedy":     # AGV dang trong giao cat da giu cho o nut phia sau
                nxt = routes[i][p + 1]
                booked[nxt] = booked.get(nxt, 0) + 1
        return occ, booked

    def moves(st):
        occ, booked = occupancy(st)
        on_ring = sum(1 for i, p in enumerate(st) if routes[i][p][0] == "R" or
                      (routes[i][p][0] == "X" and routes[i][p + 1][0] == "R"))
        for i, p in enumerate(st):
            r = routes[i]
            if r[p][0] == "out":
                continue
            nxt = r[p + 1]
            if nxt[0] == "X":                               # xin quyen di qua giao cat
                if occ.get(nxt, 0) >= 1:
                    continue                                # loai tru (do tang thoi gian bao dam)
                after = r[p + 2]
                if policy != "greedy" and occ.get(after, 0) + booked.get(after, 0) >= _cap(layout, after):
                    continue                                # khong chan hop: phia sau phai con cho
                if policy == "admission" and after[0] == "R" and r[p][0] != "R" and on_ring >= ring_cap - 1:
                    continue                                # vao vong chi khi vong con it nhat mot cho trong
            else:
                if policy == "greedy" and occ.get(nxt, 0) >= _cap(layout, nxt):
                    continue                                # khong giu cho truoc: phai doi doan phia sau trong
            yield i, tuple(p + 1 if j == i else q_ for j, q_ in enumerate(st))

    while q:
        st = q.popleft()
        states += 1
        occ, _ = occupancy(st)
        max_cross = max(max_cross, max((c for node, c in occ.items() if node[0] == "X"), default=0))
        succ = list(moves(st))
        if not succ:
            if any(routes[i][p][0] != "out" for i, p in enumerate(st)) and dead is None:
                dead = st
            continue
        for _, ns in succ:
            if ns not in parent:
                parent[ns] = st
                q.append(ns)
    out = {"policy": policy, "agvs": n, "ring_capacity": ring_cap, "states": states, "deadlock": dead is not None,
           "mutual_exclusion": max_cross <= 1, "trace": []}
    if dead is not None and want_trace:
        path, s = [], dead
        while s is not None:
            path.append(s); s = parent[s]
        out["trace"] = [_describe(routes, st) for st in reversed(path)]
        out["stuck"] = _stuck(routes, dead, layout, policy)
    return out


NAMES = "ABCDEFGHIJ"


def _node_vn(node) -> str:
    return {"in": "chờ ở nhánh vào", "X": f"trong giao cắt X{node[-1]}", "R": f"trên đoạn vòng R{node[-1]}",
            "out": "đã ra"}[node[0]]


def _describe(routes, st) -> str:
    return "; ".join(f"{NAMES[i]} {_node_vn(routes[i][p])}" for i, p in enumerate(st) if routes[i][p][0] != "out") or "mọi xe đã ra"


def _stuck(routes, st, layout, policy) -> list[str]:
    """Giai thich vi sao tung AGV khong di duoc o trang thai be tac."""
    occ = {}
    for i, p in enumerate(st):
        occ.setdefault(routes[i][p], []).append(NAMES[i])
    lines = []
    for i, p in enumerate(st):
        r = routes[i]
        if r[p][0] == "out":
            continue
        nxt = r[p + 1]
        if nxt[0] == "X" and occ.get(nxt):
            why = f"giao cắt X{nxt[1]} đang có {', '.join(occ[nxt])}"
        elif nxt[0] == "X":
            after = r[p + 2]
            why = f"giao cắt X{nxt[1]} trống nhưng đoạn phía sau R{after[1]} đã đầy ({', '.join(occ.get(after, []))}), không được chặn hộp"
        else:
            why = f"đoạn R{nxt[1]} phía trước đã đầy ({', '.join(occ.get(nxt, []))})"
        lines.append(f"{NAMES[i]} {_node_vn(r[p])}: {why}")
    return lines


SHORT = Layout(ring=tuple((i % 4, 2) for i in range(8)), cross=(0, 2))   # 8 xe vong, moi xe qua 2 giao cat
LONG = Layout(ring=tuple((i % 4, 3) for i in range(6)), cross=(0, 2))    # 6 xe vong, moi xe qua 3 giao cat

SCENARIOS = [
    ("short", "8 AGV đi vòng, mỗi xe qua 2 giao cắt, 2 xe cắt ngang", SHORT,
     {"greedy": "deadlock", "exit": "ok", "admission": "ok"}),
    ("long", "6 AGV đi vòng, mỗi xe qua 3 giao cắt, 2 xe cắt ngang", LONG,
     {"greedy": "ok", "exit": "deadlock", "admission": "ok"}),
]
POLICY_VN = {"greedy": "Chỉ loại trừ (cấp khi giao cắt trống)", "exit": "Thêm luật không chặn hộp",
             "admission": "Không chặn hộp + giữ một chỗ trống trên vòng"}


def run_all() -> list[dict]:
    out = []
    for key, title, layout, expect in SCENARIOS:
        for policy in ("greedy", "exit", "admission"):
            r = check(layout, policy)
            r.update(scenario=key, scenario_title=title, policy_title=POLICY_VN[policy], expect=expect[policy],
                     ok=(r["deadlock"] == (expect[policy] == "deadlock")) and r["mutual_exclusion"])
            out.append(r)
    return out


def sweep(n: int = 80, seed: int = 7) -> dict:
    """Thu ba luat tren nhieu so do ngau nhien DAY XE (so AGV di vong tu bang den gap doi suc chua vong,
    moi xe qua 2 den k+1 giao cat). Do nhay: luat thieu phai lo be tac o nhieu so do."""
    import random
    rnd = random.Random(seed)
    count = {"greedy": 0, "exit": 0, "admission": 0}
    worst, bad = 0, []
    for _ in range(n):
        k = rnd.randint(2, 3)
        ring = tuple((rnd.randrange(k), rnd.randint(2, k + 1)) for _ in range(rnd.randint(k, 2 * k)))
        cross = tuple(rnd.randrange(k) for _ in range(rnd.randint(0, 1)))
        lay = Layout(n_cross=k, cap=1, ring=ring, cross=cross)
        for p in count:
            r = check(lay, p, want_trace=False)
            worst = max(worst, r["states"])
            count[p] += r["deadlock"]
            if p == "admission" and (r["deadlock"] or not r["mutual_exclusion"]):
                bad.append(str(lay))
    return {"layouts": n, "deadlocks": count, "max_states": worst, "admission_failures": bad}
