"""寸法データからモデルを組み立て、保存し、できた物の頂点を測って書き出す。

  blender --background --factory-startup --python tools/blender/model.py -- <案件>
"""
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import interior  # noqa: E402
import structure  # noqa: E402


def clean():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    u = bpy.context.scene.unit_settings
    u.system, u.length_unit = "METRIC", "MILLIMETERS"


def measure():
    """保存したモデルを開き直した状態で、物ごとに頂点の座標(mm)を測る。"""
    out = {}
    for ob in bpy.data.objects:
        if ob.type != "MESH" or not ob.get("tag"):
            continue
        co, M = np.empty(len(ob.data.vertices) * 3, np.float32), np.array(ob.matrix_world)
        ob.data.vertices.foreach_get("co", co)
        co = np.round((co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]) * 1000, 2)
        axes = [np.unique(co[:, k]).tolist() for k in range(3)]
        faces = []
        if ob["tag"] in ("wall", "roof"):          # 図面の線と比べるための、面の輪郭
            at = co.tolist()
            for p in ob.data.polygons:
                if ob.data.materials[p.material_index].name.endswith("#目地"):
                    continue
                faces.append([at[i] for i in p.vertices])
        curved = ob["tag"] in ("light",) or max(map(len, axes)) > 400
        out[ob.name] = {"tag": ob["tag"], "min": [a[0] for a in axes], "max": [a[-1] for a in axes],
                        "axes": [[a[0], a[-1]] for a in axes] if curved else axes, "faces": faces, "storey": ob.get("storey")}
    return out


if __name__ == "__main__":
    project = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    d = json.loads((project / "work" / "shapes.json").read_text(encoding="utf-8"))
    scene = json.loads((project / "work" / "scene.json").read_text(encoding="utf-8"))
    clean()
    made = {}
    for i, st in enumerate(d["storeys"]):
        st["first"] = i == 0
        st["pres"] = [q["pre"] for q in d["storeys"] if q["name"] == st["name"] or q["twin"] == st["name"]]       # 同じ形を使う階
        before = set(bpy.data.objects)
        if st["twin"]:                              # 形も中身も同じ階は、頂点を共有した写しを積む
            src = next(q for q in d["storeys"] if q["name"] == st["twin"])
            for ob in made[st["twin"]]:
                c = ob.copy()
                c.name = ob.name.replace(src["pre"].strip(), st["name"], 1)
                c.location.z += (st["building"]["fl"] - src["building"]["fl"]) / 1000
                c["storey"] = st["name"]
                ob.users_collection[0].objects.link(c)
        else:
            structure.storey(st, scene)
            interior.build(st, scene)
            interior.lights(st)
            made[st["name"]] = sorted(set(bpy.data.objects) - before, key=lambda o: o.name)
            for ob in made[st["name"]]:
                ob["storey"] = st["name"]
    structure.build(d, scene)
    bpy.context.view_layer.update()
    extra = project / "extra.py"
    if extra.exists():                              # 特殊な形は案件ごとの追加スクリプトで作る
        ns = {"__name__": "extra", "building": d["building"], "storeys": d["storeys"], "roofs": d["roofs"], "scene": scene}
        exec(compile(extra.read_text(encoding="utf-8"), str(extra), "exec"), ns)
    (project / "model").mkdir(exist_ok=True)
    path = project / "model" / "model.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(path))
    out = {"building_sha256": d["building_sha256"], "assumed": structure.DETAIL, "objects": measure()}
    (project / "work" / "measured.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"モデル: 物 {len(out['objects'])} 個、面 {sum(len(o.data.polygons) for o in bpy.data.objects if o.type == 'MESH'):,}")
