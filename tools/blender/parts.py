"""階段・手すり・バルコニーと、大きな建物に出てくる建具。"""
import math

from geom import Mesh

SIDE = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0)}


# ---- 建具。F は structure.Frame（u は壁に沿う向き、d は外への向き、z は高さ） ----

def curtain(m, F, o, W, H, z, din, dout, bars, glazing):
    """方立と無目で割った、大きなガラスの壁。cols は縦の割り、rows は無目の高さ（穴の下端から）。"""
    s, h, w = f"サッシ {o['color']}", W / 2, 60
    d1, d0 = dout - 10, dout - 150
    bars(F, m, -h, h, z, z + H, d0, d1, w, s)
    n = o.get("cols") or max(1, round(W / 1500))
    zs = [z] + [z + q for q in o.get("rows") or []] + [z + H]
    for i in range(1, n):
        F.box(m, (-h + W * i / n - w / 2, d0, z + w), (-h + W * i / n + w / 2, d1, z + H - w), s, "z")
    for q in zs[1:-1]:
        F.box(m, (-h + w, d0 + 20, q - w / 2), (h - w, d1 - 5, q + w / 2), s, "u")
    for i in range(n):
        for a, c in zip(zs, zs[1:]):
            glazing(F, m, -h + W * i / n + w / 2, -h + W * (i + 1) / n - w / 2, a + w / 2, c - w / 2, (d0 + d1) / 2 + 30, "@型ガラス" if o.get("glass") == "frosted" else "@ガラス")


def lining(m, F, W, H, z, din, dout, mat, t=20, out=5):
    """三方の枠（穴の内側に張る）。"""
    h = W / 2
    for s in (-1, 1):
        F.box(m, (s * h, din - out, z), (s * (h - t), dout + out, z + H), mat, "z")
    F.box(m, (-h + t, din - out, z + H - t), (h - t, dout + out, z + H), mat, "u")


def auto(m, F, o, W, H, z, din, dout, glazing):
    """引分けの自動ドア。両脇ははめ殺し、上に開閉装置の箱。"""
    s, h, top = f"サッシ {o['color']}", W / 2, 180
    dm = (din + dout) / 2
    lining(m, F, W, H, z, din, dout, s, 40)
    F.box(m, (-h + 40, dm - 90, z + H - 40 - top), (h - 40, dm + 90, z + H - 40), s, "u")
    q = (W - 80) / 4
    for i in range(4):
        a, c, d = -h + 40 + q * i, -h + 40 + q * (i + 1), dm + (25 if i in (1, 2) else -25)
        a, c = a - (30 if i == 1 else 0), c + (30 if i == 2 else 0)
        for u0, u1, z0, z1 in ((a, a + 25, z + 5, z + H - 40 - top), (c - 25, c, z + 5, z + H - 40 - top), (a + 25, c - 25, z + 5, z + 65), (a + 25, c - 25, z + H - 90 - top, z + H - 40 - top)):
            F.box(m, (u0, d - 18, z0), (u1, d + 18, z1), s)
        glazing(F, m, a + 25, c - 25, z + 65, z + H - 90 - top, d, "@ガラス")
    F.box(m, (-h + 40, din, z - 2), (h - 40, dout, z + 2), "@アルミ", "u")


def double(m, F, o, W, H, z, din, dout):
    """両開き戸。swing の側の面にそろえ、押し棒を付ける。"""
    wood, h = f"戸 {o['color']}", W / 2
    lining(m, F, W, H, z, din, dout, f"サッシ {o['color']}" if o.get("frame") == "metal" else "@木枠", 30)
    _, sw = F.sign(o["swing"])
    face = dout if sw > 0 else din
    a, c = sorted((face - sw * 12, face - sw * 54))
    for s in (-1, 1):
        u0, u1 = sorted((s * 3, s * (h - 33)))
        F.box(m, (u0, a, z + 6), (u1, c, z + H - 33), wood, "z")
        for d, f in ((a, -1), (c, 1)):
            m.tube([F(s * 70, d + f * 45, z + 750), F(s * 70, d + f * 45, z + 1350)], 13, "@金物", 18)
            for q in (820, 1280):
                m.tube([F(s * 70, d, z + q), F(s * 70, d + f * 45, z + q)], 8, "@金物", 12)


