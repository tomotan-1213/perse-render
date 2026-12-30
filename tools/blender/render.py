"""材質・添景・光・カメラを付けて描画する。

  blender --background --factory-startup --python-exit-code 3 --python tools/blender/render.py -- <案件> [--final] [--shots 名前,名前]
      [--view '{"at":[x,y,z],"look":[x,y],"lens":24}'] [--width 1280] [--samples 200] [--denoise] [--cpu]

--final は本番。図面との照合に合格したモデルでなければ描画しない。ノイズ除去は切る（--denoise で使え、記録に残る）。
--view は、その場だけ視点を差し替える。位置は mm、z は床（FL）からの高さ（"from": "GL" なら地面から）。
"""
import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
import dressing  # noqa: E402
import light  # noqa: E402
import materials  # noqa: E402
from geom import collection  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def gate(project, d):
    """本番を描いてよいか。照合の記録と、今のモデル・寸法データが同じ物かを見る。"""
    f = project / "work" / "check.json"
    if not f.exists():
        return "図面との照合をまだしていない"
    c = json.loads(f.read_text(encoding="utf-8"))
    if not c["ok"]:
        return f"図面との照合に合格していない（不一致 {c.get('failed')} 件）"
    if c["model_sha256"] != sha(project / "model" / "model.blend"):
        return "照合のあとにモデルが変わっている"
    if c["building_sha256"] != d["building_sha256"]:
        return "照合のあとに寸法データが変わっている"


def device(s, cpu=False):
    """使える中で一番速い装置を選ぶ。GPU が無ければ CPU。"""
    p = bpy.context.preferences.addons["cycles"].preferences
    for kind in () if cpu else ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            p.compute_device_type = kind
        except TypeError:
            continue
        p.get_devices()
        got = [q for q in p.devices if q.type == kind]
        if got:
            for q in p.devices:
                q.use = q.type == kind
            s.cycles.device = "GPU"
            return kind, got[0].name
    p.compute_device_type = "NONE"
    s.cycles.device = "CPU"
    return "CPU", ""


def camera(s, v, fl, aspect):
    """水平に構えたカメラ。縦の線を垂直に保ち、上下は建築写真のようにレンズをずらして合わせる。"""
    ob = s.camera or bpy.data.objects.new("カメラ", bpy.data.cameras.new("カメラ"))
    if s.camera is None:
        s.collection.objects.link(ob)
        s.camera = ob
    if v.get("storey") and v["storey"] not in fl:
        raise SystemExit(f"視点の storey「{v['storey']}」という階が無い。あるのは {list(fl)}")
    base = 0 if v.get("from") == "GL" else fl[v["storey"]] if v.get("storey") else next(iter(fl.values()))
    at = Vector((v["at"][0], v["at"][1], v["at"][2] + base)) / 1000
    look = Vector((v["look"][0] / 1000, v["look"][1] / 1000, at.z))
    ob.location = at
    ob.rotation_euler = (look - at).to_track_quat("-Z", "Y").to_euler()
    c = ob.data
    c.sensor_width, c.lens, c.clip_start, c.clip_end = 36, v.get("lens", 24), 0.02, 2000
    c.shift_y = (0.5 - v.get("horizon", 0.5)) / aspect        # horizon は、画面の下から測った水平線の位置（0〜1）
    c.dof.use_dof = True
    c.dof.focus_distance = v.get("focus", (look - at).length * 1000) / 1000
    c.dof.aperture_fstop = v.get("f", 8)
    bpy.context.view_layer.update()
    near = []
    dg = bpy.context.evaluated_depsgraph_get()
    for k in range(24):
        a = 2 * math.pi * k / 24
        ok, p, *_ , hit, _ = s.ray_cast(dg, at, (math.cos(a), math.sin(a), 0), distance=0.12)
        if ok:
            near.append(hit.name)
    if near:
        print(f"注意: 視点が {near[0]} に近すぎる（12 cm 以内）。物の中に入っていないか確かめる")


