"""寸法データから、建物と外構を組み立てる。寸法はすべて寸法データの値を使う。

ここで決めている細かい納まり（サッシの奥行、樋の位置など）は DETAIL にまとめた。
図面に無い値なので、モデルを作るたびに「仮定」として一覧に出す。
"""
import fnmatch
import math

import parts
import roof
from geom import Mesh, boards, ccw, collection

DETAIL = {
    "サッシの奥行": 85, "サッシを外壁の面から出す寸法": 10, "障子（動く枠）の見付": 38, "窓台の水切りの出": 25,
    "戸の厚さ": 36, "玄関ドアの厚さ": 50, "取っ手の高さ": 950, "基礎の水切りの出": 14,
    "屋根のはぜ（立ち上がり）の高さ": roof.HZ, "樋の受け金物の間隔": roof.BRACKET, "デッキの束の間隔": 910, "側溝（L形）の幅": 300,
}
SIDE = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0)}


def walls(d, col, patterns):
    s, b = d["shapes"], d["building"]
    fl = b["levels"]["FL"]
    m = Mesh(1)
    for band in s["bands"]:
        z0, z1 = band["z"]
        for a, c, fin in band["sides"]:
            wall_side(m, a, c, z0, z1, fin, patterns)
        for t in band["up"]:
            m.face([(*p, z1) for p in ccw(t)], b["exterior_finish"])
        for t in band["down"]:
            m.face([(*p, z0) for p in ccw(t)[::-1]], b["exterior_finish"])
    for a, c, fin, z0, za, zc in s["gable"]:
        flat = abs(za - zc) < 0.01
        if flat and fin in patterns:
            wall_side(m, a, c, z0, za, fin, patterns)
        else:
            m.face([(*a, z0), (*c, z0), (*c, zc), (*a, za)], b["exterior_finish"] if not d["pre"] else fin)
    for q in s["soffit"]:                      # 上の階が張り出した下の面
        for t in q["tris"]:
            m.face([(*p, q["z"]) for p in ccw(t)[::-1]], b["exterior_finish"])
    m.build(f"壁 {d['pre']}".strip(), col, tag="wall")
    m = Mesh(8)
    for a, c, n, z0, z1, fin in s["drops"]:    # 天井の高さが違う所の縦の面
        t = 10
        A, C = (a[0] + n[0] * t, a[1] + n[1] * t), (c[0] + n[0] * t, c[1] + n[1] * t)
        for p, q in ((a, c), (A, C)):
            m.face([(*p, z0), (*q, z0), (*q, z1), (*p, z1)], fin)
        m.face([(*a, z0), (*c, z0), (*C, z0), (*A, z0)], fin)
    if m.f:
        m.build(f"天井の見切り {d['pre']}".strip(), col, tag="detail")
    if not d["first"]:
        return

    # 基礎の上の水切り
    top = b["foundation"]["top"]
    w = Mesh(2)
    out = DETAIL["基礎の水切りの出"]
    band = next(q for q in s["bands"] if q["z"][0] == top)
    for a, c, fin in band["sides"]:
        if fin != b["exterior_finish"]:
            continue
        dx, dy = c[0] - a[0], c[1] - a[1]
        k = math.hypot(dx, dy)
        n = (dy / k, -dx / k)
        e = (dx / k * out, dy / k * out)
        lo = (a[0] - e[0], a[1] - e[1])
        w.box((lo[0] - n[0], lo[1] - n[1], top - 12), (c[0] + e[0] + n[0] * out, c[1] + e[1] + n[1] * out, top + 4), "@サッシ")
    if w.f:
        w.build("基礎の水切り", col, tag="detail")


def wall_side(m, a, c, z0, z1, fin, patterns):
    dx, dy = c[0] - a[0], c[1] - a[1]
    L = math.hypot(dx, dy)
    pat = patterns.get(fin)
    if fin == "jamb":
        m.face([(*a, z0), (*c, z0), (*c, z1), (*a, z1)], "@下地")
    elif pat and pat["kind"] in ("boards", "tiles"):
        # 模様は建物の座標にそろえ、段や角をまたいでもつなげる
        u = (dx / L, dy / L, 0)
        s = a[0] * u[0] + a[1] * u[1]
        q = dict(pat, **{"from": (-(s % pat["width"]), pat.get("base", 0) - z0)})
        boards(m, (*a, z0), u, (0, 0, 1), L, z1 - z0, fin, q, seed=f"{fin}{round(s / pat['width'])}{u}")
    else:
        m.face([(*a, z0), (*c, z0), (*c, z1), (*a, z1)], fin)


