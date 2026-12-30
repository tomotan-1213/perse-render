"""屋根・破風・樋・笠木を作る。面の形は tools/roofs.py が計算した物を使う。"""
import math

from geom import Mesh, ccw

HZ = 25              # 屋根のはぜ（立ち上がり）の高さ
BRACKET = 910        # 樋の受け金物の間隔


def at(f, p):
    return f[0] * p[0] + f[1] * p[1] + f[2]


def strip(m, a, c, f, w0, w1, h0, h1, mat, end=0):
    """面 f の上で、辺 a→c（左が内側）に沿う細長い箱。w は辺から内側への位置。"""
    L = math.dist(a[:2], c[:2])
    u = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
    n = (-u[1], u[0])
    P = lambda t, w, h: (a[0] + u[0] * t + n[0] * w, a[1] + u[1] * t + n[1] * w, at(f, (a[0] + u[0] * t + n[0] * w, a[1] + u[1] * t + n[1] * w)) + h)
    lo, up = [[P(t, w, h) for t, w in ((-end, w0), (L + end, w0), (L + end, w1), (-end, w1))] for h in (h0, h1)]
    m.face(up, mat)
    for i in range(4):
        j = (i + 1) % 4
        m.face([lo[i], lo[j], up[j], up[i]], mat)


def tiles(m, q, f, size, mat):
    """桟瓦。水の流れに沿って並ぶ波形の列を、1枚ずつ少し傾けて重ねる。"""
    from shapely_free import inside
    k = math.hypot(f[0], f[1])
    g = (-f[0] / k, -f[1] / k)                       # 下る向き
    u = (-g[1], g[0])
    W, D = size[0], size[1] / math.sqrt(1 + k * k)   # 平面で見た働き長さ
    ring = q["rings"][0]
    S = [p[0] * u[0] + p[1] * u[1] for p in ring]
    T = [p[0] * g[0] + p[1] * g[1] for p in ring]
    prof = [(0.0, 30), (0.08, 44), (0.2, 50), (0.32, 40), (0.46, 20), (0.62, 12), (0.8, 16), (1.0, 30)]
    j, t = 0, max(T)
    while t > min(T) - D:
        i, s = 0, min(S)
        while s < max(S):
            c = ((s + W / 2) * u[0] + (t - D / 2) * g[0], (s + W / 2) * u[1] + (t - D / 2) * g[1])
            if inside(c, ring) and not any(inside(c, h) for h in q["rings"][1:]):
                off, tone = m.piece()
                P = lambda a, d, h: ((s + a * W) * u[0] + (t - d) * g[0], (s + a * W) * u[1] + (t - d) * g[1], at(f, ((s + a * W) * u[0] + (t - d) * g[0], (s + a * W) * u[1] + (t - d) * g[1])) + h)
                for (a0, h0), (a1, h1) in zip(prof, prof[1:]):
                    m.face([P(a0, -12, h0 + 16), P(a1, -12, h1 + 16), P(a1, D, h1), P(a0, D, h0)], mat, None, off, tone, smooth=True)
                    m.face([P(a0, -12, h0 - 2), P(a1, -12, h1 - 2), P(a1, -12, h1 + 16), P(a0, -12, h0 + 16)], mat, None, off, tone)
            s += W
            i += 1
        t -= D
        j += 1


def one(r, col, outside):
    fin, T = {"fascia": r["finish"].get("top"), "soffit": r["finish"].get("top"), **r["finish"]}, r["thickness"]
    name = (" " + r["name"]) if r["name"] else ""
    m, trim, tile = Mesh(3), Mesh(4), Mesh(6)
    sloped = r["kind"] != "flat"
    for q in r["facets"]:
        f = q["plane"]
        many = [q["rings"][0]] if len(q["rings"]) == 1 else q["tris"]
        for t in many:
            m.face([(*p, at(f, p)) for p in ccw(t)], fin["top"])
            if not r["parapet"]:
                m.face([(*p, at(f, p) - T) for p in ccw(t)[::-1]], fin["soffit"])
        if r.get("tile") and sloped:
            tiles(tile, q, f, r["tile"], fin["top"])
        for a, c, k in q["edges"]:
            down = lambda p: (p[0], p[1], p[2] - T)
            if k in ("eave", "verge"):
                m.face([down(a), down(c), c, a], fin["fascia"])
            if not sloped:
                if k == "eave":
                    strip(trim, a, c, f, -4, 60, -30, 12, fin["fascia"], 4)
                continue
            if r.get("tile"):
                if k == "ridge" and abs(a[2] - c[2]) < 1:       # 大棟
                    for w, h in ((150, 60), (125, 150), (100, 240)):
                        strip(trim, a, c, f, -1, w, h - 90, h, fin["top"], 30)
                elif k == "ridge":                              # 隅棟
                    for w, h in ((110, 60), (85, 130)):
                        strip(trim, a, c, f, -1, w, h - 70, h, fin["top"], 0)
                elif k == "verge":
                    strip(trim, a, c, f, -20, 130, -60, 62, fin["top"], 0)
            elif k == "ridge":
                strip(trim, a, c, f, 0, 130, 0, HZ + 8, fin["top"], 8)
            elif k == "verge":
                strip(trim, a, c, f, -18, 10, -30, HZ + 2, fin["top"])
    for w in r["walls"]:                                         # 入母屋の破風の壁
        m.face(w, fin.get("gable") or fin["fascia"])
    m.build("屋根" + name, col, tag="roof")
    for a, c in r["seams"]:
        f = [0, 0, 0]
        L = math.dist(a[:2], c[:2])
        g = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
        s = (c[2] - a[2]) / L
        f = [g[0] * s, g[1] * s, a[2] - (g[0] * a[0] + g[1] * a[1]) * s]
        strip(trim, a, c, f, -5, 5, 0, HZ, fin["top"])
    if trim.f:
        trim.build("屋根の金物" + name, col, tag="detail")
    if tile.f:
        tile.build("屋根の瓦" + name, col, tag="detail")
    if r.get("gutter"):
        gutters(r, col, name, outside)


