"""Sinh mo hinh o-to-mat thoi gian (timed automata) cho UPPAAL: mot giao cat, hai AGV, may chu bien,
mang len/xuong co tre va mat goi, xe nang voi camera.

    python3 uppaal/build_uppaal.py            -> uppaal/vericross.xml (VeriCross) va uppaal/vericross_naive.xml (thiet ke N)

Don vi thoi gian: 1 = 0,1 giay. Gia tri lay tu thong so mau (v = 1,5 m/s, s_req = 3 m, giao cat 4 m).
Mo bang UPPAAL 4.1 tro len (giay phep hoc thuat mien phi tai uppaal.org), menu Verifier, chay tung truy van.
"""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

CONST = dict(
    T_ETA=20,     # tu luc gui yeu cau toi vach dung: 3 m / 1,5 m/s = 2,0 s
    T_DEC=7,      # tu luc gui yeu cau toi diem phai quyet dinh: 0,77 s (lam tron xuong: quyet dinh som hon)
    T_PASS=27,    # qua giao cat khi dang chay: 4 m / 1,5 m/s = 2,67 s (lam tron len)
    T_START=33,   # qua giao cat tu vach dung, tang toc 0,75 m/s^2: 3,27 s (lam tron len)
    DMAX=3,       # tre toi da moi chieu 0,3 s (mo hinh cho phep moi gia tri trong [0, DMAX])
    G=1,          # khoang dem 0,1 s
    RETRY=10,     # AGV dang dung gui lai yeu cau moi 1 s (> 2 DMAX)
    H=60,         # tam camera: xe nang vao giao cat 6 s sau khi camera thay
    P=30,         # xe nang chiem giao cat 3 s
)


FUNCS = """bool ok(id_t k) {
    for (j : id_t) {
        if (j != k && resv[j]) return false;
    }
    return !fork_seen && !fork_in;
}

int window_for(id_t k) {
    return upKind[k] == 0 ? T_ETA + T_PASS + BUDGET : BUDGET + T_START;
}
"""


def declarations(design: int, budget: int, loss: bool) -> str:
    c = "\n".join(f"const int {k} = {v};" for k, v in CONST.items())
    return f"""// VeriCross 5G: mo hinh mot giao cat. Sinh tu uppaal/build_uppaal.py.
// DESIGN = 0: VeriCross (han tinh tu luc GUI yeu cau). DESIGN = 1: thiet ke N (han tinh tu luc NHAN).
const int DESIGN = {design};
const int BUDGET = {budget};   // may chu chua them bao nhieu cho mot vong khu hoi (0: cua so sat)
const bool LOSS = {"true" if loss else "false"};
{c}
// Rang buoc tinh: moi cua so (ke ca khoang dem) phai ket thuc truoc khi xe nang chua thay co the toi.
// Cua so khi dang chay: T_ETA + T_PASS + BUDGET + G <= H; tu vach dung: BUDGET + T_START + G <= H.

const int NA = 2;
typedef int[0, NA - 1] id_t;

broadcast chan req[NA], ereq[NA], dgrant[NA], grant[NA];

int[0, 7] seq[NA];        // so thu tu yeu cau hien tai cua moi AGV
int[0, 7] upSeq[NA];      // ban tin dang tren duong len
int[0, 1] kind[NA];       // 0: xin khi dang chay, 1: xin tu vach dung
int[0, 1] upKind[NA];
int gEp[NA];  int[0, 7] gSp[NA];     // may chu vua cap (cho duong xuong)
int dE[NA];   int[0, 7] dS[NA];      // ban tin dang tren duong xuong
int gE[NA];   int[0, 7] gS[NA];      // ban tin vua toi AGV
bool resv[NA];            // may chu dang giu cho cho AGV
int resE[NA];
bool incross[NA];         // AGV dang o trong giao cat
bool fork_seen = false;   // camera da thay xe nang dang toi
bool fork_in = false;     // xe nang dang o trong giao cat

{FUNCS}"""


