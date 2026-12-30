"""寸法データ building.yaml の読み込みと検算。モデルの元になる平面の形も計算する。

  python tools/building.py <案件>     検算し、<案件>/work/shapes.json を書く

書き方は .claude/skills/perse-drawing/references/building-yaml.md。
階・客室の型・同じ階の繰り返しは、ここで階ごとの普通の寸法データに展開する。
"""
import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

import yaml
from shapely import constrained_delaunay_triangles
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

import roofs
from roofs import polys, rings, tris

NEED = ["name", "site", "grid", "foundation", "exterior_finish", "finishes", "views", "sources", "assumptions"]
PER = ("walls", "openings", "rooms", "fixtures", "furniture", "lights", "electrical", "stairs", "columns", "railings", "balconies")
KINDS = {"sliding", "fixed", "casement", "awning", "curtain", "entrance", "auto", "hinged", "double", "pocket", "folding", "bath_fold", "elevator", "shoji", "fusuma", "open"}
SIDES = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0)}
FLIP = {"x": {"east": "west", "west": "east"}, "y": {"north": "south", "south": "north"}}
SLAB = 190          # 床の構造の厚さ（見えるのは吹き抜けの縁だけ）
OVERHANG = 400      # 上の階が張り出すとき、床から軒天までの下がり
MAX_STOREYS = 10


def load(project):
    return yaml.safe_load((Path(project) / "building.yaml").read_text(encoding="utf-8"))


def digest(path):
    # 改行の違いで別物と判定しない（Windows の git が CRLF に変えるため）
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# ---- 階の展開 ----

def placed(q, unit, at):
    """客室の型の1項目を、置く位置へ移す。mirror が x なら左右、y なら上下、xy なら両方を裏返す。"""
    W, D = unit["size"][:2]
    mirror = at.get("mirror") or ""

    def pt(p):
        x, y = (W - p[0] if "x" in mirror else p[0]), (D - p[1] if "y" in mirror else p[1])
        return [at["at"][0] + x, at["at"][1] + y, *p[2:]]
    q = copy.deepcopy(q)
    for k in ("center", "at", "from", "to"):
        if k in q:
            q[k] = pt(q[k])
    for k in ("path", "centers"):
        if k in q:
            q[k] = [pt(p) for p in q[k]]
    if "area" in q:
        a = q["area"]
        if isinstance(a[0], (list, tuple)):
            q["area"] = [pt(p) for p in a]
        else:
            (x0, y0), (x1, y1) = pt(a[:2]), pt(a[2:])
            q["area"] = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    for k in ("hinge", "swing", "slide", "facing", "face", "up", "turn"):
        for m in mirror:
            if k in q:
                q[k] = FLIP[m].get(q[k], q[k])
    for k in ("id", "name", "room"):
        if k in q:
            q[k] = f"{at['as']} {q[k]}"
    return q


def expand(b):
    """階ごとの寸法データの一覧にする。storeys の無い書き方は、1階建てとして読む。"""
    out = []
    if "storeys" not in b:
        raw = [{"name": "", "fl": b["levels"]["FL"], **{k: b[k] for k in PER if k in b}}]
    else:
        raw = b["storeys"]
    done = {}
    for s in raw:
        if "same_as" in s:
            if s["same_as"] not in done:
                raise SystemExit(f"{s['name']}: same_as の「{s['same_as']}」が、下の階に無い")
            q = {**copy.deepcopy(done[s["same_as"]]), **{k: v for k, v in s.items() if k != "same_as"}}
        else:
            q = copy.deepcopy(s)
            for at in q.pop("place", []):
                if at.get("unit") not in b.get("units", {}):
                    raise SystemExit(f"{s['name']}: units に「{at.get('unit')}」が無い")
                u = b["units"][at["unit"]]
                q.setdefault("placed", []).append([at["at"][0], at["at"][1], at["at"][0] + u["size"][0], at["at"][1] + u["size"][1]])
                for k in PER:
                    if k == "walls":
                        q.setdefault("walls", {}).setdefault("interior", []).extend(placed(w, u, at) for w in (u.get("walls") or []))
                    elif u.get(k):
                        q.setdefault(k, []).extend(placed(v, u, at) for v in u[k])
        done[q["name"]] = q
        e = q["walls"]["exterior"]
        q["walls"]["exterior"] = e if isinstance(e, list) else [e]
        for r in q["rooms"]:
            a = r["area"]
            r["ring"] = [list(p) for p in a] if isinstance(a[0], (list, tuple)) else [[a[0], a[1]], [a[2], a[1]], [a[2], a[3]], [a[0], a[3]]]
        q["levels"] = {"FL": q["fl"]}
        for k in ("details", "foundation", "light_types"):
            q[k] = b.get(k) or {}
        q["exterior_finish"] = s.get("exterior_finish", q.get("exterior_finish", b["exterior_finish"]))
        q["pre"] = q["name"] + " " if q["name"] else ""
        out.append(q)
    return out


