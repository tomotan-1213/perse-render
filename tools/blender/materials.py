"""仕上げの名前ごとに材質を作る。色・つや・凹凸・部材ごとの色のむらは scene.yaml の materials に書く。

写真の素材は「平均の色」を指定の色に合わせてから使う。木目や汚れの濃淡だけを写真から取り、色は図面の仕上げに従わせるため。
"""
import json
import re
from pathlib import Path

import bpy
import numpy as np

# 図面に色の指定が無い細かい部品。scene.yaml に同じ名前を書けば上書きできる。
BASE = {
    "@サッシ": {"color": "#1d1e1f", "rough": 0.38, "bevel": 0.8}, "サッシ 黒": {"color": "#1d1e1f", "rough": 0.38, "bevel": 0.8}, "サッシ 白": {"color": "#e8e8e6", "rough": 0.38, "bevel": 0.8},
    "戸 白": {"color": "#e9e7e2", "rough": 0.45, "bevel": 1}, "@サッシ金物": {"color": "#202122", "rough": 0.3, "metal": 0.6},
    "@シール": {"color": "#151515", "rough": 0.7}, "@アルミ": {"color": "#c9cacb", "rough": 0.32, "metal": 1}, "@金物": {"color": "#b9b9b8", "rough": 0.24, "metal": 1},
    "@ガラス": {"kind": "glass"}, "@型ガラス": {"kind": "frosted"},
    "@木枠": {"color": "#eceae5", "rough": 0.45, "bevel": 1}, 
    "@浴室の枠": {"color": "#d8d8d6", "rough": 0.3}, "@下地": {"color": "#bfb9ae", "rough": 0.9},
    "@コンクリート": {"color": "#a9a7a2", "rough": 0.9, "grain": [1.2, 0.25], "mottle": 0.06, "bevel": 3}, "@白い樹脂": {"color": "#ededeb", "rough": 0.4, "bevel": 0.6},
    "@黒": {"color": "#161616", "rough": 0.45, "bevel": 0.5}, "@流し": {"color": "#a7a8a8", "rough": 0.3, "metal": 1}, "@陶器": {"color": "#f0efec", "rough": 0.08},
    "@印": {"color": "#8a8a88", "rough": 0.5}, "@画面": {"color": "#050506", "rough": 0.12, "coat": 0.4}, "@椅子の座": {"color": "#77736c", "rough": 0.95, "grain": [1.6, 0.3], "sheen": 0.3},
    "@白い布": {"color": "#e9e6df", "rough": 0.95, "grain": [1.4, 0.25], "sheen": 0.2},
    "@発光面": {"color": "#f2f2f0", "rough": 0.5}, "@電球": {"color": "#f4f3ee", "rough": 0.3}, "@乳白カバー": {"color": "#f4f3ef", "rough": 0.35},
    "@ステンレス": {"color": "#b4b4b3", "rough": 0.28, "metal": 1, "bevel": 0.8}, "@造作の木": {"color": "#4a3527", "rough": 0.45, "bevel": 1},
    "@襖の縁": {"color": "#1f1a17", "rough": 0.3, "bevel": 1}, "@襖の引手": {"color": "#3a3128", "rough": 0.35, "metal": 0.8}, "@障子紙": {"kind": "paper", "color": "#f1ede2"},
    "@段鼻": {"color": "#4c4b49", "rough": 0.7}, "@手すり": {"color": "#8f9091", "rough": 0.3, "metal": 1, "bevel": 1}, "@手すり子": {"color": "#8f9091", "rough": 0.3, "metal": 1}, "@板ガラス": {"kind": "glass"},
    "@湯": {"kind": "water"}, "@湯の底": {"color": "#4f5552", "rough": 0.8, "mottle": 0.08, "mottle_scale": 3}, "@鏡": {"color": "#f2f3f2", "rough": 0.0, "metal": 1},
    "@鳥の子": {"color": "#ece7da", "rough": 0.9}, "@障子紙の白": {"color": "#efeadd", "rough": 0.95}, "@軸の裂地": {"color": "#7a7460", "rough": 0.9, "grain": [1.2, 0.2]}, "@焼き物": {"color": "#5b4a3c", "rough": 0.45, "mottle": 0.1, "mottle_scale": 14},
    "@本0": {"color": "#6b2f2a", "rough": 0.7}, "@本1": {"color": "#d8d0bd", "rough": 0.8}, "@本2": {"color": "#2f4250", "rough": 0.7}, "@本3": {"color": "#8a7a55", "rough": 0.75},
    "@ボトル0": {"color": "#e8e4da", "rough": 0.35}, "@ボトル1": {"color": "#5a4636", "rough": 0.35},
    "@紙": {"color": "#eeebe2", "rough": 0.7}, "@刷り0": {"color": "#8d9a86", "rough": 0.5, "mottle": 0.35, "mottle_scale": 30}, "@刷り1": {"color": "#a98a6c", "rough": 0.5, "mottle": 0.35, "mottle_scale": 24},
    "@刷り2": {"color": "#6f8794", "rough": 0.5, "mottle": 0.35, "mottle_scale": 36}, "@刷り文字": {"color": "#a9a69f", "rough": 0.7}, "@革": {"color": "#6b4a32", "rough": 0.55, "grain": [1.2, 0.2]},
    "@コーヒー": {"color": "#24130a", "rough": 0.06}, "@緑茶": {"color": "#8f9440", "rough": 0.06}, "@真ちゅう": {"color": "#b08d4c", "rough": 0.25, "metal": 1},
    "@車の窓": {"color": "#0c0f11", "rough": 0.05, "coat": 1.0}, "@タイヤ": {"color": "#1b1b1b", "rough": 0.85}, "@車の前照灯": {"color": "#d9dee0", "rough": 0.08, "coat": 1.0}, "@車の尾灯": {"color": "#7d1412", "rough": 0.12, "coat": 1.0},
    "@ペンダントの外側": {"color": "#23241f", "rough": 0.4, "metal": 0.2}, "@ペンダントの内側": {"color": "#efeee9", "rough": 0.6},
}