def elevator(m, F, o, W, H, z, din, dout):
    """エレベーターの乗り場。face の側から見る、中央から開く2枚の扉と枠。"""
    _, s = F.sign(o["face"])
    f = dout if s > 0 else -din
    P = lambda u, d, q: F(u, s * d, q)
    B = lambda a, c, mat, g: m.box(P(*a), P(*c), mat, None)
    h = W / 2
    for q in (-1, 1):
        B((q * h, f + 12, z), (q * (h + 60), f - 140, z + H), "@ステンレス", "z")
        B((q * 2, f - 60, z + 8), (q * h, f - 90, z + H), f"戸 {o['color']}", "z")
    B((-h - 60, f + 12, z + H), (h + 60, f - 140, z + H + 60), "@ステンレス", "u")
    B((-h, f, z - 2), (h, f - 90, z + 3), "@アルミ", "u")
    B((h + 160, f, z + 930), (h + 240, f + 6, z + 1130), "@ステンレス", "z")       # 呼びボタン
    for q in (985, 1075):
        m.tube([P(h + 200, f + 6, z + q), P(h + 200, f + 9, z + q)], 14, "@発光面", 20)
    B((-90, f, z + H + 110), (90, f + 5, z + H + 180), "@画面", "u")


def screens(m, F, o, W, H, z, din, dout):
    """障子・襖の引違い。鴨居と敷居つき。"""
    n, h, s = o.get("panels", 2), W / 2, 36
    lining(m, F, W, H, z, din, dout, "@造作の木", s, 0)
    F.box(m, (-h, din, z - 6), (h, dout, z + 1), "@造作の木", "u")
    w = (W - 2 * s) / n
    dm = (din + dout) / 2
    for i in range(n):
        d = dm + (18 if (i in (1, 2) if n == 4 else i % 2) else -18)
        a = -h + s + w * i - (12 if i else 0)
        c = -h + s + w * (i + 1) + (12 if i < n - 1 else 0)
        slide = o.get("opened", 0) * w * ({1: -1, 2: 1}.get(i, 0) if n == 4 else -1 if i == 1 else 0)       # 4枚は中の2枚を左右へ、2枚は1枚を寄せる
        a, c = a + slide, c + slide
        z0, z1 = z + 3, z + H - s + 8
        if o["kind"] == "fusuma":
            F.box(m, (a + 18, d - 9, z0 + 18), (c - 18, d + 9, z1 - 18), f"戸 {o['color']}", "z")
            for u0, u1, q0, q1 in ((a, a + 18, z0, z1), (c - 18, c, z0, z1), (a + 18, c - 18, z0, z0 + 18), (a + 18, c - 18, z1 - 18, z1)):
                F.box(m, (u0, d - 12, q0), (u1, d + 12, q1), "@襖の縁")
            for f in (-1, 1):
                u = a + 60 if i % 2 else c - 60
                m.tube([F(u, d + f * 9, z + 950), F(u, d + f * 10.5, z + 950)], 26, "@襖の引手", 28)
            continue
        for u0, u1, q0, q1 in ((a, a + 30, z0, z1), (c - 30, c, z0, z1), (a + 30, c - 30, z0, z0 + 45), (a + 30, c - 30, z1 - 40, z1)):
            F.box(m, (u0, d - 15, q0), (u1, d + 15, q1), "@造作の木")
        k = o.get("grid", [3, 7])
        i0, i1, j0, j1 = a + 30, c - 30, z0 + 45, z1 - 40
        for q in range(1, k[0]):
            u = i0 + (i1 - i0) * q / k[0]
            F.box(m, (u - 4, d - 2, j0), (u + 4, d + 13, j1), "@造作の木", "z")
        for q in range(1, k[1]):
            v = j0 + (j1 - j0) * q / k[1]
            F.box(m, (i0, d - 2, v - 4), (i1, d + 13, v + 4), "@造作の木", "u")
        m.face([F(i0, d - 3, j0), F(i1, d - 3, j0), F(i1, d - 3, j1), F(i0, d - 3, j1)], "@障子紙")


