"""見た目のデータ scene.yaml の読み込み。仕上げの割り付け（床板・タイル1枚ずつ）も計算する。

寸法データに無い見た目の決めごと（板を張る向き、材質、カメラ、時刻、添景）を扱う。
書き方は .claude/skills/perse-render/references/scene-yaml.md。
"""
import json
import random
from pathlib import Path

import yaml
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

import building


def pieces(poly, pat, name):
    """床の形を、板やタイル1枚ずつに切り分ける。"""
    x0, y0, x1, y1 = poly.bounds
    r, out, g = random.Random(name), [], pat.get("gap", 0.6)
    along = pat.get("along", "x")
    if pat["kind"] == "planks":
        w, L = pat["width"], pat["length"]
        lo, hi, a0, a1 = (y0, y1, x0, x1) if along == "x" else (x0, x1, y0, y1)
        cells, i = [], 0
        while lo + i * w < hi:
            s = a0 - r.uniform(0.15, 0.95) * L
            while s < a1:
                p, q = lo + i * w + g / 2, lo + (i + 1) * w - g / 2
                cells.append(box(s + g / 2, p, s + L - g / 2, q) if along == "x" else box(p, s + g / 2, q, s + L - g / 2))
                s += L
            i += 1
    else:
        w, h = (pat["width"], pat["height"])
        ox, oy = x0 + ((x1 - x0) % w) / 2 - w, y0 + ((y1 - y0) % h) / 2 - h
        cells = [box(ox + i * w + g / 2, oy + j * h + g / 2, ox + (i + 1) * w - g / 2, oy + (j + 1) * h - g / 2)
                 for i in range(int((x1 - x0) / w) + 3) for j in range(int((y1 - y0) / h) + 3)]
    for c in cells:
        for p in building.polys(c.intersection(poly)):
            out.append({"ring": [list(q) for q in p.exterior.coords[:-1]], "grain": along if pat["kind"] == "planks" else ("x" if r.random() < 0.5 else "y")})
    return out


def wanted(s):
    """scene.yaml に出てくる素材と、必要な解像度。"""
    out = {"textures": {}, "hdris": {}, "models": {}}

    def add(kind, name, res):
        have = out[kind].setdefault(name, [])
        if res not in have:
            have.append(res)
    for r in [*(s.get("materials") or {}).values(), *(v for v in (s.get("ground") or {}).values() if isinstance(v, dict))]:
        if r.get("tex"):
            add("textures", r["tex"], r.get("res", "2k"))
    for q in (s.get("shots") or {}).values():
        if q.get("sky"):
            add("hdris", q["sky"], "4k"), add("hdris", q["sky"], "8k")       # 8k は本番だけ
    n = s.get("neighbors") or {}
    for q in [*(s.get("props") or []), *(s.get("plants") or {}).values(), *((n.get("trees") or {}).get("kinds") or [])]:
        if q.get("model"):
            add("models", q["model"], q.get("res", "2k"))
    if n.get("hedge_model"):
        add("models", n["hedge_model"], "2k")
    return out


def prepare(project):
    project = Path(project)
    d = json.loads((project / "work" / "shapes.json").read_text(encoding="utf-8"))
    f = project / "scene.yaml"
    s = yaml.safe_load(f.read_text(encoding="utf-8")) if f.exists() else {}
    pat = s.get("patterns") or {}
    s["patterns"] = pat
    shape = lambda ps: unary_union([Polygon(p["rings"][0], p["rings"][1:]) for p in ps])
    s["floors"], s["ceilings"], s["ceil_pieces"] = {}, {}, {}
    for b, r, q in ((st["building"], r, q) for st in d["storeys"] if not st["twin"] for r, q in zip(st["building"]["rooms"], st["shapes"]["rooms"])):
        name = b["pre"] + r["name"]
        p = pat.get(r["finish"].get("floor"))
        if p and q["floor"]:
            s["floors"][name] = pieces(shape(q["floor"]), {**p, **({"kind": "tiles"} if p["kind"] != "planks" else {})}, name)
        if r.get("open"):
            continue
        c = shape(q["net"])
        for o in b.get("lights") or []:
            t = b["light_types"][o["type"]]
            if t["kind"] == "downlight":
                c = c.difference(Point(o["at"]).buffer(t["diameter"] / 2, 16))
        p = pat.get(r["finish"]["ceiling"])
        if p and p["kind"] in ("boards", "planks", "tiles") and (p["kind"] != "boards" or box(*c.bounds).area - c.area > 5e4):
            q = p if p["kind"] != "boards" else {"kind": "planks", "width": p["width"], "length": p.get("length", 3640), "gap": p.get("gap", 3), "along": "x"}
            s["ceil_pieces"][name] = pieces(c, q, name + "c")          # 長方形でない天井や、格子の天井は1枚ずつに切り分ける
        s["ceilings"][name] = [t for g in building.polys(c) for t in building.tris(g)]
    s["assets"] = wanted(s)
    (project / "work" / "scene.json").write_text(json.dumps(s, ensure_ascii=False, default=str), encoding="utf-8")
    return s