def rooms(d, col, scene):
    b, s = d["building"], d["shapes"]
    fl = b["levels"]["FL"]
    bh, bt = b.get("details", {}).get("baseboard", [60, 9])
    for r, q in zip(b["rooms"], s["rooms"]):
        z = fl + r["floor"]
        name = d["pre"] + r["name"]
        m = Mesh(name)
        pieces = scene["floors"].get(name)
        for p in q["floor"]:
            m.prism(p["rings"][0], z - 190, z - (4 if pieces else 0), r["finish"]["floor"] + ("#目地" if pieces else ""), p["tris"], bottom=False)
        for i, pc in enumerate(pieces or []):
            off, tone = m.piece()
            g = pc["grain"]
            m.face([(*p, z) for p in ccw(pc["ring"])], r["finish"]["floor"], g, off, tone)
            for a, c in zip(ccw(pc["ring"]), ccw(pc["ring"])[1:] + ccw(pc["ring"])[:1]):
                m.face([(*a, z - 4), (*c, z - 4), (*c, z), (*a, z)], r["finish"]["floor"], g, off, tone)
        if m.f:
            m.build(f"床 {name}", col, tag="floor")
        if r.get("open"):
            continue
        m = Mesh(name + "c")
        zc = fl + r["ceiling"]
        fin = r["finish"]["ceiling"]
        pat = scene["patterns"].get(fin)
        if name in scene.get("ceil_pieces", {}):
            for pc in scene["ceil_pieces"][name]:
                off, tone = m.piece()
                m.face([(*p, zc) for p in ccw(pc["ring"])[::-1]], fin, pc["grain"], off, tone)
            for t in scene["ceilings"][name]:
                m.face([(*p, zc + 4) for p in ccw(t)[::-1]], fin + "#目地")
        elif pat and pat["kind"] == "boards":
            x0, y0 = [min(p[k] for q_ in q["net"] for p in q_["rings"][0]) for k in (0, 1)]
            x1, y1 = [max(p[k] for q_ in q["net"] for p in q_["rings"][0]) for k in (0, 1)]
            boards(m, (x0, y1, zc), (1, 0, 0), (0, -1, 0), x1 - x0, y1 - y0, fin, dict(pat, along="u"), seed=name)
        else:
            for t in scene["ceilings"][name]:
                m.face([(*p, zc) for p in ccw(t)[::-1]], fin)
        m.build(f"天井 {name}", col, tag="ceiling")
        if r["finish"].get("base") and q["edges"]:
            m = Mesh(name + "b")
            for a, c in q["edges"]:
                L = math.dist(a, c)
                u = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
                n = (-u[1], u[0])          # 部屋の内側（輪郭は左回り）
                P = lambda t, w, h: (a[0] + u[0] * t + n[0] * w, a[1] + u[1] * t + n[1] * w, z + h)
                prof = [(0, 0), (bt, 0), (bt, bh - 3), (bt - 3, bh), (0, bh)]
                off, tone = m.piece()
                for (w0, h0), (w1, h1) in zip(prof, prof[1:]):
                    m.face([P(0, w0, h0), P(L, w0, h0), P(L, w1, h1), P(0, w1, h1)][::-1], r["finish"]["base"], None, off, tone)
                for t in (0, L):
                    m.face([P(t, w, h) for w, h in prof][:: 1 if t else -1], r["finish"]["base"], None, off, tone)
            m.build(f"巾木 {name}", col, tag="detail")


class Frame:
    """建具1つの座標。u は壁に沿う向き、d は外（または基準の側）への向き、z は高さ（GL から）。"""

    def __init__(self, o, ext, line_side):
        self.o, self.x = o, o["along"] == "x"
        self.cx, self.cy = o["center"]
        self.s = line_side

    def __call__(self, u, d, z):
        return (self.cx + u, self.cy + d * self.s, z) if self.x else (self.cx + d * self.s, self.cy + u, z)

    def box(self, m, a, b, mat, grain=None, piece=None):
        g = {"u": "x" if self.x else "y", "z": "z", "d": "y" if self.x else "x"}.get(grain)
        m.box(self(*a), self(*b), mat, g, piece=piece)

    def sign(self, side):
        """方角 side が、壁に沿う向き（hinge・slide）か厚さの向き（swing）でどちらの符号か。"""
        v = SIDE[side]
        return v[0 if self.x else 1], v[1 if self.x else 0] * self.s