# ---- 階段 ----

def steps(q, rise):
    """段の一覧。(踏面の手前の位置, 奥の位置, 高さ, 折り返した後か)。位置は上り口からの距離。"""
    (x0, y0, x1, y1), up = q["area"], q["up"]
    L = (y1 - y0) if up in ("north", "south") else (x1 - x0)
    n, r = q["steps"], rise / q["steps"]
    if q.get("kind", "straight") == "straight":
        g = L / (n - 1)
        return [(g * i, g * (i + 1), r * (i + 1), 0) for i in range(n - 1)], g, r
    land = q["landing"]
    k = math.ceil(n / 2)
    g = (L - land) / (k - 1)
    out = [(g * i, g * (i + 1), r * (i + 1), 0) for i in range(k - 1)]
    out.append((L - land, L, r * k, 2))
    out += [(L - land - g * i, L - land - g * (i + 1), r * (k + i + 1), 1) for i in range(n - k - 1)]
    return out, g, r


def stair(q, z, rise, col, pre):
    m = Mesh(q["name"])
    (x0, y0, x1, y1), up = q["area"], q["up"]
    u = SIDE[up]
    o = (x0 if u[0] >= 0 else x1, y0 if u[1] >= 0 else y1)
    W = (x1 - x0) if u[1] else (y1 - y0)
    # 横の位置 s は、turn（折り返した後の側）へ向かって増える
    turn = SIDE[q["turn"]] if q.get("turn") else ((1, 0) if u[1] else (0, 1))
    c = (o[0] if u[0] else (x0 if turn[0] > 0 else x1), o[1] if u[1] else (y0 if turn[1] > 0 else y1))
    P = lambda t, s, h: (c[0] + u[0] * t + turn[0] * s, c[1] + u[1] * t + turn[1] * s, z + h)
    fin = q["finish"]
    treads, g, r = steps(q, rise)
    ret = q.get("kind") == "return"
    gap = q.get("gap", 100) if ret else 0
    w = (W - gap) / 2 if ret else W
    waist = 150
    flights = [[t for t in treads if t[3] == k] for k in ((0, 1) if ret else (0,))]
    for k, F in enumerate(flights):
        s0, s1 = (0, w) if k == 0 else (w + gap, W)
        prof = [(F[0][0], F[0][2] - r)]
        for a, b, h, _ in F:
            prof += [(a, h), (b, h)]
        end = F[-1][1], F[-1][2]
        under = lambda t: F[0][2] + abs(t - F[0][0]) / g * r - r - waist
        prof += [(end[0], under(end[0])), (F[0][0], under(F[0][0]))]
        for s, d in ((s0, 1), (s1, -1)):
            m.face([P(t, s, h) for t, h in prof][::d], fin["side"])
        for i in range(len(prof)):
            (t0, h0), (t1, h1) = prof[i], prof[(i + 1) % len(prof)]
            tread = i < len(prof) - 3
            m.face([P(t0, s0, h0), P(t0, s1, h0), P(t1, s1, h1), P(t1, s0, h1)], fin["tread"] if tread else fin["side"])
        for a, b, h, _ in F:                      # 段鼻
            f = 1 if b > a else -1
            m.box(P(a - f * 1, s0 + 40, h - 1), P(a + f * 40, s1 - 40, h + 3), "@段鼻")
    if ret:
        a, b, h, _ = next(t for t in treads if t[3] == 2)
        m.box(P(a, 0, h - 200), P(b, W, h), fin["tread"])
    m.build(f"階段 {pre}{q['name']}", col, tag="stairs")
    m = Mesh(1)
    H, off = 850, 60
    lines = []
    for k, F in enumerate(flights):
        sides = ([w - off] if k == 0 else [w + gap + off]) if ret else ([off, W - off] if q.get("rail", "both") == "both" else [off])
        for s in sides:
            lines.append(([(F[0][0] + (g / 2 if k == 0 else -g / 2), F[0][2]), (F[-1][1] - (g / 2 if k == 0 else -g / 2), F[-1][2])], s, F))
    for line, s, F in lines:
        m.tube([P(t, s, h + H) for t, h in line], 18, "@手すり", 16)
        for i, (a, b, h, _) in enumerate(F):
            for f in ((0.25, 0.75) if q.get("rail_kind", "bars") == "bars" else (0.5,)):
                t = a + (b - a) * f
                top = line[0][1] + (t - line[0][0]) / (line[1][0] - line[0][0]) * (line[1][1] - line[0][1]) if line[1][0] != line[0][0] else h
                m.tube([P(t, s, h), P(t, s, top + H - 10)], 6, "@手すり子", 8)
    m.build(f"階段の手すり {pre}{q['name']}", col, tag="detail")


