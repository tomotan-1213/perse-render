"""屋根の形の計算。平面図の上の多角形と、面の傾き z = a*x + b*y + c の組にして返す。

kind: gable（切妻）・hip（寄棟）・irimoya（入母屋）・shed（片流れ・下屋）・flat（陸屋根）。
上の階に当たる所、隣の屋根に隠れる所は、ここで切り取る。
"""
from shapely import constrained_delaunay_triangles
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

BIG = 1e6
COPING = 40          # 笠木の厚さ
NEED = {"gable": ("eave_height", "slope", "thickness", "ridge_along", "eaves", "verges"), "hip": ("eave_height", "slope", "thickness", "eaves"),
        "irimoya": ("eave_height", "slope", "thickness", "eaves", "ridge_along", "gable"), "shed": ("eave_height", "slope", "thickness", "high", "eaves"), "flat": ("top", "thickness")}


def polys(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 1]


def tris(p):
    return [[list(c) for c in t.exterior.coords[:3]] for t in constrained_delaunay_triangles(p).geoms]


def rings(p):
    return [[list(c) for c in r.coords[:-1]] for r in (p.exterior, *p.interiors)]


def at(plane, p):
    return plane[0] * p[0] + plane[1] * p[1] + plane[2]


def height(planes, p):
    """その点の上にある面の高さ。どの面にも入らなければ、一番近い面で答える。"""
    q = Point(p[:2])
    d = min(g.distance(q) for g, _ in planes)
    return max(at(f, p) for g, f in planes if g.distance(q) <= d + 0.01)


def area(r):
    a = r["area"]
    return Polygon(a) if isinstance(a[0], (list, tuple)) else box(*a)


def validate(r, names):
    if r.get("kind") not in NEED:
        return [f"kind「{r.get('kind')}」は未対応（{'・'.join(NEED)} だけ。ほかの形は extra.py で作る）"]
    bad = [f"{k} が無い" for k in NEED[r["kind"]] if k not in r]
    if r.get("on") not in names:
        bad.append(f"storey「{r.get('on')}」という階が無い（どの階の上に架かるかを書く）")
    if r["kind"] != "flat" and "area" in r and isinstance(r["area"][0], (list, tuple)):
        bad.append("勾配のある屋根の area は長方形で書く（L 形は2枚に分け、少し重ねる）")
    if not bad and r["kind"] == "irimoya":
        x0, y0, x1, y1 = r["area"]
        W, D = (x1 - x0, y1 - y0) if r["ridge_along"] == "x" else (y1 - y0, x1 - x0)
        g = r["gable"]
        if not 0 < g.get("inset", 0) < min(W, D) / 2 or not 0 <= g.get("verge", 0) < g["inset"]:
            bad.append("gable の inset（外壁の芯から破風の壁まで）は、奥行の半分より小さく、verge（破風の出）より大きくする")
    if not bad and r["kind"] == "shed" and r["high"] not in ("north", "south", "east", "west"):
        bad.append("high に方角が要る")
    return bad


def over(r):
    """外壁の芯から屋根の端まで [西, 南, 東, 北]。"""
    e, v = r.get("eaves", 0), r.get("verges", r.get("eaves", 0))
    k = r["kind"]
    if k == "gable":
        return [v, e, v, e] if r["ridge_along"] == "x" else [e, v, e, v]
    if k == "shed":
        return [v, e, v, e] if r["high"] in ("north", "south") else [e, v, e, v]
    return [e] * 4


def footprint(r):
    a = area(r)
    if r["kind"] == "flat":
        return a.buffer(max(r.get("eaves", 0), 150), join_style="mitre")
    (x0, y0, x1, y1), o = a.bounds, over(r)
    return box(x0 - o[0], y0 - o[1], x1 + o[2], y1 + o[3])


def half(a, b, c):
    """a*x + b*y + c >= 0 の側。"""
    k = (a * a + b * b) ** 0.5
    a, b, c = a / k, b / k, c / k
    p, u = (-a * c, -b * c), (-b, a)
    q = [(p[0] + u[0] * s * BIG + a * t * BIG, p[1] + u[1] * s * BIG + b * t * BIG) for s, t in ((-1, 0), (1, 0), (1, 1), (-1, 1))]
    return Polygon(q)


