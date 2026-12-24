"""Kiem chung mo hinh thoi gian LIEN TUC bang do thi vung (zone graph, DBM), khong can cai UPPAAL.

Doc chinh cac khuon trong build_uppaal.py (cung nguon voi file .xml), sinh ma C++ roi bien dich va duyet het.
Ngu nghia theo UPPAAL: kenh broadcast; dieu kien (guard) xet TRUOC khi cap nhat; ben gui cap nhat truoc ben nhan;
vi tri committed khong cho thoi gian troi; bat bien (invariant) phai dung khi o trong vi tri.
Rut gon: ngoai suy ExtraM, bo dong ho va bien khong con dung, so thu tu tinh tuong doi, gop vung bi bao ham.

    python3 uppaal/zone_check.py            chay ca ba mo hinh va phep tu kiem tra (giao thuc Fischer)

Day la cong cu do doi tu viet, KHONG thay cho viec doi chieu bang UPPAAL.
"""
from __future__ import annotations

import json, re, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import build_uppaal as B

ENGINE = r'''
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <functional>
#include <string>
#include <unordered_map>
#include <vector>
using namespace std;
typedef int b_t;                       // can = 2*c + (1 neu <=, 0 neu <)
static const b_t INF = 1<<28; static const b_t LE0 = 1;
static inline b_t le(int c){return 2*c+1;} static inline b_t lt(int c){return 2*c;}
static inline b_t add(b_t a,b_t b){return (a>=INF||b>=INF)?INF:a+b-((a|b)&1);}
//@DECL@
struct Z{ b_t m[N][N];
  bool close(){for(int k=0;k<N;k++)for(int i=0;i<N;i++){b_t a=m[i][k]; if(a>=INF)continue;
      for(int j=0;j<N;j++){b_t v=add(a,m[k][j]); if(v<m[i][j])m[i][j]=v;}}
    for(int i=0;i<N;i++) if(m[i][i]<LE0) return false; return true;}
  bool con(int i,int j,b_t b){ if(add(b,m[j][i])<LE0) return false; if(b>=m[i][j]) return true; m[i][j]=b;
    for(int a=0;a<N;a++){b_t p=add(m[a][i],b); if(p>=INF)continue; for(int c=0;c<N;c++){b_t v=add(p,m[j][c]); if(v<m[a][c])m[a][c]=v;}}
    return m[0][0]>=LE0; }
  void up(){for(int i=1;i<N;i++)m[i][0]=INF;}
  void down(){for(int j=1;j<N;j++){m[0][j]=LE0; for(int i=1;i<N;i++) if(m[i][j]<m[0][j]) m[0][j]=m[i][j];}}
  void reset(int x){for(int j=0;j<N;j++){m[x][j]=m[0][j];m[j][x]=m[j][0];} m[x][x]=LE0;}
  void freec(int x){for(int j=0;j<N;j++){ if(j!=x){m[x][j]=INF; m[j][x]=m[j][0];} } m[x][x]=LE0; m[0][x]=LE0;}
  bool sub(const Z&o)const{for(int i=0;i<N;i++)for(int j=0;j<N;j++)if(m[i][j]>o.m[i][j])return false;return true;}
  void extra(){bool ch=false; for(int i=0;i<N;i++)for(int j=0;j<N;j++){ if(i==j)continue;
      if(i&&m[i][j]<INF&&m[i][j]>le(MAXC[i])){m[i][j]=INF;ch=true;}
      else if(j&&m[i][j]<lt(-MAXC[j])){m[i][j]=lt(-MAXC[j]);ch=true;}} if(ch)close();}
};
struct C{int i,j;b_t b;};              // x_i - x_j < hoac <= b
struct Succ{S s; Z z; string name; bool commit;};
//@MODEL@
static string keyOf(const S&s){return string((const char*)&s,sizeof(S));}
static bool applyInv(const S&s,Z&z){vector<C> v; inv(s,v); for(auto&c:v) if(!z.con(c.i,c.j,c.b)) return false; return true;}
static void subtract(const Z&a,const Z&b,vector<Z>&out){ Z r=a; for(int i=0;i<N;i++)for(int j=0;j<N;j++){ if(i==j||b.m[i][j]>=INF||r.m[i][j]<=b.m[i][j])continue;
    Z t=r; b_t nb=b.m[i][j]; if(t.con(j,i,(b_t)(1-nb))) out.push_back(t); if(!r.con(i,j,nb)) return; } }
struct Node{S s;Z z;int par;string name;bool dead;};
int main(){ static vector<Node> nodes; unordered_map<string,vector<int>> pass; deque<int> q;
  bool hit[8]={0}; int hitNode[8]; int deadN=-1; long edges=0,kept=0;
  auto push=[&](const S&s,Z z,int par,const string&nm){ S t=s; canon(t); vector<int> act; dead(t,act); for(int x:act) z.freec(x);
    if(!applyInv(t,z)) return; if(!committed(t)){ z.up(); if(!applyInv(t,z)) return; } z.extra();
    string k=keyOf(t); auto&v=pass[k]; for(int id:v) if(!nodes[id].dead&&z.sub(nodes[id].z)) return;
    for(int id:v) if(!nodes[id].dead&&nodes[id].z.sub(z)){nodes[id].dead=true;}
    nodes.push_back({t,z,par,nm,false}); int id=nodes.size()-1; v.push_back(id); q.push_back(id);
    for(int k2=0;k2<NQ;k2++) if(!hit[k2]&&query(k2,t)){hit[k2]=true;hitNode[k2]=id;} };
  S s0; memset(&s0,0,sizeof s0); initS(s0); Z z0; for(int i=0;i<N;i++)for(int j=0;j<N;j++)z0.m[i][j]=LE0; push(s0,z0,-1,"bat dau");
  while(!q.empty()){ int id=q.front();q.pop_front(); if(nodes[id].dead)continue; if(nodes.size()>LIMIT){printf("{\"complete\":false,\"states\":%zu}\n",nodes.size());return 2;}
    S s=nodes[id].s; Z z=nodes[id].z; vector<Edge> es; succ(s,es); vector<Z> rem; if(deadN<0) rem.push_back(z); bool com=committed(s);
    for(auto&e:es){ Z t=z; bool ok=true; for(auto&c:e.g) if(!t.con(c.i,c.j,c.b)){ok=false;break;} if(!ok)continue; edges++;
      Z u=t; for(int x:e.r)u.reset(x);
      vector<C> iv; inv(e.t,iv); Z g=t; bool gok=true;     // dieu kien dich keo nguoc qua reset
      for(auto&c:iv){ bool ri=false,rj=false; for(int x:e.r){if(x==c.i)ri=true;if(x==c.j)rj=true;} int a=ri?0:c.i,b=rj?0:c.j;
        if(a==b){ if(c.b<LE0) gok=false; } else if(!g.con(a,b,c.b)) gok=false; if(!gok)break; }
      if(!gok)continue;
      if(!rem.empty()){ Z d=g; if(!com) d.down(); vector<Z> nr; for(auto&a:rem) subtract(a,d,nr); rem.swap(nr); }
      push(e.t,u,id,e.name); }
    if(deadN<0&&!rem.empty()) deadN=id; }
  for(auto&n:nodes) if(!n.dead) kept++;
  auto trace=[&](int id){ string o="["; vector<string> v; while(id>=0){v.push_back(nodes[id].name);id=nodes[id].par;} for(int i=v.size()-1;i>=0;i--){o+="\""+v[i]+"\"";if(i)o+=",";} return o+"]"; };
  printf("{\"complete\":true,\"states\":%ld,\"explored\":%zu,\"edges\":%ld,\"deadlock\":%s,\"deadlock_trace\":%s,\"reach\":[",kept,nodes.size(),edges,deadN>=0?"true":"false",deadN>=0?trace(deadN).c_str():"[]");
  for(int k=0;k<NQ;k++) printf("%s{\"hit\":%s,\"trace\":%s}",k?",":"",hit[k]?"true":"false",hit[k]?trace(hitNode[k]).c_str():"[]"); printf("]}\n"); }
'''


