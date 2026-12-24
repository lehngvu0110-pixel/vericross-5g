"""Camera Studio (`vericross camera studio`): hieu chuan camera va do sai so khoang cach that, ngay tren trinh duyet.

Trinh tu: bam 4 diem tren san -> xem luoi met co khop vach that khong -> hoc nen luc loi di trong -> dung nguoi vao tung
vach da do bang thuoc, bam vach do -> chuong trinh so khoang cach camera do voi khoang cach that, de xuat phan bu sai so,
ghi camera.json de `vericross edge --camera` dung ngay.
"""
from __future__ import annotations

import csv, io, json, threading, time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path

import numpy as np

from .camera import Calib, CameraGate, DualDetector, ObjectNet, PresenceDetector, _need_cv2, cv2


def suggest(rows: list) -> dict | None:
    """rows: [(that, do)]. Sai nguy hiem la do XA hon that (tuong con xa ma vat da toi gan): phan bu phai phu het chieu nay."""
    if not rows:
        return None
    e = np.array([m - t for t, m in rows])
    far = max(0.0, float(max((m - t) - 0.04 * m for t, m in rows)))
    return {"n": len(rows), "mean": round(float(e.mean()), 2), "p95_abs": round(float(np.percentile(np.abs(e), 95)), 2),
            "max_far": round(float(max(0.0, e.max())), 2), "max_near": round(float(max(0.0, -e.min())), 2),
            "err_m": round(far + 0.2, 2), "marks": len({t for t, _ in rows})}