def roof_list(b, storeys):
    if "roofs" in b:
        return [dict(r, on=r.get("storey") or (storeys[0]["name"] if len(storeys) == 1 else None)) for r in b["roofs"]]
    pts = [p for e in storeys[-1]["walls"]["exterior"] for p in e["path"]]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [dict(b["roof"], name="", on=storeys[-1]["name"], area=[min(xs), min(ys), max(xs), max(ys)])] if "roof" in b else []


# ---- 平面の形 ----

def opening_box(o, depth=400):
    (x, y), w = o["center"], o["width"] / 2
    return box(x - w, y - depth / 2, x + w, y + depth / 2) if o["along"] == "x" else box(x - depth / 2, y - w, x + depth / 2, y + w)


def exterior(s):
    """階の外壁の芯で囲む形と、外の面・内の面で囲む形。"""
    es = s["walls"]["exterior"]
    side = lambda k, f: unary_union([Polygon(e["path"]).buffer(f * e[k], join_style="mitre") for e in es])
    return unary_union([Polygon(e["path"]) for e in es]), side("outside", 1), side("inside", -1)


def interior_walls(s, line):
    out = []
    for w in s["walls"].get("interior") or []:
        (x0, y0), (x1, y1), t = w["from"], w["to"], w["thickness"] / 2
        out.append(box(min(x0, x1) - t, min(y0, y1) - t, max(x0, x1) + t, max(y0, y1) + t).intersection(line))
    for c in s.get("columns") or []:
        (x, y), (w, d) = c["at"], c["size"]
        out.append(box(x - w / 2, y - d / 2, x + w / 2, y + d / 2))
    return out


def room_poly(r):
    return Polygon(r["ring"])


def covered(s):
    """部屋のうち、天井が要る所（吹き抜けの下でない所）。"""
    return [r for r in s["rooms"] if not r.get("open")]


# ---- 検算 ----

