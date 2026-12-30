"""例題を使った確認。Blender を動かすので、全部で1分ほどかかる。"""
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import building  # noqa: E402
import run  # noqa: E402

DEMO = ROOT / "examples" / "demo-house"


def step(cmd):
    return subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**run.os.environ, "PYTHONUTF8": "1"})


def blender(script, *args):
    return step([run.blender(), "--background", "--factory-startup", "--python-exit-code", "3", "--python", ROOT / "tools" / "blender" / script, "--", *args])


def make(tmp, *swap):
    """例題を写し、寸法データの一部を書き換えて、モデルと照合までを通す。"""
    p = tmp / "case"
    p.mkdir()
    shutil.copytree(DEMO / "drawings", p / "drawings")
    text = (DEMO / "building.yaml").read_text(encoding="utf-8")
    for a, b in swap:
        assert a in text
        text = text.replace(a, b, 1)
    (p / "building.yaml").write_text(text, encoding="utf-8")
    shutil.copy(DEMO / "scene.yaml", p)
    assert step([run.PY, "tools/drawing.py", p]).returncode == 0
    run.prepare(p)
    r = blender("model.py", p)
    assert r.returncode == 0, r.stdout[-2000:]
    return p, step([run.PY, "tools/check.py", p])


@pytest.fixture(scope="module")
def good(tmp_path_factory):
    return make(tmp_path_factory.mktemp("good"))


def test_model_matches_drawings(good):
    p, r = good
    c = json.loads((p / "work" / "check.json").read_text(encoding="utf-8"))
    assert r.returncode == 0 and c["ok"] and c["dims"] > 150


@pytest.mark.parametrize("swap", [
    ("center: [2730, 0], along: x, width: 3510", "center: [2730, 0], along: x, width: 3500"),        # 窓の幅を 10 mm 狭く
    ("center: [5460, 0], along: x, width: 780", "center: [5480, 0], along: x, width: 780"),          # 窓の位置を 20 mm 横へ
    ("eave_height: 3400", "eave_height: 3405"),                                                       # 軒の高さを 5 mm 高く
])
def test_wrong_dimension_is_found_and_final_is_refused(tmp_path, swap):
    p, r = make(tmp_path, swap)
    assert r.returncode == 1 and not json.loads((p / "work" / "check.json").read_text(encoding="utf-8"))["ok"]
    f = blender("render.py", p, "--final")
    assert f.returncode != 0 and "本番の描画を中止" in f.stdout + f.stderr


def test_final_is_refused_without_or_after_check(good, tmp_path):
    p = tmp_path / "case"
    shutil.copytree(good[0], p)
    with open(p / "model" / "model.blend", "ab") as f:
        f.write(b"x")
    f = blender("render.py", p, "--final")
    assert "照合のあとにモデルが変わっている" in f.stdout + f.stderr
    (p / "work" / "check.json").unlink()
    f = blender("render.py", p, "--final")
    assert f.returncode != 0 and "まだしていない" in f.stdout + f.stderr


def test_partial_sums_are_checked():
    b = building.load(DEMO)
    assert building.validate(b) == []
    b["rooms"][0]["area"][2] += 100
    assert building.validate(b)


def test_sun_position():
    """東経137・北緯35。春分の南中は高度 55 度、方位 180 度に近い。"""
    src = (ROOT / "tools" / "blender" / "light.py").read_text(encoding="utf-8").replace("import bpy\n", "").replace("from mathutils import Vector\n", "").replace("from shapely_free import room_at\n", "")
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("light_only", None))
    exec(src, m.__dict__)
    el, az = m.sun_position(35, 137, m.parse("2026-03-21 11:59"))
    assert abs(el - 55.3) < 0.7 and abs(az - 180) < 1.5
    el, az = m.sun_position(35, 137, m.parse("2026-06-21 09:00"))
    assert 48 < el < 52 and 88 < az < 100


@pytest.fixture(scope="module")
def small(tmp_path_factory):
    p = tmp_path_factory.mktemp("small")
    shutil.copy(ROOT / "tests" / "small.yaml", p / "building.yaml")
    shutil.copy(ROOT / "tests" / "small-scene.yaml", p / "scene.yaml")
    run.prepare(p)
    r = blender("model.py", p)
    assert r.returncode == 0, r.stdout[-2000:]
    return p


def test_other_building_renders_offline_on_cpu(small):
    """例題に無い組み合わせ（棟が南北、設備も外構も無し）を、素材の取得と GPU なしで描く。"""
    assert blender("viewer.py", small).returncode == 0
    r = blender("render.py", small, "--cpu", "--width", "160", "--samples", "4")
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert len(list((small / "renders" / "試し描き").glob("*.png"))) == 2


def test_check_without_any_comparison_is_not_a_pass(small):
    r = step([run.PY, "tools/check.py", small])
    f = small / "work" / "check.json"
    assert r.returncode != 0 and (not f.exists() or not json.loads(f.read_text(encoding="utf-8"))["ok"])


def test_viewer_defines_every_function_it_calls():
    """画面のスクリプトが、無い関数を呼んでいないこと（ブラウザなしで分かる範囲）"""
    js = (ROOT / "tools/viewer.html").read_text(encoding="utf-8").split("<script>")[1]
    for name in ("start", "go", "sync", "show", "draw", "size", "loop"):
        assert js.count(f"function {name}(") == 1, name


def test_life_shapes_and_cloth():
    r = step([run.blender(), "--background", "--factory-startup", "--python-exit-code", "3", "--python", ROOT / "tests" / "life_shapes.py"])
    assert "小物の形: 合格" in r.stdout, r.stdout[-800:] + r.stderr[-800:]