def gutters(r, col, name, outside):
    g = r["gutter"]
    m = Mesh(5)
    R, fin = g["width"] / 2, g["finish"]
    E = [(a, c) for q in r["facets"] for a, c, k in q["edges"] if k == "eave"]
    for a, c in E:
        L = math.dist(a, c)
        u = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
        n = (u[1], -u[0])                                        # 外向き
        P = lambda t, w, z: (a[0] + u[0] * t + n[0] * w, a[1] + u[1] * t + n[1] * w, z)
        ext = [R * 2 + 6 if any(math.dist(p[i], e) < 1 for p in E if p != (a, c) for i in (0, 1)) else 0 for e in (a, c)]
        t0, t1, tip = -ext[0], L + ext[1], a[2]
        zc, yc = tip - 45, R + 6
        half = [(math.cos(math.pi * k / 14) * R, -math.sin(math.pi * k / 14) * R) for k in range(15)]
        for (p0, z0), (p1, z1) in zip(half, half[1:]):
            for s, off in ((1, 0), (-1, 2.5)):
                k = 1 - off / R
                m.face([P(t0, yc + p0 * k, zc + z0 * k), P(t1, yc + p0 * k, zc + z0 * k), P(t1, yc + p1 * k, zc + z1 * k), P(t0, yc + p1 * k, zc + z1 * k)][::-s], fin, smooth=True)
        for t, d in ((t0, 1), (t1, -1)):
            m.face([P(t, yc + p, zc + z) for p, z in half], fin), m.face([P(t + d, yc + p, zc + z) for p, z in half][::-1], fin)
        for p in (-R, R):
            m.tube([P(t0, yc + p, zc), P(t1, yc + p, zc)], 3.5, fin, 8)
        t = 200
        while t < L - 100:
            m.tube([P(t, 0, zc + 20), P(t, yc, zc + 8), P(t, yc + R, zc + 2)], 3, fin, 6)
            t += BRACKET
        if not g.get("pipe"):
            continue
        side = 0 if n[0] < -0.5 else 2 if n[0] > 0.5 else 1 if n[1] < 0 else 3
        end = r["over"][(side + 1) % 4]
        rp, wall, zb, foot = g["pipe"] / 2, -(r["over"][side] - outside), zc - R, g.get("to", 30)
        for t in (end - 50, L - end + 50):                       # 竪樋: 建物の角のそば
            y1 = wall + rp + 25
            m.tube([P(t, yc, zb + 8), P(t, yc, zb - 60), P(t, yc - 25, zb - 95), P(t, y1 + 25, zb - 260), P(t, y1, zb - 295), P(t, y1, foot)], rp, fin, 20)
            z = foot + 570
            while z < zb - 500:
                m.tube([P(t, y1, z), P(t, y1, z + 22)], rp + 3, fin, 20)
                m.tube([P(t, y1, z + 11), P(t, wall, z + 11)], 5, fin, 8)
                z += 900
    m.build("樋" + name, col, tag="detail")


def build(d, col):
    outside = d["storeys"][0]["building"]["walls"]["exterior"][0]["outside"]
    for r in d["roofs"]:
        one(r, col, outside)
    for st in d["storeys"]:
        for i, q in enumerate(st["shapes"]["copings"]):          # 陸屋根の立ち上がりの笠木
            m = Mesh(7)
            m.prism(q["rings"][0], q["z"], q["z"] + 40, q["finish"], q["tris"])
            for h in q["rings"][1:]:
                for a, c in zip(h, h[1:] + h[:1]):
                    m.face([(*a, q["z"]), (*c, q["z"]), (*c, q["z"] + 40), (*a, q["z"] + 40)], q["finish"])
            m.build(f"笠木 {st['pre']}{i + 1}", col, tag="roof")