def linear(c):
    """#rrggbb を、光の計算で使う線形の値へ。"""
    v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]


class Nodes:
    def __init__(self, mat):
        mat.use_nodes = True
        self.t = mat.node_tree
        self.t.nodes.clear()

    def __call__(self, kind, _in=None, **props):
        n = self.t.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        for k, v in (_in or {}).items():
            s = n.inputs[k]
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, s)
            else:
                s.default_value = v
        return n

    def math(self, op, a, b=0.0, clamp=False):
        return self("ShaderNodeMath", {0: a, 1: b}, operation=op, use_clamp=clamp).outputs[0]

    def out(self, sock):
        self("ShaderNodeOutputMaterial", {"Surface": sock})


def texture(root, name, res):
    folder = root / "textures" / name
    files = json.loads((folder / f"{res}.json").read_text(encoding="utf-8"))
    img = {}
    for k in ("col", "nor", "rough", "disp"):
        if k in files:
            img[k] = bpy.data.images.load(str(folder / files[k]), check_existing=True)
            img[k].colorspace_settings.name = "sRGB" if k == "col" else "Non-Color"
    return img, files["size_m"]


def mean(image):
    """画像の平均（線形）。小さく縮めた複製で測る。"""
    if "mean" not in image:
        c = image.copy()
        c.scale(64, 64)
        a = np.empty(64 * 64 * 4, np.float32)
        c.pixels.foreach_get(a)
        bpy.data.images.remove(c)
        a = a.reshape(-1, 4)[:, :3]
        if image.colorspace_settings.name == "sRGB":
            a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
        image["mean"] = [float(x) for x in a.mean(0)]
    return list(image["mean"])


