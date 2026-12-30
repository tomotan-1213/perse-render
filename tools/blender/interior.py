"""設備と家具の形。外形の寸法は寸法データの size に合わせる。

各関数は、中心の底を原点とし、正面を +y に向けて描く。A=左右、B=奥行、H=高さ（mm）。
"""
import json
import math
from collections import Counter

import life
import ryokan
from geom import Mesh, boards, collection
from shapely_free import room_at
from structure import SIDE


def fronts(m, x0, x1, y, z0, z1, n, mat, gap=3, t=19, grain="z", rows=None):
    """扉や引き出しの前板。y は前面。rows は下からの高さの割合。"""
    w = (x1 - x0) / n
    edges = [z0 + (z1 - z0) * r for r in (rows or [0, 1])]
    for i in range(n):
        for a, b in zip(edges, edges[1:]):
            m.box((x0 + w * i + gap / 2, y - t, a + gap / 2), (x0 + w * (i + 1) - gap / 2, y, b - gap / 2), mat, grain)


def slab_with_hole(m, a, b, hole, z0, z1, mat):
    (x0, y0), (x1, y1), (u0, v0, u1, v1) = a, b, hole
    pc = m.piece()
    for p, q in (((x0, y0), (u0, y1)), ((u1, y0), (x1, y1)), ((u0, y0), (u1, v0)), ((u0, v1), (u1, y1))):
        m.box((*p, z0), (*q, z1), mat, "x", piece=pc)


def island(m, A, B, H, f, q):
    a, b, top, fr = A / 2, B / 2, f["top"], f["front"]
    hole = (-650, b - 90 - 420, 100, b - 90)
    slab_with_hole(m, (-a, -b), (a, b), hole, H - 30, H, top)
    u0, v0, u1, v1 = hole
    m.box((u0 - 2, v0 - 2, H - 230), (u1 + 2, v1 + 2, H - 228), "@流し")
    for p, r in (((u0 - 2, v0 - 2), (u0, v1 + 2)), ((u1, v0 - 2), (u1 + 2, v1 + 2)), ((u0, v0 - 2), (u1, v0)), ((u0, v1), (u1, v1 + 2))):
        m.box((*p, H - 229), (*r, H - 30), "@流し")
    m.cyl(((u0 + u1) / 2, v0 + 90), 42, H - 228, H - 226, "@アルミ")
    # 水栓
    x, y = (u0 + u1) / 2, v0 - 48
    m.cyl((x, y), 26, H, H + 8, "@金物"), m.cyl((x, y), 14, H, H + 120, "@金物", 24)
    arc = [(x, y + 95 - 95 * math.cos(t), H + 300 + 95 * math.sin(t)) for t in (math.pi * k / 14 for k in range(15))]
    m.tube([(x, y, H + 100), (x, y, H + 300)] + arc[1:] + [(x, y + 190, H + 230)], 11, "@金物", 20)
    m.tube([(x + 12, y, H + 80), (x + 40, y, H + 84), (x + 88, y, H + 110)], 6, "@金物", 12)
    # 本体。扉の側（+y）、反対側は食卓に面する化粧板
    m.box((-a + 20, -b + 40, 80), (a - 20, b - 45, H - 32), "@下地", skip="+z")
    m.box((-a + 45, -b + 90, 0), (a - 45, b - 95, 80), "@黒")
    fronts(m, -a + 20, a - 20, b - 26, 80, H - 55, 4, fr)
    n = 6
    w = (A - 40) / n
    for i in range(n):
        m.box((-a + 20 + w * i + 0.8, -b + 21, 80), (-a + 20 + w * (i + 1) - 0.8, -b + 40, H - 32), fr, "z")
    for s in (-1, 1):
        m.box((s * (a - 1), -b + 21, 0), (s * (a - 20), b - 45, H - 30), fr, "z")


def counter(m, A, B, H, f, q):
    a, b = A / 2, B / 2
    m.box((-a, -b, H - 30), (a, b, H), f["top"], "x")
    m.box((-a + 1, -b, 80), (a - 1, b - 42, H - 31), "@下地")
    m.box((-a + 20, -b, 0), (a - 20, b - 75, 80), "@黒")
    fronts(m, -a + 1, a - 1, b - 20, 80, H - 52, 4, f["front"])
    for s in (-1, 1):
        m.box((s * a, -b, 0), (s * (a - 18), b - 21, H - 30), f["front"], "z")


