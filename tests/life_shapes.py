"""Blender の中で動かす確認。小物の形がすべて作れ、size に収まり、布が台に掛かって止まること。"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "blender"))
import bpy  # noqa: E402
import dressing  # noqa: E402
import life  # noqa: E402
from geom import Mesh, collection  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
col = collection("試し")
SIZE = {"monitor": (540, 200, 420), "car": (4250, 1700, 1500), "cart": (1100, 620, 1800), "suitcase": (450, 270, 680), "laundry": (1700, 560, 1350), "curtain": (3000, 190, 2300)}
EXTRA = {"laundry": {"cloths": [[300, 500, "白"]]}, "blocks": {"count": 6}}
for kind, fn in life.KIND.items():
    A, B, H = SIZE.get(kind, (400, 300, 200))
    m = Mesh(1)
    fn(m, A, B, H, {"main": "白"}, {"size": [A, B, H], **EXTRA.get(kind, {})})
    lo, hi = ([f(v[k] for v in m.v) for k in range(3)] for f in (min, max))
    assert m.f and lo[2] > -5, (kind, "床より下に出ている", lo)
    assert hi[2] < H * 1.45 + 80, (kind, "高さが size より大きい", hi)      # 冊子や紙は、台より少し上に出る

box = Mesh(1)
box.box((-300, -300, 0), (300, 300, 400), "白"), box.box((-3000, -3000, -10), (3000, 3000, 0), "白")
box.build("台", col)
with tempfile.TemporaryDirectory() as t:
    shape = []
    for _ in range(2):                             # 2回目は控えから
        below, before = dressing.Below(), set(col.objects)
        dressing.prop(1, {"name": "布", "kind": "cloth", "at": [200, 0], "drop": 1000, "size": [500, 300, 60], "finish": "白", "gather": 0.1}, {}, None, {"storeys": [{"fl": 0}]}, col, below, Path(t))
        ob = (set(col.objects) - before).pop()
        shape.append([(ob.matrix_basis @ v.co).z for v in ob.data.vertices])
        bpy.data.objects.remove(ob)
    assert len(list(Path(t).glob("cloth/*.npy"))) == 1
z = shape[0]
assert shape[0] == shape[1], "控えから戻した形が違う"
assert 0.395 < max(z) < 0.45, ("台の上に載っていない", max(z))
assert min(z) < 0.33, ("台の端から垂れていない", min(z))
assert min(z) > 0, ("床を抜けている", min(z))
print("小物の形: 合格")
