"""建物のまわりと生活感。芝・砂利・植栽・隣家・小物を置く。建物の形には触らない。

ここで置く物はすべて「添景」で、描画の記録に一覧として残す。
"""
import json
import math
import random
import re

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector, noise
from mathutils.bvhtree import BVHTree

import interior
import life
import materials
from geom import Mesh, collection


def scatter_group(src):
    """点ごとに向き・大きさ・種類を変えて src の物を並べる、ジオメトリノード。"""
    g = bpy.data.node_groups.new("散布", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = g.nodes.new, g.links.new
    i, o = N("NodeGroupInput"), N("NodeGroupOutput")
    c, p = N("GeometryNodeCollectionInfo"), N("GeometryNodeInstanceOnPoints")
    c.inputs["Separate Children"].default_value = c.inputs["Reset Children"].default_value = True
    c.inputs["Collection"].default_value = src
    p.inputs["Pick Instance"].default_value = True
    for name, kind, sock in (("rot", "FLOAT_VECTOR", "Rotation"), ("scl", "FLOAT", "Scale"), ("pick", "INT", "Instance Index")):
        a = N("GeometryNodeInputNamedAttribute")
        a.data_type = kind
        a.inputs["Name"].default_value = name
        s = next(q for q in a.outputs if q.enabled and q.name == "Attribute")
        L(s, p.inputs[sock])
    L(i.outputs[0], p.inputs["Points"]), L(c.outputs[0], p.inputs["Instance"]), L(p.outputs[0], o.inputs[0])
    return g


def scatter(name, points, sources, col):
    """points: [(x, y, z)[m], (rx, ry, rz), 倍率, 種類の番号]"""
    if not points:
        return
    src = bpy.data.collections.new(name + "の元")
    for i, ob in enumerate(sources):
        ob.name = f"{name}{i:03d}"            # 名前の順に番号が付く
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        src.objects.link(ob)
    me = bpy.data.meshes.new(name)
    me.from_pydata([p[0] for p in points], [], [])
    a = me.attributes.new("rot", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", [c for p in points for c in p[1]])
    a = me.attributes.new("scl", "FLOAT", "POINT")
    a.data.foreach_set("value", [p[2] for p in points])
    a = me.attributes.new("pick", "INT", "POINT")
    a.data.foreach_set("value", [p[3] for p in points])
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    mod = ob.modifiers.new("散布", "NODES")
    mod.node_group = scatter_group(src)
    return ob


def jitter(area, step, rng):
    x0, y0, x1, y1 = [c / 1000 for c in area]
    nx, ny = max(1, int((x1 - x0) / step)), max(1, int((y1 - y0) / step))
    for i in range(nx):
        for j in range(ny):
            yield x0 + (i + rng.random()) * (x1 - x0) / nx, y0 + (j + rng.random()) * (y1 - y0) / ny


def grass_tuft(seed, mat, radius=55, blades=70, height=(18, 42)):
    r = random.Random(seed)
    m = Mesh(seed)
    for _ in range(blades):
        a, d = r.uniform(0, 6.28), radius * math.sqrt(r.random())
        x, y = d * math.cos(a), d * math.sin(a)
        h, w, t = r.uniform(*height), r.uniform(1.1, 2.0), r.uniform(0, 6.28)
        lean, b = r.uniform(0.1, 0.9) * h, r.uniform(0, 6.28)
        tone = r.random()
        P = []
        for k in range(4):
            s = k / 3
            cx, cy, z = x + math.cos(b) * lean * s * s, y + math.sin(b) * lean * s * s, h * s * (1 - 0.18 * s) - 4
            q = w * (1 - s) ** 0.7 / 2
            P.append(((cx - math.cos(t) * q, cy - math.sin(t) * q, z), (cx + math.cos(t) * q, cy + math.sin(t) * q, z), s))
        for (a0, b0, s0), (a1, b1, s1) in zip(P, P[1:]):
            pts = [a0, b0, b1, a1] if s1 < 1 else [a0, b0, a1]
            m.face(pts, mat, tone=tone, smooth=True, uv=[(0, s0), (1, s0), (1, s1), (0, s1)][:len(pts)])
    return m.build(f"芝の株{seed}", collection("添景"))


def stone(seed, mat):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.5)
    ob = bpy.context.object
    r = random.Random(seed)
    off, sq = Vector([r.uniform(0, 50) for _ in range(3)]), Vector((1, r.uniform(0.65, 0.95), r.uniform(0.45, 0.7)))
    for v in ob.data.vertices:
        d = v.co.normalized()
        v.co = Vector(a * b for a, b in zip(v.co * (1 + 0.55 * noise.noise(d * 1.1 + off) + 0.12 * noise.noise(d * 3 + off)), sq))
    ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
    ob.data.materials.append(mat)
    return ob


def ground(b, s, root, col):
    """敷地の芝・砂利と、敷地の外の地面。"""
    rng = random.Random(3)
    G = {"soil": {"color": "#5b5a34", "rough": 0.95}, "around": {"color": "#6b7042", "rough": 0.95}, "grass": ["#4a5a26", "#8c9a4e"],
         "gravel": ["#8c8a84", "#a9a69e", "#77756f"], **s.get("ground", {})}
    M = bpy.data.materials.new
    soil, grass, grit, out = M("添景 芝の下地"), M("添景 芝"), M("添景 砂利"), M("添景 周囲の地面")
    materials.surface(soil, {**G["soil"], "world": True}, root)
    materials.surface(out, {**G["around"], "world": True}, root)
    materials.leaf(grass, *G["grass"])
    materials.stones(grit, G["gravel"])
    under = Mesh(1)
    lawn, pebble = [], []
    for q in b.get("outdoor", []):
        if q["kind"] not in ("lawn", "gravel"):
            continue
        x0, y0, x1, y1 = q["area"]
        z = q["top"] - (6 if q["kind"] == "lawn" else 22)
        under.prism([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], -80, z, "添景 芝の下地", bottom=False)
        if q["kind"] == "lawn":
            for x, y in jitter(q["area"], 0.062, rng):
                lawn.append(((x, y, z / 1000), (rng.uniform(-.12, .12), rng.uniform(-.12, .12), rng.uniform(0, 6.28)), rng.uniform(0.75, 1.2), rng.randrange(8)))
        else:
            for layer, step in ((0, 0.021), (1, 0.026)):
                for x, y in jitter(q["area"], step, rng):
                    lawn_z = z / 1000 + 0.003 + layer * 0.011
                    pebble.append(((x, y, lawn_z), tuple(rng.uniform(0, 6.28) for _ in range(3)), rng.uniform(0.016, 0.031), rng.randrange(6)))
    under.build("芝と砂利の下地", col)
    scatter("芝", lawn, [grass_tuft(i, "添景 芝") for i in range(8)], col)
    scatter("砂利", pebble, [stone(i, grit) for i in range(6)], col)
    edge = [p[:2] for p in b["site"].get("boundary") or []]
    if edge:                                # 舗装も芝も無い敷地の残り。一番低い仕上げより下に敷く
        low = min([-5] + [q["top"] - 26 for q in b.get("outdoor", []) if q["kind"] in ("lawn", "gravel", "paving", "slab") and q["top"] <= 0])
        lot = Mesh(3)
        lot.prism([list(p) for p in edge], -70, low, "添景 周囲の地面", bottom=False)
        lot.build("敷地の地面", col)
    far = Mesh(2)
    far.face([(-3e5, -3e5, -62), (3e5, -3e5, -62), (3e5, 3e5, -62), (-3e5, 3e5, -62)], "添景 周囲の地面")
    far.build("周囲の地面", col)
    return [f"芝 {len(lawn):,} 株", f"砂利 {len(pebble):,} 粒"]


class Library:
    """取得した 3D 素材を、同じ物は1回だけ読む。"""
    def __init__(self, root, leaf):
        self.root, self.leaf, self.have = root, leaf, {}

    def get(self, model, names, res="2k"):
        folder = self.root / "models" / model
        path = str(folder / json.loads((folder / f"{res}.json").read_text(encoding="utf-8"))["file"])
        todo = [n for n in names if (model, n) not in self.have]
        if todo:
            with bpy.data.libraries.load(path) as (src, dst):
                lack = [n for n in todo if n not in src.objects]
                if lack:
                    raise SystemExit(f"素材 {model} に {lack} が無い")
                dst.objects = list(todo)
            for n, ob in zip(todo, dst.objects):
                for mat in ob.data.materials:
                    if mat and self.leaf.get(model) and re.search("lea(f|ves)", mat.name) and not mat.get("tinted"):
                        materials.tint(mat, *self.leaf[model])
                        mat["tinted"] = 1
                self.have[model, n] = (ob, ob.matrix_basis.copy())
        out = []
        for n in names:
            ob, mat = self.have[model, n]
            c = ob.copy()                 # 形は共有する
            c.parent, c.matrix_basis = None, mat
            for k in list(c.modifiers):
                if k.type == "NODES":
                    c.modifiers.remove(k)
            out.append(c)
        return out


def bounds(obs):
    P = [ob.matrix_basis @ Vector(c) for ob in obs for c in ob.bound_box]
    return Vector(min(p[k] for p in P) for k in range(3)), Vector(max(p[k] for p in P) for k in range(3))


def settle(obs, at, rot, scale, z, flat=False):
    """物の組を、底が z に接するように置く。"""
    T = Matrix.Diagonal((scale, scale, scale, 1))
    if flat:                              # 本を寝かせる
        T = Matrix.Rotation(math.pi / 2, 4, "Y") @ T
    c = obs[0].matrix_basis.translation.copy()
    for ob in obs:
        ob.matrix_basis = T @ Matrix.Translation(-c) @ ob.matrix_basis
    if flat:
        lo, hi = bounds(obs)
        for ob in obs:
            ob.matrix_basis = Matrix.Translation(-(lo + hi) / 2) @ ob.matrix_basis
    for ob in obs:
        ob.matrix_basis = Matrix.Rotation(math.radians(rot), 4, "Z") @ ob.matrix_basis
    lo, _ = bounds(obs)
    for ob in obs:
        ob.matrix_basis = Matrix.Translation((at[0], at[1], z - lo.z)) @ ob.matrix_basis


class Below:
    """真下にある面の高さを測る。

    Blender の scene.ray_cast は、物を1つ置くたびに建物全体の形を計算し直すので、
    大きな建物では何分もかかる。真下にある物だけを、丸みを付ける前の形で調べる。
    """
    def __init__(self):
        self.seen, self.rows, self.trees = set(), [], {}

    def refresh(self):
        for ob in bpy.context.scene.objects:
            if ob.type == "MESH" and ob.name not in self.seen and ob.data.polygons:
                self.seen.add(ob.name)
                ob_m = ob.matrix_basis
                P = [ob_m @ Vector(c) for c in ob.bound_box]
                self.rows.append((ob, *(f(p[k] for p in P) for k in (0, 1) for f in (min, max)), min(p.z for p in P), ob_m.inverted()))

    def near(self, x0, x1, y0, y1, z):
        """この範囲の下にある物。"""
        return [(ob, inv) for ob, a, b, c, d, low, inv in self.rows if a <= x1 and b >= x0 and c <= y1 and d >= y0 and low <= z and not ob.hide_viewport]

    def cast(self, x, y, z, rows=None):
        best = None
        for ob, inv in rows if rows is not None else self.near(x, x, y, y, z):
            tree = self.trees.get(ob.data.name)
            if tree is None:
                bm = bmesh.new()
                bm.from_mesh(ob.data)
                tree = self.trees[ob.data.name] = BVHTree.FromBMesh(bm)
                bm.free()
            hit, *_ = tree.ray_cast(inv @ Vector((x, y, z)), inv.to_3x3() @ Vector((0, 0, -1)))
            if hit is not None:
                h = (ob.matrix_basis @ hit).z
                best = h if best is None else max(best, h)
        return best


def floor_under(below, x, y, z):
    """物が浮いたり沈んだりしないように、置く高さは数字で書かず必ず測る。"""
    h = below.cast(x, y, z)
    if h is None:
        raise SystemExit(f"({x:.2f}, {y:.2f}) の下に、物を置く面が無い")
    return h


def props(s, lib, b, root, col):
    made = []
    fl = {t["name"]: t["fl"] for t in b["storeys"]}
    every, below = set(s["shots"]), Below()
    alone = {q["name"]: set(q["shots"]) for q in s.get("props") or [] if q.get("shots")}
    for i, q in enumerate(s.get("props", [])):
        before = set(col.objects)
        for ob in before:                       # 別の場面だけの物の上には載せない
            off = "prop" in ob and not alone.get(ob["prop"], every) & alone.get(q["name"], every)
            if ob.hide_viewport != off:         # 同じ値でも書くと、場面全体の計算がやり直しになる
                ob.hide_viewport = off
        for at in q.get("ats", [q.get("at")]):  # ats は同じ物を何か所も置くとき。[x, y, 階, 向き] まで書ける
            prop(i, {**q, "at": at, **({"storey": at[2]} if len(at) > 2 else {}), **({"rotate": at[3]} if len(at) > 3 else {})}, fl, lib, b, col, below, root)
        for ob in set(col.objects) - before:
            ob["prop"] = q["name"]              # 場面ごとに見せるかを、描くときに名前で選ぶ
        made.append(q["name"])
    for ob in col.objects:
        if ob.hide_viewport:
            ob.hide_viewport = False
    return made


def prop(i, q, fl, lib, b, col, below, root):
    below.refresh()
    x, y = q["at"][0] / 1000, q["at"][1] / 1000
    if q.get("storey") and q["storey"] not in fl:
        raise SystemExit(f"{q['name']}: 階「{q['storey']}」が無い")
    base = fl[q["storey"]] if q.get("storey") else 0             # storey を書いたら、drop はその階の床から
    z = floor_under(below, x, y, (base + q["drop"] if "drop" in q else (base or b["storeys"][0]["fl"]) + 1300) / 1000)
    if q.get("kind") == "cushion":
        m = Mesh(i)
        m.cushion((0, 0, 0), q["size"], q["finish"], puff=0.75, axis="x", wrinkle=4, seed=i)
        ob = m.build(q["name"], col)
        ob.rotation_euler = Euler((0, math.radians(q.get("lean", -18)), math.radians(q.get("rotate", 0))))
        ob.location = (x, y, z + q["size"][2] / 2000 * 0.93)
        return
    if q.get("kind") == "cloth":                # 上から落として、下の物に掛ける
        m = Mesh(i)
        A, B, up = q["size"]
        m.grid(life.tumble(q), max(24, round(A / 14)), max(24, round(B / 14)), q["finish"], size=(A / 1000, B / 1000))
        ob = m.build(q["name"], col)
        ob.rotation_euler = Euler((0, 0, math.radians(q.get("rotate", 0))))
        ob.location = (x, y, z + up / 1000)
        life.drop(ob, q.get("frames", 60), q.get("thick", 4), below, root)
        return
    if q.get("kind") in interior.KIND:          # 家具と同じ形の部品。row で同じ物を並べる
        m = Mesh(i)
        interior.KIND[q["kind"]](m, *q["size"], {"main": q["finish"], "top": q["finish"], "front": q["finish"]}, q)
        ob = m.build(q["name"], col, bevel=interior.BEVEL.get(q["kind"], 0))
        row = q.get("row", {"count": 1, "step": [0, 0]})
        for k in range(row["count"]):
            c = ob if k == 0 else ob.copy()
            if k:
                col.objects.link(c)
            c.rotation_euler = Euler((0, 0, math.radians(q.get("rotate", 0))))
            c.location = (x + row["step"][0] * k / 1000, y + row["step"][1] * k / 1000, z - q.get("sink", 0) / 1000)
        return
    if q.get("pot"):
        R, H = q["pot"]
        m = Mesh(i)
        m.lathe((0, 0), [(0, 0), (R * 0.72, 0), (R * 0.76, 6), (R, H - 6), (R, H), (R - 12, H), (R - 16, H - 40)], q.get("pot_finish", "@白い樹脂"), 64)
        m.lathe((0, 0), [(0, H - 32), (R * 0.5, H - 30), (R - 14, H - 38)], "添景 芝の下地", 48)
        p = m.build(q["name"] + "の鉢", col)
        p.location = (x, y, z)
        z += (H - 40) / 1000
    obs = lib.get(q["model"], q.get("objects") or [q["model"]], q.get("res", "2k"))
    for ob in obs:
        col.objects.link(ob)
    settle(obs, (x, y), q.get("rotate", 0), q.get("scale", 1), z, q.get("flat", False))


def moved(s):
    """人が動かした家具（引いたままの椅子など）。描くときだけ動かし、照合に使うモデルは変えない。"""
    made = []
    for name, q in (s.get("moved") or {}).items():
        ob = bpy.data.objects.get(name)
        if ob is None:
            raise SystemExit(f"moved: 家具「{name}」が無い")
        lo, hi = bounds([ob])
        c = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, 0))
        T = Matrix.Translation(c + Vector((q["by"][0] / 1000, q["by"][1] / 1000, 0))) @ Matrix.Rotation(math.radians(q.get("rotate", 0)), 4, "Z") @ Matrix.Translation(-c)
        ob.matrix_basis = T @ ob.matrix_basis
        made.append(f"動かした家具: {name}")
    return made