def expose(s, ev, wb, look, tint):
    v = s.view_settings
    v.view_transform, v.look = "AgX", look
    s.cycles.film_exposure, v.exposure = light.K / (1.2 * 2 ** ev), 0      # 計算の側で掛ける。後から掛けると、打ち切りの判定が露出前の明るさで行われ、暗い場面ほどざらつく
    v.use_white_balance, v.white_balance_temperature, v.white_balance_tint = True, wb, tint


def main():
    a = argparse.ArgumentParser()
    a.add_argument("project")
    a.add_argument("--final", action="store_true")
    a.add_argument("--shots")
    a.add_argument("--view")
    a.add_argument("--width", type=int)
    a.add_argument("--samples", type=int)
    a.add_argument("--denoise", action="store_true")
    a.add_argument("--cpu", action="store_true")
    a = a.parse_args(sys.argv[sys.argv.index("--") + 1:])
    project = Path(a.project).resolve()
    d = json.loads((project / "work" / "shapes.json").read_text(encoding="utf-8"))
    sc = json.loads((project / "work" / "scene.json").read_text(encoding="utf-8"))
    b, storeys = d["building"], [q["building"] for q in d["storeys"]]
    fl = {s["name"]: s["fl"] for s in storeys}
    why = gate(project, d)
    if why and a.final:
        raise SystemExit("本番の描画を中止: " + why)
    if why:
        print("注意（試し描きは続ける）:", why)
    names = a.shots.split(",") if a.shots else list(sc["shots"])
    lack = [n for n in names if n not in sc["shots"]]
    if lack:
        raise SystemExit(f"scene.yaml の shots に無い: {lack}。あるのは {list(sc['shots'])}")
    quality = {**{"width": 3840, "height": 2160, "samples": 4096, "noise": 0.02}, **sc.get("final", {})} if a.final else {**{"width": 1600, "height": 900, "samples": 128, "noise": 0.1}, **sc.get("preview", {})}

    bpy.ops.wm.open_mainfile(filepath=str(project / "model" / "model.blend"))
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    kind, gpu = device(s, a.cpu)
    if not a.final and kind in ("CPU", "ONEAPI"):       # 遅い PC の試し描きは、小さく粗くして数分で終わらせる
        quality.update(width=960, height=540, samples=min(quality["samples"], 96))
        print("注意: 高速な GPU が無いので、試し描きを小さく粗くする（--width・--samples で変えられる）")
    store = ROOT / "assets"
    materials.apply(sc.get("materials", {}), store)
    stage = {q["name"]: q["shots"] for q in sc.get("props") or [] if q.get("shots")}       # その場面だけに置く物
    wrong = sorted({n for v in stage.values() for n in v} - set(sc["shots"]))
    if wrong:
        raise SystemExit(f"props の shots に、scene.yaml に無い場面がある: {wrong}")
    sc["props"] = [q for q in sc.get("props") or [] if set(q.get("shots") or names) & set(names)]
    made = dressing.build({**b, "storeys": storeys, "roofs": d["roofs"]}, sc, store)
    W = a.width or quality["width"]
    H = round(W * quality["height"] / quality["width"] / 2) * 2
    s.render.resolution_x, s.render.resolution_y = W, H
    c = s.cycles
    c.samples, c.use_adaptive_sampling, c.adaptive_threshold = a.samples or quality["samples"], True, quality["noise"]
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces, c.transparent_max_bounces = 16, 8, 6, 8, 48
    c.caustics_reflective = c.caustics_refractive = False
    c.blur_glossy = 0.5
    c.use_light_tree = True
    c.sampling_pattern = "TABULATED_SOBOL"        # 既定の並べ方だと、残ったノイズをノイズ除去がしわ模様に変えてしまう
    c.use_denoising = a.denoise or not a.final
    if c.use_denoising:
        c.denoiser, c.denoising_input_passes, c.denoising_use_gpu = "OPENIMAGEDENOISE", "RGB_ALBEDO_NORMAL", kind != "CPU"
    s.render.use_persistent_data = True
    out = project / "renders" / ("本番" if a.final else "試し描き")
    out.mkdir(parents=True, exist_ok=True)
    for n in names:
        q = sc["shots"][n]
        col = collection("光")
        for ob in list(col.objects):
            bpy.data.objects.remove(ob)
        when = light.parse(q["time"])
        el, az = light.sun_position(b["site"]["latitude"], b["site"]["longitude"], when, b["site"].get("utc_offset", 9))
        az -= b["site"].get("north", 0)
        direct, sky_lux = light.daylight(el, q.get("cloud", 0.2))
        s.world = s.world or bpy.data.worlds.new("空")
        info = light.sky(s.world, store, q.get("sky"), q.get("sky_res", "8k" if a.final else "4k"), az, q.get("sky_lux") or sky_lux)
        if direct:
            light.sun(col, el, az, direct * q.get("sun", 1))
        for st in storeys:
            light.fixtures(col, st, q.get("lights", False), q.get("dim", 1.0))
        light.neighbors(el < 0)
        for ob in bpy.data.objects:
            if ob.get("prop"):
                ob.hide_render = n not in stage.get(ob["prop"], [n])
        v = json.loads(a.view) if a.view else sc["cameras"][q["camera"]]
        camera(s, v, fl, W / H)
        expose(s, q["ev"], q.get("white", 5500), q.get("look", "AgX - Base Contrast"), q.get("tint", 10 if q.get("white", 5500) >= 5000 else 0))
        c.sample_clamp_indirect = 5 * 1.2 * 2 ** q["ev"] / light.K      # 画面で真っ白になる明るさの5倍まで。まれな強い点だけを抑える
        k = q.get("samples_scale", 1)                                   # ざらつきやすい画像だけ増やす。ざらつきは回数の平方根で減る
        c.samples, c.adaptive_threshold = round((a.samples or quality["samples"]) * k), quality["noise"] / math.sqrt(k)
        t = time.time()
        s.render.image_settings.file_format, s.render.image_settings.color_depth = "PNG", "16" if a.final else "8"
        path = out / (n + ("_視点の確認" if a.view else "") + ".png")
        s.render.filepath = str(path)
        try:
            bpy.ops.render.render(write_still=True)
        except RuntimeError as e:
            raise SystemExit(f"描画に失敗: {e}\nGPU のメモリ不足なら、--cpu を付けるか --width を小さくする")
        if a.final:
            im = s.render.image_settings
            im.file_format, im.color_depth, im.exr_codec = "OPEN_EXR", "16", "DWAA"
            bpy.data.images["Render Result"].save_render(str(path.with_suffix(".exr")), scene=s)
        rec = {"画像": path.name, "本番": a.final, "視点": v, "日時": str(when), "太陽": {"高度": round(el, 1), "方位": round(az, 1), "照度lx": round(direct * q.get("sun", 1))}, "空": info,
               "照明": q.get("lights", False), "露出EV100": q["ev"], "白の基準K": q.get("white", 5500), "大きさ": [W, H], "計算回数の上限": c.samples, "ノイズの目標": c.adaptive_threshold,
               "ノイズ除去": c.use_denoising, "画像生成AI": False, "装置": [kind, gpu], "秒": round(time.time() - t), "Blender": bpy.app.version_string,
               "モデル": sha(project / "model" / "model.blend"), "寸法データ": d["building_sha256"], "照合": why or "合格", "状況": q.get("story", ""), "添景": [x for x in made if n in stage.get(x, [n])] + list(q.get("note", []))}
        path.with_suffix(".json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"描画: {path.name} {W}x{H} {rec['秒']} 秒（{kind} {gpu}）", flush=True)


main()