def openings(d, col):
    from shapely_free import outward
    b = d["building"]
    fl = b["levels"]["FL"]
    det = b.get("details", {})
    cw, cp = det.get("casing", [25, 10])
    for o in b.get("openings") or []:
        ext, e = outward(b, o)
        F = Frame(o, ext is not None, ext or 1)
        if ext is not None:
            din, dout = -e["inside"], e["outside"]
        else:
            t = next(w["thickness"] for w in b["walls"].get("interior", []) if on_wall(o, w)) / 2
            din, dout = -t, t
        W, H, z = o["width"], o["height"], fl + o["sill"]
        m = Mesh(o["id"])
        k = o["kind"]
        if k == "curtain":
            parts.curtain(m, F, o, W, H, z, din, dout, bars, glazing)
        elif k == "auto":
            parts.auto(m, F, o, W, H, z, din, dout, glazing)
        elif k == "double":
            parts.double(m, F, o, W, H, z, din, dout)
        elif k == "elevator":
            parts.elevator(m, F, o, W, H, z, din, dout)
        elif k in ("shoji", "fusuma"):
            parts.screens(m, F, o, W, H, z, din, dout)
        elif k == "open":
            parts.lining(m, F, W, H, z, din, dout, o.get("frame_finish") or "@木枠")
        elif k in ("sliding", "fixed", "casement", "awning"):
            window(m, F, o, W, H, z, din, dout, cw, cp, det.get("window_frame", 40))
        else:
            door(m, F, o, W, H, z, din, dout, cw, cp)
        m.build(f"建具 {d['pre']}{o['id']}", col, tag="opening", bevel=0)["exterior"] = int(ext is not None)


def on_wall(o, w):
    (x, y), (x0, y0), (x1, y1) = o["center"], w["from"], w["to"]
    return (x0 == x1 == x and min(y0, y1) <= y <= max(y0, y1) and o["along"] == "y") or (y0 == y1 == y and min(x0, x1) <= x <= max(x0, x1) and o["along"] == "x")


def bars(F, m, u0, u1, z0, z1, d0, d1, w, mat, w_bottom=None):
    """四方の枠。"""
    wb = w_bottom or w
    F.box(m, (u0, d0, z0), (u0 + w, d1, z1), mat, "z")
    F.box(m, (u1 - w, d0, z0), (u1, d1, z1), mat, "z")
    F.box(m, (u0 + w, d0, z1 - w), (u1 - w, d1, z1), mat, "u")
    F.box(m, (u0 + w, d0, z0), (u1 - w, d1, z0 + wb), mat, "u")


def glazing(F, m, u0, u1, z0, z1, d, mat):
    """複層ガラスの2枚。ごくわずかに傾け、実物のように映り込みを二重にする。"""
    for dd, tilt in ((d - 8, 0.15), (d + 8, -0.12)):
        m.face([F(u0, dd, z0), F(u1, dd + tilt, z0), F(u1, dd + tilt * 1.5, z1), F(u0, dd, z1)], mat)