class T:
    """Mot khuon (template) UPPAAL."""

    def __init__(self, name, params="", decl=""):
        self.name, self.params, self.decl = name, params, decl
        self.locs, self.trans, self.init = [], [], None

    def loc(self, name, inv=None, committed=False, init=False, x=0, y=0):
        lid = f"{self.name}_{name}"
        self.locs.append((lid, name, inv, committed, x, y))
        if init:
            self.init = lid
        return lid

    def tr(self, src, dst, guard=None, sync=None, assign=None, select=None, nail=None):
        self.trans.append((f"{self.name}_{src}", f"{self.name}_{dst}", select, guard, sync, assign, nail))

    def xml(self) -> str:
        pos = {lid: (x, y) for lid, _, _, _, x, y in self.locs}
        out = [f"<template><name>{self.name}</name>"]
        if self.params:
            out.append(f"<parameter>{escape(self.params)}</parameter>")
        if self.decl:
            out.append(f"<declaration>{escape(self.decl)}</declaration>")
        for lid, name, inv, com, x, y in self.locs:
            s = f'<location id="{lid}" x="{x}" y="{y}"><name x="{x - 20}" y="{y - 34}">{name}</name>'
            if inv:
                s += f'<label kind="invariant" x="{x - 20}" y="{y + 14}">{escape(inv)}</label>'
            if com:
                s += "<committed/>"
            out.append(s + "</location>")
        out.append(f'<init ref="{self.init}"/>')
        for k, (a, b, sel, g, sy, asg, nail) in enumerate(self.trans):
            (x1, y1), (x2, y2) = pos[a], pos[b]
            mx, my = (x1 + x2) // 2, (y1 + y2) // 2 + (k % 3) * 16 - 16
            if a == b:
                mx, my = x1 + 60, y1 - 60 - (k % 4) * 30
            s = f'<transition><source ref="{a}"/><target ref="{b}"/>'
            yy = my
            for kind, val in (("select", sel), ("guard", g), ("synchronisation", sy), ("assignment", asg)):
                if val:
                    s += f'<label kind="{kind}" x="{mx}" y="{yy}">{escape(val)}</label>'
                    yy += 16
            if a == b:
                s += f'<nail x="{x1 + 40}" y="{y1 - 50}"/><nail x="{x1 - 40}" y="{y1 - 50}"/>'
            out.append(s + "</transition>")
        out.append("</template>")
        return "\n".join(out)


