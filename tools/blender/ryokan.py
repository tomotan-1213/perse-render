"""宿の設備と家具の形（受付・本棚・床の間・大浴場・広縁など）。描き方の決まりは interior.py と同じ。

A=左右、B=奥行、H=高さ（mm）。中心の底が原点で、正面は +y。外形は寸法データの size に収める。
"""
import math

from mathutils import Vector, noise


def reception(m, A, B, H, f, q):
    """受付。正面は縦の格子、天板は張り出した石。"""
    a, b, t = A / 2, B / 2, 40
    m.box((-a, -b, H - t), (a, b, H), f["top"], "x")
    m.box((-a + 40, -b + 250, 0), (a - 40, b - 60, H - t), "@黒")
    n = round((A - 80) / 45)
    w = (A - 80) / n
    for i in range(n):
        x = -a + 40 + w * i
        m.box((x + w * 0.2, b - 60, 90), (x + w * 0.8, b - 30, H - t - 12), f["front"], "z")
    m.box((-a + 40, b - 62, 0), (a - 40, b - 40, 90), f["front"], "x")
    for s in (-1, 1):
        m.box((s * a, -b, 0), (s * (a - 40), b - 25, H - t), f["front"], "z")
    m.box((-a + 40, -b + 20, 700), (a - 40, -b + 250, 730), f["front"], "x")


def bookcase(m, A, B, H, f, q):
    """棚。books を真にすると本を並べる。"""
    a, b, t, w = A / 2, B / 2, 30, f["main"]
    m.box((-a, -b, 0), (a, -b + 12, H), w, "z")
    cols, rows = max(1, round(A / 900)), max(2, round(H / 380))
    for i in range(cols + 1):
        x = -a + (A - t) * i / cols
        m.box((x, -b + 12, 0), (x + t, b, H), w, "z")
    for j in range(rows + 1):
        z = (H - t) * j / rows
        m.box((-a, -b + 12, z), (a, b - 2, z + t), w, "x")
    if q.get("books"):
        for j in range(rows):
            for i in range(cols):
                x, end = -a + (A - t) * i / cols + t + 6, -a + (A - t) * (i + 1) / cols - 10
                end = x + (end - x) * m.rng.uniform(0.45, 1)
                while x < end - 40:
                    d, h = m.rng.uniform(14, 40), m.rng.uniform(0.6, 0.85) * (H / rows - t)
                    z = (H - t) * j / rows + t
                    m.box((x, -b + 30, z), (x + d, -b + 30 + min(B - 60, m.rng.uniform(150, 210)), z + h), f"@本{m.rng.randrange(4)}", "z")
                    x += d + 0.6


def tokonoma(m, A, B, H, f, q):
    """床の間。床板・床柱・落とし掛けと、正面の軸。"""
    a, b, w = A / 2, B / 2, f["main"]
    m.box((-a, -b, 0), (a, b, 90), w, "x")
    m.box((-a, b - 90, 0), (-a + 90, b, H), w, "z")
    m.box((-a + 90, b - 70, H - 330), (a, b - 30, H - 270), w, "x")
    m.box((-a + 90, b - 60, H - 270), (a, b - 40, H), "@鳥の子")
    m.box((-230, -b + 6, 620), (230, -b + 9, 1900), "@軸の裂地"), m.box((-170, -b + 9, 800), (170, -b + 10, 1640), "@障子紙の白")
    m.tube([(-255, -b + 14, 615), (255, -b + 14, 615)], 12, w, 16)
    m.lathe((a * 0.45, 0), [(0, 90), (55, 90), (85, 150), (95, 210), (60, 290), (32, 330), (40, 350), (34, 350), (26, 325)], "@焼き物", 40)


def zaisu(m, A, B, H, f, q):
    """座椅子。"""
    a, b = A / 2, B / 2
    m.pad((0, 20, 45), (A, B - 40, 90), 30, f["main"], puff=8, n=12)
    k = len(m.v)
    m.pad((0, 0, (H - 70) / 2), (A - 10, 60, H - 90), 26, f["main"], puff=5, axis=1, n=12)
    m.v[k:] = [(x, -b + 32 + y + 28 * (1 - z / H), z + 70) for x, y, z in m.v[k:]]