def validate_storey(b, s):
    bad = []
    for k in ("walls", "rooms"):
        if not s.get(k):
            return [f"項目が無い: {k}"]
    lines = []
    for e in s["walls"]["exterior"]:
        path = e["path"]
        p = Polygon(path)
        if not p.is_valid or p.area <= 0:
            return ["外壁の芯の多角形が閉じていないか、交差している"]
        if not p.exterior.is_ccw:
            bad.append("外壁の芯は左回りに書く")
        for a, c in zip(path, path[1:] + path[:1]):
            if a[0] != c[0] and a[1] != c[1]:
                bad.append(f"斜めの外壁は未対応: {a}→{c}（extra.py で作る）")
        lines += [LineString([a, c]) for a, c in zip(path, path[1:] + path[:1])]
    line = exterior(s)[0]
    lines += [LineString([w["from"], w["to"]]) for w in s["walls"].get("interior") or []]
    names, boxes = set(), []
    for o in s.get("openings") or []:
        n = o["id"]
        if n in names:
            bad.append(f"建具の名前が重複: {n}")
        names.add(n)
        if o["kind"] not in KINDS:
            bad.append(f"{n}: 知らない kind「{o['kind']}」")
        for k, v in (("hinge", ("entrance", "hinged")), ("swing", ("entrance", "hinged", "double")), ("slide", ("pocket",))):
            if o["kind"] in v and o.get(k) not in SIDES:
                bad.append(f"{n}: {k} に方角が要る")
        (x, y), w = o["center"], o["width"] / 2
        span = LineString([(x - w, y), (x + w, y)] if o["along"] == "x" else [(x, y - w), (x, y + w)])
        if not any(ln.buffer(0.5, cap_style="flat").contains(span.buffer(0.1)) for ln in lines):
            bad.append(f"{n}: 穴が壁の芯の上に収まっていない（中心 {o['center']}、幅 {o['width']}）")
        q = opening_box(o, 20)
        for m, p, z0, z1 in boxes:
            if z0 < o["sill"] + o["height"] and o["sill"] < z1 and p.intersection(q).area > 1:
                bad.append(f"{n} と {m} が重なっている")
        boxes.append((n, q, o["sill"], o["sill"] + o["height"]))
    rects = [(r["name"], room_poly(r)) for r in s["rooms"]]
    for i, (n, r) in enumerate(rects):
        if any(a[0] != c[0] and a[1] != c[1] for a, c in zip(s["rooms"][i]["ring"], s["rooms"][i]["ring"][1:] + s["rooms"][i]["ring"][:1])):
            bad.append(f"{n}: 斜めの辺のある部屋は未対応")
        for m, q in rects[:i]:
            if r.intersection(q).area > 1:
                bad.append(f"部屋が重なっている: {n} と {m}")
    if len({n for n, _ in rects}) < len(rects):
        bad.append("部屋の名前が重複している")
    inside = unary_union([r for (n, r), q in zip(rects, s["rooms"]) if not q.get("outdoor")])
    gap = line.difference(inside.buffer(1)).area / 1e6
    if gap > 0.05:
        bad.append(f"どの部屋にも入らない床が {gap:.2f} m² ある")
    units = [box(*q) for q in s.get("placed", [])]
    if any(p.intersection(q).area > 1 for i, p in enumerate(units) for q in units[:i]):
        bad.append("客室の型の置き場所が重なっている")
    names = {n for n, _ in rects}
    bad += [f"{q['name']}: 部屋「{q['room']}」が無い" for k in ("fixtures", "furniture") for q in s.get(k) or [] if q.get("room") and q["room"] not in names]
    used = {s["exterior_finish"], *(e.get("finish") for e in s["walls"]["exterior"])}
    for r in s["rooms"]:
        used |= set((r.get("finish") or {}).values())
    for key in ("fixtures", "furniture", "railings", "balconies", "stairs"):
        for f in s.get(key) or []:
            v = f.get("finish")
            used |= set(v.values()) if isinstance(v, dict) else {v} if v else set()
    bad += finishes(b, used)
    for q in s.get("lights") or []:
        if q["type"] not in s["light_types"]:
            bad.append(f"light_types に無い記号: {q['type']}")
        if not any(p.buffer(1).contains(Point(q["at"])) for _, p in rects):
            bad.append(f"照明 {q['type']} {q['at']} が、どの部屋にも入っていない")
    return bad


def finishes(b, used):
    return [f"finishes に無い仕上げ名: {u}" for u in sorted(filter(None, used - set(b["finishes"])))]