def ih(m, A, B, H, f, q):
    a, b = A / 2, B / 2
    m.box((-a, -b, 0), (a, b, H), f["top"])
    for x, y, r in ((-150, 0, 100), (150, 0, 100)):
        ring(m, x, y, r, H + 0.2, "@印")
    for i in range(5):
        m.box((-60 + i * 28, b - 28, H), (-52 + i * 28, b - 20, H + 0.2), "@印")


def ring(m, x, y, r, z, mat, w=1.5, n=64):
    P = lambda k, q: (x + q * math.cos(2 * math.pi * k / n), y + q * math.sin(2 * math.pi * k / n), z)
    for k in range(n):
        m.face([P(k, r - w), P(k, r), P(k + 1, r), P(k + 1, r - w)], mat)


def hood(m, A, B, H, f, q):
    a, b, s = A / 2, B / 2, f["main"]
    m.box((-a, -b, 0), (a, b, 45), s, "x", skip="-z")
    m.face([(-a, b, 8), (a, b, 8), (a, -b, 8), (-a, -b, 8)], "@黒")
    for p, r in (((-a, -b), (a, -b + 40)), ((-a, b - 40), (a, b)), ((-a, -b), (-a + 40, b)), ((a - 40, -b), (a, b))):
        m.box((*p, 0), (*r, 8), s)
    m.box((-a, -b, 45), (a, -b + 330, H), s, "x")
    m.box((-a + 60, -b + 60, 4), (a - 60, b - 60, 7), "@アルミ")
    for i in range(4):
        m.box((a - 200 + i * 34, b, 16), (a - 182 + i * 34, b + 1.5, 28), "@黒")


def shelf(m, A, B, H, f, q):
    m.box((-A / 2, -B / 2, 0), (A / 2, B / 2, H), f["main"], "x")


def wall_tile(m, A, B, H, f, q, patterns=None):
    pat = (patterns or {}).get(f["main"], {"kind": "tiles", "width": 100, "height": 100, "gap": 3, "depth": 2})
    boards(m, (A / 2, B / 2, 0), (-1, 0, 0), (0, 0, 1), A, H, f["main"], pat, seed=q["name"])
    for x0, x1 in ((-A / 2, -A / 2 + 0.5), (A / 2 - 0.5, A / 2)):
        m.box((x0, -B / 2, 0), (x1, B / 2 - 1, H), f["main"])
    m.box((-A / 2, -B / 2, H - 0.5), (A / 2, B / 2 - 1, H), f["main"])


def vanity(m, A, B, H, f, q):
    a, b = A / 2, B / 2
    m.box((-a, -b, H - 40), (a, b, H), f["top"], "x")
    m.lathe((0, 10), [(0, H + 12), (150, H + 14), (185, H + 60), (195, H + 120), (205, H + 120), (196, H + 50), (165, H), (0, H)], "@陶器")
    m.box((-a + 2, -b, 180), (a - 2, b - 22, H - 41), "@下地"), fronts(m, -a + 2, a - 2, b - 2, 180, H - 42, 2, f["front"])
    m.tube([(0, -b + 60, H), (0, -b + 60, H + 230), (0, -b + 80, H + 250), (0, -b + 190, H + 245)], 12, "@金物")


def washer_pan(m, A, B, H, f, q):
    a, b = A / 2, B / 2
    m.box((-a, -b, 0), (a, b, 12), f["main"])
    for p, r in (((-a, -b), (a, -b + 25)), ((-a, b - 25), (a, b)), ((-a, -b), (-a + 25, b)), ((a - 25, -b), (a, b))):
        m.box((*p, 0), (*r, H), f["main"])


def bathtub(m, A, B, H, f, q):
    a, b, t = A / 2, B / 2, 70
    slab_with_hole(m, (-a, -b), (a, b), (-a + t, -b + t, a - t, b - t), H - 40, H, f["main"])
    m.box((-a, -b, 0), (a, -b + 20, H - 40), f["main"]), m.box((-a, b - 20, 0), (a, b, H - 40), f["main"])
    m.box((-a, -b, 0), (-a + 20, b, H - 40), f["main"]), m.box((a - 20, -b, 0), (a, b, H - 40), f["main"])
    lo, hi = [(-a + t + 60, -b + t + 40), (a - t - 60, -b + t + 40), (a - t - 60, b - t - 40), (-a + t + 60, b - t - 40)], [(-a + t, -b + t), (a - t, -b + t), (a - t, b - t), (-a + t, b - t)]
    m.face([(*p, 90) for p in lo], f["main"])
    for i in range(4):
        j = (i + 1) % 4
        m.face([(*hi[i], H), (*hi[j], H), (*lo[j], 90), (*lo[i], 90)][::-1], f["main"])