def higher(f, g):
    """面 f が面 g より高い側。"""
    d = [p - q for p, q in zip(f, g)]
    return half(*d) if abs(d[0]) + abs(d[1]) > 1e-9 else (box(-BIG, -BIG, BIG, BIG) if d[2] > 0 else Polygon())


def facets(r):
    """上の面の (多角形, 傾き)。端は屋根の先まで。"""
    k, a, foot = r["kind"], area(r), footprint(r)
    if k == "flat":
        return [(a if r.get("parapet") else a.buffer(r.get("eaves", 0), join_style="mitre"), [0, 0, r["top"]])]
    (x0, y0, x1, y1), s, h = a.bounds, r["slope"], r["eave_height"]
    F = {"south": [0, s, h - s * y0], "north": [0, -s, h + s * y1], "west": [s, 0, h - s * x0], "east": [-s, 0, h + s * x1]}
    if k == "shed":
        return [(foot, F[{"north": "south", "south": "north", "east": "west", "west": "east"}[r["high"]]])]
    along = r.get("ridge_along") or ("x" if x1 - x0 >= y1 - y0 else "y")
    long, ends = (("south", "north"), ("west", "east")) if along == "x" else (("west", "east"), ("south", "north"))
    if k == "gable":
        return [(foot.intersection(higher(F[long[1 - i]], F[long[i]])), F[long[i]]) for i in (0, 1)]
    out = []
    for n in (*long, *ends):
        g = foot
        for m in F:
            if m != n:
                g = g.intersection(higher(F[m], F[n]))
        out.append([g, F[n], n])
    if k == "irimoya":
        i, v = r["gable"]["inset"], r["gable"].get("verge", 0)
        core = box(x0 + i - v, y0 - BIG, x1 - i + v, y1 + BIG) if along == "x" else box(x0 - BIG, y0 + i - v, x1 + BIG, y1 - i + v)
        for q in out:
            if q[2] in long:             # 上の切妻は、破風の先まで延ばす
                q[0] = unary_union([q[0], foot.intersection(core).intersection(higher(F[long[1 - long.index(q[2])]], q[1]))])
            else:                        # 妻側の面は、破風の壁で止める
                lim = {"west": box(-BIG, -BIG, x0 + i, BIG), "east": box(x1 - i, -BIG, BIG, BIG), "south": box(-BIG, -BIG, BIG, y0 + i), "north": box(-BIG, y1 - i, BIG, BIG)}[q[2]]
                q[0] = q[0].intersection(lim)
    return [(g, f) for g, f, _ in out if g.area > 1]


def gable_walls(r):
    """入母屋の破風の壁。縦の三角形。"""
    if r["kind"] != "irimoya":
        return []
    (x0, y0, x1, y1), s, h, i = area(r).bounds, r["slope"], r["eave_height"], r["gable"]["inset"]
    X = r["ridge_along"] == "x"
    lo, hi, a, c = (y0, y1, x0, x1) if X else (x0, x1, y0, y1)
    zb, T = h + i * s, r["thickness"]
    m = (lo + hi) / 2
    q0 = lo + i + T / s
    out = []
    for t, f in ((a + i, -1), (c - i, 1)):
        P = lambda q, z: [t, q, z] if X else [q, t, z]
        tri = [P(q0, zb), P(lo + hi - q0, zb), P(m, h + (m - lo) * s - T)]
        out.append(tri if (f == 1) == X else tri[::-1])
    return out


def segments(p):
    for ring in rings(orient(p)):
        for a, c in zip(ring, ring[1:] + ring[:1]):
            if LineString([a, c]).length > 1:
                yield a, c