def validate(b, storeys=None):
    """読み間違い・書き間違いを文章の一覧で返す。空なら合格。"""
    bad = [f"項目が無い: {k}" for k in NEED if k not in b]
    bad += [f"項目が無い: {k}" for k in (() if "storeys" in b else ("levels", "walls", "openings", "rooms")) if k not in b]
    if "roof" not in b and "roofs" not in b:
        bad.append("項目が無い: roof か roofs")
    if bad:
        return bad
    storeys = storeys or expand(b)
    if len(storeys) > MAX_STOREYS:
        bad.append(f"{len(storeys)} 階ある。対応は {MAX_STOREYS} 階まで")
    if len({s["name"] for s in storeys}) < len(storeys):
        bad.append("階の名前が重複している")
    for s in storeys:
        bad += [s["pre"] + x for x in validate_storey(b, s)]
    used = {b["foundation"]["finish"]}
    for f in b.get("outdoor") or []:
        used |= {f.get("finish")}
    rs = roof_list(b, storeys)
    for r in rs:
        used |= set(r.get("finish", {}).values()) | {(r.get("gutter") or {}).get("finish")}
        bad += [f"屋根{r['name']}: {x}" for x in roofs.validate(r, [s["name"] for s in storeys])]
    bad += finishes(b, used)
    if bad:
        return bad
    # 階どうしのつながり
    for i, (lo, up) in enumerate(zip(storeys, storeys[1:])):
        name = f"{lo['name']} と {up['name']}"
        if up["fl"] <= lo["fl"]:
            bad.append(f"{name}: 床の高さが下から順になっていない")
            continue
        for r in covered(lo):
            top = min([up["fl"] + q["floor"] - SLAB for q in up["rooms"] if not q.get("void") and room_poly(q).intersection(room_poly(r)).area > 1] or [1e9])
            if lo["fl"] + r["ceiling"] > top:
                bad.append(f"{lo['pre']}{r['name']}: 天井（GL+{lo['fl'] + r['ceiling']}）が、上の階の床（GL+{top + SLAB}）にぶつかる")
        opened = unary_union([room_poly(r) for r in lo["rooms"] if r.get("open")])
        void = unary_union([room_poly(r) for r in up["rooms"] if r.get("void")])
        if opened.symmetric_difference(void).area > 1e4:
            bad.append(f"{name}: 吹き抜けの位置が合わない（下の階の open と、上の階の void を同じ範囲にする）")
    bad += [f"{storeys[0]['pre']}{r['name']}: 一番下の階に void は書けない" for r in storeys[0]["rooms"] if r.get("void")]
    bad += [f"{storeys[-1]['pre']}{r['name']}: 一番上の階に open は書けない" for r in storeys[-1]["rooms"] if r.get("open")]
    for s in storeys:
        for o, r in ((o, r) for o in s.get("openings") or [] for r in covered(s) if not r.get("outdoor")):
            if o["sill"] + o["height"] > r["ceiling"] + 1 and room_poly(r).intersection(opening_box(o)).area > 5e4:
                bad.append(f"{s['pre']}{o['id']}: 上端 {o['sill'] + o['height']} が「{r['name']}」の天井 {r['ceiling']} より高い")
    tops = [exterior(s)[1] for s in storeys]
    for i, s in enumerate(storeys):
        above = tops[i + 1] if i + 1 < len(tops) else Polygon()
        roof = unary_union([roofs.footprint(r) for r in rs if r["on"] == s["name"]])
        rest = tops[i].difference(unary_union([above, roof]).buffer(1)).area / 1e6
        if rest > 0.05:
            bad.append(f"{s['pre']}上に階も屋根も無い所が {rest:.2f} m² ある")
    return bad


# ---- モデルの元になる形 ----

