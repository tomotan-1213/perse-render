"""太陽・空・照明器具の光。すべて実際の明るさ（ルクス・ルーメン）から決める。

Blender の光は W で表すので、視感度 179 lm/W で割って渡す。
"""
import datetime as dt
import fnmatch
import json
import math

import bpy
import numpy as np
from mathutils import Vector

from shapely_free import room_at

K = 179.0


def sun_position(lat, lon, when, tz=9):
    """太陽の高度と方位（度。方位は北から時計回り）。NOAA の略算式で、誤差は 0.5 度ほど。"""
    n = when.timetuple().tm_yday
    h = when.hour + when.minute / 60
    g = 2 * math.pi / 365 * (n - 1 + (h - 12) / 24)
    eq = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dec = 0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g)
    ha = math.radians((h * 60 + eq + 4 * lon - 60 * tz) / 4 - 180)
    la = math.radians(lat)
    el = math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha))
    az = math.atan2(-math.sin(ha), math.tan(dec) * math.cos(la) - math.sin(la) * math.cos(ha))
    return math.degrees(el), math.degrees(az) % 360


def daylight(el, cloud):
    """太陽に垂直な面の照度と、空だけの水平面照度（lx）。IES の晴天・薄曇りの式を雲の量で混ぜる。"""
    if el <= 0.5:
        return 0.0, None
    s = math.sin(math.radians(el))
    direct = (1 - cloud) * 127500 * math.exp(-0.21 / s) + cloud * 127500 * math.exp(-0.80 / s)
    sky = (1 - cloud) * (800 + 15500 * math.sqrt(s)) + cloud * (300 + 45000 * s)
    return direct, sky


def kelvin(t):
    """色温度の色。明るさ（輝度）が 1 になるようにそろえる。"""
    l = bpy.data.lights.new("k", "POINT")
    l.use_temperature, l.temperature = True, t
    c = list(l.temperature_color)
    bpy.data.lights.remove(l)
    y = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    return [x / y for x in c]