class Studio:
    def __init__(self, source, out="camera.json", calib: Calib | None = None, dual=True):
        _need_cv2()
        self.source, self.out, self.calib, self.net = str(source), Path(out), calib, ObjectNet() if dual else None
        self.det = self.gate = self.frame = self.size = None
        self.status, self.dist, self.recent, self.rows, self.saved = "chưa hiệu chuẩn", None, deque(maxlen=9), [], False
        self.lock, self.stop = threading.Lock(), threading.Event()
        self.n = 0

    # ---- luong doc hinh
    def loop(self):
        live = self.source.isdigit() or "://" in self.source
        while not self.stop.is_set():
            cap = cv2.VideoCapture(int(self.source) if self.source.isdigit() else self.source)
            fps, t0, k = cap.get(cv2.CAP_PROP_FPS) or 25, time.monotonic(), 0
            while not self.stop.is_set():
                if not live:
                    time.sleep(max(0.0, t0 + k / fps - time.monotonic()))
                ok, fr = cap.read(); k += 1
                if not ok:
                    break
                if fr.shape[1] > 960:
                    fr = cv2.resize(fr, (960, round(fr.shape[0] * 960 / fr.shape[1])), interpolation=cv2.INTER_AREA)
                self._one(fr)
            cap.release()
            if k <= 1:
                self.status = "không đọc được camera hoặc video"
                self.stop.wait(1.0)

    def _one(self, fr):
        with self.lock:
            self.size, self.n = (fr.shape[1], fr.shape[0]), self.n + 1
            if self.det:
                t = time.monotonic()
                d, self.status = self.det(fr)
                self.gate.update(d, self.status, t)
                self.dist = min(d) if d else None
                self.recent.append(self.dist)
            self.frame = fr

    # ---- thao tac
    def set_calib(self, d: dict):
        img, gnd = [[float(v) for v in p] for p in d["image"]], [[float(v) for v in p] for p in d["ground"]]
        if len(img) != 4 or len(gnd) != 4 or any(len(p) != 2 for p in img + gnd):
            raise ValueError("cần đúng 4 điểm")
        for pts in (img, gnd):                                  # 4 diem phai tao tu giac loi, khong co 3 diem thang hang
            q = np.float32(pts)
            cr = [float(np.cross(np.append(q[(i + 1) % 4] - q[i], 0), np.append(q[(i + 2) % 4] - q[(i + 1) % 4], 0))[2]) for i in range(4)]
            if min(abs(c) for c in cr) < 1e-3 or len({c > 0 for c in cr}) != 1:
                raise ValueError("4 điểm phải bấm lần lượt theo vòng, không có 3 điểm thẳng hàng")
        kw = {k: min(hi, max(lo, float(d[k]))) for k, lo, hi in
              (("range_m", 2, 40), ("cross_m", 0, 10), ("half_width", .3, 5), ("v_max", .3, 8)) if k in d}
        with self.lock:
            self.calib = Calib(img, gnd, width=self.size[0] if self.size else 0, **kw)
            self.det, self.gate, self.rows, self.saved, self.status = None, None, [], False, "chưa học nền"

    def learn(self):
        if not self.calib:
            raise ValueError("hiệu chuẩn trước đã")
        with self.lock:
            self.det = DualDetector(self.calib, self.net) if self.net else PresenceDetector(self.calib)
            self.gate = CameraGate(self.calib); self.recent.clear(); self.status = "đang học nền"

    def mark(self, true_m: float):
        with self.lock:
            got = [d for d in self.recent if d is not None]
            if self.status != "ok" or len(got) < 5:
                raise ValueError("camera chưa thấy vật ổn định, đứng yên tại vạch vài giây rồi bấm lại")
            self.rows.append((float(true_m), round(float(np.median(got)), 2))); self.saved = False

    def save(self, use_suggested: bool):
        with self.lock:
            s = suggest(self.rows)
            if use_suggested and s:
                self.calib.err_m = max(0.2, s["err_m"])
            self.calib.save(self.out); self.saved = True

    def lines(self):
        """Luoi met tren anh: vach ngang moi 2 m, hai mep loi di, vung giao cat."""
        if not self.calib or not self.size:
            return []
        c, inv = self.calib, np.linalg.inv(self.calib.H)
        out = []
        def add(kind, a, b, text=""):
            p = cv2.perspectiveTransform(np.float32([[a, b]]), inv)[0]
            out.append({"k": kind, "a": p[0].round(1).tolist(), "b": p[1].round(1).tolist(), "t": text})
        for y in np.arange(0, c.range_m + .01, 2):
            add("line" if y else "stop", (-c.half_width, y), (c.half_width, y), f"{y:g} m")
        add("edge", (-c.half_width, -c.cross_m), (-c.half_width, c.range_m)); add("edge", (c.half_width, -c.cross_m), (c.half_width, c.range_m))
        add("cross", (-c.half_width, -c.cross_m), (c.half_width, -c.cross_m), "mép xa giao cắt")
        return out

    def warnings(self):
        if not self.calib or not self.size:
            return []
        w, h = self.size
        c, inv, out = self.calib, np.linalg.inv(self.calib.H), []
        p = cv2.perspectiveTransform(np.float32([[[-c.half_width, -c.cross_m], [c.half_width, -c.cross_m], [0, c.range_m], [0, c.range_m - 1]]]), inv)[0]
        if p[:2, 1].max() > h or p[:2, 0].min() < 0 or p[:2, 0].max() > w:
            out.append("Camera không thấy hết giao cắt. Lùi camera ra hoặc chúc xuống, nếu không vật đã vào trong sẽ bị mất dấu.")
        px = float(np.linalg.norm(p[2] - p[3]))
        if px < 4:
            out.append(f"Ở {c.range_m:g} m, 1 mét chỉ còn {px:.1f} điểm ảnh: sai số sẽ lớn. Giảm tầm nhìn hoặc đặt camera cao hơn.")
        return out

    def state(self) -> dict:
        with self.lock:
            now, g = time.monotonic(), self.gate
            free = max(0.0, g.limit(now) - now) if g else 0.0
            boxes = [{"b": b[:4], "d": round(b[4], 1), "n": n} for b, n in
                     zip(self.det.boxes, getattr(self.det, "names", None) or [""] * len(self.det.boxes))] if self.det else []
            return {"size": self.size, "status": self.status, "dist": None if self.dist is None else round(self.dist, 2),
                    "free": round(free, 1), "boxes": boxes, "rows": self.rows, "stats": suggest(self.rows), "lines": self.lines(),
                    "warnings": self.warnings(), "calib": self.calib.__dict__ if self.calib else None, "saved": self.saved,
                    "out": self.out.name, "learned": bool(self.det and (self.det.base if self.net else self.det).bg is not None)}

    def jpeg(self) -> bytes:
        with self.lock:
            fr = self.frame
        return b"" if fr is None else cv2.imencode(".jpg", fr, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()

    def report(self) -> str:
        b = io.StringIO(); w = csv.writer(b)
        w.writerow(["that_m", "camera_do_m", "sai_so_m"])
        w.writerows([t, m, round(m - t, 2)] for t, m in self.rows)
        return "\ufeff" + b.getvalue()

    # ---- HTTP
    def server(self, host="127.0.0.1", port=8090):
        st = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _out(self, code, kind, body: bytes):
                self.send_response(code)
                for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")):
                    self.send_header(k, v)
                self.end_headers(); self.wfile.write(body)

            def do_GET(self):
                p = self.path.split("?")[0]
                if p == "/":
                    self._out(200, "text/html; charset=utf-8", resources.files("vericross").joinpath("studio.html").read_bytes())
                elif p == "/frame.jpg":
                    j = st.jpeg(); self._out(200 if j else 503, "image/jpeg", j)
                elif p == "/state":
                    self._out(200, "application/json", json.dumps(st.state(), ensure_ascii=False).encode())
                elif p == "/report.csv":
                    self._out(200, "text/csv; charset=utf-8", st.report().encode())
                else:
                    self._out(404, "text/plain", b"404")

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                if self.headers.get("Content-Type") != "application/json" or not 0 < n < 8192:   # chan trang khac gui lenh toi
                    return self._out(400, "text/plain", b"400")
                try:
                    d = json.loads(self.rfile.read(n))
                    {"/calib": st.set_calib, "/learn": lambda _: st.learn(), "/mark": lambda d: st.mark(d["m"]),
                     "/undo": lambda _: st.rows and st.rows.pop(), "/save": lambda d: st.save(bool(d.get("fix")))}[self.path](d)
                    self._out(200, "application/json", b"{}")
                except (KeyError, TypeError, ValueError, AttributeError) as e:
                    self._out(400, "text/plain; charset=utf-8", str(e).encode())
        return ThreadingHTTPServer((host, port), H)

    def run(self, host="127.0.0.1", port=8090, browser=False):
        srv = self.server(host, port)
        threading.Thread(target=self.loop, daemon=True).start()
        print(f"Camera Studio: http://{host}:{srv.server_address[1]}  (Ctrl+C để dừng)", flush=True)
        if browser:
            import webbrowser
            webbrowser.open(f"http://127.0.0.1:{srv.server_address[1]}")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            self.stop.set(); srv.server_close()