def shapes(b, storeys=None):
    """階ごとの壁・床・天井の形と、屋根の面。"""
    S = storeys or expand(b)
    n = len(S)
    lines, outers, inners = zip(*(exterior(s) for s in S))
    rs, R = [], roof_list(b, S)
    for i, s in enumerate(S):
        on = [r for r in R if r["on"] == s["name"]]
        above = unary_union([Polygon(), *outers[i + 1:]])
        for j, (r, zone) in enumerate(zip(on, roofs.zones(on))):
            free = roofs.area(r).intersection(outers[i]).area < roofs.area(r).area * 0.1        # 庇のように、壁の外に架かる屋根
            q = roofs.build(r, unary_union([above, outers[i]]) if free else above, [(k < j, o) for k, o in enumerate(on) if k != j])
            rs.append({**q, "zone": Polygon() if free else zone})
    rings_ = [o.difference(i) for o, i in zip(outers, inners)]
    inner = [unary_union(interior_walls(s, ln)) for s, ln in zip(S, lines)]
    holes = [(opening_box(o), s["fl"] + o["sill"], s["fl"] + o["sill"] + o["height"]) for s in S for o in s.get("openings") or []]
    found = b["foundation"]
    levels, gables = [], []
    hangs = []
    for i, s in enumerate(S):
        fl, nxt = s["fl"], (S[i + 1]["fl"] if i + 1 < n else None)
        base = 0 if i == 0 else fl
        above = outers[i + 1] if nxt else Polygon()
        over = above.difference(outers[i]) if nxt else Polygon()
        # 上に階の無い所は、屋根ごとに分ける。壁は天井の少し上までを段で作り、その上は屋根の裏まで延ばす
        parts = []
        hang = [(h, _hang(h, box(min(h["from"][0], h["to"][0]), min(h["from"][1], h["to"][1]), max(h["from"][0], h["to"][0]), max(h["from"][1], h["to"][1])), lines[i], s["walls"]["exterior"][0])) for h in s["walls"].get("hanging") or []]
        hangs.append(hang)
        bare = unary_union([outers[i]] + [q for _, q in hang]).buffer(1, join_style="mitre").difference(above)
        for r in rs:
            if r["on"] != s["name"]:
                continue
            zone = bare.intersection(r["zone"])
            bare = bare.difference(r["zone"])
            if zone.area < 1:
                continue
            tops = [fl + q["ceiling"] for q in covered(s) if not q.get("outdoor") and room_poly(q).intersection(zone).area > 1] or [fl + 2100]
            z = max(tops) + 60
            low = min(roofs.height(r["walltop"], p) for g in polys(rings_[i].intersection(zone)) for p in g.exterior.coords)
            if z > low:
                raise SystemExit(f"{s['pre']}天井（GL+{z}）が屋根の裏（GL+{low:.0f}）にぶつかる。軒高か天井高を確かめる")
            parts.append((zone, z, r))
        top = nxt or max(z for _, z, _ in parts)
        zs = {base, fl, top} | {h["bottom"] for h, _ in hang} | {z for _, z, _ in parts}
        if i == 0:
            zs.add(found["top"])
        if over.area > 1:
            zs.add(nxt - OVERHANG)
        for _, z0, z1 in holes:
            zs |= {z0, z1}
        zs = sorted(z for z in zs if base <= z <= top)
        low = min([z for _, z, _ in parts] or [1e9])
        flat = []
        for z0, z1 in zip(zs, zs[1:]):
            mid = (z0 + z1) / 2
            g = unary_union([rings_[i], inner[i]] if mid > fl else [rings_[i]])
            g = unary_union([g] + [q for h, q in hang if h["bottom"] < mid])
            for zone, z, _ in parts:
                if mid > z:
                    g = g.difference(zone)
            if nxt and mid > low:          # 低い屋根の上に出る所は、上の階の外壁を下へ延ばす
                g = unary_union([g, rings_[i + 1].intersection(outers[i])])
            if over.area > 1 and mid > nxt - OVERHANG:
                g = unary_union([g, rings_[i + 1].intersection(over)])
            g = g.difference(unary_union([q for q, a, c in holes if a < mid < c] or [Polygon()]))
            flat.append((z0, z1, g))
        levels.append(flat)
        gables.append((parts, over))

    out = []
    for i, s in enumerate(S):
        fl, nxt = s["fl"], (S[i + 1]["fl"] if i + 1 < n else None)
        parts, over = gables[i]
        above = outers[i + 1] if nxt else Polygon()
        named = [(r, q, q.bounds) for r, q in ((r, room_poly(r)) for r in s["rooms"])]
        cuts = [sorted({p[k] for r in s["rooms"] for p in r["ring"]}) for k in (0, 1)]
        ext = [(e.get("finish"), Polygon(e["path"]).buffer(e["outside"] + 20, join_style="mitre")) for e in s["walls"]["exterior"]]

        at_z = {}                          # 高さごとに、そこに掛かる建具の穴。数万回呼ばれるので、外形で先に落とす

        def finish(p, z):
            if z not in at_z:
                at_z[z] = [(q, q.bounds) for q, a, c in holes if a <= z <= c]
            x, y = p.x, p.y
            if any(b[0] <= x <= b[2] and b[1] <= y <= b[3] and q.contains(p) for q, b in at_z[z]):
                return "jamb"
            for r, q, b in named:
                if b[0] <= x <= b[2] and b[1] <= y <= b[3] and q.contains(p) and (r.get("open") or z < fl + r["ceiling"] + 60 or not nxt or above.contains(p)):
                    return r["finish"]["wall"]
            if z < found["top"] and i == 0:
                return found["finish"]
            return next((f for f, q in ext if f and q.contains(p)), s["exterior_finish"])

        def sides(poly, z, keep=None):
            got = []
            for ring_ in rings(poly):
                for a, c in zip(ring_, ring_[1:] + ring_[:1]):
                    (x0, y0), (x1, y1) = a, c
                    k = 1 if x0 == x1 else 0
                    lo, hi = min(a[k], c[k]), max(a[k], c[k])
                    pts = [a] + sorted(([x0, v] if k else [v, y0] for v in cuts[k] if (x0 == x1 or y0 == y1) and lo + 1 < v < hi - 1), key=lambda q: abs(q[0] - x0) + abs(q[1] - y0)) + [c]
                    m = ((y1 - y0), -(x1 - x0))       # 外周は左回り、穴は右回りなので、これが壁の外を向く
                    f = 5 / max(1e-9, (m[0] ** 2 + m[1] ** 2) ** 0.5)
                    for q, t in zip(pts, pts[1:]):
                        c0 = Point((q[0] + t[0]) / 2, (q[1] + t[1]) / 2)
                        if keep is None or keep.distance(c0) < 0.05:
                            got.append([q, t, finish(Point(c0.x + m[0] * f, c0.y + m[1] * f), z)])
            return got

        bands, flat = [], levels[i]
        ends = {z for _, z, _ in parts}
        for j, (z0, z1, g) in enumerate(flat):
            nx = flat[j + 1][2] if j + 1 < len(flat) else levels[i + 1][0][2] if nxt else None
            pv = flat[j - 1][2] if j else levels[i - 1][-1][2] if i else None
            up = g.difference(nx) if nx is not None else Polygon()
            if z1 in ends:               # 屋根の裏まで続く所には、上の面を作らない
                up = up.difference(unary_union([zone for zone, z, _ in parts if z == z1]))
            dn = g.difference(pv) if pv is not None else Polygon()
            bands.append({"z": [z0, z1], "sides": [q for p in polys(g) for q in sides(orient(p), (z0 + z1) / 2)],
                          "up": [t for p in polys(up) for t in tris(p)], "down": [t for p in polys(dn) for t in tris(p)]})
        soffit = [{"z": nxt - OVERHANG, "tris": [t for p in polys(over) for t in tris(p)]}] if nxt and over.area > 1 else []

        gable = []
        for zone, z, r in parts:
            ring_ = unary_union([rings_[i].intersection(zone)] + [q.intersection(zone) for _, q in hangs[i]])
            edge = ring_.boundary
            for poly, plane in r["walltop"]:
                for p in polys(ring_.intersection(poly)):
                    for a, c, f in sides(orient(p), z + 1, edge):
                        gable.append([a, c, f, z, roofs.at(plane, a), roofs.at(plane, c)])

        copings = [{"rings": rings(p), "tris": tris(p), "z": roofs.at(r["walltop"][0][1], (0, 0)), "finish": r["finish"].get("coping") or r["finish"]["top"]}
                   for zone, _, r in parts if r["parapet"] for p in polys(rings_[i].intersection(zone).buffer(20, join_style="mitre").difference(above))]

        walls = unary_union([rings_[i], inner[i]])
        rooms = []
        for r in s["rooms"]:
            area = room_poly(r)
            net = area.difference(walls)
            if not polys(net):
                raise SystemExit(f"{s['pre']}{r['name']}: 壁を引くと床が残らない。area を確かめる")
            shape = lambda g: [{"rings": rings(p), "tris": tris(p)} for p in polys(g)]
            if r.get("void"):
                rooms.append({"name": r["name"], "net": shape(net), "floor": [], "edges": []})
                continue
            # 床は戸の下（壁の芯まで）へ延ばす
            low = fl + (r["floor"] if not r.get("outdoor") else 0)
            under = [] if r.get("outdoor") else [q for o in s.get("openings") or [] if fl + o["sill"] - low <= 30 for q in [opening_box(o, 2000).intersection(area).intersection(walls)]]
            floor = unary_union([net.buffer(0.01, join_style="mitre")] + under).buffer(-0.01, join_style="mitre")
            casing = b.get("details", {}).get("casing", [25])[0]
            gone = unary_union([opening_box(o).buffer(casing, join_style="mitre") for o in s.get("openings") or [] if o["sill"] <= r["floor"] + 60] or [Polygon()])
            solid = walls.buffer(1)
            edges = []
            for ring_ in [q for p in polys(net) for q in rings(p)]:
                for a, c in zip(ring_, ring_[1:] + ring_[:1]):
                    seg = LineString([a, c])
                    if seg.length < 1 or not solid.contains(seg):
                        continue      # 段差の線など、壁の無い辺
                    seg = seg.difference(gone)
                    edges += [[list(q) for q in t.coords] for t in getattr(seg, "geoms", [seg]) if t.length > 1]
            rooms.append({"name": r["name"], "net": shape(net), "floor": shape(floor), "edges": edges})
        out.append({"bands": bands, "gable": gable, "soffit": soffit, "drops": drops(s, walls, nxt), "copings": copings, "rise": nxt - fl if nxt else None, "rooms": rooms})
    return out, [{k: v for k, v in r.items() if k not in ("zone", "walltop")} for r in rs]