def armchair(m, A, B, H, f, q):
    """木の肘掛け椅子。"""
    a, b, w = A / 2, B / 2, f["main"]
    c = f.get("seat", "@椅子の座")
    for s in (-1, 1):
        x = s * (a - 22)
        m.tube([(x, b - 40, 0), (x, b - 55, 560)], [13, 19], w, 20)
        m.tube([(x, -b + 30, 0), (x, -b + 75, 360), (x, -b + 65, 560), (x, -b + 18, H - 20)], [13, 19, 18, 13], w, 20)
        m.box((x - 30, -b + 40, 560), (x + 22, b - 12, 584), w, "y")
        m.tube([(x, b - 52, 330), (x, -b + 72, 330)], 13, w, 16)
    for y in (b - 55, -b + 72):
        m.tube([(-a + 22, y, 330), (a - 22, y, 330)], 13, w, 16)
    for z in (H - 60, H - 170, H - 280):
        m.tube([(-a + 22, -b + 32 + (H - 20 - z) * 0.12, z), (a - 22, -b + 32 + (H - 20 - z) * 0.12, z)], 12, w, 16)
    m.pad((0, 20, 395), (A - 90, B - 110, 110), 30, c, puff=14, n=14)
    k = len(m.v)
    m.pad((0, 0, 0), (A - 96, 90, H - 420), 34, c, puff=12, axis=1, n=14)
    m.v[k:] = [(x, -b + 118 + y - z * 0.16, z + 440 + (H - 420) / 2 - 22) for x, y, z in m.v[k:]]


def round_table(m, A, B, H, f, q):
    m.cyl((0, 0), min(A, B) / 2, H - 24, H, f["main"], 64), m.cyl((0, 0), 26, 20, H - 24, f["main"], 24), m.cyl((0, 0), min(A, B) * 0.3, 0, 20, f["main"], 48)


def water(m, x0, y0, x1, y1, z):
    """湯の面。さざ波は材質で付ける。"""
    m.face([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], "@湯")


def pool(m, A, B, H, f, q):
    """石の縁の大きな浴槽。湯の面は縁の water 下（既定 30）。中に1段の腰掛け。"""
    a, b, r, w = A / 2, B / 2, 220, f["main"]
    n, k = max(1, round(A / 900)), max(1, round(B / 900))
    for s in (-1, 1):                     # 縁石。1本ずつ
        for i in range(n):
            m.box((-a + A * i / n + 1.5, s * b, H - 90), (-a + A * (i + 1) / n - 1.5, s * (b - r), H), w, "x")
        for i in range(k):
            m.box((s * a, -b + r + (B - 2 * r) * i / k + 1.5, H - 90), (s * (a - r), -b + r + (B - 2 * r) * (i + 1) / k - 1.5, H), w, "y")
        m.box((-a + 15, s * (b - 15), 0), (a - 15, s * (b - r + 15), H - 91), w, "x"), m.box((s * (a - 15), -b + r, 0), (s * (a - r + 15), b - r, H - 91), w, "y")
    m.face([(-a + r, -b + r, 6), (a - r, -b + r, 6), (a - r, b - r, 6), (-a + r, b - r, 6)], w)
    m.box((-a + r, -b + r - 10, 0), (a - r, -b + r + 380, H * 0.45), w, "x")
    water(m, -a + r - 14, -b + r - 14, a - r + 14, b - r + 14, H - q.get("water", 30))