def window(m, F, o, W, H, z, din, dout, cw, cp, fw):
    sash = f"サッシ {o['color']}"
    glass = "@型ガラス" if o.get("glass") == "frosted" else "@ガラス"
    d1 = dout + DETAIL["サッシを外壁の面から出す寸法"]
    d0 = d1 - DETAIL["サッシの奥行"]
    h = W / 2
    bars(F, m, -h, h, z, z + H, d0, d1, fw, sash)
    # 外のシールと水切り
    F.box(m, (-h - 8, dout, z - 8), (h + 8, dout + 3, z), "@シール"), F.box(m, (-h - 8, dout, z + H), (h + 8, dout + 3, z + H + 8), "@シール")
    F.box(m, (-h - 8, dout, z), (-h, dout + 3, z + H), "@シール"), F.box(m, (h, dout, z), (h + 8, dout + 3, z + H), "@シール")
    if o["sill"] > 100:
        out = d1 + DETAIL["窓台の水切りの出"]
        F.box(m, (-h - 10, dout, z - 14), (h + 10, out, z - 8), sash)
    s = DETAIL["障子（動く枠）の見付"]
    i0, i1, j0, j1 = -h + fw, h - fw, z + fw, z + H - fw
    if o["kind"] == "sliding":
        n = o.get("panels", 2)
        w = (i1 - i0) / n
        for i in range(n):
            back = i in (1, 2) if n == 4 else i == 0       # 内側のレール
            a = i0 + w * i - (s / 2 if i and not (n == 4 and i == 2) else 0)
            c = i0 + w * (i + 1) + (s / 2 if i < n - 1 and not (n == 4 and i == 1) else 0)
            da = d0 + 10 if back else d0 + 44
            bars(F, m, a, c, j0 - 12, j1 + 6, da, da + 30, s, sash, s + 12)
            glazing(F, m, a + s, c - s, j0 + s, j1 - s + 6, da + 15, glass)
            if (n == 2 and i == 0) or (n == 4 and i in (1, 2)):
                e = a + s / 2 if (n == 4 and i == 2) else c - s / 2
                F.box(m, (e - 9, d0 - 4, z + min(H * 0.45, 1000)), (e + 9, da, z + min(H * 0.45, 1000) + 90), "@サッシ金物")
        for dd in (d0 + 25, d0 + 59):                          # 下のレール
            F.box(m, (i0, dd - 2, z + fw), (i1, dd + 2, z + fw + 6), "@アルミ")
    elif o["kind"] == "fixed":
        glazing(F, m, i0, i1, j0, j1, (d0 + d1) / 2, glass)
        bars(F, m, i0, i1, j0, j1, (d0 + d1) / 2 - 16, (d0 + d1) / 2 + 16, 8, sash)
    else:
        bars(F, m, i0, i1, j0, j1, d0 + 14, d0 + 60, s, sash)
        glazing(F, m, i0 + s, i1 - s, j0 + s, j1 - s, d0 + 37, glass)
        zc = z + min(H * 0.5, 500)
        F.box(m, (i1 - 24, d0 - 22, zc), (i1 - 8, d0 + 14, zc + 24), "@サッシ金物"), F.box(m, (i1 - 24, d0 - 28, zc - 90), (i1 - 8, d0 - 16, zc + 24), "@サッシ金物")
    # 室内の木枠（穴の内側に見付 cw、壁から cp 出す）。床までの窓は下枠を床にそろえる
    a, c = din - cp, d0
    low = o["sill"] <= 30
    F.box(m, (-h, a, z), (-h + cw, c, z + H), "@木枠", "z"), F.box(m, (h - cw, a, z), (h, c, z + H), "@木枠", "z")
    F.box(m, (-h + cw, a, z + H - cw), (h - cw, c, z + H), "@木枠", "u")
    F.box(m, (-h + cw, din if low else a, z), (h - cw, c, z + (4 if low else cw)), "@木枠", "u")


def door(m, F, o, W, H, z, din, dout, cw, cp):
    h = W / 2
    k = o["kind"]
    if k == "entrance":
        return entrance(m, F, o, W, H, z, din, dout, cw, cp)
    frame = "@浴室の枠" if k == "bath_fold" else "@木枠"
    # 三方の枠。見付 cw は穴の外側、壁から cp 出す
    for s in (-1, 1):
        F.box(m, (s * h, din - cp, z), (s * (h + cw), dout + cp, z + H + cw), frame, "z")
        F.box(m, (s * (h - 6), din - cp, z), (s * h, dout + cp, z + H), frame, "z")
    F.box(m, (-h, din - cp, z + H), (h, dout + cp, z + H + cw), frame, "u")
    F.box(m, (-h + 6, din - cp, z + H - 6), (h - 6, dout + cp, z + H), frame, "u")
    F.box(m, (-h, din, z - 3), (h, dout, z + 1.5), "@木枠" if k != "bath_fold" else "@アルミ", "u")
    t = DETAIL["戸の厚さ"]
    i, top = h - 9, z + H - 9
    if k == "hinged":
        hs, _ = F.sign(o["hinge"])
        _, sw = F.sign(o["swing"])
        d0, d1 = sorted((sw * (dout + cp - 12), sw * (dout + cp - 12 - t)))      # 開く側の面に近づける
        leaf(m, F, -i, i, z + 8, top, d0, d1, o)
        lever(m, F, -hs * (i - 55), -hs, z + DETAIL["取っ手の高さ"], d0, d1)
        for q in (200, H / 2, H - 250):
            m.cyl(F(hs * (i + 2), sw * (dout + cp - 8), 0)[:2], 6, z + q, z + q + 90, "@金物", 12)
    elif k == "pocket":
        s, _ = F.sign(o["slide"])
        leaf(m, F, -i, i, z + 8, top, -t / 2, t / 2, o)
        for f in (-1, 1):
            F.box(m, (-s * (i - 45) - 12, f * t / 2, z + 880), (-s * (i - 45) + 12, f * (t / 2 + 1.5), z + 1040), "@金物", "z")
    elif k == "folding":
        n = 4 if W > 1200 else 2
        w = 2 * i / n
        for q in range(n):
            F.box(m, (-i + w * q + 1.5, dout - 34, z + 8), (-i + w * (q + 1) - 1.5, dout - 10, top), f"戸 {o['color']}", "z")
        for q in ([w, -w] if n == 4 else [0]):
            F.box(m, (q - 6 - 40, dout - 10, z + 900), (q + 6 - 40, dout + 14, z + 1060), "@金物", "z")
    elif k == "bath_fold":
        for a, c in ((-i, 0), (0, i)):
            bars(F, m, a + 1, c - 1, z + 8, top, -12, 12, 30, "@浴室の枠")
            m.face([F(a + 31, 0, z + 38), F(c - 31, 0, z + 38), F(c - 31, 0, top - 30), F(a + 31, 0, top - 30)], "@型ガラス")