def toilet(m, A, B, H, f, q):
    a, b = A / 2, B / 2
    m.box((-a + 10, -b, 380), (a - 10, -b + 190, H), f["main"])
    n = 40

    def oval(k, r, z, back=0):
        t = 2 * math.pi * k / n
        return (r * a * math.cos(t), 60 + r * (b - 60) * math.sin(t) * (1 if math.sin(t) > 0 else 0.75) - back, z)
    prof = [(0.62, 0), (0.62, 120), (0.75, 260), (0.97, 385), (1, 400), (1, 415), (1, 430), (0.98, 440), (0, 444)]
    m.grid(lambda s, t: oval(s * n, *prof[min(int(round(t * 8)), 8)]), n, 8, f["main"], close_u=True)
    m.box((-a * 0.6, -b, 0), (a * 0.6, 40, 380), f["main"])


def tv_board(m, A, B, H, f, q):
    a, b, w = A / 2, B / 2, f["main"]
    for x in (-a + 90, a - 90):
        for y in (-b + 60, b - 60):
            m.tube([(x, y, 0), (x, y, 110)], [13, 18], "@黒", 16)
    m.box((-a, -b, H - 22), (a, b, H), w, "x"), m.box((-a, -b, 110), (a, b, 130), w, "x")
    for x in (-a, a - 20, -a + A / 3, a - A / 3):
        m.box((x, -b, 130), (x + 20, b - 4, H - 22), w, "z")
    m.box((-a, -b, 130), (a, -b + 8, H - 22), w, "x")
    for i in (0, 2):                       # 両端は縦格子の扉、中央は開いた棚
        x0 = -a + A / 3 * i + 22
        x1 = -a + A / 3 * (i + 1) - (2 if i == 0 else 22)
        n = 22
        s = (x1 - x0) / n
        m.box((x0, b - 18, 134), (x1, b - 14, H - 26), "@黒")
        for k in range(n):
            m.box((x0 + s * k, b - 16, 134), (x0 + s * k + s * 0.62, b - 2, H - 26), w, "z")
    m.box((-a + A / 3 + 20, -b + 8, 270), (a - A / 3, b - 30, 286), w, "x")


def tv(m, A, B, H, f, q):
    a, b = A / 2, B / 2
    m.box((-a, b - 26, 0), (a, b - 1, H), f["main"])
    m.face([(a - 6, b, 14), (-a + 6, b, 14), (-a + 6, b, H - 6), (a - 6, b, H - 6)], "@画面")
    m.box((-a, b - 1, 0), (a, b, 13), f["main"]), m.box((-a, b - 1, H - 5), (a, b, H), f["main"])
    m.box((-a, b - 1, 0), (-a + 5, b, H), f["main"]), m.box((a - 5, b - 1, 0), (a, b, H), f["main"])
    m.box((-a * 0.4, -b, H * 0.25), (a * 0.4, b - 26, H * 0.75), "@黒")


def plank_top(m, A, B, z0, z1, mat, n):
    """板をはいだ天板。幅は少しずつ変える。"""
    along = "x" if A >= B else "y"
    L, W = max(A, B), min(A, B)
    cuts = [0]
    for i in range(n):
        cuts.append(cuts[-1] + 1 + m.rng.uniform(-0.18, 0.18))
    cuts = [-W / 2 + W * c / cuts[-1] for c in cuts]
    for p, q in zip(cuts, cuts[1:]):
        if along == "x":
            m.box((-L / 2, p, z0), (L / 2, q, z1), mat, "x")
        else:
            m.box((p, -L / 2, z0), (q, L / 2, z1), mat, "y")


def table(m, A, B, H, f, q):
    w, a, b = f["main"], A / 2, B / 2
    plank_top(m, A, B, H - 28, H, w, 5 if min(A, B) > 700 else 4)
    ins, r = (70, 30) if H > 500 else (45, 19)
    for x in (-1, 1):
        for y in (-1, 1):
            px, py = x * (a - ins), y * (b - ins)
            m.tube([(px + x * 14, py + y * 14, 0), (px, py, H - 28)], [r * 0.62, r], w, 28, tone=m.rng.random())
    h = 70 if H > 500 else 40
    for y in (-1, 1):
        m.box((-a + ins, y * (b - ins) - 11, H - 28 - h), (a - ins, y * (b - ins) + 11, H - 28), w, "x")
    for x in (-1, 1):
        m.box((x * (a - ins) - 11, -b + ins, H - 28 - h), (x * (a - ins) + 11, b - ins, H - 28), w, "y")
    if H < 500:
        plank_top(m, A - 150, B - 150, 120, 134, w, 3)