def plants(b, s, lib, col):
    """図面にある木・低木。大きさは図面に合わせる。"""
    made, rng = [], random.Random(11)
    P = s.get("plants", {})
    for q in b.get("outdoor", []):
        if q["kind"] not in ("tree", "shrub"):
            continue
        p = P.get(q["name"])
        if not p:
            print(f"注意: scene.yaml の plants に「{q['name']}」が無いので、画像に入れない")
            continue
        for c in q.get("centers") or [q["center"]]:
            for k in range(p.get("count", 1)):       # 何株か重ねて、葉の量を実物に近づける
                obs = lib.get(p["model"], [p["objects"][k % len(p["objects"])]])
                lo, hi = bounds(obs)
                size = q["size"][2] / 1000 * (1 if k == 0 else rng.uniform(0.75, 0.97)) / (hi.z - lo.z)
                spread = p.get("spread", 0) / 1000
                a = rng.uniform(0, 6.28)
                col.objects.link(obs[0])
                settle(obs, (c[0] / 1000 + spread * math.cos(a), c[1] / 1000 + spread * math.sin(a)), rng.uniform(0, 360) if "rotate" not in p else p["rotate"], size, q.get("base", -10) / 1000)
        made.append(q["name"])
    return made


SHELL = ("壁", "屋根", "屋根の金物", "屋根の瓦", "笠木", "樋", "基礎の水切り")