def surface(mat, r, root):
    n = Nodes(mat)
    color, rough = linear(r["color"]), r.get("rough", 0.5)
    base = n("ShaderNodeRGB").outputs[0]
    base.default_value = (*color, 1)
    pos = n("ShaderNodeNewGeometry").outputs["Position"]
    rgh, normal, height = rough, None, None
    if r.get("bevel"):
        normal = n("ShaderNodeBevel", {"Radius": r["bevel"] / 1000}, samples=4).outputs[0]
    if r.get("tex"):
        img, size = texture(root, r["tex"], r.get("res", "2k"))
        size = r.get("size") or size
        uv = pos if r.get("world") else n("ShaderNodeUVMap").outputs[0]
        uv = n("ShaderNodeMapping", {"Vector": uv, "Scale": (1 / size, 1 / size, 1), "Rotation": (0, 0, 1.5707963 if r.get("rotate") else 0)}).outputs[0]
        tex = lambda k: n("ShaderNodeTexImage", {"Vector": uv}, image=img[k], interpolation="Cubic").outputs[0]
        m = mean(img["col"])
        ratio = n("ShaderNodeVectorMath", {0: tex("col"), 1: [1 / max(x, 1e-3) for x in m]}, operation="MULTIPLY").outputs[0]
        ratio = n("ShaderNodeGamma", {"Color": ratio, "Gamma": r.get("contrast", 1.0)}).outputs[0]
        gray = r.get("mono", 0.0)          # 写真の色みを捨てて、濃淡だけ使う割合
        if gray:
            bw = n("ShaderNodeRGBToBW", {0: ratio}).outputs[0]
            ratio = mix_rgb(n, gray, ratio, bw)
        base = n("ShaderNodeVectorMath", {0: base, 1: ratio}, operation="MULTIPLY").outputs[0]
        if "rough" in img:
            k = mean(img["rough"])[0]
            rgh = n.math("ADD", n.math("MULTIPLY", n.math("SUBTRACT", tex("rough"), k), r.get("rough_var", 0.7)), rough, clamp=True)
        if "disp" in img and r.get("relief", 0.3):
            height = n.math("MULTIPLY", tex("disp"), r.get("relief", 0.3) / 1000)
    gain = 1.0
    if r.get("var"):                        # 板・タイル1枚ごとの濃淡
        tone = n("ShaderNodeAttribute", attribute_name="tone").outputs["Fac"]
        gain = n.math("ADD", n.math("MULTIPLY", tone, 2 * r["var"]), 1 - r["var"])
    if r.get("mottle"):                     # 大きなむら。塗り・コンクリートが一様に見えないように
        big = n("ShaderNodeTexNoise", {"Vector": pos, "Scale": r.get("mottle_scale", 0.9), "Detail": 5.0, "Roughness": 0.6}).outputs[0]
        gain = n.math("MULTIPLY", gain, n.math("ADD", n.math("MULTIPLY", n.math("SUBTRACT", big, 0.5), 4 * r["mottle"]), 1.0))
        rgh = n.math("ADD", rgh, n.math("MULTIPLY", n.math("SUBTRACT", big, 0.5), 0.25), clamp=True)
    if gain != 1.0:
        base = n("ShaderNodeVectorMath", {0: base, 1: gain}, operation="MULTIPLY").outputs[0]
    if r.get("grain"):                      # [粒の大きさ mm, 深さ mm]
        s, depth = r["grain"]
        g = n("ShaderNodeTexNoise", {"Vector": pos, "Scale": 1000 / s, "Detail": 3.0, "Roughness": 0.65}).outputs[0]
        g = n.math("MULTIPLY", g, depth / 1000)
        height = g if height is None else n.math("ADD", height, g)
    if r.get("trowel"):                     # [うねりの大きさ mm, 深さ mm]。コテのあと、板金のたわみ
        s, depth = r["trowel"]
        g = n("ShaderNodeTexNoise", {"Vector": pos, "Scale": 1000 / s, "Detail": 2.0, "Distortion": r.get("swirl", 0.6)}).outputs[0]
        g = n.math("MULTIPLY", g, depth / 1000)
        height = g if height is None else n.math("ADD", height, g)
    if height is not None:
        q = {"Height": height, "Distance": 1.0, "Strength": 1.0}
        if normal is not None:
            q["Normal"] = normal
        normal = n("ShaderNodeBump", q).outputs[0]
    p = {"Base Color": base, "Roughness": rgh, "Metallic": r.get("metal", 0), "Coat Weight": r.get("coat", 0), "Coat Roughness": r.get("coat_rough", 0.1), "Sheen Weight": r.get("sheen", 0), "IOR": r.get("ior", 1.5)}
    if normal is not None:
        p["Normal"] = normal
    n.out(n("ShaderNodeBsdfPrincipled", p).outputs[0])


def mix_rgb(n, f, a, b):
    return n("ShaderNodeMix", {0: f, 6: a, 7: b}, data_type="RGBA").outputs[2]