def chair(m, A, B, H, f, q):
    w, a, b = f["main"], A / 2, B / 2
    seat = 430
    t = lambda: m.rng.random()
    for s in (-1, 1):
        m.tube([(s * (a - 16), b - 18, 0), (s * (a - 34), b - 42, seat - 45)], [11, 16], w, 20, tone=t())
        m.tube([(s * (a - 14), -b + 12, 0), (s * (a - 30), -b + 52, seat - 60), (s * (a - 28), -b + 50, seat + 60), (s * (a - 18), -b + 22, H - 75), (s * (a - 17), -b + 18, H - 30)], [11, 16, 16, 13, 11], w, 20, tone=t())
        m.tube([(s * (a - 27), b - 34, 215), (s * (a - 23), -b + 34, 215)], 9, w, 14, tone=t())
        m.box((s * (a - 34) - 9, -b + 55, seat - 75), (s * (a - 34) + 9, b - 45, seat - 32), w, "y")
    m.box((-a + 40, b - 52, seat - 75), (a - 40, b - 34, seat - 32), w, "x"), m.box((-a + 40, -b + 46, seat - 75), (a - 40, -b + 64, seat - 32), w, "x")
    # 背もたれ: ゆるく湾曲した幅広の板
    R = 520
    for z0, z1, th in ((H - 118, H, 17), (seat + 125, seat + 168, 13)):
        off, tone = m.piece()
        ang = math.asin((a - 6) / R)

        def fn(s, u, z0=z0, z1=z1, th=th):
            t_ = ang * (2 * s - 1)
            v = 2 * math.pi * u
            e = th / 2 * (abs(math.cos(v)) ** 0.7) * (1 if math.cos(v) > 0 else -1)
            h = (z1 - z0) / 2 * (abs(math.sin(v)) ** 0.45) * (1 if math.sin(v) > 0 else -1)
            crown = -10 * (2 * s - 1) ** 2 if z1 == H else 0
            r = R + e
            lean = -(z0 + z1 - 2 * seat) / 2 * 0.06
            return (r * math.sin(t_), -b + 40 + R * math.cos(ang) - r * math.cos(t_) + lean * 0.4 + (R - R * math.cos(ang)) * 0.0, (z0 + z1) / 2 + h * (1 + crown / 100) + (0 if h < 0 else crown * 0.4))
        m.grid(fn, 28, 24, w, close_v=True, tone=tone, size=(A / 1000, 0.3), off=off)
    m.cushion((0, 2, seat - 18), (A - 34, B - 40, 38), "@椅子の座", puff=0.25, nu=28, wrinkle=0.6, seed=3)


def sofa(m, A, B, H, f, q):
    c, a, b = f["main"], A / 2, B / 2
    arm, base, seat = 170, 150, 430
    for x in (-a + 90, a - 90):
        for y in (-b + 80, b - 80):
            m.tube([(x, y, 0), (x, y, base)], [14, 20], "@オークの脚", 20)
    m.box((-a + 25, -b + 25, base - 15), (a - 25, b - 45, base), "@黒")
    m.pad((0, 0, base + 65), (A - 12, B - 14, 150), 22, c)
    for s in (-1, 1):
        m.pad((s * (a - arm / 2), 0, (base + 590) / 2), (arm, B, 590 - base), 46, c, puff=7, axis=0, seed=2 + s)
    m.pad((0, -b + 84, (base + 640) / 2), (A - 2 * arm + 20, 160, 640 - base), 40, c, puff=6, axis=1, seed=5)
    n = 2
    w = (A - 2 * arm) / n
    for i in range(n):
        x = -a + arm + w * (i + 0.5)
        m.pad((x, 60, seat - 62), (w - 4, B - 200, 176), 42, c, puff=22, axis=2, n=20, seed=11 + i)
        tilt(m, lambda k: k.cushion((x + (i - 0.5) * 6, 0, 0), (w - 14, 190, 400), c, puff=0.55, nu=56, axis="y", wrinkle=5, seed=21 + i), (0, -b + 235, seat + 165), 11, H - 2)