def leaf(m, F, u0, u1, z0, z1, d0, d1, o):
    glass, wood = o.get("glass"), f"戸 {o['color']}"        # 色は建具表の指定
    if glass:
        s = 101
        bars(F, m, u0, u1, z0, z1, d0, d1, s, wood)
        dm = (d0 + d1) / 2
        m.face([F(u0 + s, dm, z0 + s), F(u1 - s, dm, z0 + s), F(u1 - s, dm, z1 - s), F(u0 + s, dm, z1 - s)], "@型ガラス" if glass == "frosted" else "@ガラス")
        for f in (d0 + 6, d1 - 6):
            bars(F, m, u0 + s, u1 - s, z0 + s, z1 - s, f - 4, f + 4, 10, wood)
    else:
        F.box(m, (u0, d0, z0), (u1, d1, z1), wood, "z")


def lever(m, F, u, s, z, d0, d1):
    for face, f in ((d0, -1), (d1, 1)):
        P = lambda a, b, c=0: F(u + a, face + f * b, z + c)
        m.tube([P(0, 0), P(0, 6)], 25, "@金物", 28)
        m.tube([P(0, 6), P(0, 42), P(s * -4, 50), P(s * -14, 54), P(s * -120, 54)], 9, "@金物", 14)


def entrance(m, F, o, W, H, z, din, dout, cw, cp):
    h, t = W / 2, DETAIL["玄関ドアの厚さ"]
    d1 = dout + 10
    d0 = d1 - 100
    fw = 40
    F.box(m, (-h, d0, z), (-h + fw, d1, z + H), "@サッシ", "z"), F.box(m, (h - fw, d0, z), (h, d1, z + H), "@サッシ", "z")
    F.box(m, (-h + fw, d0, z + H - fw), (h - fw, d1, z + H), "@サッシ", "u"), F.box(m, (-h + fw, d0, z), (h - fw, d1, z + 18), "@アルミ", "u")
    i0, i1 = -h + fw + 3, h - fw - 3
    a, c = d1 - 22 - t, d1 - 22
    F.box(m, (i0, a, z + 20), (i1, c - 6, z + H - fw - 4), f"戸 {o['color']}", "z")
    n = 7
    w = (i1 - i0) / n
    for q in range(n):                    # 外側の縦板
        F.box(m, (i0 + w * q + 1.5, c - 6, z + 20), (i0 + w * (q + 1) - 1.5, c, z + H - fw - 4), f"戸 {o['color']}", "z")
    hs, _ = F.sign(o["hinge"])
    u = -hs * (h - fw - 75)
    L = 1200 if "1,200" in str(o.get("note", "")) or "1200" in str(o.get("note", "")) else 600
    zc = z + 1000 + L * 0.1
    m.tube([F(u, c + 45, zc - L / 2), F(u, c + 45, zc + L / 2)], 14, "@サッシ金物", 20)
    for q in (-L / 2 + 120, L / 2 - 120):
        m.tube([F(u, c, zc + q), F(u, c + 45, zc + q)], 9, "@サッシ金物", 14)
    for q in (-150, 260):
        m.tube([F(u + hs * 0 - hs * -48 * 0, c, zc + q), F(u, c + 7, zc + q)], 20, "@金物", 24)
    F.box(m, (i0 + 3, d0 - 1, z + 1), (i1 - 3, d0 + 1, z + 2), "@アルミ")
    for s in (-1, 1):
        F.box(m, (s * h, din - cp, z), (s * (h - cw), d0, z + H), "@木枠", "z")
    F.box(m, (-h + cw, din - cp, z + H - cw), (h - cw, d0, z + H), "@木枠", "u")