def agv() -> T:
    t = T("AGV", "const id_t i", "clock x, r, c;\nint Eloc;\nbool have;")
    t.loc("Idle", init=True, x=0, y=0)
    t.loc("Approach", "x <= T_DEC", x=200, y=0)
    t.loc("Commit", "x <= T_ETA", x=400, y=-120)
    t.loc("Cross", "x <= T_ETA + T_PASS", x=600, y=-120)
    t.loc("Brake", "x <= T_ETA", x=400, y=120)
    t.loc("Stopped", "x <= RETRY", x=600, y=120)
    t.loc("Decide", committed=True, x=800, y=120)
    t.loc("Restart", "c <= T_START", x=800, y=-20)
    send = "seq[i] = (seq[i] + 1) % 8, x = 0, have = false"
    # UPPAAL xet guard TRUOC khi ben gui cap nhat, nen phai so voi dS (ban tin dang tren duong xuong), khong phai gS
    t.tr("Idle", "Approach", sync="req[i]!", assign=f"kind[i] = 0, {send}")
    t.tr("Approach", "Approach", guard="dS[i] == seq[i]", sync="grant[i]?", assign="have = true, Eloc = gE[i], r = 0")
    # VeriCross: cua so tinh tu luc gui; AGV toi vach luc T_ETA, ra luc T_ETA + T_PASS (tinh tu luc gui)
    t.tr("Approach", "Commit", guard="x >= T_DEC && DESIGN == 0 && have && T_ETA + T_PASS <= Eloc")
    t.tr("Approach", "Brake", guard="x >= T_DEC && DESIGN == 0 && !(have && T_ETA + T_PASS <= Eloc)")
    # Thiet ke N: tin rang cua so ket thuc luc nhan + E
    t.tr("Approach", "Commit", guard="x >= T_DEC && DESIGN == 1 && have && r <= Eloc - (T_ETA + T_PASS - T_DEC)")
    t.tr("Approach", "Brake", guard="x >= T_DEC && DESIGN == 1 && !have")
    t.tr("Approach", "Brake", guard="x >= T_DEC && DESIGN == 1 && have && r > Eloc - (T_ETA + T_PASS - T_DEC)")
    t.tr("Commit", "Cross", guard="x >= T_ETA", assign="incross[i] = true")
    t.tr("Cross", "Idle", guard="x >= T_ETA + T_PASS", assign="incross[i] = false, have = false")
    t.tr("Brake", "Stopped", guard="x >= T_ETA", sync="req[i]!", assign=f"kind[i] = 1, {send}")
    t.tr("Stopped", "Stopped", guard="x >= RETRY", sync="req[i]!", assign=f"kind[i] = 1, {send}")
    t.tr("Stopped", "Decide", guard="dS[i] == seq[i]", sync="grant[i]?", assign="have = true, Eloc = gE[i], r = 0")
    t.tr("Decide", "Restart", guard="DESIGN == 0 && x <= Eloc - T_START", assign="c = 0, incross[i] = true")
    t.tr("Decide", "Stopped", guard="DESIGN == 0 && x > Eloc - T_START")
    t.tr("Decide", "Restart", guard="DESIGN == 1 && r <= Eloc - T_START", assign="c = 0, incross[i] = true")
    t.tr("Decide", "Stopped", guard="DESIGN == 1 && r > Eloc - T_START")
    t.tr("Restart", "Idle", guard="c >= T_START", assign="incross[i] = false, have = false")
    return t


def uplink() -> T:
    t = T("Uplink", "const id_t i", "clock u;")
    t.loc("Empty", init=True, x=0, y=0)
    t.loc("Full", "u <= DMAX", x=240, y=0)
    cp = "u = 0, upSeq[i] = seq[i], upKind[i] = kind[i]"
    t.tr("Empty", "Full", sync="req[i]?", assign=cp)
    t.tr("Full", "Full", sync="req[i]?", assign=cp)                 # ban moi de len ban cu (ban cu coi nhu mat)
    t.tr("Full", "Empty", sync="ereq[i]!")
    t.tr("Full", "Empty", guard="LOSS")
    return t


def downlink() -> T:
    t = T("Downlink", "const id_t i", "clock d;")
    t.loc("Empty", init=True, x=0, y=0)
    t.loc("Full", "d <= DMAX", x=240, y=0)
    cp = "d = 0, dE[i] = gEp[i], dS[i] = gSp[i]"
    t.tr("Empty", "Full", sync="dgrant[i]?", assign=cp)
    t.tr("Full", "Full", sync="dgrant[i]?", assign=cp)
    t.tr("Full", "Empty", sync="grant[i]!", assign="gE[i] = dE[i], gS[i] = dS[i]")
    t.tr("Full", "Empty", guard="LOSS")
    return t


def edge() -> T:
    t = T("Edge", "", "id_t cur;")
    t.loc("Ready", init=True, x=0, y=0)
    t.loc("Send", committed=True, x=260, y=0)
    t.tr("Ready", "Send", select="k : id_t", guard="ok(k)", sync="ereq[k]?",
         assign="cur = k, gEp[k] = window_for(k), gSp[k] = upSeq[k]")
    t.tr("Ready", "Ready", select="k : id_t", guard="!ok(k)", sync="ereq[k]?")
    t.tr("Send", "Ready", sync="dgrant[cur]!", assign="resv[cur] = true, resE[cur] = gEp[cur]")
    return t