def glass(mat, frosted=False):
    """薄い窓ガラス。目に見える反射は残し、光はまっすぐ通す。"""
    n = Nodes(mat)
    lp = n("ShaderNodeLightPath")
    clear = n("ShaderNodeBsdfTransparent", {"Color": (0.90, 0.925, 0.91, 1)}).outputs[0]
    if frosted:
        see = n("ShaderNodeBsdfRefraction", {"Color": (0.95, 0.96, 0.95, 1), "Roughness": 0.35, "IOR": 1.15}).outputs[0]
    else:
        see = clear
    geo = n("ShaderNodeNewGeometry")
    c = n.math("ABSOLUTE", n("ShaderNodeVectorMath", {0: geo.outputs["Incoming"], 1: geo.outputs["Normal"]}, operation="DOT_PRODUCT").outputs["Value"])
    r = n.math("ADD", n.math("MULTIPLY", n.math("POWER", n.math("SUBTRACT", 1.0, c), 5.0), 0.957), 0.043)
    fres = n.math("DIVIDE", n.math("MULTIPLY", r, 2.0), n.math("ADD", r, 1.0))      # 面1枚で表と裏の反射を受け持つ。表裏どちらから見ても同じ
    refl = n("ShaderNodeBsdfGlossy", {"Color": (1, 1, 1, 1), "Roughness": 0.0}).outputs[0]
    real = n("ShaderNodeMixShader", {0: fres, 1: see, 2: refl}).outputs[0]
    soft = n.math("MAXIMUM", lp.outputs["Is Shadow Ray"], lp.outputs["Is Diffuse Ray"])
    n.out(n("ShaderNodeMixShader", {0: soft, 1: real, 2: clear}).outputs[0])


def leaf(mat, low, high, trans=0.35):
    """芝の葉。根元 low から先 high へ色が変わり、葉ごとに濃淡がある。"""
    n = Nodes(mat)
    v = n("ShaderNodeSeparateXYZ", {0: n("ShaderNodeUVMap").outputs[0]}).outputs[1]
    m = n("ShaderNodeMix", {0: v, 6: (*linear(low), 1), 7: (*linear(high), 1)}, data_type="RGBA")
    c = m.outputs[2]
    tone = n("ShaderNodeAttribute", attribute_name="tone").outputs["Fac"]
    rnd = n("ShaderNodeObjectInfo").outputs["Random"]
    patch = n("ShaderNodeTexNoise", {"Vector": n("ShaderNodeNewGeometry").outputs["Position"], "Scale": 1.3, "Detail": 3.0}).outputs[0]
    gain = n.math("ADD", n.math("ADD", n.math("MULTIPLY", tone, 0.7), n.math("MULTIPLY", rnd, 0.25)), n.math("MULTIPLY", patch, 0.6))
    c = n("ShaderNodeVectorMath", {0: c, 1: n.math("ADD", gain, 0.22)}, operation="MULTIPLY").outputs[0]
    a = n("ShaderNodeBsdfPrincipled", {"Base Color": c, "Roughness": 0.5, "Specular IOR Level": 0.35}).outputs[0]
    b = n("ShaderNodeBsdfTranslucent", {"Color": c}).outputs[0]
    n.out(n("ShaderNodeMixShader", {0: trans, 1: a, 2: b}).outputs[0])


def stones(mat, colors):
    """砂利。石ごとに色を変える。"""
    n = Nodes(mat)
    ramp = n("ShaderNodeValToRGB", {"Fac": n("ShaderNodeObjectInfo").outputs["Random"]})
    e = ramp.color_ramp.elements
    while len(e) < len(colors):
        e.new(0.5)
    for i, c in enumerate(colors):
        e[i].position = i / max(1, len(colors) - 1)
        e[i].color = (*linear(c), 1)
    g = n("ShaderNodeTexNoise", {"Scale": 220.0, "Detail": 4.0}).outputs[0]
    n.out(n("ShaderNodeBsdfPrincipled", {"Base Color": ramp.outputs[0], "Roughness": 0.8, "Normal": n("ShaderNodeBump", {"Height": g, "Distance": 0.0008}).outputs[0]}).outputs[0])


