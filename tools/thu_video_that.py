"""Thu bo phat hien cua vericross.camera tren video quay that (intel-iot-devkit/sample-videos, CC BY 4.0).

    git clone --depth 1 https://github.com/intel-iot-devkit/sample-videos.git
    python tools/thu_video_that.py sample-videos [--out thu_muc_ghi_video]

Nhan gan bang mat, moi giay mot khung: khung trong (EMPTY), khung bo qua vi vat o ngay mep hoac chi con bong (SKIP),
con lai la co vat trong vung san. Don vi khoang cach o day la QUY UOC: cac video nay khong co hieu chinh that,
nen chi danh gia duoc "co thay vat hay khong", khong danh gia duoc sai so met.
"""
import argparse, json
from pathlib import Path

import cv2
import numpy as np

from vericross.camera import Calib, CameraGate, PresenceDetector, annotate

FPS, W = 12, 768


def sec(s):
    out = set()
    for p in s.split():
        a, _, b = p.partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return out


# ten: (4 goc vung san tren anh rong 768 px, giay bat dau hoc nen luc trong, nhom, EMPTY, SKIP)
CLIPS = {
    "worker-zone-detection": ([[-60, 432], [830, 432], [768, 70], [110, 100]], 45, "chỉnh", "0-2 10-11 31-33 45-47 56-57 75", ""),
    "people-detection": ([[60, 432], [640, 432], [745, 215], [25, 215]], 9, "chỉnh", "0-1 7-14 22-27 35-43 48-49", "21 47"),
    "person-bicycle-car-detection": ([[-5, 432], [773, 432], [773, 2], [-5, 2]], 9, "chỉnh", "0 9-13 20-24 30-39 50-53", "1 8"),
    "one-by-one-person-detection": ([[-5, 432], [773, 432], [773, 290], [-5, 290]], 1, "kiểm tra",
                                    "0-5 21-22 46-50 71-74 88-92 121-123 137-139", "20 45 70 87 120 136"),
    "store-aisle-detection": ([[400, 432], [600, 432], [455, 120], [425, 120]], 0, "kiểm tra", "0-5", "6"),
    "car-detection": ([[-5, 430], [773, 430], [773, 2], [-5, 2]], 3, "kiểm tra", "0-4 10-14 20-24 28-30", "9 25"),
}


def frames(path):
    cap = cv2.VideoCapture(str(path))
    fps, out, i = cap.get(cv2.CAP_PROP_FPS), [], 0
    while True:
        ok, f = cap.read()
        if not ok:
            return out
        while len(out) <= i * FPS / fps:
            out.append(cv2.resize(f, (W, 432), interpolation=cv2.INTER_AREA))
        i += 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("folder"); ap.add_argument("--out"); a = ap.parse_args()
    res = {}
    for name, (quad, learn, group, empty, skip) in CLIPS.items():
        F = frames(Path(a.folder) / f"{name}.mp4")
        c = Calib(quad, [[-1.7, 0], [1.7, 0], [1.7, 10], [-1.7, 10]], range_m=8, cross_m=0, delay=0)
        det, gate = PresenceDetector(c), CameraGate(c)
        for f in F[learn * FPS:learn * FPS + det.learn]:
            det(f)
        det.prev, E, S = None, sec(empty), sec(skip)
        n = dict(group=group, co_vat=0, bo_sot=0, trong=0, bao_gia=0, khoa_vi_xe_dich=0)
        vw = cv2.VideoWriter(str(Path(a.out) / f"{name}.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, 432)) if a.out else None
        for i, f in enumerate(F):
            d, st = det(f); gate.update(d, st, i / FPS)
            if vw:
                vw.write(annotate(f, det, gate, i / FPS, metric=False))
            if i % FPS or i // FPS in S:
                continue
            if i // FPS in E:
                n["trong"] += 1
                n["khoa_vi_xe_dich" if st != "ok" else "bao_gia"] += bool(st != "ok" or d)
            else:
                n["co_vat"] += 1; n["bo_sot"] += st == "ok" and not d
        if vw:
            vw.release()
        res[name] = n
    print(json.dumps(res, ensure_ascii=False, indent=1))
    for g in ("chỉnh", "kiểm tra"):
        print(g, {k: sum(v[k] for v in res.values() if v["group"] == g) for k in ("co_vat", "bo_sot", "trong", "bao_gia", "khoa_vi_xe_dich")})


if __name__ == "__main__":
    main()