def reservation() -> T:
    t = T("Reservation", "const id_t i", "clock ec;")
    t.loc("Free", init=True, x=0, y=0)
    t.loc("Held", "ec <= resE[i] + G", x=240, y=0)
    t.tr("Free", "Held", sync="dgrant[i]?", assign="ec = 0")
    t.tr("Held", "Held", sync="dgrant[i]?", assign="ec = 0")
    t.tr("Held", "Free", guard="ec >= resE[i] + G", assign="resv[i] = false")
    return t


def forklift() -> T:
    t = T("Forklift", "", "clock f;")
    t.loc("Far", init=True, x=0, y=0)
    t.loc("Seen", "f <= H", x=220, y=0)
    t.loc("In", "f <= P", x=440, y=0)
    t.tr("Far", "Seen", assign="fork_seen = true, f = 0")
    t.tr("Seen", "In", guard="f >= H", assign="fork_seen = false, fork_in = true, f = 0")
    t.tr("In", "Far", guard="f >= P", assign="fork_in = false")
    return t


QUERIES = [
    ("A[] not (incross[0] && incross[1])", "An toan: khong bao gio hai AGV cung trong giao cat"),
    ("A[] not (fork_in && (incross[0] || incross[1]))", "An toan: khong bao gio AGV va xe nang cung trong giao cat"),
    ("A[] not deadlock", "Khong ket cung thoi gian (khong co trang thai ma thoi gian khong troi tiep va khong buoc nao di duoc)"),
    ("E<> incross[0]", "AGV A co the qua giao cat (mo hinh khong tam thuong)"),
    ("E<> incross[1]", "AGV B co the qua giao cat"),
    ("E<> AGV(0).Restart", "AGV A co the dung o vach roi khoi dong lai qua giao cat"),
]


def build(design: int, budget: int, loss: bool = True) -> str:
    temps = [agv(), uplink(), downlink(), edge(), reservation(), forklift()]
    system = """A0 = AGV(0); A1 = AGV(1);
U0 = Uplink(0); U1 = Uplink(1);
D0 = Downlink(0); D1 = Downlink(1);
R0 = Reservation(0); R1 = Reservation(1);
E = Edge(); F = Forklift();
system A0, A1, U0, U1, D0, D1, E, R0, R1, F;"""
    q = "".join(f"<query><formula>{escape(f)}</formula><comment>{escape(cmt)}</comment></query>" for f, cmt in QUERIES)
    q = q.replace("AGV(0).Restart", "A0.Restart")
    return ("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"
            "<!DOCTYPE nta PUBLIC '-//Uppaal Team//DTD Flat System 1.1//EN' 'http://www.it.uu.se/research/group/darts/uppaal/flat-1_2.dtd'>\n"
            f"<nta>\n<declaration>{escape(declarations(design, budget, loss))}</declaration>\n"
            + "\n".join(t.xml() for t in temps)
            + f"\n<system>{escape(system)}</system>\n<queries>{q}</queries>\n</nta>\n")


if __name__ == "__main__":
    here = Path(__file__).parent
    c = CONST
    assert c["T_ETA"] + c["T_PASS"] + 2 * c["DMAX"] + c["G"] <= c["H"], "cua so vuot tam camera"
    assert c["RETRY"] > 2 * c["DMAX"], "chu ky gui lai phai dai hon khu hoi toi da"
    (here / "vericross.xml").write_text(build(design=0, budget=2 * c["DMAX"]), encoding="utf-8")
    (here / "vericross_tight.xml").write_text(build(design=0, budget=0), encoding="utf-8")
    (here / "vericross_naive.xml").write_text(build(design=1, budget=0), encoding="utf-8")
    print("Da ghi uppaal/vericross.xml, vericross_tight.xml, vericross_naive.xml")