def outdoor(d, col, patterns):
    b = d["building"]
    for i, q in enumerate(b.get("outdoor", [])):
        m = Mesh(q["name"])
        k, fin = q["kind"], q.get("finish")
        pat = patterns.get(fin)
        if k == "deck":
            x0, y0, x1, y1 = q["area"]
            p = pat or {"width": 120, "gap": 5, "thickness": 30}
            t, step = p.get("thickness", 30), p["width"] + p["gap"]
            n = round((y1 - y0 + p["gap"]) / step)
            w = (y1 - y0 + p["gap"]) / n - p["gap"]         # 端まできれいに割り付ける
            for j in range(n):
                y = y0 + j * (w + p["gap"])
                cut = x0 + (x1 - x0) * (0.5 if j % 2 else 1)
                for a, c in ((x0, cut - 1.5), (cut + 1.5, x1)) if cut < x1 else ((x0, x1),):
                    m.box((a, y, q["top"] - t), (c, y + w, q["top"]), fin, "x")
            u = Mesh(1)
            z = q["top"] - t
            nx = max(1, round((x1 - x0) / DETAIL["デッキの束の間隔"]))
            for j in range(nx + 1):
                x = min(max(x0 + (x1 - x0) * j / nx, x0 + 80), x1 - 80)
                u.box((x - 30, y0 + 25, z - 90), (x + 30, y1, z), fin, "y")
                for y in (y0 + 75, (y0 + y1) / 2, y1 - 120):
                    u.box((x - 45, y - 45, 40), (x + 45, y + 45, z - 90), fin, "z"), u.box((x - 90, y - 90, -20), (x + 90, y + 90, 40), "@コンクリート")
            u.box((x0, y0, z - 90), (x1, y0 + 25, z), fin, "x"), u.box((x0, y0 + 25, z - 90), (x0 + 25, y1, z), fin, "y"), u.box((x1 - 25, y0 + 25, z - 90), (x1, y1, z), fin, "y")
            u.build(f"外構の下地 {q['name']}", col, tag="detail", bevel=2)
        elif k in ("slab", "paving"):
            x0, y0, x1, y1 = q["area"]
            top = q["top"]
            if pat and pat["kind"] == "tiles":
                pt = dict(pat, **{"from": (((x1 - x0) % pat["width"]) / 2, 0)})
                boards(m, (x0, y0, top), (1, 0, 0), (0, 1, 0), x1 - x0, y1 - y0, fin, pt, seed=q["name"])
                h = top - q.get("bottom", 0)
                for o, u, L in (((x0, y0), (1, 0, 0), x1 - x0), ((x1, y0), (0, 1, 0), y1 - y0), ((x1, y1), (-1, 0, 0), x1 - x0), ((x0, y1), (0, -1, 0), y1 - y0)):
                    if h > 60:
                        boards(m, (*o, q.get("bottom", 0)), u, (0, 0, 1), L, h - 0.0, fin, dict(pt, height=max(h, 50), **{"from": (pt["from"][0] if u[0] else 0, 0)}), seed=q["name"] + str(u))
                    else:
                        m.face([(*o, -20), (o[0] + u[0] * L, o[1] + u[1] * L, -20), (o[0] + u[0] * L, o[1] + u[1] * L, top), (*o, top)], fin)
            else:
                m.box((x0, y0, min(-60, top - 100)), (x1, y1, top), fin)
        elif k == "road":
            (x0, y0, x1, y1), top = q["area"], q["top"]
            m.face([(x0 - 40000, y0, top), (x1 + 40000, y0, top), (x1 + 40000, y1 - DETAIL["側溝（L形）の幅"], top), (x0 - 40000, y1 - DETAIL["側溝（L形）の幅"], top)], fin)
            g, y = DETAIL["側溝（L形）の幅"], y1            # 側溝。600 ごとに目地
            x = x0 - 40000
            while x < x1 + 40000:
                pc = m.piece()
                m.box((x + 3, y - g, top - 80), (x + 597, y - 50, top + 6), "@コンクリート", "x", piece=pc), m.box((x + 3, y - 50, top - 80), (x + 597, y, max(top + 50, 0)), "@コンクリート", "x", piece=pc)
                x += 600
        elif k == "fence":
            fence(m, q, fin, pat, b)
        elif k == "post":                  # 庇を支える独立した柱。1本ずつ別の物にして、照合で芯を測る
            w, dp, h = q["size"]
            for j, (x, y) in enumerate(q.get("centers") or [q["center"]]):
                p = Mesh(j)
                p.box((x - w / 2, y - dp / 2, -60), (x + w / 2, y + dp / 2, h), fin, "z")
                p.build(f"外構 {q['name']} {j + 1}", col, tag="outdoor", bevel=5)
            continue
        else:
            continue          # 芝・砂利・植栽・車は、描画のときに置く
        m.build(f"外構 {q['name']}", col, tag="outdoor")