def _conj(txt):
    out, d, cur, k = [], 0, "", 0
    while k < len(txt):
        ch = txt[k]
        d += ch in "([" ; d -= ch in ")]"
        if d == 0 and txt.startswith("&&", k):
            out.append(cur.strip()); cur = ""; k += 2; continue
        cur += ch; k += 1
    return [c for c in out + [cur.strip()] if c]


def _split(txt):
    out, d, cur = [], 0, ""
    for ch in txt:
        d += ch in "([" ; d -= ch in ")]"
        if ch == "," and d == 0:
            out.append(cur.strip()); cur = ""
        else:
            cur += ch
    return [c for c in out + [cur.strip()] if c]


def gen(insts, consts, variables, funcs, queries, maxc, canon="", limit=6_000_000):
    """insts: [(ten, khuon T, {tham so: gia tri})]; variables: [(ten, kich thuoc)]; maxc: ten dong ho -> hang so lon nhat."""
    clocks, locals_, procs = [], [], []
    for name, t, par in insts:
        cl, vs = [], []
        for d in filter(None, (x.strip() for x in t.decl.replace("\n", " ").split(";"))):
            ty, rest = d.split(None, 1)
            (cl if ty == "clock" else vs).extend(x.strip() for x in rest.split(","))
        clocks += [f"{name}_{c}" for c in cl]; locals_ += [f"{name}_{v}" for v in vs]
        procs.append((name, t, par, cl, vs))
    idx = {c: k + 1 for k, c in enumerate(clocks)}
    gvars = [v for v, _ in variables]

    def tr(expr, p, sel=None):
        name, _, par, _, vs = p
        e = expr
        for v in vs:
            e = re.sub(rf"\b{v}\b", f"s.{name}_{v}", e)
        for v in gvars:
            e = re.sub(rf"(?<!\.)\b{v}\b", f"s.{v}", e)
        for k, val in {**par, **(sel or {})}.items():
            e = re.sub(rf"\b{k}\b", str(val), e)
        return re.sub(r"\b(" + "|".join(f[0] for f in funcs) + r")\(", r"\1(s,", e) if funcs else e

    def split_guard(g, p, sel=None):
        data, clk = [], []
        for c in _conj(g or ""):
            m = re.match(r"^(\w+)\s*(<=|>=|==|<|>)\s*(.+)$", c)
            if m and m.group(1) in p[3]:
                x, op, rhs = idx[f"{p[0]}_{m.group(1)}"], m.group(2), tr(m.group(3), p, sel)
                if op in ("<=", "<", "=="):
                    clk.append(f"{{{x},0,{'lt' if op == '<' else 'le'}({rhs})}}")
                if op in (">=", ">", "=="):
                    clk.append(f"{{0,{x},{'lt' if op == '>' else 'le'}(-({rhs}))}}")
            else:
                assert not any(re.search(rf"\b{x}\b", c) for x in p[3]), f"dieu kien dong ho phuc tap: {c}"
                data.append("(" + tr(c, p, sel) + ")")
        return " && ".join(data) or "true", clk

    def split_assign(a, p, sel=None):
        code, rs = [], []
        for c in _split(a or ""):
            lhs, rhs = c.split("=", 1)
            if lhs.strip() in p[3]:
                assert rhs.strip() == "0"; rs.append(idx[f"{p[0]}_{lhs.strip()}"])
            else:
                code.append(f"{tr(lhs.strip(), p, sel)} = {tr(rhs.strip(), p, sel)};")
        return " ".join(code), rs

    decl = [f"static const int N={len(clocks) + 1}; static const int NQ={len(queries)}; static const size_t LIMIT={limit};"]
    decl += [f"static const int {k}={int(v)};" for k, v in consts.items()]
    decl.append("static const int MAXC[N]={0," + ",".join(str(maxc[c.split('_', 1)[1]]) for c in clocks) + "};")
    decl.append("struct S{ signed char loc[%d]; " % len(procs) + " ".join(f"short {v}{f'[{n}]' if n else ''};" for v, n in variables)
                + " " + " ".join(f"short {v};" for v in locals_) + " };")
    M = ["struct Edge{S t; vector<C> g; vector<int> r; string name;};"]
    for f, body in funcs:
        for v in gvars:
            body = re.sub(rf"\b{v}\b", f"s.{v}", body)
        M.append(body)
    lid = [{loc[0]: k for k, loc in enumerate(t.locs)} for _, t, *_ in procs]
    M.append("static void initS(S&s){" + "".join(f"s.loc[{k}]={lid[k][p[1].init]};" for k, p in enumerate(procs)) + "}")
    M.append("static bool committed(const S&s){return false" + "".join(
        f"||s.loc[{k}]=={lid[k][l[0]]}" for k, p in enumerate(procs) for l in p[1].locs if l[3]) + ";}")
    iv = []
    for k, p in enumerate(procs):
        for l in p[1].locs:
            if l[2]:
                iv.append(f"if(s.loc[{k}]=={lid[k][l[0]]}){{" + "".join(f"v.push_back({c});" for c in split_guard(l[2], p)[1]) + "}")
    M.append("static void inv(const S&s,vector<C>&v){" + "\n".join(iv) + "}")
    # dong ho chet: khong duoc doc tren duong nao truoc khi dat lai
    dd = []
    for k, p in enumerate(procs):
        _, t, _, cl, _ = p
        for c in cl:
            rd = lambda txt: bool(txt and re.search(rf"\b{c}\b", txt))
            act = {l[0] for l in t.locs if rd(l[2])} | {e[0] for e in t.trans if rd(e[3])}
            while True:
                more = {e[0] for e in t.trans if e[1] in act and not re.search(rf"\b{c}\s*=\s*0", e[5] or "")} - act
                if not more:
                    break
                act |= more
            for l in t.locs:
                if l[0] not in act:
                    dd.append(f"if(s.loc[{k}]=={lid[k][l[0]]})v.push_back({idx[p[0] + '_' + c]});")
    M.append("static void dead(const S&s,vector<int>&v){" + "".join(dd) + "}")
    M.append("static void canon(S&s){" + canon + "}")
    M.append("static bool query(int k,const S&s){" + "".join(
        f"if(k=={k})return {q};" for k, q in enumerate(queries)) + "return false;}")
    recv, send = [], []
    for k, p in enumerate(procs):
        name, t, par, cl, vs = p
        for (a, b, sel, g, sy, asg, _n) in t.trans:
            sels = [{}] if not sel else [{sel.split(":")[0].strip(): v} for v in range(consts["NA"])]
            for sd in sels:
                dg, cg = split_guard(g, p, sd)
                code, rs = split_assign(asg, p, sd)
                nm = f"{name}:{a.split('_', 1)[1]}>{b.split('_', 1)[1]}"
                if sy and sy.endswith("?"):
                    assert not cg, "ben nhan broadcast khong duoc co dieu kien dong ho"
                    ch, ix = re.match(r"(\w+)\[(.+)\]\?", sy).groups()
                    recv.append((k, lid[k][a], lid[k][b], ch, tr(ix, p, sd), dg, code, rs, nm))
                else:
                    ch, ix = re.match(r"(\w+)\[(.+)\]!", sy).groups() if sy else ("", "0")
                    send.append((k, lid[k][a], lid[k][b], ch, tr(ix, p, sd), dg, cg, code, rs, nm))
    chans = sorted({x[3] for x in recv} | {x[3] for x in send if x[3]})
    cid = {c: k for k, c in enumerate(chans)}
    M.append("struct R{int p,to,id;};")
    M.append("static void recvs(const S&s,int ch,int ix,int from,vector<R>&v){" + "\n".join(
        f"if(from!={k}&&ch=={cid[ch]}&&s.loc[{k}]=={a}&&ix==({ix})&&({dg}))v.push_back({{{k},{b},{n}}});"
        for n, (k, a, b, ch, ix, dg, code, rs, nm) in enumerate(recv)) + "}")
    M.append("static void rapply(S&s,int id,Edge&e){switch(id){" + "\n".join(
        f'case {n}:{{{code}{"".join(f"e.r.push_back({x});" for x in rs)}e.name+=" + {nm}";}}break;'
        for n, (k, a, b, ch, ix, dg, code, rs, nm) in enumerate(recv)) + "}}")
    comset = "static bool isC(const S&s,int p){return false" + "".join(
        f"||(p=={k}&&s.loc[{k}]=={lid[k][l[0]]})" for k, p in enumerate(procs) for l in p[1].locs if l[3]) + ";}"
    M.append(comset)
    M.append(r'''static void emit(const S&s0,Edge e,int from,int to,int ch,int ix,vector<Edge>&out){
  vector<R> rv; if(ch>=0) recvs(s0,ch,ix,from,rv); bool com=committed(s0);
  function<void(size_t,Edge,bool)> go=[&](size_t k,Edge x,bool c){
    if(k>=rv.size()){ if(com&&!c)return; out.push_back(x); return; }
    size_t j=k; while(j<rv.size()&&rv[j].p==rv[k].p) j++;
    for(size_t a=k;a<j;a++){ Edge y=x; rapply(y.t,rv[a].id,y); y.t.loc[rv[a].p]=rv[a].to; go(j,y,c||isC(s0,rv[a].p)); } };
  e.t.loc[from]=to; go(0,e,isC(s0,from)); }''')
    sc = []
    for (k, a, b, ch, ix, dg, cg, code, rs, nm) in send:
        sc.append(f'if(s0.loc[{k}]=={a}){{const S&s=s0; if({dg}){{Edge e; e.t=s0; int ix={ix}; e.name="{nm}";'
                  + "".join(f"e.g.push_back({c});" for c in cg) + "".join(f"e.r.push_back({x});" for x in rs)
                  + f"{{S&s=e.t; {code}}} emit(s0,e,{k},{b},{cid[ch] if ch else -1},ix,out);}}}}")
    M.append("static void succ(const S&s0,vector<Edge>&out){" + "\n".join(sc) + "}")
    src = ENGINE.replace("//@DECL@", "\n".join(decl)).replace("//@MODEL@", "\n".join(M))
    return src.replace("struct Succ{S s; Z z; string name; bool commit;};\n", "")