def neighbors(b, s, lib, col, root):
    """隣家は、この建物の外側だけを向きと色を変えて並べる。木立ちで地平線を隠す。"""
    pts = [p for t in b["storeys"] for e in t["walls"]["exterior"] for p in e["path"]]
    cx, cy = [(min(p[k] for p in pts) + max(p[k] for p in pts)) / 2000 for k in range(2)]
    ext = [ob for ob in bpy.data.objects if ob.name.split(" ")[0] in SHELL or ob.get("exterior")]
    for i, q in enumerate(s.get("neighbors", {}).get("houses", [])):
        swap = {b["exterior_finish"]: q["wall"], **{f: q["wall"] for t in b["storeys"] for r in t["rooms"] if r.get("outdoor") for f in (r["finish"].get("wall"),) if f}}
        swap |= {r["finish"][k]: q["roof"] for r in b["roofs"] for k in ("top", "fascia") if r["finish"].get(k)}
        cache = {}
        T = Matrix.Translation((q["at"][0] / 1000, q["at"][1] / 1000, -0.05)) @ Matrix.Rotation(math.radians(q["rotate"]), 4, "Z") @ Matrix.Diagonal((*q.get("scale", [1, 1, 1]), 1)) @ Matrix.Translation((-cx, -cy, 0))
        for ob in ext:
            c = ob.copy()
            c["tag"] = ""
            col.objects.link(c)
            c.matrix_world = T @ ob.matrix_world
            for k, slot in enumerate(c.material_slots):
                n = slot.material.name
                slot.link = "OBJECT"
                if n.startswith("@ガラス") or n.startswith("@型ガラス"):
                    key = f"添景 隣家の窓 {i} {ob.name}"
                    if key not in bpy.data.materials:
                        materials.surface(bpy.data.materials.new(key), {"color": "#2a2d2f", "rough": 0.04, "coat": 0.5}, root)
                    slot.material = bpy.data.materials[key]
                elif n in swap:
                    if n not in cache:
                        cache[n] = bpy.data.materials.new(f"添景 隣家{i} {k}")
                        materials.surface(cache[n], {"color": swap[n], "rough": 0.8, "grain": [2.0, 0.4], "mottle": 0.04}, root)
                    slot.material = cache[n]
                else:
                    slot.material = bpy.data.materials[n]
    N, rng, made = s.get("neighbors", {}), random.Random(5), []
    for g in N.get("hedges", []):
        x0, y0, x1, y1 = [c / 1000 for c in g["line"]]
        L = math.hypot(x1 - x0, y1 - y0)
        src = lib.get(N["hedge_model"], N["hedge_objects"])
        h = [bounds([o]) for o in src]
        P = []
        for k in range(int(L / g.get("step", 0.28))):
            t = (k + rng.random()) / (L / g.get("step", 0.28))
            j = rng.randrange(len(src))
            P.append(((x0 + (x1 - x0) * t + rng.uniform(-.18, .18), y0 + (y1 - y0) * t + rng.uniform(-.18, .18), -0.08), (0, 0, rng.uniform(0, 6.28)), g["height"] / 1000 * rng.uniform(0.92, 1.08) / (h[j][1].z - h[j][0].z), j))
        for o in src:
            o.matrix_basis = Matrix.Identity(4)
        scatter("生垣" + str(len(made)), P, src, col)
        made.append("生垣")
    T = N.get("trees")
    if T:
        src = [lib.get(t["model"], [t["object"]], t.get("res", "2k"))[0] for t in T["kinds"]]
        hs = []
        for o in src:
            o.matrix_basis = Matrix.Identity(4)
            lo, hi = bounds([o])
            hs.append(hi.z - lo.z)
        P = []
        for t in T.get("at", []):
            j = t[2]
            P.append(((t[0] / 1000, t[1] / 1000, -0.1), (0, 0, rng.uniform(0, 6.28)), t[3] / 1000 / hs[j], j))
        far = T.get("ring")
        if far:
            for k in range(far["count"]):
                a, d = 2 * math.pi * (k + rng.random() * 0.8) / far["count"], rng.uniform(*far["distance"]) / 1000
                j = rng.randrange(len(src))
                P.append(((cx + d * math.cos(a), cy + d * math.sin(a), -0.3), (0, 0, rng.uniform(0, 6.28)), rng.uniform(*far["height"]) / 1000 / hs[j], j))
        g = T.get("hills")
        if g:                                # 木で覆われた丘。distance の手前から奥へ高くなる
            d0, d1 = [v / 1000 for v in g["distance"]]
            top = g["height"] / 1000

            def rise(a, d):
                t = min(1, max(0, (d - d0) / (d1 - d0)))
                n = noise.noise(Vector((math.cos(a) * 1.7, math.sin(a) * 1.7, 3.1))) + 0.45 * noise.noise(Vector((math.cos(a) * 5, math.sin(a) * 5, d / 160)))
                return top * t * t * (3 - 2 * t) * max(0.15, 0.75 + 0.8 * n)
            hill = Mesh(4)
            materials.surface(bpy.data.materials.new("添景 林の下"), {"color": "#2f3820", "rough": 1.0, "mottle": 0.1, "mottle_scale": 0.05}, root)
            pt = lambda a, d: ((cx + d * math.cos(a)) * 1000, (cy + d * math.sin(a)) * 1000, rise(a, d) * 1000 - 90)
            hill.grid(lambda s_, t_: pt(-2 * math.pi * s_, d0 + (d1 - d0) * t_), 180, 24, "添景 林の下", close_u=True)
            hill.build("周囲の丘", col)
            for k in range(g["trees"]):
                a, d = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(d0 ** 2, d1 ** 2))
                j = rng.randrange(len(src))
                x, y, z = pt(a, d)
                P.append(((x / 1000, y / 1000, z / 1000 - 0.3), (0, 0, rng.uniform(0, 6.28)), rng.uniform(*far["height"]) / 1000 / hs[j], j))
        scatter("周囲の木", P, src, col)
        made.append("周囲の木")
    return made + (["隣家"] if N.get("houses") else [])


def build(b, s, root):
    col = collection("添景")
    lib = Library(root, s.get("leaves", {}))
    made = ground(b, s, root, col)
    made += moved(s)
    made += props(s, lib, b, root, col)
    made += plants(b, s, lib, col)
    made += neighbors(b, s, lib, col, root)
    return made