def tilt(m, fn, at, deg, top):
    """部品を後ろへ傾けて置く。上端は top を超えない。"""
    n = len(m.v)
    fn(m)
    s, c = math.sin(math.radians(deg)), math.cos(math.radians(deg))
    pts = [(x, y * c - z * s + at[1], y * s + z * c + at[2]) for x, y, z in m.v[n:]]
    dz = min(0, top - max(p[2] for p in pts))
    m.v[n:] = [(x + at[0], y, z + dz) for x, y, z in pts]


def rug(m, A, B, H, f, q):
    from mathutils import noise, Vector
    a, b = A / 2, B / 2

    def fn(s, t):
        x, y = -a + A * s, -b + B * t
        e = min(1, min(a - abs(x), b - abs(y)) / 12)
        return (x + 2.5 * noise.noise(Vector((y / 130, 0, 1))), y + 2.5 * noise.noise(Vector((x / 130, 3, 1))), 1 + (H - 1) * e ** 0.5 * (0.86 + 0.14 * noise.noise(Vector((x / 25, y / 25, 0)))))
    m.grid(fn, 160, 190, f["main"], size=(A / 1000, B / 1000))


def bed(m, A, B, H, f, q):
    a, b = A / 2, B / 2           # 正面（足元）が +y
    m.box((-a, -b, 60), (a, b, 200), "@オークの脚", "x"), m.box((-a, -b, 0), (a, -b + 40, 900), "@オークの脚", "x")
    m.cushion((0, 20, 320), (A - 40, B - 60, 240), "@白い布", puff=0.08, nu=48, wrinkle=2)
    m.cushion((0, 260, H - 10), (A + 60, B - 520, 110), f["main"], puff=0.3, nu=64, wrinkle=12, seed=4)
    for s in (-1, 1):
        m.cushion((s * A * 0.25, -b + 260, H + 40), (680, 420, 150), "@白い布", puff=0.7, nu=40, wrinkle=5, seed=7 + s)


def fridge(m, A, B, H, f, q):
    a, b = A / 2, B / 2
    m.box((-a, -b, 20), (a, b - 60, H), f["main"], "z")
    for x0, x1, z0, z1 in ((-a, 0, 800, H), (0, a, 800, H), (-a, a, 420, 800), (-a, a, 30, 420)):
        m.box((x0 + 2, b - 56, z0 + 2), (x1 - 2, b, z1 - 2), f["main"], "z")


KIND = {"island": island, "counter": counter, "ih": ih, "hood": hood, "shelf": shelf, "wall_tile": wall_tile, "vanity": vanity, "washer_pan": washer_pan,
        "bathtub": bathtub, "toilet": toilet, "tv_board": tv_board, "tv": tv, "low_table": table, "dining_table": table, "desk": table, "chair": chair,
        "sofa": sofa, "rug": rug, "bed": bed, "fridge": fridge, **ryokan.KIND, **life.KIND}
BEVEL = {"island": 1.2, "counter": 1.2, "hood": 1.5, "shelf": 1.5, "tv_board": 1.0, "tv": 1.0, "low_table": 2.5, "dining_table": 3, "desk": 2, "chair": 0, "bathtub": 6, "toilet": 6, "vanity": 1.5, "fridge": 4, **ryokan.BEVEL, **life.BEVEL}


def place(ob, q, z):
    """正面が +y の形を、facing の向きに回して置く。"""
    fx, fy = SIDE[q.get("facing", "north")]
    ob.rotation_euler = (0, 0, math.atan2(-fx, fy))
    ob.location = (q["center"][0] / 1000, q["center"][1] / 1000, z / 1000)


MADE = {}          # 作った形。客室ごとに同じベッドや椅子を作り直さず、頂点を共有した写しを置く
PLACE = ("name", "center", "facing", "room", "bottom", "note")