def run(src) -> dict:
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "m.cpp").write_text(src)
        r = subprocess.run(["g++", "-std=c++17", "-O2", "-w", "-o", f"{d}/m", f"{d}/m.cpp"], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[:3000])
        out = subprocess.run([f"{d}/m"], capture_output=True, text=True)
        if not out.stdout:
            raise RuntimeError(f"bo kiem chung dung bat thuong, ma {out.returncode}")
        return json.loads(out.stdout)


def fischer(good=True, n=3) -> dict:
    """Tu kiem tra: giao thuc Fischer, bai mau kinh dien. Dung (cho > 2 nhip): an toan. Sai (cho >= 1): vi pham."""
    t = B.T("P", "const id_t i", "clock x;")
    t.loc("A", init=True); t.loc("Req", "x <= K"); t.loc("Wait"); t.loc("CS")
    t.tr("A", "Req", guard="id == 0", assign="x = 0")
    t.tr("Req", "Wait", guard="x <= K", assign="x = 0, id = i + 1")
    t.tr("Wait", "Req", guard="id == 0", assign="x = 0")
    t.tr("Wait", "CS", guard="x > K && id == i + 1" if good else "x >= 1 && id == i + 1")
    t.tr("CS", "A", assign="id = 0")
    pairs = "||".join(f"(s.loc[{a}]==3&&s.loc[{b}]==3)" for a in range(n) for b in range(a))
    return run(gen([(f"P{k}", t, {"i": k}) for k in range(n)], {"K": 2, "NA": n}, [("id", 0)], [], [pairs, "s.loc[0]==3"], {"x": 2}))


