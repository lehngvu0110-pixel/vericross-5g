"""Khoi camera: tu khung hinh ra "som nhat bao gio co vat vao giao cat", dua thang cho may chu bien.

    khung hinh -> PresenceDetector -> khoang cach tren mat san (m) -> CameraGate.limit(t) -> Edge

Hai nguyen tac de loi cua camera khong thanh loi an toan:
  1. Khong tin van toc do duoc. Chi dung toc do toi da cho phep trong kho v_max:
         som_nhat = t_khung + max(0, d - sai_so) / v_max ;  khong thay gi: (tam_nhin - sai_so) / v_max.
     May chu chi cap cua so ket thuc truoc moc do, nen dung voi moi cach di chuyen khong nhanh hon v_max.
  2. Nghi ngo thi khong cap quyen: mat hinh, hinh dung, bi che, qua toi, khung hinh cu deu dong cong.

Bo phat hien so voi nen da hoc luc duong trong (khong can GPU, khong can mo hinh da huan luyen). No thay
"co vat gi do", khong phan loai nguoi hay xe nang: voi an toan thi vat nao cung phai nhuong. Lop khac (YOLO...)
thay duoc, chi can ham __call__(frame) -> (danh sach khoang cach, trang thai). DualDetector ghep them mang YOLOX.
Gioi han: vat gan nhu cung mau voi san co the bi bo sot; phai do lai tai hien truong.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import numpy as np

try:
    import cv2
except ImportError:                                   # pragma: no cover
    cv2 = None


def _need_cv2():
    if cv2 is None:
        raise SystemExit("Cần OpenCV: pip install 'vericross[camera]'")


@dataclass
class Calib:
    """4 diem tren anh (pixel) ung voi 4 diem tren san (m). Truc y cua san: khoang cach toi mep giao cat, doc loi di."""
    image: list
    ground: list
    range_m: float = 14.0        # tam nhin da kiem tra: vat o gan hon muc nay phai duoc thay
    cross_m: float = 4.0         # giao cat nam o -cross_m <= y <= 0; camera phai nhin thay het vung nay
    half_width: float = 1.7      # nua be rong loi di (m): ngoai do la ke hang, bo qua
    v_max: float = 2.0           # m/s, toc do toi da cho phep
    err_m: float = 0.4           # sai so khoang cach cong them
    err_rel: float = 0.04        # va theo ti le khoang cach
    width: int = 0               # be rong anh luc hieu chuan (px); khac thi co lai truoc khi dung; 0: khong co
    delay: float = 0.15          # tuoi toi da cua khung hinh luc doc duoc (bo dem camera, duong truyen), giay

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            return cls(**json.load(f))

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)

    @property
    def H(self):
        _need_cv2()
        return cv2.getPerspectiveTransform(np.float32(self.image), np.float32(self.ground))


class PresenceDetector:
    """So voi nen da hoc khi duong trong. Tra ve khoang cach (m) cua tung vat va trang thai camera."""

    def __init__(self, calib: Calib, learn: int = 25, k_sigma: float = 5.0, min_delta: float = 14.0,
                 tol: int = 1, max_move: float = 0.02):
        _need_cv2()
        self.c, self.learn, self.k, self.min_delta = calib, learn, k_sigma, min_delta
        self.H, self.buf, self.bg, self.sig, self.mask = calib.H, [], None, None, None
        self.prev, self.same, self.quiet = None, 0, 0
        self.tol, self.max_move, self.moved = tol, max_move, 0.0
        self.boxes: list = []
        self.M = None                                          # phep dich khung hinh hien tai so voi nen

    def _roi(self, shape):
        """Vung anh ma mot vat cao toi 2,3 m dung trong loi di co the chiem: chan nam trong loi di."""
        h, w = shape
        inv = np.linalg.inv(self.H)
        hw, r, b = self.c.half_width, self.c.range_m + 2, -self.c.cross_m
        p = cv2.perspectiveTransform(np.float32([[[-hw, b], [hw, b], [hw, r], [-hw, r]]]), inv)[0]
        m = np.zeros((h, w), np.uint8)
        cv2.fillConvexPoly(m, cv2.convexHull(p.astype(np.int32)), 255)
        return m

    def _anchor(self):
        """Chon cac diem moc tren nen de do camera xe dich."""
        self.gray0 = cv2.cvtColor(self.bg.astype(np.uint8), cv2.COLOR_BGR2GRAY)
        self.pts = cv2.goodFeaturesToTrack(self.gray0, 200, 0.01, 12)

    def _align(self, g):
        """Dua khung hinh ve dung vi tri cua nen (camera rung, gia do lun, chong rung dien tu).
        Tra ve (anh da khop, do xe dich px). Qua it diem moc khop thi giu nguyen anh: chi lam tang bao dong gia."""
        self.M = None
        if self.pts is None or len(self.pts) < 12:
            return g, 0.0
        q, ok, _ = cv2.calcOpticalFlowPyrLK(self.gray0, cv2.cvtColor(g.astype(np.uint8), cv2.COLOR_BGR2GRAY), self.pts, None, winSize=(21, 21), maxLevel=3)
        ok = ok.ravel() == 1
        if ok.sum() < 12:
            return g, 0.0
        M, inl = cv2.estimateAffinePartial2D(self.pts[ok], q[ok], ransacReprojThreshold=1.0)
        if M is None or inl.sum() < max(10, 0.3 * len(self.pts)):
            return g, 0.0
        self.M = M
        h, w = g.shape[:2]
        c = np.float32([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]])
        move = float(np.linalg.norm(c @ M.T - c[:, :2], axis=1).max())
        return cv2.warpAffine(g, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE), move

    def _refresh(self):
        k = np.ones((2 * self.tol + 1,) * 2, np.uint8)                     # du 1 px sai lech con lai khong bien van san thanh vat
        self.hi, self.lo = cv2.dilate(self.bg, k), cv2.erode(self.bg, k)
        self.bg_s = np.maximum(self.bg[self.sample], 1)
        self.thr = np.maximum(self.min_delta * min(1.0, float(self.bg_s.mean()) / 110), self.k * self.sig).astype(np.float32)

    def __call__(self, frame):
        g = cv2.GaussianBlur(frame if frame.ndim == 3 else cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR), (5, 5), 0).astype(np.float32)
        self.boxes = []
        self.same = self.same + 1 if self.prev is not None and np.array_equal(g, self.prev) else 0
        self.prev = g
        mu, sd = cv2.meanStdDev(g)
        if mu.mean() < 12 or sd.mean() < 6:
            return [], "bị che hoặc quá tối"
        if self.same >= 5:
            return [], "hình đứng yên"
        if self.bg is None:
            self.buf.append(g)
            if len(self.buf) < self.learn:
                return [], "đang học nền"
            st = np.stack(self.buf)
            self.bg, self.sig, self.buf = np.median(st, 0).astype(np.float32), (st.std(0) + 1.0).astype(np.float32), []
            self.mask = self._roi(g.shape[:2])
            ys, xs = np.nonzero(self.mask)
            self.sample = ys[::17], xs[::17]
            self._refresh(); self._anchor()
        g, self.moved = self._align(g)
        if self.moved > self.max_move * g.shape[1]:                          # lech nhieu: hieu chinh khoang cach khong con dung
            return [], "camera bị xê dịch"
        floor = self.mask > 0
        ys, xs = self.sample                                    # vai nghin diem san la du de do do sang
        gain = float(np.clip(np.median(g[ys, xs] / self.bg_s), 0.5, 2.0))    # den sang toi dan
        gn = cv2.multiply(g, (1 / gain,) * 4)
        diff = cv2.max(cv2.subtract(gn, self.hi), cv2.subtract(self.lo, gn))                       # xet tung kenh mau: vat cung do sang voi san van lo ra
        b, gr, rd = cv2.split(cv2.compare(diff, self.thr, cv2.CMP_GT))
        fg = cv2.bitwise_or(cv2.bitwise_or(b, gr), rd)
        if (fg > 0).mean() > 0.6:
            return [], "khung cảnh đổi đột ngột"
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((9, 5), np.uint8))
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(fg)
        out = []
        for k in range(1, n):
            x, y, w, h, area = st[k]
            if area < 25 or not (floor[y:y + h, x:x + w] & (lab[y:y + h, x:x + w] == k)).any():
                continue
            xs = np.float32([[[x, y + h], [x + w / 2, y + h], [x + w, y + h]]])               # canh duoi: cho gan nhat
            gd = cv2.perspectiveTransform(xs, self.H)[0]
            d = float(gd[:, 1].min()) if y + h < g.shape[0] - 1 else 0.0                        # cham mep duoi anh: coi nhu da toi
            if d > self.c.range_m + 3 or gd[:, 0].min() > self.c.half_width + .4 or gd[:, 0].max() < -self.c.half_width - .4:
                continue
            out.append(max(0.0, d)); self.boxes.append((int(x), int(y), int(w), int(h), max(0.0, d)))
        self.quiet = 0 if fg.any() else self.quiet + 1
        if self.quiet > 25:                                    # nen chi cap nhat khi khong co gi la, du nho, suot 25 khung
            cv2.accumulateWeighted(gn, self.bg, 0.01); self._refresh()
        return out, "ok"


class ObjectNet:
    """Mang YOLOX-Nano (Apache 2.0, chay CPU bang OpenCV). Tra ve [(x, y, w, h, ten, diem)]."""
    NAMES = {0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

    def __init__(self, path=None, size: int = 416, thr: float = 0.3):
        _need_cv2()
        from importlib import resources
        self.net = cv2.dnn.readNetFromONNX(str(path or resources.files("vericross").joinpath("models/yolox_nano.onnx")))
        self.size, self.thr, self.ids = size, thr, list(self.NAMES)
        g, st = [], []
        for k in (8, 16, 32):
            y, x = np.mgrid[:size // k, :size // k]
            g.append(np.stack([x.ravel(), y.ravel()], 1)); st.append(np.full((x.size, 1), k))
        self.grid, self.stride = np.concatenate(g), np.concatenate(st)

    def __call__(self, frame):
        h, w = frame.shape[:2]
        r = self.size / max(h, w)
        pad = np.full((self.size, self.size, 3), 114, np.uint8)
        small = cv2.resize(frame, (int(w * r), int(h * r)))
        pad[:small.shape[0], :small.shape[1]] = small
        self.net.setInput(cv2.dnn.blobFromImage(pad))
        o = self.net.forward()[0]
        p = o[:, 5:][:, self.ids] * o[:, 4:5]
        s = p.max(1); m = s > self.thr
        if not m.any():
            return []
        c, wh = (o[m, :2] + self.grid[m]) * self.stride[m] / r, np.exp(o[m, 2:4]) * self.stride[m] / r
        b, s, k = np.concatenate([c - wh / 2, wh], 1), s[m], p[m].argmax(1)
        return [(*map(float, b[i]), self.NAMES[self.ids[k[i]]], float(s[i]))
                for i in np.array(cv2.dnn.NMSBoxes(b.tolist(), s.tolist(), self.thr, .5)).ravel()]


class DualDetector:
    """Lop so nen la chinh; mang nhan dien lam hai viec phu:
      * canh luc hoc nen: thay nguoi trong loi di thi hoc lai tu dau, de khong coi nguoi la san nha;
      * gan ten vat (nguoi, xe) va THEM vat neu lop so nen khong thay.
    Mang khong bao gio duoc bac bo lop so nen. Do tren video that: loi ich nam o viec thu nhat; voi vat gan trung
    mau san, mang cung khong thay, nen khong coi day la cach bu cho gioi han do."""

    def __init__(self, calib: Calib, net: ObjectNet | None = None, **kw):
        self.base, self.net, self.c = PresenceDetector(calib, **kw), net or ObjectNet(), calib
        self.learn, self.boxes, self.names, self.only_net = self.base.learn, [], [], 0

    @property
    def moved(self):
        return self.base.moved

    def _seen(self, frame):
        out = []
        h = frame.shape[0]
        for x, y, w, bh, name, _ in self.net(frame):
            foot = np.float32([[[x + w / 2, min(h - 1, y + bh)]]])
            if self.base.M is not None:                         # dua chan vat ve toa do cua nen da hoc
                foot = cv2.transform(foot, cv2.invertAffineTransform(self.base.M))
            gx, gy = cv2.perspectiveTransform(foot, self.base.H)[0][0]
            d = 0.0 if y + bh >= h - 2 else max(0.0, float(gy))
            if abs(gx) <= self.c.half_width + .4 and -self.c.cross_m - 1 <= gy and d <= self.c.range_m + 3:
                out.append((int(x), int(y), int(w), int(bh), d, name))
        return out

    def __call__(self, frame):
        learning = self.base.bg is None
        if learning and len(self.base.buf) % 5 == 0 and self._seen(frame):
            self.base.buf = []; self.boxes, self.names = [], []
            return [], "có vật trong lối đi lúc học nền"
        dists, status = self.base(frame)
        self.boxes, self.names = list(self.base.boxes), [""] * len(self.base.boxes)
        if status != "ok":
            return dists, status
        seen = self._seen(frame)
        self.only_net += bool(seen and not dists)
        self.boxes += [s[:5] for s in seen]; self.names += [s[5] for s in seen]
        return dists + [s[4] for s in seen], status


class CameraGate:
    """Giu ket qua khung hinh moi nhat. limit(t) = moc som nhat co vat vao giao cat; khong tin duoc thi = t."""

    def __init__(self, calib: Calib, max_age: float = 0.5, hold: float = 2.0):
        self.c, self.max_age, self.hold, self.clock = calib, max_age, hold, None
        self.seen = (-1e9, -1e9)                               # (luc thay vat gan nhat, moc som nhat khi do)
        self.start = None                                      # luc phat khung hinh dau tien (pump ghi)
        self.last = (-1e9, -1e9, "chưa có hình")              # mot tuple: luong camera ghi, luong may chu doc

    def attach(self, clock):
        self.clock = clock

    def update(self, dists, status, t=None):
        """t: luc CHUP khung hinh (khong phai luc xu ly xong)."""
        c = self.c
        t = self.clock.now() if t is None else t
        d = min([c.range_m, *dists])
        e = t + max(0.0, d - c.err_m - c.err_rel * d) / c.v_max if status == "ok" else t
        if dists or status != "ok":
            self.seen = (t, e)
        elif t - self.seen[0] <= self.hold:                    # vat vua thay bong bien mat: giu moc cu them `hold` giay
            e = min(e, self.seen[1])
        self.last = (t, e, status)

    def limit(self, t: float) -> float:
        t0, e, status = self.last
        return e if t - t0 <= self.max_age and status == "ok" else t


def pump(source, calib: Calib, gate: CameraGate, stop, out: str | None = None, realtime: bool = True, dual: bool = True):
    """Doc camera (so) hoac file video, cap nhat gate. Chay trong luong rieng; stop la threading.Event."""
    import time
    _need_cv2()
    cap = cv2.VideoCapture(int(source) if str(source).isdigit() else str(source))
    det, vw, n = (DualDetector if dual else PresenceDetector)(calib), None, 0
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    live, t0 = str(source).isdigit() or "://" in str(source), time.monotonic()
    if live:
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)                     # khong de khung hinh cu xep hang
    c0 = gate.start = gate.clock.now() if gate.clock else 0.0   # luc phat khung hinh dau tien
    while not stop.is_set():
        if realtime and not live:                               # file video dong vai camera: may cham thi bo khung cu nhu camera that
            while (time.monotonic() - t0) * fps - n > 1 and cap.grab():
                n += 1
            time.sleep(max(0.0, t0 + n / fps - time.monotonic()))
        # gio CHUP: file video thi la gio cua khung hinh do, khong phai gio doc xong; may cham se thanh khung cu va bi tu choi
        t = c0 + n / fps if realtime and not live and gate.clock else gate.clock.now() if gate.clock else n / fps
        ok, fr = cap.read()
        if not ok:
            gate.update([], "mất hình", t); break
        if calib.width and fr.shape[1] != calib.width:
            fr = cv2.resize(fr, (calib.width, round(fr.shape[0] * calib.width / fr.shape[1])), interpolation=cv2.INTER_AREA)
        d, st = det(fr)
        gate.update(d, st, t - calib.delay)
        n += 1
        if out:
            if vw is None:
                vw = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), fps, (fr.shape[1], fr.shape[0]))
            vw.write(annotate(fr, det, gate, gate.clock.now() if gate.clock else t))
    cap.release()
    if vw:
        vw.release()
    return n


def annotate(fr, det, gate, t, metric=True):
    """metric=False: video khong co hieu chinh that, khong in met va giay."""
    im = fr.copy()
    for (x, y, w, h, d), name in zip(det.boxes, getattr(det, "names", None) or [""] * len(det.boxes)):
        col = (200, 110, 20) if name else (95, 17, 224)         # xanh: mang nhan dien; hong: so voi nen
        cv2.rectangle(im, (x, y), (x + w, y + h), col, 2)
        text = " ".join(filter(None, (name, f"{d:.1f} m" if metric else ("" if name else "object"))))
        cv2.putText(im, text, (x, max(46, y - 6) if not name else min(im.shape[0] - 8, y + h + 18)), cv2.FONT_HERSHEY_SIMPLEX, .55, col, 2)
    left = gate.limit(t) - t
    cv2.rectangle(im, (0, 0), (im.shape[1], 30), (75, 31, 11), -1)
    cv2.putText(im, ("BLOCKED: camera" if gate.last[2] != "ok" else "OBJECT" if det.boxes else "CLEAR") if not metric else f"free for at least {left:.1f} s" if left > 0 else "BLOCKED: no lease", (10, 21),
                cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 255, 255), 2)
    return im


# ------------------------------------------------------------------ canh dung san, co dap an, de do bo phat hien
class Scene:
    """Dung khung hinh 3D don gian cua loi xe nang nhin tu camera cao 4 m, kem khoang cach that."""
    W, HT, F, CAM_H, PITCH, BACK = 640, 360, 520.0, 4.0, 0.33, 10.0

    def __init__(self, seed=0, noise=3.0, light=1.0, contrast=1.0):
        _need_cv2()
        self.rng, self.noise, self.light, self.contrast = np.random.default_rng(seed), noise, light, contrast
        self.base = self._background()
        self.bank = [np.round(self.rng.normal(0, noise, (self.HT + 64, self.W + 64, 3))).astype(np.int16) for _ in range(6)]

    def project(self, p):
        p = np.atleast_2d(np.asarray(p, float))
        y, z = p[:, 1] + self.BACK, p[:, 2] - self.CAM_H
        c, s = np.cos(self.PITCH), np.sin(self.PITCH)
        dep, up = y * c - z * s, y * s + z * c
        return np.stack([self.W / 2 + self.F * p[:, 0] / dep, self.HT / 2 - self.F * up / dep], 1)

    def calib(self, **kw) -> Calib:
        g = [[-1.5, -4.0], [1.5, -4.0], [1.5, 12.0], [-1.5, 12.0]]
        return Calib(self.project([[*q, 0] for q in g]).tolist(), g, **kw)

    def _box(self, im, x, y0, w, l, h, col, z0=0.0):
        for f, pts in ((.75, [(x + w / 2, y0, z0), (x + w / 2, y0 + l, z0), (x + w / 2, y0 + l, h), (x + w / 2, y0, h)]),
                       (.75, [(x - w / 2, y0, z0), (x - w / 2, y0 + l, z0), (x - w / 2, y0 + l, h), (x - w / 2, y0, h)]),
                       (1.15, [(x - w / 2, y0, h), (x + w / 2, y0, h), (x + w / 2, y0 + l, h), (x - w / 2, y0 + l, h)]),
                       (1.0, [(x - w / 2, y0, z0), (x + w / 2, y0, z0), (x + w / 2, y0, h), (x - w / 2, y0, h)])):
            cv2.fillConvexPoly(im, np.round(self.project(pts)).astype(np.int32), [min(255, c * f) for c in col], cv2.LINE_AA)

    def _background(self):
        im = np.full((self.HT, self.W, 3), (150, 152, 155), np.uint8)
        for k in range(12, -1, -1):
            for sx in (-1, 1):
                self._box(im, sx * 2.7, .05 + 2 * k, 1.4, 1.9, 4.5, (120 + 9 * (k % 3), 105, 90 + 20 * (k % 2)))
        for sx in (-1.6, 1.6):
            a, b = self.project([(sx, 0, 0), (sx, 24, 0)]).astype(int)
            cv2.line(im, tuple(map(int, a)), tuple(map(int, b)), (60, 200, 230), 2, cv2.LINE_AA)
        return im

    def frame(self, objs=(), gain=1.0):
        im = self.base.copy()
        for kind, x, y in sorted(objs, key=lambda o: -o[2]):
            k, base = self.contrast, np.array([150, 152, 155])
            mix = lambda c: tuple(base + k * (np.array(c) - base))
            if kind == "xe nâng":
                self._box(im, x, y + 1.0, 1.1, 1.6, 2.1, mix((20, 120, 235)))
                self._box(im, x, y, .9, 1.0, .15, mix((60, 60, 60)))
            else:
                self._box(im, x, y, .5, .35, .85, mix((90, 60, 45)))
                self._box(im, x, y, .5, .35, 1.7, mix((40, 170, 90)), .85)
        im = cv2.convertScaleAbs(im, alpha=self.light * gain)
        a, dy, dx = self.bank[self.rng.integers(len(self.bank))], *self.rng.integers(0, 64, 2)      # nhieu: dich ngau nhien mot anh nhieu co san
        return cv2.add(im, a[dy:dy + self.HT, dx:dx + self.W], dtype=cv2.CV_8U)


def evaluate(cases=None, runs: int = 12, fps: int = 15, seed: int = 1) -> dict:
    """Moi luot mot vat di vao giao cat voi toc do doi ngau nhien (co luc dung lai), khong qua v_max.
    Vi pham = co khung hinh ma camera bao "trong toi moc M" nhung vat that vao truoc M, hoac dang o trong giao cat."""
    import time
    cases = cases or {"đủ sáng": {}, "tối (40 %)": dict(light=.4, noise=4), "nhiễu mạnh": dict(noise=9),
                      "vật mờ (tương phản 35 %)": dict(contrast=.35)}
    out = {}
    for name, kw in cases.items():
        frames = missed = viol = 0
        slack, errs, first, ms = [], [], [], []
        for r in range(runs):
            rng, sc = np.random.default_rng([seed, r]), Scene(seed=r, **kw)
            c = sc.calib(); det, gate = PresenceDetector(c), CameraGate(c)
            kind = ("người", "xe nâng")[r % 2]
            for _ in range(det.learn):
                det(sc.frame())
            y, t, v, x, log, seen = 18.0, 0.0, 1.0, float(rng.uniform(-.8, .8)), [], None
            size, enter, leave = (.35 if kind == "người" else 2.6), None, None
            while y > -5.5 and t < 120:
                if rng.random() < 1 / fps:
                    v = float(rng.choice([0, .5, 1, 1.5, c.v_max], p=[.1, .15, .25, .25, .25]))
                t0 = time.perf_counter(); d, st = det(sc.frame([(kind, x, y)], gain=1 + .06 * np.sin(t))); ms.append((time.perf_counter() - t0) * 1e3)
                gate.update(d, st, t); log.append((t, gate.limit(t))); frames += 1
                if y <= 0 and enter is None: enter = t
                if y + size < -c.cross_m and leave is None: leave = t
                if -c.cross_m < y < c.range_m:
                    if d: errs.append(min(d) - max(0.0, y)); seen = seen or y
                    else: missed += 1
                y -= v / fps; t += 1 / fps
            enter, leave = enter or t, leave or t
            sl = [max(enter, tk) - lim for tk, lim in log if tk < leave]          # vat o trong giao cat: lim phai = tk
            viol += sum(x < -1e-9 for x in sl); slack += sl; first.append(seen or 0.0)
        out[name] = {"frames": frames, "missed_in_range": missed, "violations": viol, "min_slack_s": round(min(slack), 2),
                     "dist_err_p95_m": round(float(np.percentile(np.abs(errs), 95)), 2) if errs else None,
                     "first_seen_min_m": round(min(first), 1), "ms_per_frame": round(float(np.median(ms)), 1)}
    return out


def make_video(path, seconds=70.0, fps=15, seed=7, every=18.0):
    """Video dung san co dap an: tra ve (hieu chinh, [(ten, vao, ra) theo giay video])."""
    sc, rng = Scene(seed), np.random.default_rng(seed)
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (sc.W, sc.HT))
    objs, truth, nxt, k = [], [], 6.0, 0
    for i in range(int(seconds * fps)):
        t = i / fps
        if t >= nxt:
            kind = ("xe nâng", "người")[k % 2]; k += 1
            objs.append([kind, float(rng.uniform(-.7, .7)), 18.0, float(rng.uniform(1.2, 2.0)), None]); nxt = t + every
        for o in objs:
            size = .35 if o[0] == "người" else 2.6
            if o[2] <= 0 and o[4] is None:
                o[4] = t
            if o[4] is not None and o[4] < 1e8 and o[2] + size < -4:
                truth.append((o[0], o[4], t)); o[4] = 1e9
            o[2] -= o[3] / fps
        vw.write(sc.frame([tuple(o[:3]) for o in objs if o[2] > -7]))
        objs = [o for o in objs if o[2] > -7]
    vw.release()
    truth += [(o[0], o[4], seconds) for o in objs if o[4] is not None and o[4] < 1e8]
    return sc.calib(), truth


def demo(workdir, seconds=70.0, out=None, blind_at=None, use_gate=True) -> dict:
    """Tron chuoi theo gio that: video -> phat hien -> may chu bien -> UDP -> hai AGV; trong tai so voi dap an cua video."""
    import asyncio, threading
    from pathlib import Path
    from .live import Clock, LiveConfig, run_remote_agv, serve_edge
    path = Path(workdir) / "loi_di.mp4"
    calib, truth = make_video(path, seconds)
    cfg = LiveConfig(speed=1.0, fork_every=0, laps=1000, pause_min=1.0, pause_max=3.0, calib_s=4.0, drift=0.02)

    async def go():
        gate, stop, ready, log = CameraGate(calib), threading.Event(), asyncio.Event(), []
        edge = asyncio.create_task(serve_edge(cfg, "127.0.0.1", 19700, verbose=False, ready=ready, gate=gate if use_gate else None))
        await ready.wait()
        if not use_gate:
            gate.attach(Clock(1.0))
        clock = gate.clock
        th = threading.Thread(target=pump, args=(path, calib, gate, stop, out), daemon=True); th.start()
        while gate.start is None:                               # dap an tinh tu khung hinh dau tien, khong tu luc nap mang nhan dien
            await asyncio.sleep(.01)
        t0 = gate.start
        agvs = [asyncio.create_task(run_remote_agv(LiveConfig(**{**cfg.__dict__, "seed": 5 + i}), "AB"[i], "127.0.0.1", 19700, log=log, clock=clock))
                for i in range(2)]
        if blind_at:
            await asyncio.sleep(blind_at); stop.set()
            await asyncio.sleep(seconds - blind_at)
        else:
            await asyncio.sleep(seconds)
        stop.set(); th.join(5)
        for x in (*agvs, edge):
            x.cancel()
        await asyncio.gather(*agvs, edge, return_exceptions=True)
        real = [(k, a + t0, b + t0) for k, a, b in truth]
        end = t0 + seconds
        runs = [x for x in log if x[1] < end]
        hit = sum(1 for _, a, b in runs for _, c, d in real if a < d and c < b)
        two = sum(1 for i, (p, a, b) in enumerate(runs) for q, c, d in runs[i + 1:] if p != q and a < d and c < b)
        return {"seconds": seconds, "objects": len(real), "agv_passes": len(runs), "agv_object_conflicts": hit, "agv_agv_conflicts": two,
                "passes_after_blind": sum(a > t0 + blind_at + cfg.horizon for _, a, _ in runs) if blind_at else None}

    return asyncio.run(go())


def make_marks_video(path, marks=(12, 10, 8, 6, 4, 2), hold=4.0, fps=15, seed=3):
    """Video tap dung Studio: loi di trong 6 giay, roi mot nguoi dung lan luot tai tung vach tren san."""
    sc = Scene(seed)
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (sc.W, sc.HT))
    for _ in range(int(6 * fps)):
        vw.write(sc.frame())
    y = 14.0
    for m in marks:
        while y > m:
            vw.write(sc.frame([("người", .3, y)])); y = max(m, y - 1.4 / fps)
        for _ in range(int(hold * fps)):
            vw.write(sc.frame([("người", .3, y)]))
    while y > -6:
        vw.write(sc.frame([("người", .3, y)])); y -= 1.4 / fps
    vw.release()
    return sc.calib()
