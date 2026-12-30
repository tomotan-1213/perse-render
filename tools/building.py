"""寸法データ building.yaml の読み込みと検算。モデルの元になる平面の形も計算する。

  python tools/building.py <案件>     検算し、<案件>/work/shapes.json を書く

書き方は .claude/skills/perse-drawing/references/building-yaml.md。
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml
from shapely import constrained_delaunay_triangles
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

NEED = ["name", "site", "levels", "grid", "walls", "openings", "rooms", "roof", "foundation", "exterior_finish", "finishes", "views", "sources", "assumptions"]
KINDS = {"sliding", "fixed", "casement", "awning", "entrance", "hinged", "pocket", "folding", "bath_fold"}
SIDES = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0)}


def load(project):
    return yaml.safe_load((Path(project) / "building.yaml").read_text(encoding="utf-8"))


def digest(path):
    # 改行の違いで別物と判定しない（Windows の git が CRLF に変えるため）
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def polys(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 1]


def opening_box(o, depth=400):
    (x, y), w = o["center"], o["width"] / 2
    return box(x - w, y - depth / 2, x + w, y + depth / 2) if o["along"] == "x" else box(x - depth / 2, y - w, x + depth / 2, y + w)


def exterior(b):
    e = b["walls"]["exterior"]
    line = Polygon(e["path"])
    return line, line.buffer(e["outside"], join_style="mitre"), line.buffer(-e["inside"], join_style="mitre")


def interior_walls(b, line):
    out = []
    for w in b["walls"].get("interior", []):
        (x0, y0), (x1, y1), t = w["from"], w["to"], w["thickness"] / 2
        out.append(box(min(x0, x1) - t, min(y0, y1) - t, max(x0, x1) + t, max(y0, y1) + t).intersection(line))
    return out


def validate(b):
    """読み間違い・書き間違いを文章の一覧で返す。空なら合格。"""
    bad = [f"項目が無い: {k}" for k in NEED if k not in b]
    if bad:
        return bad
    path = b["walls"]["exterior"]["path"]
    line = Polygon(path)
    if not line.is_valid or line.area <= 0:
        return ["外壁の芯の多角形が閉じていないか、交差している"]
    if not line.exterior.is_ccw:
        bad.append("外壁の芯は左回りに書く")
    for a, c in zip(path, path[1:] + path[:1]):
        if a[0] != c[0] and a[1] != c[1]:
            bad.append(f"斜めの外壁は未対応: {a}→{c}（extra.py で作る）")
    if b["roof"].get("kind") != "gable":
        bad.append(f"屋根の kind「{b['roof'].get('kind')}」は未対応（gable だけ。ほかの形は extra.py で作る）")
    lines = [LineString([a, c]) for a, c in zip(path, path[1:] + path[:1])]
    lines += [LineString([w["from"], w["to"]]) for w in b["walls"].get("interior", [])]
    names, boxes = set(), []
    for o in b["openings"]:
        n = o["id"]
        if n in names:
            bad.append(f"建具の名前が重複: {n}")
        names.add(n)
        if o["kind"] not in KINDS:
            bad.append(f"{n}: 知らない kind「{o['kind']}」")
        for k, v in (("hinge", ("entrance", "hinged")), ("swing", ("entrance", "hinged")), ("slide", ("pocket",))):
            if o["kind"] in v and o.get(k) not in SIDES:
                bad.append(f"{n}: {k} に方角が要る")
        (x, y), w = o["center"], o["width"] / 2
        span = LineString([(x - w, y), (x + w, y)] if o["along"] == "x" else [(x, y - w), (x, y + w)])
        if not any(ln.buffer(0.5, cap_style="flat").contains(span.buffer(0.1)) for ln in lines):
            bad.append(f"{n}: 穴が壁の芯の上に収まっていない（中心 {o['center']}、幅 {o['width']}）")
        for m, q in boxes:
            if q.intersection(opening_box(o, 20)).area > 1:
                bad.append(f"{n} と {m} が重なっている")
        boxes.append((n, opening_box(o, 20)))
    rects = [(r["name"], box(*r["area"])) for r in b["rooms"]]
    for i, (n, r) in enumerate(rects):
        for m, q in rects[:i]:
            if r.intersection(q).area > 1:
                bad.append(f"部屋が重なっている: {n} と {m}")
    inside = unary_union([r for (n, r), q in zip(rects, b["rooms"]) if not q.get("outdoor")])
    gap = line.difference(inside.buffer(1)).area / 1e6
    if gap > 0.05:
        bad.append(f"どの部屋にも入らない床が {gap:.2f} m² ある")
    used = {b["exterior_finish"], b["foundation"]["finish"], *b["roof"].get("finish", {}).values()}
    for r in b["rooms"]:
        used |= set(r["finish"].values())
    for key in ("fixtures", "furniture", "outdoor"):
        for f in b.get(key, []):
            v = f.get("finish")
            used |= set(v.values()) if isinstance(v, dict) else {v} if v else set()
    bad += [f"finishes に無い仕上げ名: {u}" for u in sorted(filter(None, used - set(b["finishes"])))]
    bad += [f"light_types に無い記号: {t}" for t in sorted({q["type"] for q in b.get("lights", [])} - set(b.get("light_types", {})))]
    return bad


def tris(p):
    return [[list(c) for c in t.exterior.coords[:3]] for t in constrained_delaunay_triangles(p).geoms]


def rings(p):
    return [[list(c) for c in r.coords[:-1]] for r in (p.exterior, *p.interiors)]


def shapes(b):
    line, outer, inner = exterior(b)
    fl = b["levels"]["FL"]
    inner_walls = unary_union(interior_walls(b, line))
    ring = outer.difference(inner)
    walls = unary_union([ring, inner_walls])
    rooms = []
    for r in b["rooms"]:
        net = box(*r["area"]).difference(walls)
        # 床は戸の下（壁の芯まで）へ延ばす
        ext = []
        for o in b["openings"]:
            low = o["sill"] - (r["floor"] if not r.get("outdoor") else 0)
            if low <= 30 and not r.get("outdoor"):
                ext.append(opening_box(o, 2000).intersection(box(*r["area"])).intersection(walls))
        floor = unary_union([net.buffer(0.01, join_style="mitre")] + ext).buffer(-0.01, join_style="mitre")
        edges = []
        for ring_ in [q for p in polys(net) for q in rings(p)]:
            for a, c in zip(ring_, ring_[1:] + ring_[:1]):
                seg = LineString([a, c])
                if seg.length < 1 or not walls.buffer(1).contains(seg):
                    continue      # 段差の線など、壁の無い辺
                for o in b["openings"]:
                    if o["sill"] <= r["floor"] + 60:
                        seg = seg.difference(opening_box(o).buffer(b.get("details", {}).get("casing", [25])[0], join_style="mitre"))
                edges += [[list(q) for q in s.coords] for s in getattr(seg, "geoms", [seg]) if s.length > 1]
        rooms.append({"name": r["name"], "net": [{"rings": rings(p), "tris": tris(p)} for p in polys(net)],
                      "floor": [{"rings": rings(p), "tris": tris(p)} for p in polys(floor)], "edges": edges})
        if not polys(net):
            raise SystemExit(f"{r['name']}: 壁を引くと床が残らない。area を確かめる")

    # 壁を、穴の上下と天井で水平に切り、段ごとの平面の形にする
    ceil = max(fl + r["ceiling"] for r in b["rooms"] if not r.get("outdoor")) + 60
    roof = b["roof"]
    low = roof["eave_height"] - b["walls"]["exterior"]["outside"] * roof["slope"] - roof["thickness"]
    if ceil > low:
        raise SystemExit(f"天井（GL+{ceil}）が屋根の裏（GL+{low:.0f}）にぶつかる。軒高か天井高を確かめる")
    hang = [(h, box(min(h["from"][0], h["to"][0]), min(h["from"][1], h["to"][1]), max(h["from"][0], h["to"][0]), max(h["from"][1], h["to"][1]))) for h in b["walls"].get("hanging", [])]
    e = b["walls"]["exterior"]
    hang = [(h, _hang(h, q, line, e)) for h, q in hang]
    zs = {0, b["foundation"]["top"], fl, ceil} | {h["bottom"] for h, _ in hang}
    for o in b["openings"]:
        zs |= {fl + o["sill"], fl + o["sill"] + o["height"]}
    zs = sorted(z for z in zs if 0 <= z <= ceil)
    named = [(r, box(*r["area"])) for r in b["rooms"]]
    cuts_x = sorted({v for r in b["rooms"] for v in (r["area"][0], r["area"][2])})
    cuts_y = sorted({v for r in b["rooms"] for v in (r["area"][1], r["area"][3])})

    def finish(p, z):
        for o in b["openings"]:
            if fl + o["sill"] <= z <= fl + o["sill"] + o["height"] and opening_box(o).contains(p):
                return "jamb"
        for r, q in named:
            if q.contains(p):
                return r["finish"]["wall"]
        return b["foundation"]["finish"] if z < b["foundation"]["top"] else b["exterior_finish"]

    def sides(poly, z):
        out = []
        for ring_ in rings(poly):
            for a, c in zip(ring_, ring_[1:] + ring_[:1]):
                (x0, y0), (x1, y1) = a, c
                along = [v for v in (cuts_y if x0 == x1 else cuts_x) if min((y0, x0)[x0 != x1], (y1, x1)[x0 != x1]) + 1 < v < max((y0, x0)[x0 != x1], (y1, x1)[x0 != x1]) - 1]
                pts = [a] + sorted(([x0, v] if x0 == x1 else [v, y0] for v in along), key=lambda q: abs(q[0] - x0) + abs(q[1] - y0)) + [c]
                n = ((y1 - y0), -(x1 - x0))       # 外周は左回り、穴は右回りなので、これが壁の外を向く
                k = 5 / max(1e-9, (n[0] ** 2 + n[1] ** 2) ** 0.5)
                for q, s in zip(pts, pts[1:]):
                    m = Point((q[0] + s[0]) / 2 + n[0] * k, (q[1] + s[1]) / 2 + n[1] * k)
                    out.append([q, s, finish(m, z)])
        return out

    bands, flat = [], []
    for z0, z1 in zip(zs, zs[1:]):
        mid = (z0 + z1) / 2
        g = unary_union([ring, inner_walls] if mid > fl else [ring])
        g = unary_union([g] + [q for h, q in hang if h["bottom"] < mid])
        g = g.difference(unary_union([opening_box(o) for o in b["openings"] if fl + o["sill"] < mid < fl + o["sill"] + o["height"]] or [Polygon()]))
        flat.append((z0, z1, g))
    for i, (z0, z1, g) in enumerate(flat):
        up = g.difference(flat[i + 1][2]) if i + 1 < len(flat) else Polygon()
        dn = g.difference(flat[i - 1][2]) if i else Polygon()
        bands.append({"z": [z0, z1], "sides": [s for p in polys(g) for s in sides(orient(p), (z0 + z1) / 2)],
                      "up": [t for p in polys(up) for t in tris(p)], "down": [t for p in polys(dn) for t in tris(p)]})
    top = unary_union([ring] + [q for _, q in hang])

    minx, miny, maxx, maxy = line.bounds
    ridge = (miny + maxy) / 2 if roof["ridge_along"] == "x" else (minx + maxx) / 2
    halves = [box(-1e6, -1e6, 1e6, ridge), box(-1e6, ridge, 1e6, 1e6)] if roof["ridge_along"] == "x" else [box(-1e6, -1e6, ridge, 1e6), box(ridge, -1e6, 1e6, 1e6)]
    gable = [s for h in halves for p in polys(top.intersection(h)) for s in sides(orient(p), ceil + 1)
             if not all(abs((q[1] if roof["ridge_along"] == "x" else q[0]) - ridge) < 0.01 for q in s[:2])]
    return {"bands": bands, "gable": {"z0": ceil, "sides": gable}, "rooms": rooms, "ridge": ridge, "bounds": [minx, miny, maxx, maxy],
            "outer": rings(outer)[0], "inner": rings(inner)[0]}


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


def prepare(project):
    """検算して shapes.json を書く。モデル作りの入口。"""
    project = Path(project)
    b = load(project)
    bad = validate(b)
    if bad:
        sys.exit("寸法データに直す所があります:\n" + "\n".join("- " + x for x in bad))
    (project / "work").mkdir(exist_ok=True)
    out = {"building": b, "shapes": shapes(b), "building_sha256": digest(project / "building.yaml")}
    (project / "work" / "shapes.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return b


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("project", type=Path)
    a = p.parse_args()
    b = prepare(a.project)
    print(f"検算: 合格（{b['name']}、部屋 {len(b['rooms'])}、建具 {len(b['openings'])}、照明 {len(b.get('lights', []))}）")
    for title, key in (("仮定（人に見せて確かめる）", "assumptions"), ("図面どうしの食い違い", "conflicts")):
        for q in b.get(key) or []:
            print(f"- {title}: " + "、".join(str(v) for v in q.values()))