def fence(m, q, fin, pat, b):
    t, h = q["thickness"], q["height"]
    pts = q["path"]
    cx = sum(p[0] for p in b["site"]["boundary"]) / len(b["site"]["boundary"])
    cy = sum(p[1] for p in b["site"]["boundary"]) / len(b["site"]["boundary"])
    pat = pat or {"kind": "tiles", "width": 400, "height": 200, "gap": 8, "depth": 3, "shift": 0}
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 == x1:
            s = 1 if cx > x0 else -1
            a, c = (min(x0, x0 + s * t), min(y0, y1)), (max(x0, x0 + s * t), max(y0, y1))
        else:
            s = 1 if cy > y0 else -1
            a, c = (min(x0, x1), min(y0, y0 + s * t)), (max(x0, x1), max(y0, y0 + s * t))
        for o, u, L in (((a[0], a[1]), (1, 0, 0), c[0] - a[0]), ((c[0], a[1]), (0, 1, 0), c[1] - a[1]), ((c[0], c[1]), (-1, 0, 0), c[0] - a[0]), ((a[0], c[1]), (0, -1, 0), c[1] - a[1])):
            boards(m, (*o, 0), u, (0, 0, 1), L, h, fin, pat, seed=str(o))
        m.face([(a[0], a[1], h), (c[0], a[1], h), (c[0], c[1], h), (a[0], c[1], h)], fin)


def electrical(d, col):
    b = d["building"]
    fl = b["levels"]["FL"]
    for i, q in enumerate(b.get("electrical") or []):
        m = Mesh(i)
        n = SIDE[q["face"]]
        u = (-n[1], n[0])
        x, y = q["at"]
        P = lambda a, o, h: (x + u[0] * a + n[0] * o, y + u[1] * a + n[1] * o, fl + q["height"] + h)
        m.box(P(-35, 0, -60), P(35, 7, 60), "@白い樹脂")
        if q["kind"] == "outlet":
            for h in (22, -22):
                m.box(P(-13, 7, h - 13), P(13, 8.5, h + 13), "@白い樹脂")
                for a in (-6, 6):
                    m.box(P(a - 1, 8.4, h - 5), P(a + 1, 8.7, h + 5), "@黒")
        else:
            m.box(P(-22, 7, -48), P(22, 10, 48), "@白い樹脂")
        m.build(f"電気 {d['pre']}{q['kind']} {i + 1}", col, tag="electrical", bevel=1)


def storey(st, scene):
    """1階分。st は階の寸法データと、平面から計算した形。"""
    col = collection("建物")
    walls(st, col, scene["patterns"])
    rooms(st, col, scene)
    for o in st["building"].get("openings") or []:        # 障子・襖の開け具合は見せ方なので、寸法データでなく scene.yaml に書く
        o["opened"] = next((v for k, v in (scene.get("opened") or {}).items() if any(fnmatch.fnmatchcase(p + o["id"], k) for p in st["pres"])), 0)
    openings(st, collection("建具", col))
    electrical(st, col)
    parts.build(st, col)


def build(d, scene):
    """屋根と外構。階に属さない物。"""
    roof.build(d, collection("建物"))
    outdoor(d, collection("外構"), scene["patterns"])