def drops(s, walls, nxt):
    """壁の無い境目で天井の高さが違う所（吹き抜けの縁、下がり天井）を閉じる、縦の面。"""
    out, solid = [], walls.buffer(0.5)
    H = lambda r: nxt if r.get("open") else s["fl"] + r["ceiling"]
    R = [(r, room_poly(r)) for r in s["rooms"]]
    for i, (r, p) in enumerate(R):
        for q, t in R[:i]:
            z0, z1 = sorted((H(r), H(q)))
            if z1 - z0 < 1:
                continue
            line = p.boundary.intersection(t.boundary).difference(solid)
            hi = r if H(r) > H(q) else q
            side = room_poly(hi)
            for g in getattr(line, "geoms", [line]):
                if g.geom_type != "LineString" or g.length < 1:
                    continue
                a, c = g.coords[0], g.coords[-1]
                u = ((c[0] - a[0]) / g.length, (c[1] - a[1]) / g.length)
                m = Point((a[0] + c[0]) / 2 - u[1] * 5, (a[1] + c[1]) / 2 + u[0] * 5)
                f = 1 if side.contains(m) else -1
                out.append([list(a), list(c), [-u[1] * f, u[0] * f], z0, z1, hi["finish"]["wall"]])
    return out


def _hang(h, q, line, e):
    """垂れ壁の断面。建物の外になる側へ outside、内側へ inside の厚さを取る。"""
    x0, y0, x1, y1 = q.bounds
    hull = Polygon(line.convex_hull)
    o, i = e["outside"], e["inside"]
    if y0 == y1:
        south = not hull.contains(Point((x0 + x1) / 2, y0 - 50))
        return box(x0 - i, y0 - (o if south else i), x1 + i, y0 + (i if south else o))
    west = not hull.contains(Point(x0 - 50, (y0 + y1) / 2))
    return box(x0 - (o if west else i), y0 - i, x0 + (i if west else o), y1 + i)