def vericross(design, budget, loss=True, only=None) -> dict:
    c = dict(B.CONST, DESIGN=design, BUDGET=budget, LOSS=int(loss), NA=2)
    a = B.agv(); keep = f"DESIGN == {1 - design}"
    a.trans = [t for t in a.trans if keep not in (t[3] or "")]
    insts = [("A0", a, {"i": 0}), ("A1", a, {"i": 1})]
    for nm, f in (("U", B.uplink), ("D", B.downlink), ("R", B.reservation)):
        insts += [(f"{nm}{k}", f(), {"i": k}) for k in (0, 1)]
    insts += [("E", B.edge(), {}), ("F", B.forklift(), {})]
    arr = "seq upSeq kind upKind gEp gSp dE dS gE gS resv resE incross".split()
    variables = [(v, 2) for v in arr] + [("fork_seen", 0), ("fork_in", 0)]
    ftxt = B.FUNCS.replace("for (j : id_t)", "for (int j = 0; j < NA; j++)").replace("id_t k", "int k")
    ftxt = re.sub(r"(bool|int) (ok|window_for)\(", r"static \1 \2(const S&s, ", ftxt)
    emax = c["T_ETA"] + c["T_PASS"] + budget
    assert not any("gS[" in (t[3] or "") for t in a.trans), "guard doc gS truoc khi ben gui ghi: sai ngu nghia UPPAAL"
    canon = """for(int i=0;i<2;i++){ s.kind[i]=0; s.gE[i]=0; s.gS[i]=0;
      if(s.loc[2+i]==0){s.upSeq[i]=s.seq[i];s.upKind[i]=0;} if(s.loc[4+i]==0){s.dS[i]=s.seq[i];s.dE[i]=0;}
      if(!(s.loc[8]==1&&s.E_cur==i)){s.gSp[i]=s.seq[i];s.gEp[i]=0;} if(!s.resv[i])s.resE[i]=0;
      int b=s.seq[i]; s.upSeq[i]=(s.upSeq[i]-b+8)%8; s.dS[i]=(s.dS[i]-b+8)%8; s.gSp[i]=(s.gSp[i]-b+8)%8; s.seq[i]=0; }
      if(s.loc[8]==0)s.E_cur=0; if(!s.A0_have)s.A0_Eloc=0; if(!s.A1_have)s.A1_Eloc=0;"""
    loc = {l[1]: k for k, l in enumerate(a.locs)}
    q = ["s.incross[0]&&s.incross[1]", "s.fork_in&&(s.incross[0]||s.incross[1])", "s.incross[0]", "s.incross[1]",
         f"s.loc[0]=={loc['Restart']}", f"s.loc[0]=={loc['Cross']}"]
    mx = {"x": emax, "r": emax, "c": c["T_START"], "u": c["DMAX"], "d": c["DMAX"], "ec": emax + c["G"], "f": c["H"]}
    return run(gen(insts, c, variables, [("ok", ftxt), ("window_for", "")], q, mx, canon))


