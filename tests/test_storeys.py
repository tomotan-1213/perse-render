"""複数階と屋根の確認。図面にあたる数字はここに手で書き、寸法データからは作らない。"""
import json
import math
import shutil
from pathlib import Path

import pytest
from test_perse import ROOT, blender, step

import building
import roofs
import run

TOWER = (ROOT / "tests" / "tower.yaml").read_text(encoding="utf-8")


# ---- 屋根。手で計算した高さと比べる（外壁の芯は 10 m × 6 m、軒高 3000、勾配 5/10） ----

BASE = {"name": "", "on": "1F", "area": [0, 0, 10000, 6000], "eave_height": 3000, "slope": 0.5, "thickness": 200, "eaves": 600, "verges": 400}
KINDS = {
    "gable": ({"ridge_along": "x"}, {(5000, 3000): 4500, (0, 0): 3000, (5000, -600): 2700, (-400, 3000): 4500}),
    "hip": ({}, {(5000, 3000): 4500, (3000, 3000): 4500, (1000, 3000): 3500, (0, 3000): 3000, (-600, 3000): 2700}),
    "irimoya": ({"ridge_along": "x", "gable": {"inset": 1500, "verge": 300}}, {(5000, 3000): 4500, (1200, 3000): 4500, (1100, 3000): 3550, (0, 3000): 3000, (1600, 500): 3250}),
    "shed": ({"high": "north"}, {(5000, 0): 3000, (5000, 6000): 6000, (5000, -600): 2700, (5000, 6600): 6300}),
    "flat": ({"top": 3400, "parapet": 500}, {(5000, 3000): 3400, (10, 10): 3400}),
}


@pytest.mark.parametrize("kind", KINDS)
def test_roof_heights(kind):
    more, want = KINDS[kind]
    r = {**BASE, "kind": kind, **more}
    assert roofs.validate(r, ["1F"]) == []
    q = roofs.build(r, building.Polygon())
    top = [(building.Polygon(f["rings"][0]), f["plane"]) for f in q["facets"]]
    for p, z in want.items():
        assert abs(roofs.height(top, p) - z) < 1, (p, z)
    area = {"gable": 10800 * 7200, "shed": 10800 * 7200, "hip": 11200 * 7200, "flat": 10000 * 6000}.get(kind)
    if area:                       # 面のすき間も重なりも無い
        assert abs(sum(g.area for g, _ in top) - area) < 10


@pytest.mark.parametrize("kind", KINDS)
def test_wall_reaches_roof(kind):
    """壁の上端が、外壁をすき間なく一周し、屋根の裏（陸屋根は笠木の下）に届く。"""
    b = json.loads(json.dumps(building.yaml.safe_load((ROOT / "tests" / "small.yaml").read_text(encoding="utf-8"))))
    b["walls"]["exterior"].update(path=[[0, 0], [10000, 0], [10000, 6000], [0, 6000]])
    b["openings"] = []
    b["rooms"][0]["area"] = [0, 0, 10000, 6000]
    b["rooms"][0]["ceiling"] = 2100
    del b["roof"]
    b["roofs"] = [{**BASE, "on": "", "kind": kind, **KINDS[kind][0], "finish": {"top": "灰色の屋根"}}]
    assert building.validate(b) == []
    (s,), _ = building.shapes(b)
    out = [t for t in s["gable"] if min(t[0][0], t[0][1], 10000 - t[0][0], 6000 - t[0][1]) < -80 and min(t[1][0], t[1][1], 10000 - t[1][0], 6000 - t[1][1]) < -80]
    assert abs(sum(math.dist(t[0], t[1]) for t in out) - 2 * (10180 + 6180)) < 1
    for a, c, _, z0, za, zc in s["gable"]:
        for (x, y), z in ((a, za), (c, zc)):
            dy, dx = min(y, 6000 - y), min(x, 10000 - x)
            want = {"gable": 3000 + dy / 2 - 200, "hip": 3000 + min(dx, dy) / 2 - 200, "irimoya": 3000 + min(dx, dy) / 2 - 200, "shed": 3000 + y / 2 - 200, "flat": 3400 + 500 - 40}[kind]
            assert abs(z - want) < 1 and z > z0


# ---- 10階建て ----

