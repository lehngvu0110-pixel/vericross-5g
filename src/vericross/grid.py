"""Chong be tac cho MOI so do kho (luoi nhieu vong long nhau), khong chi mot vong.

Luat "giu mot cho trong tren vong" (deadlock.py) chi dung cho mot vong mot chieu. Kho that la luoi: nhieu duong
mot chieu cat nhau, tao ra nhieu chu trinh chong len nhau. File nay:

  * sinh luoi k x k giao cat, hang chan chay sang dong, hang le sang tay, cot chan xuong nam, cot le len bac;
    doan giua hai giao cat chua `seg_cap` xe; xe vao tu nhanh rieng, di mot lo trinh don (khong lap nut) roi ra;
  * kiem chung vet can moi thu tu di chuyen voi bon luat cap quyen:
      "greedy"  : chi loai tru tren giao cat (con cho la cho di);
      "exit"    : them luat khong chan hop (chi vao giao cat khi doan phia sau con cho, va giu cho do);
      "banker"  : may chu bien biet lo trinh cua moi xe va chi cho mot buoc di chuyen khi trang thai SAU buoc
                  do van "an toan": ton tai mot thu tu de tung xe, lan luot mot minh, chay het lo trinh ra ngoai
                  (y tuong thuat toan Banker cua Dijkstra);
      "banker_exit": ca hai.

Menh de 7 (ghi chu ky thuat, muc 7): voi luat "banker", moi so do va moi lo trinh don, khong co be tac.
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass

NAMES = "ABCDEFGHIJKLMNOP"


@dataclass(frozen=True)
class Grid:
    k: int = 3
    seg_cap: int = 1
    routes_xy: tuple = ()          # moi xe: day giao cat (hang, cot) lien ke theo dung chieu duong

    def step_ok(self, a, b) -> bool:
        (r1, c1), (r2, c2) = a, b
        if r1 == r2 and abs(c1 - c2) == 1:
            return (c2 - c1) == (1 if r1 % 2 == 0 else -1)
        if c1 == c2 and abs(r1 - r2) == 1:
            return (r2 - r1) == (1 if c1 % 2 == 0 else -1)
        return False

    def routes(self) -> list[tuple]:
        out = []
        for i, path in enumerate(self.routes_xy):
            assert all(self.step_ok(a, b) for a, b in zip(path, path[1:])), f"lo trinh {i} sai chieu duong"
            r = [("in", i), ("X",) + tuple(path[0])]
            for a, b in zip(path, path[1:]):
                r += [("S",) + tuple(a) + tuple(b), ("X",) + tuple(b)]
            out.append(tuple(r + [("out",)]))
        return out

    def cap(self, node) -> float:
        return {"X": 1, "S": self.seg_cap, "in": 1}.get(node[0], float("inf"))


def random_grid(rnd: random.Random, k: int = 3, n_agv: int = 6, max_hops: int = 4, seg_cap: int = 1) -> Grid:
    g = Grid(k, seg_cap)
    routes = []
    while len(routes) < n_agv:
        cur = (rnd.randrange(k), rnd.randrange(k))
        path = [cur]
        for _ in range(rnd.randint(1, max_hops)):
            nxt = [(cur[0] + dr, cur[1] + dc) for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0))]
            nxt = [p for p in nxt if 0 <= p[0] < k and 0 <= p[1] < k and g.step_ok(cur, p) and p not in path]
            if not nxt:
                break
            cur = rnd.choice(nxt)
            path.append(cur)
        routes.append(tuple(path))
    return Grid(k, seg_cap, tuple(routes))


# Hai chu trinh co huong trong luoi 3 x 3, chung nhau giao cat (1,1)
CYCLE_A = ((0, 1), (0, 2), (1, 2), (1, 1))
CYCLE_B = ((1, 1), (1, 0), (2, 0), (2, 1))


def _around(cycle, start, hops):
    return tuple(cycle[(start + h) % len(cycle)] for h in range(hops + 1))


def cycle_grid(rnd: random.Random, n_agv: int | None = None) -> Grid:
    """Luoi 3 x 3 voi xe chay quanh hai chu trinh chong nhau (noi de sinh be tac nhat), co the them xe cat ngang."""
    n_agv = n_agv or rnd.randint(4, 6)
    routes = []
    for _ in range(n_agv):
        roll = rnd.random()
        if roll < 0.45:
            routes.append(_around(CYCLE_A, rnd.randrange(4), rnd.randint(2, 3)))
        elif roll < 0.9:
            routes.append(_around(CYCLE_B, rnd.randrange(4), rnd.randint(2, 3)))
        else:                                              # xe cat ngang qua giao cat chung
            routes.append(((1, 2), (1, 1), (1, 0)))
    return Grid(3, 1, tuple(routes))


# Kich ban dat ten
LOOP_DENSE = Grid(3, 1, tuple(_around(CYCLE_A, s % 4, 2) for s in range(8)))           # 8 xe, moi xe 2 doan quanh vong A
LOOP_LONG = Grid(3, 1, tuple(_around(CYCLE_A, s, 3) for s in range(4)))                 # 4 xe, moi xe 3 doan quanh vong A
TWO_LOOPS = Grid(3, 1, tuple(_around(CYCLE_A, s, 3) for s in (0, 1, 2)) +
                 tuple(_around(CYCLE_B, s, 3) for s in (0, 1, 2)))                        # 6 xe tren hai vong chung giao cat (1,1)


def _safe(routes, cap, st, occ) -> bool:
    """Ton tai thu tu de tung xe, lan luot mot minh, chay het lo trinh (cac xe khac dung yen)?
    Bot mot xe ra chi giai phong cho, nen chon tham lam bat ky xe nao chay duoc la du (ket qua khong doi)."""
    occ = dict(occ)
    left = [i for i, p in enumerate(st) if routes[i][p][0] != "out"]
    while left:
        moved = False
        for i in list(left):
            r, p = routes[i], st[i]
            if all(occ.get(m, 0) < cap(m) for m in r[p + 1:-1]):
                occ[r[p]] -= 1
                left.remove(i)
                moved = True
        if not moved:
            return False
    return True


def _safe_plus(routes, cap, st, occ, memo: dict) -> bool:
    """Banker+: an toan khi va chi khi co BAT KY chuoi di chuyen hop le nao dua moi xe ra het (duoc di xen ke).
    Tim het, khong gioi han, co nho ket qua trong `memo` (ban chay that co ngan sach thi luu chuoi: live_grid.py)."""
    if st in memo:
        return memo[st]
    seen, stack, ok = {st}, [st], False
    while stack:
        cur = stack.pop()
        if memo.get(cur):
            ok = True; break
        o = {}
        for i, p in enumerate(cur):
            o[routes[i][p]] = o.get(routes[i][p], 0) + 1
        if _safe(routes, cap, cur, o):
            ok = True; break
        for i, p in enumerate(cur):
            r = routes[i]
            if r[p][0] != "out" and o.get(r[p + 1], 0) < cap(r[p + 1]):
                ns = tuple(p + 1 if j == i else x for j, x in enumerate(cur))
                if ns not in seen and memo.get(ns) is not False:
                    seen.add(ns); stack.append(ns)
    if ok:
        memo[st] = True
    else:
        memo.update((x, False) for x in seen)
    return ok


def check(grid: Grid, policy: str = "banker", want_trace: bool = True, limit: int = 3_000_000) -> dict:
    routes, cap = grid.routes(), grid.cap
    use_exit = policy in ("exit", "banker_exit")
    use_bank = policy in ("banker", "banker_exit", "banker_plus")
    memo: dict = {}
    safe_fn = (lambda *x: _safe_plus(*x, memo)) if policy == "banker_plus" else _safe
    init = tuple(0 for _ in routes)
    parent = {init: None}
    q = deque([init])
    states, dead, max_x, over = 0, None, 0, False

    def occupancy(st):
        occ, booked = {}, {}
        for i, p in enumerate(st):
            node = routes[i][p]
            occ[node] = occ.get(node, 0) + 1
            if use_exit and node[0] == "X":
                nxt = routes[i][p + 1]
                booked[nxt] = booked.get(nxt, 0) + 1
        return occ, booked

    def moves(st):
        occ, booked = occupancy(st)
        for i, p in enumerate(st):
            r = routes[i]
            if r[p][0] == "out":
                continue
            nxt = r[p + 1]
            if nxt[0] == "X":
                if occ.get(nxt, 0) >= 1:
                    continue
                if use_exit:
                    after = r[p + 2]
                    if occ.get(after, 0) + booked.get(after, 0) >= cap(after):
                        continue
            elif not (use_exit and r[p][0] == "X"):         # cho phia sau da duoc giu thi khong can xet lai
                if occ.get(nxt, 0) >= cap(nxt):
                    continue
            ns = tuple(p + 1 if j == i else x for j, x in enumerate(st))
            if use_bank:
                o2 = dict(occ)
                o2[r[p]] -= 1
                o2[nxt] = o2.get(nxt, 0) + 1
                if not safe_fn(routes, cap, ns, o2):
                    continue
            yield ns

    while q:
        st = q.popleft()
        states += 1
        if states > limit:
            over = True
            break
        occ, _ = occupancy(st)
        max_x = max(max_x, max((c for n, c in occ.items() if n[0] == "X"), default=0))
        succ = list(moves(st))
        if not succ:
            if any(routes[i][p][0] != "out" for i, p in enumerate(st)) and dead is None:
                dead = st
            continue
        for ns in succ:
            if ns not in parent:
                parent[ns] = st
                q.append(ns)
    out = {"policy": policy, "agvs": len(routes), "states": states, "deadlock": dead is not None,
           "mutual_exclusion": max_x <= 1, "complete": not over, "trace": []}
    if dead is not None and want_trace:
        path, s = [], dead
        while s is not None:
            path.append(s); s = parent[s]
        out["trace"] = [_describe(routes, x) for x in reversed(path)]
    return out


def _node_vn(node) -> str:
    if node[0] == "in":
        return "chờ ở nhánh vào"
    if node[0] == "X":
        return f"trong giao cắt ({node[1]},{node[2]})"
    if node[0] == "S":
        return f"trên đoạn ({node[1]},{node[2]})→({node[3]},{node[4]})"
    return "đã ra"


def _describe(routes, st) -> str:
    return "; ".join(f"{NAMES[i]} {_node_vn(routes[i][p])}" for i, p in enumerate(st) if routes[i][p][0] != "out") or "mọi xe đã ra"


POLICIES = ("greedy", "exit", "banker", "banker_exit", "banker_plus")
POLICY_VN = {"greedy": "Chỉ loại trừ", "exit": "Không chặn hộp", "banker": "Banker (còn thứ tự để mọi xe ra)",
             "banker_exit": "Banker + không chặn hộp", "banker_plus": "Banker+ (cho phép xen kẽ)"}


def sweep(n: int = 40, seed: int = 11, policies: tuple = ("greedy", "exit", "banker", "banker_exit")) -> dict:
    """Quet nhieu luoi ngau nhien (xe chay quanh hai chu trinh chong nhau); dem so luoi be tac theo tung luat."""
    rnd = random.Random(seed)
    count = {p: 0 for p in policies}
    worst, failures, incomplete = 0, [], 0
    for _ in range(n):
        g = cycle_grid(rnd)
        for p in policies:
            r = check(g, p, want_trace=False)
            worst = max(worst, r["states"])
            incomplete += not r["complete"]
            count[p] += r["deadlock"]
            if p.startswith("banker") and (r["deadlock"] or not r["mutual_exclusion"]):
                failures.append((p, g.routes_xy))
    return {"grids": n, "deadlocks": count, "max_states": worst, "banker_failures": failures, "incomplete": incomplete}