def main() -> int:
    bad = 0
    g, b = fischer(True), fischer(False)
    ok = not g["reach"][0]["hit"] and g["reach"][1]["hit"] and b["reach"][0]["hit"]
    bad += not ok
    print(f"Tự kiểm tra (Fischer, 3 tiến trình): bản đúng {'an toàn' if not g['reach'][0]['hit'] else 'VI PHẠM'}, "
          f"bản cài lỗi {'bị phát hiện' if b['reach'][0]['hit'] else 'KHÔNG phát hiện'}: {'ĐẠT' if ok else 'LỆCH'}\n")
    d2 = 2 * B.CONST["DMAX"]
    names = ["hai AGV cùng trong giao cắt", "AGV và xe nâng cùng trong giao cắt", "A qua được", "B qua được",
             "A dừng rồi khởi động lại qua được", "A qua không cần dừng"]
    for title, ds, bu, safe in (("VeriCross, máy chủ chừa khứ hồi", 0, d2, True), ("VeriCross, cửa sổ sát", 0, 0, True),
                                ("Thiết kế N, cửa sổ sát", 1, 0, False)):
        r = vericross(ds, bu)
        h = [x["hit"] for x in r["reach"]]
        ok = r["complete"] and (not (h[0] or h[1]) if safe else (h[0] or h[1])) and all(h[2:5]) and not r["deadlock"]
        bad += not ok
        print(f"{title}: {r['states']} vùng, {'ĐẠT' if ok else 'LỆCH'} kỳ vọng")
        for n, x in zip(names, h):
            print(f"    {n:<40} {'có' if x else 'không'}")
        print(f"    {'kẹt thời gian (deadlock)':<40} {'có' if r['deadlock'] else 'không'}")
        if "--trace" in sys.argv:
            for k in (0, 1):
                if h[k]:
                    print("    kịch bản:", *r["reach"][k]["trace"], sep="\n      ")
            if r["deadlock"]:
                print("    kẹt:", *r["deadlock_trace"], sep="\n      ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