def tint(mat, hue=0.0, sat=1.0, val=1.0):
    """取得した植物の葉の色を、樹種に合わせて寄せる。"""
    t = mat.node_tree
    for l in list(t.links):
        if l.to_socket.name in ("Diffuse", "Base Color") and l.from_socket.name == "Color":
            h = t.nodes.new("ShaderNodeHueSaturation")
            a, b = l.from_socket, l.to_socket
            h.inputs["Hue"].default_value, h.inputs["Saturation"].default_value, h.inputs["Value"].default_value = 0.5 + hue, sat, val
            t.links.new(a, h.inputs["Color"]), t.links.new(h.outputs[0], b)


def water(mat, r):
    """湯の面。屈折と反射にさざ波を付ける。影の光は素通りさせ、水の底が真っ黒にならないようにする。"""
    n = Nodes(mat)
    pos = n("ShaderNodeNewGeometry").outputs["Position"]
    a = n("ShaderNodeTexNoise", {"Vector": pos, "Scale": 5.0, "Detail": 2.0, "Distortion": 0.8}).outputs[0]
    b = n("ShaderNodeTexNoise", {"Vector": pos, "Scale": 17.0, "Detail": 2.0}).outputs[0]
    h = n.math("ADD", n.math("MULTIPLY", a, r.get("wave", 6) / 1000), n.math("MULTIPLY", b, r.get("wave", 6) / 6000))
    nor = n("ShaderNodeBump", {"Height": h, "Distance": 1.0, "Strength": 1.0}).outputs[0]
    tint = (*linear(r.get("color", "#cfe3dc")), 1)
    see = n("ShaderNodeBsdfRefraction", {"Color": tint, "Roughness": 0.0, "IOR": 1.333, "Normal": nor}).outputs[0]
    refl = n("ShaderNodeBsdfGlossy", {"Color": (1, 1, 1, 1), "Roughness": 0.0, "Normal": nor}).outputs[0]
    real = n("ShaderNodeMixShader", {0: n("ShaderNodeFresnel", {"IOR": 1.333, "Normal": nor}).outputs[0], 1: see, 2: refl}).outputs[0]
    lp = n("ShaderNodeLightPath")
    soft = n.math("MAXIMUM", lp.outputs["Is Shadow Ray"], lp.outputs["Is Diffuse Ray"])
    n.out(n("ShaderNodeMixShader", {0: soft, 1: real, 2: n("ShaderNodeBsdfTransparent", {"Color": tint}).outputs[0]}).outputs[0])


def paper(mat, color):
    """障子紙。半分は裏へ光が抜ける。"""
    n = Nodes(mat)
    q = {"Color": (*linear(color), 1)}
    n.out(n("ShaderNodeMixShader", {0: 0.5, 1: n("ShaderNodeBsdfDiffuse", q).outputs[0], 2: n("ShaderNodeBsdfTranslucent", q).outputs[0]}).outputs[0])


def plain(mat, color, rough=0.5, metal=0):
    surface(mat, {"color": color, "rough": rough, "metal": metal}, None)


def make(mat, r, root):
    kind = r.get("kind", "surface")
    if kind == "surface":
        surface(mat, r, root)
    elif kind == "water":
        water(mat, r)
    elif kind == "paper":
        paper(mat, r["color"])
    else:
        glass(mat, kind == "frosted")


def apply(recipes, root):
    """今あるすべての仕上げに材質を付ける。決め方が無い仕上げがあれば、名前を並べて止まる。"""
    table = {**BASE, **recipes}
    lack = []
    for name in table:                      # 添景だけに使う仕上げも、先に作っておく
        if name not in bpy.data.materials:
            bpy.data.materials.new(name).use_fake_user = True
    for mat in list(bpy.data.materials):
        if mat.users == 0 or mat.name == "Dots Stroke":
            continue
        name = re.sub(r"\.\d{3}$", "", mat.name)
        if name in table:
            make(mat, table[name], root)
        elif name.endswith("#目地"):
            b = table.get(name[:-3])
            c = (b or {}).get("joint")
            if c is None:
                c = "#" + "".join(f"{int(int((b or {'color': '#808080'})['color'][i:i + 2], 16) * 0.6):02x}" for i in (1, 3, 5))
            surface(mat, {"color": c, "rough": 0.9}, root)
        else:
            lack.append(name)
    if lack:
        raise SystemExit("scene.yaml の materials に、次の仕上げの決め方が無い: " + "、".join(sorted(set(lack))))