def sky(world, root, name, res, azimuth, lux):
    """実際に撮った空。太陽の部分は削り、太陽は別の光で置く（二重に数えないため）。"""
    if not name:                          # 空の写真を使わないときは、一様な空
        world.use_nodes = True
        bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
        bg.inputs[0].default_value, bg.inputs[1].default_value = (*kelvin(7000), 1), lux / K / math.pi
        return {"hdri": None, "sky_lux": round(lux)}
    folder = root / "hdris" / name
    src = bpy.data.images.load(str(folder / json.loads((folder / f"{res}.json").read_text())["file"]), check_existing=True)
    w, h = src.size
    a = np.empty(w * h * 4, np.float32)
    src.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)
    y = a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722
    up = y[h // 2:]
    j, i = np.unravel_index(np.argmax(up), up.shape)
    top = float(np.percentile(up[::4, ::4], 99.7)) if up.max() > 200 * np.median(up) else float("inf")
    a[..., :3] *= np.minimum(1, top / np.maximum(y, 1e-9))[..., None]
    y = np.minimum(y, top)
    el = (np.arange(h // 2) + 0.5) / h * math.pi
    E = float((y[h // 2:].mean(1) * np.sin(el) * np.cos(el)).sum() * 2 * math.pi * math.pi / h)      # 水平面の照度（元の単位）
    img = bpy.data.images.new("空", w, h, float_buffer=True, is_data=True)
    img.colorspace_settings.name = src.colorspace_settings.name
    img.pixels.foreach_set(a.ravel())
    img.update()
    img.pack()
    bpy.data.images.remove(src)
    world.use_nodes = True
    t = world.node_tree
    t.nodes.clear()
    N, L = t.nodes.new, t.links.new
    o, bg, env, mp, tc = N("ShaderNodeOutputWorld"), N("ShaderNodeBackground"), N("ShaderNodeTexEnvironment"), N("ShaderNodeMapping"), N("ShaderNodeTexCoord")
    env.image = img
    have = (0.5 - (i + 0.5) / w) * 2 * math.pi            # 画像の中の太陽の向き（東から左回り）
    want = math.radians(90 - azimuth)
    mp.inputs["Rotation"].default_value = (0, 0, have - want)
    bg.inputs["Strength"].default_value = lux / K / E
    L(tc.outputs["Generated"], mp.inputs[0]), L(mp.outputs[0], env.inputs[0]), L(env.outputs[0], bg.inputs[0]), L(bg.outputs[0], o.inputs[0])
    return {"hdri": name, "sky_lux": round(lux)}


def sun(col, el, az, lux):
    l = bpy.data.lights.new("太陽", "SUN")
    l.energy, l.angle = lux / K, math.radians(0.53)
    l.color = kelvin(5700 - 2900 * math.exp(-el / 9))
    ob = bpy.data.objects.new("太陽", l)
    d = Vector((math.sin(math.radians(az)) * math.cos(math.radians(el)), math.cos(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(el))))
    ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    col.objects.link(ob)


def glow(ob, name, lumen, t, seen=None):
    """器具の光る面。seen を渡すと、目に見える明るさだけを与えて部屋は照らさない。"""
    area = sum(p.area for p in ob.data.polygons if ob.data.materials[p.material_index].name == name)
    m = bpy.data.materials.new(f"点灯 {ob.name}")
    m.use_nodes = True
    n = m.node_tree
    n.nodes.clear()
    o, e = n.nodes.new("ShaderNodeOutputMaterial"), n.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*kelvin(t), 1)
    n.links.new(e.outputs[0], o.inputs[0])
    if seen:                      # カメラからだけ見え、ほかの光は素通りさせる。照らすのは別に置いた光
        e.inputs[1].default_value = seen / K
        lp, thru, mix = (n.nodes.new(k) for k in ("ShaderNodeLightPath", "ShaderNodeBsdfTransparent", "ShaderNodeMixShader"))
        n.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0]), n.links.new(thru.outputs[0], mix.inputs[1]), n.links.new(e.outputs[0], mix.inputs[2])
        n.links.new(mix.outputs[0], o.inputs[0])
        m.cycles.emission_sampling = "NONE"
    else:
        e.inputs[1].default_value = lumen / K / (math.pi * area)
    for s in ob.material_slots:
        if s.material.name == name:
            s.link = "OBJECT"
            s.material = m


def lit(on, b, room):
    """点けるか。on は真偽か、点ける所の一覧。「LDK」は部屋、「3F」は階、「3F 0? 寝室」のように * と ? も使える。"""
    full = b["pre"] + room
    return on if isinstance(on, bool) else any(p in (room, b["name"], full) or fnmatch.fnmatchcase(full, p) for p in on)


def fixtures(col, b, on=True, dim=1.0):
    """1階分の照明器具。明るさと色温度は照明の表の値。"""
    fl = b["levels"]["FL"]
    for i, q in enumerate(b.get("lights") or []):
        t = b["light_types"][q["type"]]
        ob = bpy.data.objects[f"照明 {b['pre']}{q['type']} {i + 1}"]
        for s in ob.material_slots:            # 前の画像の点灯を戻す
            s.link = "DATA"
        x, y = q["at"]
        r = room_at(b, (x, y))
        if not lit(on, b, r["name"]):
            continue
        if t["kind"] == "downlight":
            half, blend = math.radians(t.get("beam", 80) / 2 + 10), 0.7
            omega = 2 * math.pi * (1 - math.cos(half)) * (1 - blend / 2)
            l = bpy.data.lights.new("灯", "SPOT")
            l.energy = 4 * math.pi * t["lumen"] * dim / omega / K
            l.color, l.spot_size, l.spot_blend, l.shadow_soft_size = kelvin(t["kelvin"]), 2 * half, blend, t["diameter"] / 2000 * 0.8
            lo = bpy.data.objects.new("灯", l)
            lo.location = (x / 1000, y / 1000, (fl + r["ceiling"] - 6) / 1000)
            lo.visible_camera = False
            col.objects.link(lo)
            glow(ob, "@発光面", t["lumen"], t["kelvin"], seen=9000 * dim)
        elif t["kind"] in ("ceiling", "lantern"):
            glow(ob, "@乳白カバー", t["lumen"] * dim, t["kelvin"])
        else:                                  # 電球は球の光1つで計算する。細かい面を光らせるより、ずっとざらつきが少ない
            l = bpy.data.lights.new("灯", "POINT")
            l.energy, l.color, l.shadow_soft_size = t["lumen"] * dim / K, kelvin(t["kelvin"]), 0.031
            lo = bpy.data.objects.new("灯", l)
            lo.location = (x / 1000, y / 1000, (fl + t["bottom"] + 48) / 1000)
            lo.visible_camera = False
            col.objects.link(lo)
            glow(ob, "@電球", t["lumen"], t["kelvin"], seen=60000 * dim)


def neighbors(on):
    """夜は隣家の窓の半分ほどに、カーテン越しの灯りをつける。"""
    for i, m in enumerate(sorted((m for m in bpy.data.materials if m.name.startswith("添景 隣家の窓")), key=lambda m: m.name)):
        p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        p.inputs["Emission Color"].default_value = (*kelvin(3000), 1)
        p.inputs["Emission Strength"].default_value = [9, 0, 5, 0, 7][i * 7 % 5] / K if on else 0


def parse(when):
    return when if isinstance(when, dt.datetime) else dt.datetime.strptime(str(when)[:16], "%Y-%m-%d %H:%M")