def twins(storeys, sh):
    """形も中身も同じ階を見つける。同じなら、モデルでは1階分の形を使い回す。"""
    def key(s, q):
        q = json.loads(json.dumps(q))
        for t in q["bands"]:
            t["z"] = [round(z - s["fl"], 3) for z in t["z"]]
        for t in q["gable"]:
            t[3:] = [round(z - s["fl"], 3) for z in t[3:]]
        for t in q["soffit"]:
            t["z"] -= s["fl"]
        for t in q["drops"]:
            t[3:5] = [t[3] - s["fl"], t[4] - s["fl"]]
        return json.dumps([{k: v for k, v in s.items() if k not in ("name", "pre", "fl", "levels")}, q], sort_keys=True)
    seen, out = {}, []
    for s, q in zip(storeys, sh):
        k = key(s, q)
        out.append(seen.get(k))
        seen.setdefault(k, s["name"])
    return out


def prepare(project):
    """検算して shapes.json を書く。モデル作りの入口。"""
    project = Path(project)
    b = load(project)
    S = expand(b) if "storeys" in b or {"levels", "walls", "rooms"} <= set(b) else []
    bad = validate(b, S)
    if bad:
        sys.exit("寸法データに直す所があります:\n" + "\n".join("- " + x for x in bad))
    (project / "work").mkdir(exist_ok=True)
    sh, rs = shapes(b, S)
    out = {"building": {k: v for k, v in b.items() if k not in (*PER, "storeys", "units")}, "roofs": rs, "building_sha256": digest(project / "building.yaml"),
           "storeys": [{"name": s["name"], "pre": s["pre"], "twin": t, "building": s, "shapes": q} for s, q, t in zip(S, sh, twins(S, sh))]}
    (project / "work" / "shapes.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return b, S


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("project", type=Path)
    a = p.parse_args()
    b, S = prepare(a.project)
    count = lambda k: sum(len(s.get(k) or []) for s in S)
    area = sum(exterior(s)[0].difference(unary_union([room_poly(r) for r in s["rooms"] if r.get("void") or r.get("outdoor")])).area for s in S) / 1e6
    print(f"検算: 合格（{b['name']}、{len(S)} 階、壁の芯で {area:,.0f} m²、部屋 {count('rooms')}、建具 {count('openings')}、照明 {count('lights')}）")
    for title, key in (("仮定（人に見せて確かめる）", "assumptions"), ("図面どうしの食い違い", "conflicts")):
        for q in b.get(key) or []:
            print(f"- {title}: " + "、".join(str(v) for v in q.values()))
