"""Hinh ve cho bao cao va slide (PNG, 200 dpi)."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import PROFILES, Params, Fleet, evaluate

INK, ACC, OK, BLUE, MUTE = "#0b1630", "#e0115f", "#0a7d4f", "#1f5fd6", "#55607a"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": MUTE, "axes.labelcolor": INK,
                     "xtick.color": MUTE, "ytick.color": MUTE})


def delay_distributions(out: Path, p: Params = Params(), seed: int = 1):
    rng = np.random.default_rng(seed)
    fig, axes = plt.subplots(1, 4, figsize=(11, 2.8), sharey=True)
    bins = np.logspace(-0.5, 3.1, 60)
    for ax, (k, prof) in zip(axes, PROFILES.items()):
        d = prof.sample(rng, 200_000) * 1000
        h, e = np.histogram(d, bins=bins, density=True)
        colors = [ACC if lo >= p.g * 1000 else BLUE for lo in e[:-1]]
        ax.bar(e[:-1], h, width=np.diff(e), align="edge", color=colors, alpha=.85)
        ax.axvline(p.g * 1000, color=INK, ls="--", lw=1)
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_ylim(1e-6, None); ax.set_yticks([])
        pg = np.mean(d > p.g * 1000) * 100
        ax.set_title(f"{prof.label}\n{prof.median_ms:g} / {prof.p999_ms:g} ms · P(D > g) " + ("< 0,01%" if pg < 0.01 else f"= {pg:.2f}%".replace(".", ",")),
                     fontsize=9.5, color=INK)
        ax.set_xlabel("trễ một chiều (ms)")
    fig.suptitle("Phân bố trễ một chiều (lognormal khớp trung vị và p99,9), trục đứng thang log; vạch đứt: khoảng đệm g = 100 ms; phần hồng là đuôi vượt g",
                 fontsize=10.5, color=INK, x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(out, dpi=200); plt.close(fig)


def fleet_bars(out: Path, p: Params = Params(), fleet: Fleet = Fleet()):
    res = evaluate(p, fleet, n=4_000_000)
    names = [r.name for r in res]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.2))
    y = np.arange(len(res))
    nv = [max(r.n_violations_per_year, 1e-2) for r in res]
    a1.barh(y, nv, color=ACC); a1.set_xscale("log"); a1.set_yticks(y, names); a1.invert_yaxis()
    for i, r in enumerate(res):
        a1.text(nv[i] * 1.15, i, (f"{r.n_violations_per_year:.1f}" if r.n_violations_per_year < 10 else f"{r.n_violations_per_year:.0f}").replace(".", ","),
                va="center", fontsize=9, color=INK)
    a1.set_title("Thiết kế N: va chạm/năm (VeriCross: 0 ở mọi mạng)", fontsize=10, color=INK, loc="left")
    a1.set_xlim(1e-2, max(nv) * 8)
    sv = [r.c_stops_per_1000 for r in res]
    a2.barh(y, sv, color=BLUE); a2.set_yticks(y, [""] * len(y)); a2.invert_yaxis()
    for i, s in enumerate(sv):
        a2.text(s + .05, i, f"{s:.2f}".replace(".", ","), va="center", fontsize=9, color=INK)
    a2.set_title("VeriCross: dừng thừa / 1.000 lượt", fontsize=10, color=INK, loc="left")
    a2.set_xlim(0, max(sv) * 1.25)
    fig.text(0.01, 0.01, f"{fleet.n_agv} AGV, {fleet.crossings_per_hour:g} lượt/giờ, {fleet.hours_per_day:g} giờ/ngày, "
             f"{fleet.days_per_year:g} ngày/năm, {fleet.conflict_share*100:g}% lượt có xe nâng: "
             f"{fleet.conflicts_per_year:,.0f}".replace(",", ".") + " lượt xung đột/năm", fontsize=8.5, color=MUTE)
    fig.tight_layout(rect=(0, 0.05, 1, 1)); fig.savefig(out, dpi=200); plt.close(fig)


def worst_case_timeline(out: Path, p: Params = Params()):
    """Kich ban xau nhat cua N: tre chieu xuong 350 ms."""
    dd, du = 0.35, 0.008
    th = p.t_clear - (dd - p.g) / 2
    issue = du + p.d_edge; recv = issue + dd; tl = th - p.g - issue
    rows = [("Hạn thật (xe nâng tới trừ g)", th - p.g, OK),
            ("N: hạn AGV tin (tính từ lúc nhận)", recv + tl, ACC),
            ("VeriCross: hạn AGV tin (tính từ lúc gửi, ×0,95)", 0.95 * tl, BLUE)]
    fig, ax = plt.subplots(figsize=(9, 2.6))
    for i, (lab, end, c) in enumerate(rows):
        ax.barh(i, end, color=c, height=.5); ax.text(0.05, i - .4, lab, fontsize=9, color=INK, zorder=5, bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
    ax.axvspan(p.s_req / p.v, p.t_clear, color="#d9dfec", alpha=.6, zorder=0)
    ax.axvline(th, color="#b25a00", lw=2); ax.text(th + .04, 2.62, "xe nâng tới", color="#b25a00", fontsize=9, bbox=dict(facecolor="white", edgecolor="none", pad=1))
    ax.axvline(p.t_dec, color=MUTE, ls="--"); ax.text(p.t_dec + .04, 2.62, "điểm quyết định", color=MUTE, fontsize=9, bbox=dict(facecolor="white", edgecolor="none", pad=1))
    ax.text((p.s_req / p.v + p.t_clear) / 2, -.72, "AGV trong giao cắt nếu đi", ha="center", fontsize=8.5, color=MUTE, bbox=dict(facecolor="#e6eaf2", edgecolor="none", pad=1))
    ax.set_yticks([]); ax.set_ylim(2.9, -1); ax.set_xlim(0, 5.6); ax.set_xlabel("thời gian tính từ lúc AGV gửi yêu cầu (s)")
    ax.set_title("Kịch bản xấu nhất: bản tin trễ 350 ms. N tin là còn quyền sau khi hết hạn thật, VeriCross thì không",
                 fontsize=10, color=INK, loc="left")
    fig.tight_layout(); fig.savefig(out, dpi=200); plt.close(fig)


def real_rtt(out: Path, p: Params = Params()):
    """Tung mau khu hoi 5G do that (CICV5G), theo thu tu do; truc dung thang log."""
    from .trace import GROUPS, load
    cols = {"n78": BLUE, "n8": OK, "n8_yeu": "#b45309", "n8_ria": ACC}
    fig, axes = plt.subplots(1, 4, figsize=(11, 4.0), sharey=True)
    fig.subplots_adjust(left=.075, right=.995, top=.84, bottom=.17, wspace=.06)
    rng = np.random.default_rng(0)
    for ax, (k, name) in zip(axes, GROUPS.items()):
        ms = load(k)[1] * 1000
        ax.plot(np.arange(len(ms)), ms + rng.uniform(-.5, .5, len(ms)), ",", color=cols[k], alpha=.5, rasterized=True)   # so do lam tron toi 1 ms, rai deu cho de nhin
        big = np.flatnonzero(ms > 250)
        ax.plot(big, ms[big], ".", ms=2.6, color=cols[k], alpha=.8, rasterized=True)
        ax.axhline(p.t_dec * 1000, color=INK, ls="--", lw=1)
        ax.set_yscale("log"); ax.set_ylim(8, 90_000); ax.set_xticks([]); ax.set_xlim(0, len(ms)); ax.grid(axis="y", color="#e3e7ef", lw=.7); ax.set_axisbelow(True)
        top = f"{ms.max():.0f} ms" if ms.max() < 1000 else f"{ms.max() / 1000:.1f} giây".replace(".", ",")
        ax.set_title(name.replace(", ", "\n"), fontsize=10, color=cols[k], loc="left", fontweight="bold")
        ax.set_xlabel(f"{len(ms):,} mẫu".replace(",", ".") + f"\ntrung vị {np.median(ms):.0f} ms, lớn nhất {top}", fontsize=9)
    axes[0].set_yticks([10, 100, 1000, 10_000], ["10 ms", "100 ms", "1 giây", "10 giây"]); axes[0].minorticks_off()
    axes[0].text(1200, 1250, "vạch đứt: hạn chót để AGV\nquyết định đi hay phanh (0,77 giây)", fontsize=8.6, color=INK, va="bottom", linespacing=1.35)
    fig.savefig(out, dpi=200); plt.close(fig)


def all_figures(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    delay_distributions(folder / "phan_bo_tre.png")
    fleet_bars(folder / "doi_xe.png")
    worst_case_timeline(folder / "kich_ban_xau.png")
    real_rtt(folder / "tre_5g_that.png")
    architecture(folder / "kien_truc.png", scale=1.45)
    from .envelope import EnvelopeParams, compute_all, figure
    ep = EnvelopeParams()
    figure(compute_all(ep), ep, folder / "duong_bao.png")
    return sorted(str(p) for p in folder.glob("*.png"))


def architecture(path, width_in: float = 9.2, height_in: float = 3.7, scale: float = 1.0):
    """So do kien truc. Moi o tu tinh kich thuoc theo chu ben trong (do bang renderer) nen chu khong cham khung."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch
    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, ax = plt.subplots(figsize=(width_in, height_in), dpi=300)
    fig.subplots_adjust(0, 0, 1, 1)
    ax.set_xlim(0, 100); ax.set_ylim(0, 40); ax.axis("off")
    FT, FB, FL = 8.2 * scale, 6.9 * scale, 6.4 * scale
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    inv = ax.transData.inverted()

    def size(txt, fs, weight="normal"):
        t = ax.text(0, 0, txt, fontsize=fs, weight=weight, linespacing=1.3)
        bb = t.get_window_extent(renderer=r)
        t.remove()
        (x0, y0), (x1, y1) = inv.transform([(bb.x0, bb.y0), (bb.x1, bb.y1)])
        return x1 - x0, y1 - y0

    boxes = {}

    def box(key, cx, cy, title, body, fc, min_w=0, min_h=0):
        tw, th = size(title, FT, "bold")
        bw, bh = size(body, FB)
        padx, pady, gap = 1.6, 1.4, 0.9
        w = max(tw, bw) + 2 * padx
        w = max(w, min_w)
        h = max(th + gap + bh + 2 * pady, min_h)
        x, y = cx - w / 2, cy - h / 2
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.0", fc=fc, ec="#33415c", lw=1.0))
        top = y + h - pady - (h - (th + gap + bh + 2 * pady)) / 2
        ax.text(cx, top, title, ha="center", va="top", fontsize=FT, weight="bold", color="#0b1f4b", linespacing=1.3)
        ax.text(cx, top - th - gap, body, ha="center", va="top", fontsize=FB, color="#1f2a44", linespacing=1.3)
        boxes[key] = (x, y, w, h)

    labels = []

    def label(x, y, txt):
        lw, lh = size(txt, FL)
        ax.text(x, y, txt, ha="center", va="center", fontsize=FL, color="#33415c", linespacing=1.25)
        labels.append((txt, x - lw / 2 - 0.6, y - lh / 2 - 0.4, lw + 1.2, lh + 0.8))

    def arrow(p, q, both=False, dashed=False):
        ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="<->" if both else "->", lw=1.1, color="#1f2a44",
                                                        linestyle="--" if dashed else "-", shrinkA=2, shrinkB=2))

    box("cam", 12, 33.4, "Camera cố định", "thấy xe nâng,\nngười sau góc khuất", "#e8f1fb", min_w=22)
    box("agv", 12, 20, "AGV / AMR", "tự dừng khi quyền\nđi hết hạn", "#e8f1fb", min_w=22)
    box("lamp", 12, 6.6, "Đèn cho xe nâng", "mặc định đỏ, xanh khi\ngiữ lời hứa còn hạn", "#e8f1fb", min_w=22)
    box("net", 38.5, 20, "Mạng 5G", "SA công cộng\nhoặc dùng riêng;\ndự phòng:\nWi-Fi 6, 4G", "#fff4dc", min_h=16)
    box("mec", 64, 20, "Máy chủ biên", "AI nhận diện;\ncấp quyền đi có hạn;\nchống bế tắc;\nghi sổ xuống đĩa",
        "#e6f5e9", min_h=16)
    box("app", 89.3, 30, "Ứng dụng", "bảng điều khiển,\nbản 3D, nhật ký", "#f1ecf8", min_w=19)
    box("ver", 89.3, 9.5, "Kiểm chứng", "Z3, duyệt mô hình;\nđo trễ mạng, tính\nđường bao", "#fde8e8", min_w=19)

    def right(k): x, y, w, h = boxes[k]; return x + w
    def left(k): return boxes[k][0]
    net, mec = boxes["net"], boxes["mec"]
    arrow((right("cam"), 33.4), (left("net"), net[1] + net[3] - 2.0))
    arrow((right("agv"), 20), (left("net"), 20), both=True)
    arrow((right("lamp"), 6.6), (left("net"), net[1] + 2.0), both=True)
    arrow((right("net"), 20), (left("mec"), 20), both=True)
    arrow((right("mec"), mec[1] + mec[3] - 2.5), (left("app"), 30))
    arrow((left("ver"), 9.5), (right("mec"), mec[1] + 2.5), dashed=True)
    # nhan dat vao khoang trong phia tren / duoi o Mang 5G va o MEC, khong de len goc o nao
    label(net[0] + net[2] / 2 + 2, net[1] + net[3] + 3.4, "uplink: video, sự kiện")
    label(net[0] + net[2] / 2 + 3, net[1] - 3.4, "yêu cầu, quyền đi, lời hứa")
    label(mec[0] + mec[2] / 2 + 1, mec[1] + mec[3] + 3.4, "tính giờ từ lúc hỏi")
    # kiem tra: khong o nao chong len o nao, khong o nao ra ngoai khung ve
    ks = list(boxes)
    for i, a in enumerate(ks):
        xa, ya, wa, ha = boxes[a]
        assert 0 <= xa and xa + wa <= 100 and 0 <= ya and ya + ha <= 40, f"o {a} ra ngoai khung"
        for b in ks[i + 1:]:
            xb, yb, wb, hb = boxes[b]
            assert xa + wa <= xb or xb + wb <= xa or ya + ha <= yb or yb + hb <= ya, f"o {a} chong o {b}"
    for txt, lx, ly, lw, lh in labels:
        assert 0 <= lx and lx + lw <= 100 and 0 <= ly and ly + lh <= 40, f"nhan '{txt}' ra ngoai khung"
        for k, (x, y, w, h) in boxes.items():
            assert lx + lw <= x or x + w <= lx or ly + lh <= y or y + h <= ly, f"nhan '{txt}' de len o {k}"
    fig.savefig(path, bbox_inches="tight", pad_inches=0.04, facecolor="white")
    plt.close(fig)
    from PIL import Image, ImageChops                     # cat le trang thua (truc ve co dinh 0..40 nen du tren duoi)
    im = Image.open(path).convert("RGB")
    bb = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
    if bb:
        m = 14
        im.crop((max(bb[0] - m, 0), max(bb[1] - m, 0), min(bb[2] + m, im.width), min(bb[3] + m, im.height))).save(path)
    return path