def sheets(work):
    """図面にあたる線と寸法。"""
    def box(x0, y0, x1, y1):
        return [[x0, y0, x1, y0], [x1, y0, x1, y1], [x1, y1, x0, y1], [x0, y1, x0, y0]]

    def dims(axis, at, *v):
        return [{"axis": axis, "a": a, "b": c, "at": at, "value": c - a} for a, c in zip(v, v[1:])]
    rest = {"scale": 100, "texts": [], "source": "DXF"}
    # 1階: 壁の線は、寸法だけを比べるので描かない（kind を site にする）
    one = {"lines": [], "dims": dims("u", -2000, 0, 12000, 16000) + dims("v", -2000, 0, 6000) + dims("u", -1000, 1000, 7000) + dims("v", 11000, 2200, 3800)}
    typ = {"lines": [], "dims": dims("u", -3000, 0, 4000, 8000, 12000) + dims("v", -2000, -1000, 3000, 6000) + dims("u", -2000, 0, 1100, 2900, 5100, 6900, 9100, 10900, 12000)}
    el = {"lines": [], "dims": dims("v", -3000, 0, 200, 3700, 7200, 10200, 13200, 16200, 19200, 22200, 25200, 28200, 31400, 32300) + dims("v", -2000, 28200, 28900, 30300)}
    for i in range(8):
        for x in (1100, 5100, 9100):
            el["lines"] += box(x, 7200 + 3000 * i + 700, x + 1800, 7200 + 3000 * i + 2100)
    for n, q in (("1階平面図", one), ("基準階平面図", typ), ("南立面図", el)):
        (work / f"{n}.json").write_text(json.dumps({**rest, **q}, ensure_ascii=False), encoding="utf-8")


def make(p, *swap):
    text = TOWER.replace("sheet: 1階平面図, kind: plan", "sheet: 1階平面図, kind: interior").replace("sheet: 基準階平面図, kind: plan", "sheet: 基準階平面図, kind: interior")
    for a, b in swap:
        assert a in text, a
        text = text.replace(a, b, 1)
    (p / "building.yaml").write_text(text, encoding="utf-8")
    shutil.copy(ROOT / "tests" / "small-scene.yaml", p / "scene.yaml")
    run.prepare(p)
    sheets(p / "work")
    r = blender("model.py", p)
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    r = step([run.PY, "tools/check.py", p])
    assert (p / "work" / "照合.md").exists(), r.stderr[-2000:]
    return p, r, (p / "work" / "照合.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def tower(tmp_path_factory):
    return make(tmp_path_factory.mktemp("tower"))


def test_ten_storeys_match(tower):
    p, r, md = tower
    assert r.returncode == 0, md[:1500]
    d = json.loads((p / "work" / "shapes.json").read_text(encoding="utf-8"))
    assert len(d["storeys"]) == 10
    assert [q["twin"] for q in d["storeys"]][4:9] == ["4F"] * 5       # 3F は下が張り出し、10F は上が屋根なので別に作る
    assert blender("viewer.py", p).returncode == 0


@pytest.mark.parametrize("swap,where", [
    (("fl: 16200, same_as: 3F", "fl: 16210, same_as: 3F"), "6F"),                                             # 6階の床を 10 mm 高く
    (("name: 5F, fl: 13200, same_as: 3F", "name: 5F, fl: 13200, same_as: 3F, openings: [{id: W9, mark: W1, center: [2050, -1000], along: x, width: 1800, height: 1400, sill: 700, kind: fixed, color: 黒, glass: clear}]"), "5F"),
    (("center: [2000, 0], along: x, width: 1800", "center: [2010, 0], along: x, width: 1800"), "（10F）"),          # 客室の型の窓を 10 mm 横へ
    (("top: 31400, parapet: 900", "top: 31400, parapet: 905"), "900"),                                            # 屋根の立ち上がりを 5 mm 高く
])
def test_wrong_storey_is_named(tmp_path, swap, where):
    p, r, md = make(tmp_path, swap)
    assert r.returncode == 1 and where in md.split("## 寸法の全件")[0]
    f = blender("render.py", p, "--final")
    assert f.returncode != 0 and "本番の描画を中止" in f.stdout + f.stderr


@pytest.mark.parametrize("a,b,why", [
    ("fl: 10200, same_as", "fl: 7000, same_as", "下から順"),
    ("fl: 13200, same_as", "fl: 12600, same_as", "ぶつかる"),
    ("ceiling: 2700, open: true", "ceiling: 2700", "吹き抜けの位置が合わない"),
    ("high: west, area: [12000, 0, 16000, 6000]", "high: west, area: [12000, 0, 16000, 4000]", "上に階も屋根も無い所"),
    ('as: "02", at: [4000, -1000]', 'as: "02", at: [3000, -1000]', "重なっている"),
    ("height: 1400, sill: 700", "height: 1400, sill: 1200", "より高い"),
    ("kind: shed, high: west", "kind: dome, high: west", "dome"),
])
def test_mistakes_in_storeys_are_explained(a, b, why):
    assert a in TOWER
    assert any(why in x for x in building.validate(building.yaml.safe_load(TOWER.replace(a, b, 1))))
    assert building.validate(building.yaml.safe_load(TOWER)) == []