def build(d, scene):
    b = d["building"]
    fl = b["levels"]["FL"]
    floor = {r["name"]: r["floor"] for r in b["rooms"]}
    nth = Counter()
    for tag, name in (("fixtures", "設備"), ("furniture", "家具")):
        col = collection(name)
        for q in b.get(tag) or []:
            w, dp, h = q["size"]
            if q.get("facing") in ("east", "west"):
                w, dp = dp, w
            fin = q.get("finish") or {}
            fin = {**{k: next(iter(fin.values()), "@下地") for k in ("main", "top", "front")}, **fin}
            z = fl + floor.get(q.get("room"), 0) + q.get("bottom", 0)
            key = json.dumps([w, dp, h, fin, {k: v for k, v in q.items() if k not in PLACE}], sort_keys=True, ensure_ascii=False)
            nth[key, q.get("room")] += 1                 # 同じ部屋に並ぶ物は、木目が同じにならないように別に作る
            key = (key, nth[key, q.get("room")])
            if key in MADE:
                ob = MADE[key].copy()
                ob.name, ob["tag"] = d["pre"] + q["name"], tag
                col.objects.link(ob)
                place(ob, q, z)
                continue
            m = Mesh(q["name"])
            fn = KIND.get(q["kind"])
            if fn is None:
                print(f"注意: 形の用意が無いので箱で置く: {q['name']}（{q['kind']}）")
                m.box((-w / 2, -dp / 2, 0), (w / 2, dp / 2, h), fin["main"])
            elif fn is wall_tile:
                fn(m, w, dp, h, fin, q, scene["patterns"])
            else:
                fn(m, w, dp, h, fin, q)
            MADE[key] = m.build(d["pre"] + q["name"], col, tag=tag, bevel=BEVEL.get(q["kind"], 0))
            place(MADE[key], q, z)


def lights(d):
    """照明器具の形。光そのものは描画のときに足す。"""
    b = d["building"]
    fl = b["levels"]["FL"]
    col = collection("照明")
    for i, q in enumerate(b.get("lights") or []):
        t = b["light_types"][q["type"]]
        x, y = q["at"]
        r = room_at(b, (x, y))
        zc, R = fl + r["ceiling"], t["diameter"] / 2
        m = Mesh(i)
        if t["kind"] == "downlight":
            m.lathe((x, y), [(R - 8, zc + 60), (R - 6, zc + 2), (R - 5, zc - 1), (R + 2, zc - 2.5), (R + 4, zc)], "@白い樹脂")
            m.face([(x + (R - 8) * math.cos(a), y + (R - 8) * math.sin(a), zc + 14) for a in (-2 * math.pi * k / 32 for k in range(32))], "@発光面")
        elif t["kind"] == "ceiling":
            m.lathe((x, y), [(0, zc - 90), (R * 0.8, zc - 88), (R * 0.97, zc - 70), (R, zc - 40), (R * 0.97, zc - 12), (R * 0.9, zc)], "@乳白カバー")
        elif t["kind"] == "lantern":          # 紙の筒の吊り下げ灯
            zb, h = fl + t["bottom"], t.get("height", t["diameter"] * 0.5)
            m.cyl((x, y), 60, zc - 22, zc, "@黒"), m.tube([(x, y, zc - 22), (x, y, zb + h)], 3, "@黒", 8)
            m.lathe((x, y), [(0, zb + 6), (R - 4, zb + 6), (R, zb + 10), (R, zb + h - 10), (R - 4, zb + h - 6), (0, zb + h - 6)], "@乳白カバー", 64)
            for z in (zb, zb + h - 12):
                m.lathe((x, y), [(R - 5, z), (R + 3, z), (R + 3, z + 12), (R - 5, z + 12)], "@造作の木", 64)
        else:
            zb = fl + t["bottom"]
            m.cyl((x, y), 48, zc - 26, zc, "@黒"), m.tube([(x, y, zc - 26), (x, y, zb + R * 0.9)], 2.2, "@黒", 8)
            h = R * 0.92
            if t["diameter"] >= 280:       # 半球の金属のかさ
                pf = [(R * math.sin(math.pi / 2 * k / 12), zb + h * math.cos(math.pi / 2 * k / 12)) for k in range(1, 13)]
                m.lathe((x, y), [(16, zb + h + 26), (17, zb + h)] + pf, "@ペンダントの外側")
                m.lathe((x, y), [(p * 0.985, z - 2) for p, z in pf][::-1], "@ペンダントの内側")
            else:                          # 筒形
                pf = [(18, zb + R * 1.3 + 20), (18, zb + R * 1.3), (R * 0.75, zb + R * 1.25), (R, zb + R * 0.9), (R, zb)]
                m.lathe((x, y), pf, "@ペンダントの外側"), m.lathe((x, y), [(p - 2, z - 1) for p, z in pf[1:]][::-1], "@ペンダントの内側")
            m.lathe((x, y), [(0, zb + 18)] + [(30 * math.sin(math.pi * k / 10), zb + 48 - 30 * math.cos(math.pi * k / 10)) for k in range(1, 9)] + [(13, zb + 90)], "@電球")
        m.build(f"照明 {d['pre']}{q['type']} {i + 1}", col, tag="light")
