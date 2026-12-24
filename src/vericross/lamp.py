"""Den giao cat cho nguoi lai xe nang. Den cung la mot khach cua giao thuc quyen di co thoi han.

Xe nang do nguoi lai, khong xin quyen, nen lop chiu loi khong cuu duoc truong hop xe nang gap AGV chet may. Den lap
o vach dung cua loi xe nang va lam viec nhu sau:

  * MAC DINH DO. Den chi xanh khi dang giu mot LOI HUA con han cua may chu: "trong D giay toi khong AGV nao duoc vao".
  * Camera thay xe nang tu xa thi tu bat xanh truoc khi xe toi; camera bo sot thi nguoi lai bam nut xin qua.
  * Den dem han tu luc GUI cau hoi (nhu AGV), va tat xanh som hon `clear` giay de xe vua qua vach kip ra khoi giao cat.
  * Mat mang, may chu tat, trinh duyet treo: khong co loi hua moi thi den tu ve do.
  * AGV dang o trong ma chua bao da ra (ke ca chet may): may chu khong hua, den do cho toi khi co nguoi xac nhan.

Menh de 11 (docs/technical-note.md, muc 6.7): neu nguoi lai chi vao khi den xanh, xe nang va AGV khong bao gio cung o
trong giao cat, voi moi do tre, mat goi, lap goi, ke ca khi AGV chet may, may chu khoi dong lai hoac camera khong thay xe nang.

Ban tin:  den -> may chu {"t": "lamp", "id": "L", "n": 12, "call": 1}
          may chu -> den {"t": "lampk", "id": "L", "n": 12, "D": 6.0}        D = 0: do
"""
from __future__ import annotations

import asyncio, json
from importlib import resources

GO, STOP, LOST = "go", "stop", "lost"


class LampClient:
    """Phan logic cua den, dung chung cho mo phong; den.html va c/vericross_client.h viet lai dung cac dong nay."""

    def __init__(self, clear: float, rho: float = 0.05, lost_after: float = 2.0):
        self.clear, self.rho, self.lost_after = clear, rho, lost_after
        self.n, self.last, self.until, self.heard = 0, 0, float("-inf"), float("-inf")
        self.sent: dict[int, float] = {}

    def ask(self, now: float) -> int:
        self.n += 1
        self.sent[self.n] = now
        self.sent.pop(self.n - 64, None)
        return self.n

    def reply(self, n: int, D: float, now: float):
        t = self.sent.pop(n, None)
        if t is None:
            return
        self.heard = now
        if n > self.last:                                    # chi theo cau tra loi moi nhat
            self.last, self.until = n, t + (1 - self.rho) * (D - self.clear)

    def left(self, now: float) -> float:
        return max(0.0, self.until - now)

    def state(self, now: float) -> str:
        return GO if now < self.until else LOST if now - self.heard > self.lost_after else STOP


class Lamp:
    """Den mo phong noi voi may chu qua UDP (chiu cung bo gay nhieu nhu AGV)."""

    def __init__(self, cfg, clock, link, edge_addr, ident="L", eps: float = 0.0):
        self.cfg, self.clock, self.link, self.edge_addr, self.id, self.eps = cfg, clock, link, edge_addr, ident, eps
        self.c, self.calls, self.transport = LampClient(cfg.fork_clear, cfg.rho), 0, None

    def local(self) -> float:
        return (1 + self.eps) * self.clock.now()

    def on_msg(self, msg, addr=None):
        if msg.get("t") == "lampk" and msg.get("id") == self.id:
            self.c.reply(int(msg["n"]), float(msg["D"]), self.local())

    def green(self) -> bool:
        return self.c.state(self.local()) == GO

    async def run(self):
        while True:
            m = {"t": "lamp", "id": self.id, "n": self.c.ask(self.local()), "call": int(self.calls > 0)}
            self.link.send(self.transport, json.dumps(m).encode(), self.edge_addr)
            await self.clock.sleep(self.cfg.lamp_poll)


def lan_ip() -> str:
    """Dia chi cua may nay trong mang noi bo (connect UDP chi chon duong di, khong gui goi nao)."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as k:
        try:
            k.connect(("10.255.255.255", 9))
            return k.getsockname()[0]
        except OSError:
            return "127.0.0.1"


async def serve(edge, host: str = "0.0.0.0", port: int = 9780, cross_name: str = "Giao cắt 1"):
    """Trang den cho dien thoai / may tinh bang (GET /) va cau hoi (GET /den?n=..&call=..) chay cung tien trinh may chu bien."""
    c = edge.cfg

    async def handle(rd: asyncio.StreamReader, wr: asyncio.StreamWriter):
        code, kind, body = 404, "text/plain; charset=utf-8", b"404"
        try:
            head = (await asyncio.wait_for(rd.readuntil(b"\r\n\r\n"), 5)).decode("latin1")
            method, path, _ = head.split("\r\n", 1)[0].split(" ", 2)
            path, _, q = path.partition("?")
            if method == "GET" and path == "/":
                code, kind = 200, "text/html; charset=utf-8"
                body = resources.files("vericross").joinpath("den.html").read_bytes()
            elif method == "GET" and path == "/den":
                a = dict(p.partition("=")[::2] for p in q.split("&") if p)
                D, why = edge.lamp_promise(a.get("call") == "1")
                code, kind = 200, "application/json"
                body = json.dumps({"n": int(a["n"]), "D": round(D, 3), "why": why, "clear": c.fork_clear, "rho": c.rho,
                                   "poll": c.lamp_poll, "name": cross_name}, ensure_ascii=False).encode()
        except (ValueError, KeyError, UnicodeDecodeError):
            code, body = 400, b"400"
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
            wr.close(); return
        try:
            wr.write(f"HTTP/1.1 {code} X\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n"
                     "Cache-Control: no-store\r\nConnection: close\r\n\r\n".encode() + body)
            await wr.drain()
        except ConnectionError:
            pass
        wr.close()
    return await asyncio.start_server(handle, host, port)