# ---- 手すり・バルコニー ----

def railing(q, z, col, pre, i):
    m = Mesh(i)
    H, base = q["height"], z + q.get("bottom", 0)
    kind, fin = q.get("kind", "bars"), q.get("finish") or "@手すり子"
    for a, c in zip(q["path"], q["path"][1:]):
        L = math.dist(a, c)
        u = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
        n = (-u[1], u[0])
        P = lambda t, w, h: (a[0] + u[0] * t + n[0] * w, a[1] + u[1] * t + n[1] * w, base + h)
        if kind == "wall":
            t = q.get("thickness", 120) / 2
            m.box(P(-t, -t, 0), P(L + t, t, H - 30), fin), m.box(P(-t - 10, -t - 10, H - 30), P(L + t + 10, t + 10, H), "@アルミ")
            continue
        m.box(P(-20, -20, H - 40), P(L + 20, 20, H), "@手すり")
        k = max(1, round(L / (1200 if kind == "glass" else 1500)))
        for j in range(k + 1):
            t = L * j / k
            m.box(P(t - 18, -18, 0), P(t + 18, 18, H - 40), fin)
        if kind == "glass":
            for j in range(k):
                t0, t1 = L * j / k + 28, L * (j + 1) / k - 28
                m.box(P(t0, -5, 70), P(t1, 5, H - 60), "@板ガラス")
        else:
            m.box(P(0, -12, 80), P(L, 12, 105), fin)
            s = 110
            for j in range(1, int(L / s)):
                m.box(P(j * s - 5, -5, 105), P(j * s + 5, 5, H - 40), fin)
    m.build(f"手すり {pre}{q.get('name') or i + 1}", col, tag="railing")


def balcony(q, z, col, pre):
    m = Mesh(q["name"])
    (x0, y0, x1, y1), top, t = q["area"], z + q.get("top", 0), q["thickness"]
    fin = q["finish"] if isinstance(q["finish"], dict) else {"top": q["finish"], "side": q["finish"]}
    a = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    m.face([(*p, top) for p in a], fin["top"])
    m.face([(*p, top - t) for p in a[::-1]], fin.get("side") or fin["top"])
    for p, c in zip(a, a[1:] + a[:1]):
        m.face([(*p, top - t), (*c, top - t), (*c, top), (*p, top)], fin.get("side") or fin["top"])
    m.build(f"バルコニー {pre}{q['name']}", col, tag="balcony")


def build(st, col):
    s, z = st["building"], st["building"]["fl"]
    for q in s.get("stairs") or []:
        stair(q, z, q.get("rise") or st["shapes"]["rise"], col, st["pre"])
    for q in s.get("balconies") or []:
        balcony(q, z, col, st["pre"])
    for i, q in enumerate(s.get("railings") or []):
        railing(q, z, col, st["pre"], i)
