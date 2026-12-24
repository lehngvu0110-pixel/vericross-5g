"""Bo giam sat quyen di phia AGV: cai dat tham chieu dung ba quy tac da chung minh.

    1. Tinh han tu luc GUI yeu cau (Dinh ly 1).
    2. Bu lech dong ho: bat dau x (1 + rho), ket thuc x (1 - rho) (Dinh ly 3).
    3. Chi nhan ban tin dung so thu tu cua yeu cau dang mo (Dinh ly 4).
    Cua so: bat dau tu luc NHAN, ket thuc tu luc GUI (Dinh ly 5).

Thoi gian la dong ho cuc bo cua AGV (giay, vi du time.monotonic()). Ban C tuong duong: c/vericross_lease.h
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Grant:
    seq: int
    start: float      # S: tinh tu luc may chu cap (giay)
    end: float        # E: tinh tu luc may chu cap (giay)


class LeaseMonitor:
    def __init__(self, rho: float = 0.05):
        if not 0 <= rho < 1:
            raise ValueError("rho phai trong [0, 1)")
        self.rho = rho
        self.seq = 0
        self.t_req: float | None = None
        self.t_recv: float | None = None
        self.grant: Grant | None = None

    def request(self, now: float) -> int:
        """Goi khi gui yeu cau. Tra ve so thu tu de gan vao ban tin."""
        self.seq += 1
        self.t_req, self.t_recv, self.grant = now, None, None
        return self.seq

    def on_grant(self, g: Grant, now: float) -> bool:
        """Goi khi nhan ban tin cap quyen. Tra ve True neu chap nhan."""
        if self.t_req is None or g.seq != self.seq or g.end <= g.start:
            return False                      # ban tin cu, lap hoac sai
        if self.grant is not None:
            return False                      # da co quyen cho yeu cau nay: bo qua ban lap
        self.grant, self.t_recv = g, now
        return True

    def window(self) -> tuple[float, float] | None:
        """Cua so an toan theo dong ho cuc bo: [t_recv + (1+rho)S, t_req + (1-rho)E]."""
        if self.grant is None:
            return None
        lo = self.t_recv + (1 + self.rho) * self.grant.start
        hi = self.t_req + (1 - self.rho) * self.grant.end
        return (lo, hi) if hi > lo else None

    def may_cross(self, enter: float, exit_: float) -> bool:
        """AGV du dinh o trong giao cat tu enter den exit_ (dong ho cuc bo). Chi True khi nam tron trong cua so."""
        w = self.window()
        return w is not None and w[0] <= enter <= exit_ <= w[1]

    def revoke(self):
        """Huy quyen (vi du khi gap su co hoac het han)."""
        self.grant = None


class DriftGuard:
    """Giam sat gia dinh lech dong ho luc chay (Dinh ly 3 can |eps| <= rho).

    Moi lan AGV gui ban tin (dong ho cuc bo q) va nhan tra loi mang dau thoi gian may chu T (dong ho cuc bo r),
    su kien may chu gan dau T xay ra trong [q, r] theo dong ho AGV. Voi hai quan sat i < j va dong ho AGV chay
    (1 + eps) lan dong ho may chu:
        (q_j - r_i) / (T_j - T_i)  <=  1 + eps  <=  (r_j - q_i) / (T_j - T_i)
    Day la khoang CHAC CHAN (khong phai uoc luong thong ke), chi gia dinh eps khong doi tren khoang do.
    Khi ca khoang nam ngoai [1 - rho, 1 + rho] thi gia dinh da bi vi pham, co bang chung.
    """

    def __init__(self, rho: float, min_baseline: float = 5.0):
        self.rho, self.min_baseline = rho, min_baseline
        self.first: tuple[float, float, float] | None = None
        self.lo, self.hi = 0.0, float("inf")
        self.samples = 0
        self.boot = None

    def server(self, boot):
        """May chu khoi dong lai thi dong ho cua no bat dau lai: bo moc cu, giu cac can da chung minh."""
        if boot != self.boot:
            self.boot, self.first = boot, None

    def add(self, q: float, r: float, T: float):
        """q: luc gui (dong ho AGV), r: luc nhan (dong ho AGV), T: dau thoi gian may chu trong ban tin tra loi."""
        if r < q:
            return
        self.samples += 1
        if self.first is None:
            self.first = (q, r, T); return
        q0, r0, T0 = self.first
        dT = T - T0
        if dT < self.min_baseline:
            return
        self.lo = max(self.lo, (q - r0) / dT)       # giao cac khoang: cang nhieu quan sat cang chat
        self.hi = min(self.hi, (r - q0) / dT)

    @property
    def known(self) -> bool:
        return self.hi < float("inf")

    @property
    def interval(self) -> tuple[float, float] | None:
        """Khoang chac chan chua eps."""
        return (self.lo - 1, self.hi - 1) if self.known else None

    @property
    def violated(self) -> bool:
        return self.known and (self.lo > 1 + self.rho or self.hi < 1 - self.rho)

    @property
    def proven_bound(self) -> float | None:
        """Can tren chac chan cua |eps| (dung de nang rho khi gia dinh ban dau sai)."""
        return max(self.hi - 1, 1 - self.lo) if self.known else None