def rock(m, c, size, mat, seed=0, n=26):
    """自然石1つ。size に収める。"""
    off = Vector((seed * 3.7, seed * 1.3, seed * 7.1))

    def fn(s, t):
        u, v = 2 * math.pi * s, math.pi * (t - 0.5)
        d = Vector((math.cos(u) * math.cos(v), math.sin(u) * math.cos(v), math.sin(v)))
        r = 1 + 0.45 * noise.noise(d * 1.2 + off) + 0.16 * noise.noise(d * 3.1 + off) + 0.05 * noise.noise(d * 8 + off)
        e = [math.copysign(abs(x) ** 0.72, x) for x in d]
        return Vector(e) * r
    k = len(m.v)
    m.grid(lambda s, t: fn(s, t), n, n // 2, mat, close_u=True, size=(2.4, 1.2), off=(seed * 0.37, seed * 0.71), tone=m.rng.random())
    P = m.v[k:]
    lo, hi = [min(p[i] for p in P) for i in range(3)], [max(p[i] for p in P) for i in range(3)]
    m.v[k:] = [tuple(c[i] + ((p[i] - lo[i]) / (hi[i] - lo[i]) - (0.5 if i < 2 else 0)) * size[i] for i in range(3)) for p in P]


def rock_pool(m, A, B, H, f, q):
    """自然石で囲んだ露天の浴槽。石は外形と高さに収める。"""
    a, b, w = A / 2, B / 2, f["main"]
    m.face([(-a + 200, -b + 200, 6), (a - 200, -b + 200, 6), (a - 200, b - 200, 6), (-a + 200, b - 200, 6)], "@湯の底")
    water(m, -a + 230, -b + 230, a - 230, b - 230, H - q.get("water", 60))
    i = 0
    for ax, L, o in (("x", A, -b), ("x", A, b), ("y", B, -a), ("y", B, a)):
        p = -L / 2
        while p < L / 2 - 60:
            s = min(m.rng.uniform(420, 860), L / 2 - p)
            if L / 2 - p - s < 260:
                s = L / 2 - p
            d = m.rng.uniform(360, 520)
            c = o - math.copysign(d / 2, o)
            h = H * m.rng.uniform(1.55, 1.9)      # 下は床に埋まる
            z = H - h * 1.0
            k = len(m.v)
            rock(m, (p + s / 2, c, z) if ax == "x" else (c, p + s / 2, z), (s * 1.0, d, h) if ax == "x" else (d, s * 1.0, h), w, seed=i + 1)
            m.v[k:] = [(x, y, max(0, v)) for x, y, v in m.v[k:]]
            p, i = p + s * 0.96, i + 1


def wash_station(m, A, B, H, f, q):
    """洗い場。席ごとに鏡・水栓・棚。"""
    a, b, w = A / 2, B / 2, f["main"]
    n = q.get("seats", 8)
    m.box((-a, -b, 0), (a, b, 420), w, "x"), m.box((-a, -b, 420), (a, -b + 40, H), w, "x")
    for i in range(n):
        x = -a + A * (i + 0.5) / n
        m.box((x - 180, -b + 40, 560), (x + 180, -b + 46, H - 60), "@鏡")
        m.box((x - 150, -b + 40, 470), (x + 150, -b + 95, 520), "@ステンレス", "x")
        m.tube([(x, -b + 95, 495), (x, -b + 200, 490), (x, -b + 215, 455)], 10, "@ステンレス", 16)
        for s in (-1, 1):
            m.cyl((x + s * 170, -b + 68), 24, 470, 520, "@ステンレス", 24)
        m.tube([(x + 215, -b + 48, 560), (x + 215, -b + 48, H - 100)], 8, "@ステンレス", 12)
        m.tube([(x + 215, -b + 60, H - 160), (x + 215, -b + 130, H - 130)], [12, 28], "@ステンレス", 20)
        for j, k in enumerate((-60, 0, 60)):
            m.cyl((x + k + 20, -b + 150), 27, 420, 580, f"@ボトル{j % 2}", 24), m.cyl((x + k + 20, -b + 150), 9, 580, 625, "@黒", 16)


def stool(m, A, B, H, f, q):
    """風呂の腰掛けと桶。"""
    a, b, w = A / 2, B / 2, f["main"]
    m.box((-a, -b, H - 28), (a, b, H), w, "x")
    for s in (-1, 1):
        m.box((s * (a - 20), -b + 10, 0), (s * (a - 45), b - 10, H - 28), w, "z")
    m.box((-a + 40, -14, H * 0.4), (a - 40, 14, H * 0.4 + 40), w, "x")


def bucket(m, A, B, H, f, q):
    r = A / 2
    m.lathe((0, 0), [(0, 0), (r * 0.92, 0), (r, H), (r - 12, H), (r * 0.92 - 12, 14), (0, 14)], f["main"], 48)
    for z in (H * 0.25, H * 0.75):
        m.lathe((0, 0), [(r * (0.92 + 0.08 * z / H) + 0.5, z - 6), (r * (0.92 + 0.08 * z / H) + 3, z), (r * (0.92 + 0.08 * z / H) + 0.5, z + 6)], "@金物", 48)


def side_table(m, A, B, H, f, q):
    a, b, w = A / 2, B / 2, f["main"]
    m.box((-a, -b, H - 22), (a, b, H), w, "x"), m.box((-a + 12, -b, 60), (a - 12, b - 24, H - 22), w, "x")
    m.box((-a + 14, b - 24, H - 190), (a - 14, b - 4, H - 26), w, "x"), m.box((-a + 14, b - 24, 62), (a - 14, b - 4, H - 194), w, "x"), m.box((-a + 40, -b + 30, 0), (a - 40, b - 60, 60), "@黒")


def paint(m, A, B, H, f, q):
    """駐車場の白線など、薄い塗り。"""
    m.box((-A / 2, -B / 2, 0), (A / 2, B / 2, H), f["main"], "x", skip="-z")


KIND = {"paint": paint, "reception": reception, "bookcase": bookcase, "tokonoma": tokonoma, "zaisu": zaisu, "armchair": armchair, "round_table": round_table, "pool": pool, "rock_pool": rock_pool,
        "wash_station": wash_station, "stool": stool, "bucket": bucket, "nightstand": side_table, "rock": lambda m, A, B, H, f, q: rock(m, (0, 0, 0), (A, B, H), f["main"], q.get("seed", 1), n=40)}
BEVEL = {"reception": 2, "bookcase": 1, "tokonoma": 2, "zaisu": 0, "armchair": 1.5, "round_table": 2, "pool": 5, "wash_station": 2, "stool": 2, "nightstand": 1.5}
