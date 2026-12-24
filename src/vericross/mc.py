"""Kiem chung mo hinh (model checking) nhieu tac nhan, thoi gian roi rac, duyet vet can.

Mo hinh: hai AGV (A, B) cung toi mot giao cat; xe nang co the xuat hien o BAT KY nhip nao (lan luot
tung chiec, khong gioi han so chiec); may chu bien cap cua so quyen di; mang khong tin cay: moi ban tin
co the tre 0..dmax nhip, bi mat, bi lap (ban tin cap quyen den hai lan) va bi dao thu tu.

He khong phu thuoc moc thoi gian tuyet doi, nen moi thoi diem duoc luu TUONG DOI so voi nhip hien tai
va so thu tu ban tin duoc luu tuong doi (moi / cu). Khong gian trang thai vi vay HUU HAN va duyet vet
can cho ket qua dung voi MOI thoi diem, khong chi trong mot chan troi thoi gian.

Kiem tra:
  * an toan: khong bao gio hai AGV cung trong giao cat; khong bao gio AGV va xe nang cung trong giao cat
  * thoi gian cho co gioi han: khi mang khong mat goi va chi co mot xe nang, khong co vong lap nao
    khien AGV cho mai; bao cao so nhip toi da den khi ca hai AGV qua giao cat.

Ba cach AGV hieu ban tin cap quyen (cua so tinh theo nhip, [dau, cuoi)):
  "vericross" : chi nhan ban tin dung so thu tu; cua so [t_recv + S, t_req + E]
  "naive"     : co kiem tra so thu tu, nhung cua so [t_req + S, t_recv + E]
  "noseq"     : cua so nhu VeriCross nhung KHONG kiem tra so thu tu

Su co thiet bi (tuy chon):
  restart  : may chu co the khoi dong lai o BAT KY nhip nao, bao nhieu lan cung duoc, va quen het quyen da cap.
             quar = so nhip may chu khong cap quyen sau khi khoi dong (0: cap ngay).
  stall    : AGV co the chet may trong giao cat, lau bao nhieu cung duoc.
  confirm  : may chu chi cap cho xe khac sau khi xe dang giu quyen bao "da ra" (hoac gui yeu cau moi, tuc la con
             o ngoai); danh sach xe chua bao ra duoc ghi xuong dia nen con nguyen sau khi khoi dong lai.

Den giao cat (forklifts="lamp", xem lamp.py): camera MU hoan toan, xe nang toi bat ky luc nao, lien tiep bao nhieu chiec
cung duoc, nhung nguoi lai chi vao khi den xanh. Den hoi may chu lien tuc, cau hoi va cau tra loi cung bi mat, tre, dao thu tu.
  lamp_rule "sent": den dem han tu luc gui cau hoi (thiet ke that); "recv": dem tu luc nhan cau tra loi (de doi chung).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
from itertools import product

APP, BRAKE, STOP, CROSS, DONE = range(5)
MODE = {APP: "đang tới", BRAKE: "đang phanh", STOP: "dừng chờ", CROSS: "TRONG GIAO CẮT", DONE: "đã qua"}
REQ, GRANT, OUT, ASK, SAY = 0, 1, 2, 3, 4   # ASK, SAY: den hoi, may chu tra loi
NOBODY = -1                      # "nguoi giu cho" gia: khoang cam cap quyen sau khi may chu khoi dong lai
DONE_AGV = (DONE, 0, None, None, None, None, 0, None)


@dataclass(frozen=True)
class Config:
    variant: str = "vericross"
    dmax: int = 2          # tre toi da mot chieu (nhip)
    loss: bool = True      # cho phep mat goi
    dup: bool = True       # cho phep ban tin cap quyen den hai lan
    forklifts: str = "many"  # "many": xe nang den lan luot, khong gioi han; "once": toi da mot chiec; "none": khong co
    slack: bool = True     # may chu chua them mot vong khu hoi khi xep xe dang dung (False: cua so sat)
    r: int = 5             # AGV gui yeu cau khi con r nhip toi giao cat
    dec: int = 3           # diem quyet dinh
    c: int = 3             # so nhip chiem giao cat khi dang chay (tu luc dung: c + 1)
    retry: int = 8         # dung cho: gui lai yeu cau moi retry nhip (phai > khu hoi toi da)
    h: int = 12            # xe nang vao giao cat h nhip sau khi camera thay (tam camera)
    p: int = 3             # so nhip xe nang chiem giao cat
    offsets: tuple = (0, 1, 2)
    n_agv: int = 2         # so AGV cung toi mot giao cat
    restart: bool = False
    quar: int = 0
    stall: bool = False
    confirm: bool = False
    lamp_max: int = 7      # loi hua dai nhat cho den (nhip)
    lamp_rule: str = "sent"
    lamp_msgs: int = 2     # so ban tin cua den cung luc tren duong truyen
    symmetry: bool = False # gop cac trang thai chi khac nhau o ten AGV (AGV giong het nhau)

    @property
    def rtt_max(self) -> int:
        return 2 * (self.dmax + 1)  # ban tin gui o nhip t den som nhat t+1, muon nhat t+1+dmax

    @property
    def eta_stop(self) -> int:
        return self.rtt_max + 1     # cua so xin tu luc dung phai du cho mot vong khu hoi


@dataclass
class Result:
    config: Config
    states: int = 0
    transitions: int = 0
    agv_agv: int = 0
    agv_fork: int = 0
    cycle: bool | None = None
    worst_ticks: int | None = None
    trace: list = field(default_factory=list)
    steps: list = field(default_factory=list)   # phan vi du co cau truc; fork: None, "gone" (da qua) hoac so nhip toi khi vao giao cat (<= 0: dang trong)
    final: str | None = None                    # "agv", "fork" hoac "cycle"

    @property
    def safe(self) -> bool:
        return self.agv_agv == 0 and self.agv_fork == 0

    def to_dict(self):
        return {"variant": self.config.variant, "loss": self.config.loss, "forklifts": self.config.forklifts,
                "edge_slack": self.config.slack, "retry": self.config.retry,
                "states": self.states, "transitions": self.transitions, "agv_agv_violations": self.agv_agv,
                "agv_forklift_violations": self.agv_fork, "safe": self.safe, "starvation_cycle": self.cycle,
                "worst_completion_ticks": self.worst_ticks, "counterexample": self.trace,
                "steps": self.steps, "final": self.final}


# AGV = (mode, dist, treq, trecv, S, E, wait, gold); thoi gian tuong doi; gold: 0 quyen moi, 1 quyen cu
def _window(cfg, a):
    mode, dist, treq, trecv, S, E, wait, gold = a
    if S is None or treq is None or trecv is None or (cfg.variant != "noseq" and gold != 0):
        return None
    return (treq + S, trecv + E) if cfg.variant == "naive" else (trecv + S, treq + E)


def _grant(cfg, eta, need, res, fa, who, lamp=0):
    """May chu (nhip hien tai = 0): cua so som nhat sau cua so cua AGV kia, sat dung nhu cau,
    va chac chan ket thuc truoc khi xe nang (da thay hoac chua thay) co the toi."""
    if cfg.confirm and any(w not in (who, NOBODY) for (_, _, w) in res):
        return None                            # con xe chua bao da ra
    s = max([lamp] + [e for (_, e, w) in res if w != who])   # lamp: den co the con xanh toi nhip nay
    # xe dang dung tinh han tu luc gui: neu phai xep sau xe kia, cua so can them mot vong khu hoi
    slack = cfg.rtt_max + 1 if (cfg.slack and need == cfg.c + 1) else 0
    e = max(eta, s + (slack if s > 0 else 0)) + need
    if cfg.forklifts == "lamp":
        return s, e                            # camera mu: chi dua vao den
    unseen = 1 + cfg.h                         # xe nang chua thay: som nhat toi o nhip 1 + h
    if fa is not None:                         # dang co xe nang trong tam camera
        if e <= fa + cfg.h:
            return s, e
        s = max(s, fa + cfg.h + cfg.p)
        e = max(eta, s + slack) + need
    return (s, e) if e <= unseen else None


def _step(cfg, st, fates, fork_now, restart=False, stalled=(), lamp_first=False):
    agvs, msgs, res, fork = [list(a) for a in st[0]], st[1], list(st[2]), st[3]
    lamp = cfg.forklifts == "lamp"
    green, inside, until = fork[1:] if lamp else (0, 0, 0)     # den con xanh, xe nang con trong, may chu nho loi hua (nhip)
    if restart:
        until = 0
        res = ([x for x in res if x[2] != NOBODY] if cfg.confirm else []) + ([(0, cfg.quar, NOBODY)] if cfg.quar else [])
    fa = fork if isinstance(fork, int) else (0 if fork_now and not lamp else None)
    kept, grants = [], []
    order = sorted(zip(msgs, fates), key=lambda x: x[0][0] != ASK) if lamp_first else zip(msgs, fates)
    for m, fate in order:
        kind, who, sd, eta, need, S, E, age = m
        if fate == "keep":
            kept.append([kind, who, sd, eta, need, S, E, age + 1])
        elif fate == "deliver":
            if kind == ASK:                                  # loi hua: khong cham cua so cua AGV nao, ke ca AGV chua bao ra
                D = min([cfg.lamp_max] + [s for (s, _, _) in res])
                if D > cfg.p:
                    until = max(until, D)
                    kept.append([SAY, NOBODY, 0, age + 1, 0, D, 0, 0])
            elif kind == SAY:                                # eta: so nhip tu luc hoi den luc may chu tra loi
                green = max(green, S - cfg.p + 1 - (eta + age + 1 if cfg.lamp_rule == "sent" else 0))
            elif kind == OUT:
                res = [x for x in res if x[2] != who]
            elif kind == REQ:
                if cfg.confirm:
                    if sd and agvs[who][0] in (CROSS, DONE):
                        continue                # may chu da nhan yeu cau moi hon: bo qua yeu cau cu
                    res = [x for x in res if x[2] != who]
                g = _grant(cfg, eta, need, res, fa, who, until)
                if g is not None:
                    res.append((g[0], g[1], who))
                    grants.append([GRANT, who, sd, 0, 0, g[0], g[1], 0])
            else:
                a = agvs[who]
                if cfg.variant != "noseq" and sd != 0:
                    continue                    # bo qua ban tin cu
                a[3], a[4], a[5], a[7] = 0, S, E, sd

    def bump(i):                                # AGV i tang so thu tu: moi ban tin cua no thanh "cu"
        for m in kept + grants:
            if m[1] == i:
                m[2] = 1
        if agvs[i][7] is not None:
            agvs[i][7] = 1

    sends = []
    for i in range(len(agvs)):
        mode, dist, treq, trecv, S, E, wait, gold = agvs[i]
        if mode == APP:
            if dist == cfg.r:
                bump(i)
                treq = 0
                trecv = S = E = gold = None
                sends.append([REQ, i, 0, cfg.r - 1, cfg.c, 0, 0, 0])
            if dist == cfg.dec:
                w = _window(cfg, (mode, dist, treq, trecv, S, E, wait, gold))
                enter = cfg.dec - 1
                if not (w and enter >= w[0] and enter + cfg.c <= w[1]):
                    mode = BRAKE
            dist -= 1
            if mode == APP and dist == 0:
                mode, dist, wait = CROSS, cfg.c, 0
            elif mode == BRAKE and dist <= 1:
                mode, wait = STOP, 0
        elif mode == BRAKE:
            dist -= 1
            if dist <= 1:
                mode, wait = STOP, 0
        elif mode == STOP:
            w = _window(cfg, (mode, dist, treq, trecv, S, E, wait, gold))
            if w and 1 >= w[0] and 1 + cfg.c + 1 <= w[1]:
                mode, dist, wait = CROSS, cfg.c + 1, -1      # vao giao cat tu nhip sau
            else:
                if wait == 0:
                    agvs[i][7] = gold
                    bump(i)
                    gold = agvs[i][7]
                    treq = 0
                    if cfg.variant != "noseq":
                        trecv = S = E = gold = None
                    sends.append([REQ, i, 0, cfg.eta_stop, cfg.c + 1, 0, 0, 0])
                wait = (wait + 1) % cfg.retry
        elif mode == CROSS:
            if wait == -1:
                wait = 0
            elif i not in stalled:
                dist -= 1
                if dist == 0:
                    mode = DONE
                    if cfg.confirm:
                        sends.append([OUT, i, 0, 0, 0, 0, 0, 0])
        agvs[i] = [mode, dist, treq, trecv, S, E, wait, gold]

    inz = [a[0] == CROSS and a[6] != -1 for a in agvs]
    fork_in = fa is not None and fa + cfg.h <= 0 < fa + cfg.h + cfg.p
    if lamp:
        inside = cfg.p if fork_now and green > 0 else inside
        fork_in = inside > 0
        if sum(m[0] >= ASK for m in kept) < cfg.lamp_msgs:
            sends.append([ASK, NOBODY, 0, 0, 0, 0, 0, 0])
    bad = "agv" if sum(inz) >= 2 else "fork" if fork_in and any(inz) else None

    # chuyen sang nhip ke tiep: moi thoi diem tru 1, bo thong tin het han
    nxt = []
    for a in agvs:
        mode, dist, treq, trecv, S, E, wait, gold = a
        if mode == DONE:
            nxt.append(DONE_AGV)
            continue
        if mode in (CROSS, BRAKE):
            treq = trecv = S = E = gold = None
        else:
            treq = None if treq is None else treq - 1
            trecv = None if trecv is None else trecv - 1
            if S is not None:
                if treq is None or trecv is None:
                    trecv = S = E = gold = None   # quyen khong gan voi yeu cau nao dang mo
                else:
                    w = (trecv + S, treq + E) if cfg.variant != "naive" else (treq + S, trecv + E)
                    if w[1] < 1:                  # cua so da qua: quyen vo dung
                        trecv = S = E = gold = None
        nxt.append((mode, dist, treq, trecv, S, E, wait, gold))
    if cfg.confirm:                                # quyen het han van giu cho toi khi xe bao ra
        res2 = tuple(sorted({(max(s - 1, 0), max(e - 1, 0), w) for (s, e, w) in res if w != NOBODY or e > 1}))
    else:
        res2 = tuple(sorted({(s - 1, e - 1, w) for (s, e, w) in res if e - 1 > 0}))
    if lamp:
        fork2 = ("L", max(green - 1, 0), max(inside - 1, 0), max(until - 1, 0))
    elif fa is None:
        fork2 = fork if fork == "X" else None
    elif fa + cfg.h + cfg.p - 1 <= 0:
        fork2 = "X" if cfg.forklifts == "once" else None
    else:
        fork2 = fa - 1
    base = [tuple(m) for m in kept + sends]
    variants = [[]]
    for g in grants:
        g = tuple(g)
        variants = [v + [g] for v in variants] + ([v + [g, g] for v in variants] if cfg.dup else [])
    agv_t = tuple(nxt)
    out = [((agv_t, tuple(sorted(base + v)), res2, fork2), bad) for v in variants]
    return [(_canon(st_), b) for st_, b in out] if cfg.symmetry else out


def _key(x):
    return tuple(-1 if v is None else v for v in x)


def _canon(st):
    """Doi ten AGV de trang thai co dang chuan (AGV giong het nhau nen hai trang thai chi khac ten la mot)."""
    agvs, msgs, res, fork = st
    order = sorted(range(len(agvs)), key=lambda i: (_key(agvs[i]), tuple(sorted(_key(m[:1] + m[2:]) for m in msgs if m[1] == i)),
                                                    tuple(sorted((s, e) for s, e, w in res if w == i))))
    new = {old: k for k, old in enumerate(order)} | {NOBODY: NOBODY}
    agvs2 = tuple(agvs[i] for i in order)
    msgs2 = tuple(sorted((m[0], new[m[1]]) + m[2:] for m in msgs))
    res2 = tuple(sorted((s, e, new[w]) for s, e, w in res))
    return (agvs2, msgs2, res2, fork)


def _successors(cfg, st):
    msgs, fork = st[1], st[3]
    opts = []
    for m in msgs:
        o = ["deliver"]
        if m[7] < cfg.dmax:
            o.append("keep")
        if cfg.loss:
            o.append("lose")
        opts.append(o)
    forks = [True, False] if cfg.forklifts == "lamp" or (fork is None and cfg.forklifts != "none") else [False]
    kinds = {m[0] for m in msgs}
    firsts = [False, True] if ASK in kinds and REQ in kinds else [False]     # may chu xu ly cau hoi cua den truoc hay sau
    boots = [False, True] if cfg.restart else [False]
    inside = [i for i, a in enumerate(st[0]) if a[0] == CROSS and a[6] != -1] if cfg.stall else []
    stalls = [tuple(i for i, b in zip(inside, bits) if b) for bits in product((0, 1), repeat=len(inside))]
    for fates in product(*opts):
        for f in forks:
            for b in boots:
                for x in stalls:
                    for lf in firsts:
                        yield from _step(cfg, st, fates, f, b, x, lf)


def _initial(cfg):
    new = lambda off: (APP, cfg.r + off, None, None, None, None, 0, None)
    fork = ("L", 0, 0, 0) if cfg.forklifts == "lamp" else None
    out = [(tuple(new(o) for o in offs), (), (), fork) for offs in product(cfg.offsets, repeat=cfg.n_agv)]
    return sorted({_canon(s) for s in out}) if cfg.symmetry else out


def _done(st):
    return all(a == DONE_AGV for a in st[0])


def check(cfg: Config = Config(), want_trace: bool = True, liveness: bool = False) -> Result:
    R = Result(cfg)
    init = _initial(cfg)
    parent = {s: None for s in init}
    succ = {} if liveness else None
    q = deque(init)
    while q:
        st = q.popleft()
        R.states += 1
        if _done(st):
            if liveness:
                succ[st] = ()
            continue
        out = set()
        for ns, bad in _successors(cfg, st):
            R.transitions += 1
            if bad:
                if bad == "agv":
                    R.agv_agv += 1
                else:
                    R.agv_fork += 1
                if want_trace and not R.trace:
                    path = _concrete(cfg, _path(parent, st))
                    R.trace = _trace_path(cfg, path, bad)
                    R.steps = [_snapshot(cfg, x) for x in path]
                    R.final = bad
                continue
            out.add(ns)
            if ns not in parent:
                parent[ns] = st if want_trace else None
                q.append(ns)
        if liveness:
            succ[st] = tuple(sorted(out, key=repr))  # thu tu co dinh: phan vi du lap lai duoc giua cac lan chay
    if liveness:
        cyc, R.worst_ticks = _longest(succ, init)
        R.cycle = bool(cyc)
        if cyc:
            R.trace = _cycle_text(cfg, cyc)
            R.steps = [_snapshot(cfg, x) for x in cyc + cyc[:1]]
            R.final = "cycle"
    return R


def _longest(succ, init):
    """Tim vong lap (= co the cho mai) va duong dai nhat toi trang thai ca hai AGV da qua."""
    GREY, BLACK = 1, 2
    color, depth = {}, {}
    for root in init:
        if color.get(root) == BLACK:
            continue
        stack = [(root, iter(succ[root]))]
        color[root] = GREY
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                stack.pop()
                color[node] = BLACK
                depth[node] = 0 if not succ[node] else 1 + max(depth[s] for s in succ[node])
                continue
            c = color.get(nxt)
            if c == GREY:
                nodes = [n for n, _ in stack]
                return nodes[nodes.index(nxt):], None
            if c is None:
                color[nxt] = GREY
                stack.append((nxt, iter(succ[nxt])))
    return False, max(depth[r] for r in init)


def _path(parent, last):
    path, s = [], last
    while s is not None:
        path.append(s)
        s = parent.get(s)
    return path[::-1]


def _snapshot(cfg, st) -> dict:
    """Mot trang thai duoi dang dict, moi thoi diem tinh tuong doi so voi nhip hien tai."""
    agvs, msgs, res, fork = st
    out = {"agv": [], "msgs": [], "res": [list(x) for x in res],
           "fork": None if fork is None else {"lamp": fork[1] > 0, "inside": fork[2] > 0} if isinstance(fork, tuple) else
           ("gone" if fork == "X" else fork + cfg.h)}
    for i, a in enumerate(agvs):
        w = _window(cfg, a)
        out["agv"].append({"id": "ABC"[i], "mode": ["approach", "brake", "stop", "cross", "done"][a[0]],
                           "label": MODE[a[0]], "dist": a[1], "window": list(w) if w else None})
    for m in msgs:
        out["msgs"].append({"kind": ("req", "grant", "out", "ask", "say")[m[0]], "who": "L" if m[1] == NOBODY else "ABC"[m[1]], "stale": bool(m[2])})
    return out


def _concrete(cfg, path):
    """Khi gop doi xung, ten AGV co the doi giua hai trang thai lien tiep. Dung lai duong di voi ten co dinh:
    tu trang thai cu the hien tai, chon buoc ke tiep co dang chuan trung voi trang thai tiep theo tren duong."""
    if not cfg.symmetry or not path:
        return path
    raw = replace(cfg, symmetry=False)
    out = [path[0]]
    for target in path[1:]:
        nxt = next((ns for ns, bad in _successors(raw, out[-1]) if bad is None and _canon(ns) == target), None)
        if nxt is None:                       # khong dung lai duoc (khong nen xay ra): tra ve duong goc
            return path
        out.append(nxt)
    return out


def _msg_vn(m):
    if m[1] == NOBODY:
        return "đèn hỏi" if m[0] == ASK else "hứa cho đèn"
    return ("yêu cầu", "cấp quyền" + (" CŨ" if m[2] else ""), "đã ra")[m[0]] + f" {'ABC'[m[1]]}"


def _trace(cfg, parent, last, bad):
    return _trace_path(cfg, _concrete(cfg, _path(parent, last)), bad)


def _trace_path(cfg, path, bad):
    lines = []
    for k, (agvs, msgs, res, fork) in enumerate(path):
        def agv(i, a):
            w = _window(cfg, a)
            return f"{'ABC'[i]} {MODE[a[0]]}" + (f" (giữ quyền, cửa sổ [{w[0]:+d}, {w[1]:+d}) nhịp)" if w else "")
        fly = ", ".join(_msg_vn(m) for m in msgs) or "không"
        ftxt = f" | xe nâng vào giao cắt sau {fork + cfg.h} nhịp" if isinstance(fork, int) else ""
        if isinstance(fork, tuple):
            ftxt = f" | đèn {'XANH' if fork[1] else 'đỏ'}{', xe nâng đang ở trong' if fork[2] else ''}"
        lines.append(f"nhịp {k:>2}: " + "; ".join(agv(i, a) for i, a in enumerate(agvs)) + f" | đang truyền: {fly}{ftxt}")
    lines.append(f"nhịp {len(path):>2}: " + ("HAI AGV CÙNG TRONG GIAO CẮT" if bad == "agv" else "AGV VÀ XE NÂNG CÙNG TRONG GIAO CẮT"))
    return lines


def _cycle_text(cfg, cyc):
    lines = []
    for k, (agvs, msgs, res, fork) in enumerate(cyc + cyc[:1]):
        fly = ", ".join(_msg_vn(m) for m in msgs) or "không"
        lines.append(f"bước {k:>2}: " + "; ".join(f"{'ABC'[i]} {MODE[a[0]]}" for i, a in enumerate(agvs)) + f" | đang truyền: {fly}")
    lines.append("=> quay lại trạng thái ban đầu của vòng: AGV có thể chờ mãi")
    return lines


SUITE = [
    # (khoa, mo ta, cau hinh, kiem tra thoi gian cho?, ky vong)
    ("safe_generous", "VeriCross, máy chủ chừa khoảng khứ hồi: an toàn", Config("vericross"), False, "safe"),
    ("safe_tight", "VeriCross, máy chủ cấp cửa sổ sát: vẫn an toàn", Config("vericross", slack=False), False, "safe"),
    ("naive_tight", "Ngây thơ (bắt đầu từ lúc gửi, kết thúc từ lúc nhận), cửa sổ sát", Config("naive", slack=False), False, "unsafe"),
    ("noseq", "Không kiểm tra số thứ tự bản tin", Config("noseq"), False, "unsafe"),
    ("live_ok", "Không mất gói, một xe nâng: không có vòng chờ mãi", Config("vericross", loss=False, forklifts="once"), True, "live"),
    ("live_short_retry", "Chu kỳ gửi lại 3 nhịp < khứ hồi 6 nhịp: có vòng chờ mãi", Config("vericross", loss=False, forklifts="once", retry=3), True, "starve"),
    ("safe3", "Ba AGV, VeriCross, trễ tối đa 1 nhịp, mất và lặp gói: an toàn",
     Config("vericross", n_agv=3, dmax=1, symmetry=True), False, "safe"),
    ("live3", "Ba AGV, không mất gói, một xe nâng: không có vòng chờ mãi",
     Config("vericross", n_agv=3, dmax=1, loss=False, forklifts="once", symmetry=True), True, "live"),
    # su co thiet bi: moi loi co mot cau hinh "chua va" (phai lo phan vi du) va mot cau hinh "da va"
    ("restart_raw", "Máy chủ khởi động lại rồi cấp quyền ngay: có va chạm",
     Config("vericross", dmax=1, restart=True, symmetry=True), False, "unsafe"),
    ("restart_quar", "Máy chủ khởi động lại, chờ hết tầm quyền cũ mới cấp: an toàn",
     Config("vericross", dmax=1, restart=True, quar=13, symmetry=True), False, "safe"),
    ("stall_raw", "AGV chết máy trong giao cắt, quyền tự hết hạn: có va chạm",
     Config("vericross", dmax=1, stall=True, forklifts="none", symmetry=True), False, "unsafe"),
    ("stall_confirm", "AGV chết máy, máy chủ chờ báo đã ra; kèm khởi động lại: an toàn",
     Config("vericross", dmax=1, stall=True, restart=True, quar=13, confirm=True, forklifts="none", symmetry=True), False, "safe"),
    ("confirm_forks", "Chờ báo đã ra, có xe nâng, máy chủ khởi động lại: an toàn",
     Config("vericross", dmax=1, restart=True, quar=13, confirm=True, symmetry=True), False, "safe"),
    ("confirm_live", "Chờ báo đã ra, không mất gói, một xe nâng: không có vòng chờ mãi",
     Config("vericross", dmax=1, loss=False, forklifts="once", confirm=True, symmetry=True), True, "live"),
    # den giao cat: camera mu, xe nang chi dua vao den
    ("lamp", "Đèn giao cắt, camera mù, AGV chết máy, máy chủ khởi động lại: an toàn",
     Config("vericross", dmax=1, n_agv=1, stall=True, restart=True, quar=13, confirm=True, forklifts="lamp"), False, "safe"),
    ("lamp_recv", "Đèn đếm hạn từ lúc nhận câu trả lời: có va chạm",
     Config("vericross", dmax=1, n_agv=1, confirm=True, forklifts="lamp", lamp_rule="recv"), False, "unsafe"),
    ("lamp_noconfirm", "Có đèn nhưng máy chủ không chờ báo đã ra, AGV chết máy: có va chạm",
     Config("vericross", dmax=1, n_agv=1, stall=True, forklifts="lamp"), False, "unsafe"),
]

# Cau hinh lon hon, chay bang `vericross mc --all`
EXTENDED = [
    ("lamp2", "Đèn giao cắt, hai AGV, camera mù, AGV chết máy, máy chủ khởi động lại: an toàn",
     Config("vericross", dmax=1, n_agv=2, stall=True, restart=True, quar=13, confirm=True, forklifts="lamp", lamp_msgs=1, symmetry=True), False, "safe"),
    ("safe3_tight", "Ba AGV, VeriCross, máy chủ cấp cửa sổ sát: an toàn",
     Config("vericross", n_agv=3, dmax=1, slack=False, symmetry=True), False, "safe"),
    ("naive3_tight", "Ba AGV, thiết kế ngây thơ, cửa sổ sát: có vi phạm",
     Config("naive", n_agv=3, dmax=1, slack=False, offsets=(0, 1), symmetry=True), False, "unsafe"),
]


def run_suite(keys=None, extended: bool = False) -> dict:
    out = {}
    for key, title, cfg, live, expect in SUITE + (EXTENDED if extended or keys else []):
        if keys and key not in keys:
            continue
        r = check(cfg, liveness=live)
        got = ("starve" if r.cycle else "live") if live else ("safe" if r.safe else "unsafe")
        out[key] = {"title": title, "expect": expect, "got": got, "ok": got == expect, "result": r}
    return out
