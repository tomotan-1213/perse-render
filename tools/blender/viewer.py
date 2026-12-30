"""モデルを、通信なしで開ける1つの HTML にする。中を歩いて視点を決め、その値を写して描画に使う。

  blender --background --factory-startup --python tools/blender/viewer.py -- <案件>
"""
import base64
import gzip
import json
import re
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from materials import BASE  # noqa: E402

project = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
d = json.loads((project / "work" / "shapes.json").read_text(encoding="utf-8"))
sc = json.loads((project / "work" / "scene.json").read_text(encoding="utf-8"))
b = d["building"]
table = {**BASE, **sc.get("materials", {})}
bpy.ops.wm.open_mainfile(filepath=str(project / "model" / "model.blend"))


def color(name):
    c = table.get(re.sub(r"#目地$", "", name), {}).get("color", "#b0aea8")
    k = 0.6 if name.endswith("#目地") else 1
    return [int(int(c[i:i + 2], 16) * k) for i in (1, 3, 5)]


twins = {st["name"]: st["twin"] for st in d["storeys"]}
fl = {st["name"]: st["building"]["fl"] for st in d["storeys"]}
pos, col, groups = [], [], []


def add(p, c):
    pos.append(np.asarray(p, np.float32)), col.append(np.repeat(np.asarray(c, np.uint8).reshape(-1, 3), 3, 0))


obs = [ob for ob in bpy.data.objects if ob.type == "MESH" and not twins.get(ob.get("storey"))]       # 同じ形の階は、1階分だけを渡して画面の側で積む
for ob in sorted(obs, key=lambda o: str(o.get("storey"))):
    if not groups or groups[-1]["storey"] != ob.get("storey"):
        n = sum(len(p) for p in pos)
        groups.append({"storey": ob.get("storey"), "from": n})
    me = ob.data
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    v, t, m = np.empty(len(me.vertices) * 3, np.float32), np.empty(n * 3, np.int32), np.empty(n, np.int32)
    me.vertices.foreach_get("co", v), me.loop_triangles.foreach_get("vertices", t), me.loop_triangles.foreach_get("material_index", m)
    names = [q.name for q in me.materials]
    keep = ~np.array([q in ("@ガラス", "@型ガラス") for q in names])[m]
    M = np.array(ob.matrix_world)
    p = (v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])[t].reshape(-1, 3, 3)
    add(p[keep].reshape(-1, 3), np.array([color(q) for q in names], np.uint8)[m][keep])
groups.append({"storey": None, "from": sum(len(p) for p in pos)})
for q in b.get("outdoor") or []:          # 描画のときに置く芝・砂利・植栽は、場所の目印だけ
    if q["kind"] in ("lawn", "gravel"):
        x0, y0, x1, y1 = [c / 1000 for c in q["area"]]
        z = q["top"] / 1000 - 0.01
        add([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y0, z), (x1, y1, z), (x0, y1, z)], [[120, 140, 84] if q["kind"] == "lawn" else [150, 148, 142]] * 2)
    if q["kind"] in ("tree", "shrub"):
        R, H = q["size"][0] / 2000, q["size"][2] / 1000
        for c in q.get("centers") or [q["center"]]:
            ring = [(c[0] / 1000 + R * np.cos(a), c[1] / 1000 + R * np.sin(a), H * 0.55) for a in np.linspace(0, 2 * np.pi, 13)]
            add([p for u, w in zip(ring, ring[1:]) for z in (0.05, H) for p in (u, w, (c[0] / 1000, c[1] / 1000, z))], [[92, 116, 66]] * 24)
P, C = np.concatenate(pos), np.concatenate(col)
step = max(2.0, float(np.abs(P).max()) * 1000 / 32000)            # 頂点の刻み mm。見て視点を決めるだけなので、大きな敷地では粗くする
P = np.round(P * 1000 / step).astype("<i2")
for g, n in zip(groups, [*groups[1:], {"from": len(P)}]):
    g["count"] = n["from"] - g["from"]
    g["lift"] = [0] + [(fl[k] - fl[g["storey"]]) / 1000 for k, t in twins.items() if t and t == g["storey"]]
data = base64.b64encode(gzip.compress(P.tobytes() + C.tobytes(), 5)).decode()
info = {"name": b.get("name", project.name), "storeys": list(fl.items()), "groups": groups, "step": step / 1000, "count": len(P), "cameras": sc.get("cameras", {})}
html = (Path(__file__).parents[1] / "viewer.html").read_text(encoding="utf-8").replace("__INFO__", json.dumps(info, ensure_ascii=False).replace("<", "\\u003c")).replace("__DATA__", data)
out = project / "model" / "視点を決める.html"
out.write_text(html, encoding="utf-8")
print(f"視点を決める画面: {out.name}（{len(html) / 1e6:.1f} MB、三角形 {len(P) // 3:,}）")