def build(r, clip, others=()):
    """1枚の屋根。clip は上の階（ここを切り取る）、others は同じ階の、ほかの屋根。"""
    me, F = area(r), facets(r)
    foot = footprint(r)
    T = r["thickness"]
    lid = r["top"] + r["parapet"] - COPING if r["kind"] == "flat" and r.get("parapet") else None
    out = {"name": r.get("name", ""), "kind": r["kind"], "on": r["on"], "finish": r.get("finish", {}), "thickness": T, "gutter": r.get("gutter"), "over": over(r), "parapet": r.get("parapet", 0),
           "tile": r.get("tile"), "facets": [], "walls": gable_walls(r), "seams": [], "area": rings(me)[0],
           "walltop": [(g if r["kind"] != "flat" else me.buffer(300, join_style="mitre"), [f[0], f[1], f[2] - T] if lid is None else [0, 0, lid]) for g, f in F]}
    cut = unary_union([clip] + [area(o).difference(me) for _, o in others])
    for i, (g, f) in enumerate(F):
        p = g.difference(cut)
        for first, o in others:           # 重なる所は高い方だけを残す
            for g2, f2 in facets(o):
                q = p.intersection(g2).intersection(area(o))
                if q.area > 1:
                    d = higher(f2, f) if f2 != f else (box(-BIG, -BIG, BIG, BIG) if first else Polygon())
                    p = p.difference(q.intersection(d))
        for q in polys(p.buffer(0)):
            q = orient(q.simplify(0.001))
            edges = []
            for a, c in segments(q):
                m = Point((a[0] + c[0]) / 2, (a[1] + c[1]) / 2)
                k = "cut"
                if g.boundary.distance(m) < 0.05:
                    level = abs(at(f, a) - at(f, c)) < 0.01
                    if any(j != i and g2.distance(m) < 0.05 and abs(at(f2, m.coords[0]) - at(f, m.coords[0])) < 0.1 for j, (g2, f2) in enumerate(F)):
                        k = "ridge" if g.area and not level or f[0] or f[1] else "cut"
                    elif lid is not None:
                        k = "parapet"
                    elif foot.boundary.distance(m) < 0.05:
                        n = (c[1] - a[1], a[0] - c[0])            # 外向き
                        k = "eave" if f[0] * n[0] + f[1] * n[1] <= 0 and level else "verge"
                    elif not level:
                        k = "verge"
                edges.append([[*a, at(f, a)], [*c, at(f, c)], k])
            out["facets"].append({"rings": rings(q), "tris": tris(q), "plane": f, "edges": edges})
            if r.get("seam"):
                out["seams"] += seams(q, f, r["seam"])
    return out


def seams(q, f, step):
    """立てはぜの線。水の流れる向きに、働き幅の間隔で並べる。"""
    k = (f[0] ** 2 + f[1] ** 2) ** 0.5
    if not k:
        return []
    g, u = (f[0] / k, f[1] / k), (abs(f[1]) / k, abs(f[0]) / k)       # 傾きの向き、並べる向き
    s = [p[0] * u[0] + p[1] * u[1] for p in q.exterior.coords]
    out, n = [], int((max(s) - min(s)) // step)
    for i in range(n + 1):
        t = max(min(min(s) + step * i, max(s) - 6), min(s) + 6)
        o = (u[0] * t, u[1] * t)
        line = LineString([(o[0] - g[0] * BIG, o[1] - g[1] * BIG), (o[0] + g[0] * BIG, o[1] + g[1] * BIG)]).intersection(q)
        for ln in getattr(line, "geoms", [line]):
            if ln.geom_type == "LineString" and ln.length > 50:
                a, c = sorted(ln.coords, key=lambda p: at(f, p))
                a = (a[0] + g[0] * 4, a[1] + g[1] * 4)            # 軒先より少し手前で止める
                out.append([[*a, at(f, a)], [*c, at(f, c)]])
    return out


def zones(rs):
    """壁の上端を受け持つ範囲。先に書いた屋根を優先し、軒の出の下は、隣の屋根の範囲に入れない。"""
    A = [area(r) for r in rs]
    wide = [a.buffer(300, join_style="mitre") for a in A]
    out = []
    for i in range(len(rs)):
        own = A[i].difference(unary_union(A[:i]))
        edge = wide[i].difference(unary_union([a for j, a in enumerate(A) if j != i] + wide[:i]))
        out.append(unary_union([own, edge]))
    return out
