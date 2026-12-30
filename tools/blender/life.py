"""暮らしの跡になる小物の形。布・カーテン・かばん・本・履き物・車など。

どれも工事に含まれない添景。寸法は scene.yaml の size（左右 A・奥行 B・高さ H、mm）。中心の底が原点で、正面は +y。
"""
import hashlib
import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector, noise


def curtain(m, A, B, H, f, q):
    """両側へ寄せたカーテン。A はレールの長さ。open は開けた割合（0〜1）で、[左, 右] と書けば左右で変えられる。"""
    o = q.get("open", 0.8)
    o = o if isinstance(o, list) else [o, o]
    for i, side in enumerate((-1, 1)):
        w = max(A / 2 * (1 - o[i]), A * 0.07)
        full = A / 2 * 1.9                                       # 広げた布の幅。寄せるほど、ひだが深くなる
        n = max(3, round(full / 270))
        x0, seed = side * (A / 2 - w / 2), q.get("seed", 1) * 5 + i
        deep = min(B / 2, 0.42 * math.sqrt(max(0, (full / n) ** 2 - (w / n) ** 2)) / 2 + 12)

        def fn(u, t, w=w, n=n, x0=x0, seed=seed, deep=deep):
            low = 1 - t
            wide = noise.noise(Vector((u * n * 0.55, seed * 2.3, 0)))              # ひだごとの幅と深さの違い。上から下まで同じ
            r = noise.noise(Vector((u * n * 0.9, t * 1.7, seed)))                  # 下へ行くほど、ひだの線が揺れる
            c = 2 * math.pi * n * u + 1.9 * wide + 1.1 * r * low
            y = deep * (0.55 + 0.45 * low ** 0.6) * (1 + 0.55 * noise.noise(Vector((u * n * 0.8 + 9, seed, t * 0.6)))) * math.sin(c)
            return (x0 + (u - 0.5) * w * (1 + 0.10 * low) + 0.20 * w / n * math.sin(2 * c), y + 9 * r * low, 10 + 5 * r * low + (H - 40) * t)
        m.grid(fn, n * 26, 40, f["main"], size=(full / 1000, H / 1000))
    m.box((-A / 2 - 20, -14, H - 26), (A / 2 + 20, 14, H), q.get("rail", "@白い樹脂"), "x")


def tumble(q):
    """布の、落とす前の形。gather（0〜1）だけ横に寄せて、しわの元を作る。"""
    A, B, _ = q["size"]
    g, seed = 1 - q.get("gather", 0.2), q.get("seed", 1)
    slope, wave = 2 * math.sqrt(max(0, 1 / g - 1)), 170

    def fn(s, t):
        x, y = (s - 0.5) * A, (t - 0.5) * B
        w = noise.noise(Vector((x / 400, y / 400, seed * 3.7)))
        return (x * g, y * (1 - 0.08 * w), slope * wave / (2 * math.pi) * math.sin(2 * math.pi * x * g / wave + 2.2 * w) + 45 * w)
    return fn


CLOTH = {"quality": 7, "mass": 0.25, "air_damping": 2.0, "tension_stiffness": 18, "compression_stiffness": 18, "shear_stiffness": 6, "bending_stiffness": 0.6}


def fall(ob, V, nx, ny, frames):
    """受け皿 V の上へ布を落とし、止まった頂点の位置を返す。"""
    me = bpy.data.meshes.new("布の受け皿")
    me.from_pydata(V.tolist(), [], [(k, k + 1, k + nx + 2, k + nx + 1) for j in range(ny) for k in range(j * (nx + 1), j * (nx + 1) + nx)])
    base = bpy.data.objects.new("布の受け皿", me)
    t = bpy.data.scenes.new("布の計算")
    t.collection.objects.link(base), t.collection.objects.link(ob)
    base.modifiers.new("受け皿", "COLLISION")
    base.collision.thickness_outer, base.collision.cloth_friction = 0.003, 30
    c = ob.modifiers.new("布", "CLOTH")
    for k, v in CLOTH.items():
        setattr(c.settings, k, v)
    k = c.collision_settings
    k.collision_quality, k.distance_min, k.use_self_collision, k.self_distance_min = 3, 0.003, True, 0.004
    c.point_cache.frame_start, c.point_cache.frame_end = 1, frames
    t.use_gravity, t.gravity = True, (0, 0, -9.81)
    for f in range(1, frames + 1):
        t.frame_set(f)
    co = np.empty(len(ob.data.vertices) * 3, np.float32)
    ob.evaluated_get(t.view_layers[0].depsgraph).data.vertices.foreach_get("co", co)
    ob.modifiers.clear()
    bpy.data.scenes.remove(t)
    bpy.data.objects.remove(base)
    return co


def drop(ob, frames, thick, below, store):
    """布を落として、下の物に掛かった形で止める。形は力学の計算で決まる。

    建物ごと計算すると遅いので、真下の面の高さだけを写した受け皿と布だけの、別の場面で計算する。
    """
    step = 0.012
    T = Matrix.LocRotScale(ob.location, ob.rotation_euler, None)
    P = [T @ v.co for v in ob.data.vertices]
    x0, x1, y0, y1 = (f(p[k] for p in P) + d for k in (0, 1) for f, d in ((min, -0.12), (max, 0.12)))
    top = min(p.z for p in P) - 0.002
    nx, ny = math.ceil((x1 - x0) / step), math.ceil((y1 - y0) / step)
    rows = below.near(x0, x1, y0, y1, top)
    V = []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = x0 + i * step, y0 + j * step
            z = below.cast(x, y, top, rows)
            V.append((x, y, top - 3 if z is None else max(z, top - 3)))
    V, co = np.array(V, np.float32), np.empty(len(P) * 3, np.float32)
    ob.data.vertices.foreach_get("co", co)
    key = hashlib.sha256(np.round(np.concatenate([V.ravel(), co, np.array(T).ravel()]), 4).tobytes() + repr((nx, frames, CLOTH, bpy.app.version_string)).encode()).hexdigest()[:24]
    done = store / "cloth" / (key + ".npy")
    if done.exists():                                          # 前と同じ布・同じ置き場所なら、計算した形を使い回す
        co = np.load(done)
    else:
        co = fall(ob, V, nx, ny, frames)
        done.parent.mkdir(parents=True, exist_ok=True)
        np.save(done, co)
    ob.data.vertices.foreach_set("co", co)
    ob.data.update()
    m = ob.modifiers.new("厚み", "SOLIDIFY")
    m.thickness, m.offset = thick / 1000, 1
    m = ob.modifiers.new("なめらか", "SUBSURF")
    m.levels, m.render_levels = 0, 2


def folded(m, A, B, H, f, q):
    """たたんで重ねた布。count 枚。"""
    n = q.get("count", 1)
    h = H / n
    r = random.Random(q.get("seed", 1))
    for i in range(n):
        x, y, w = r.uniform(-4, 4), r.uniform(-4, 4), r.uniform(0.97, 1)
        for k in range(3):                                      # 三つ折りの層
            m.pad((x, y + 2 * k, h * (i + (k + 0.5) / 3)), (A * w, B * w - 3 * k, h / 3), min(h / 6.2, 9), f["main"], puff=h / 40, seed=i * 3 + k)


def suitcase(m, A, B, H, f, q):
    """車輪つきの旅行かばん。立てた姿。"""
    body = H * 0.74 if q.get("handle") else H * 0.96
    m.pad((0, 0, 45 + (body - 45) / 2), (A, B, body - 45), 38, f["main"])
    for k in range(-3, 4):
        for s in (-1, 1):
            m.tube([(k * A / 8.4, s * (B / 2 + 0.5), 100), (k * A / 8.4, s * (B / 2 + 0.5), body - 60)], 4, f["main"], 10)
    m.box((-A / 2 - 1, -3, 70), (A / 2 + 1, 3, body - 20), "@黒")
    m.tube([(-60, 0, body - 2), (-50, 0, body + 20), (50, 0, body + 20), (60, 0, body - 2)], 7, "@黒", 10)
    if q.get("handle"):
        for s in (-1, 1):
            m.cyl((s * A * 0.22, -B / 2 + 22), 6, body - 20, H, "@アルミ", 12)
        m.pad((0, -B / 2 + 22, H - 12), (A * 0.44 + 34, 26, 24), 9, "@黒")
    for x in (-A / 2 + 45, A / 2 - 45):
        for y in (-B / 2 + 35, B / 2 - 35):
            m.tube([(x - 11, y, 24), (x + 11, y, 24)], 24, "@黒", 20)
            m.box((x - 9, y - 10, 26), (x + 9, y + 10, 52), "@黒")


def bag(m, A, B, H, f, q):
    """持ち手つきの布のかばん。口は少し開き、胴はたるむ。"""
    body, seed = H * 0.66, q.get("seed", 1)

    def fn(s, t):
        a = 2 * math.pi * s
        c, d = math.cos(a), math.sin(a)
        r = 0.86 + 0.14 * math.sin(math.pi * min(1, t * 1.25)) - 0.10 * t
        w = noise.noise(Vector((c * 1.6, d * 1.6 + seed, t * 2.6)))
        x = math.copysign(abs(c) ** 0.45, c) * A / 2 * r * (1 + 0.05 * w)
        y = math.copysign(abs(d) ** 0.55, d) * B / 2 * (r - 0.30 * t) * (1 + 0.16 * w)
        return (x, y, body * t * (1 + 0.05 * w - 0.05 * abs(c) * t))
    m.grid(fn, 72, 26, f["main"], close_u=True, size=(2 * (A + B) / 1000, body / 1000))
    m.grid(lambda s, t: tuple(v * (0.985 if k < 2 else 1) for k, v in enumerate(fn(1 - s, 0.25 + 0.75 * t))), 72, 14, f["main"], close_u=True, size=(2 * (A + B) / 1000, body / 1000))
    m.pad((0, 0, 8), (A * 0.84, B * 0.84, 16), 7, f["main"])
    for s in (-1, 1):
        y = s * B * 0.27
        P = [(A * 0.21 * math.cos(math.pi * k / 14), y + s * 14 * math.sin(math.pi * k / 14), body * 0.90 + (H - body * 0.90) * math.sin(math.pi * k / 14) ** 0.7) for k in range(15)]
        m.tube(P, 6, q.get("handle_finish", "@革"), 10)


def pages(m, A, B, H, f, q):
    """開いた雑誌・本。左右の頁が、とじ目から弧を描いて落ちる。"""
    m.box((-A / 2 - 2, -B / 2 - 2, 0), (A / 2 + 2, B / 2 + 2, 1.2), f["main"])
    for s in (-1, 1):
        top = lambda u, h=H: 1.4 + h * (math.sin(math.pi * min(1, u * 1.15 + 0.10)) * 0.55 + 0.45 * (1 - u)) * (1 - 0.25 * u)
        fn = lambda a, t, s=s: (s * A / 2 * (a if s > 0 else 1 - a), (t - 0.5) * B, top(a if s > 0 else 1 - a))
        m.grid(fn, 26, 2, "@紙", size=(A / 2000, B / 1000))
        for e in (-1, 1):
            m.grid(lambda a, t, s=s, e=e: (s * A / 2 * (a if s * e < 0 else 1 - a), e * B / 2, 1.2 + (top(a if s * e < 0 else 1 - a) - 1.2) * t), 26, 1, "@紙")
        m.face([(s * A / 2, -s * B / 2, 1.2), (s * A / 2, s * B / 2, 1.2), (s * A / 2, s * B / 2, top(1)), (s * A / 2, -s * B / 2, top(1))], "@紙")
        r = random.Random(q.get("seed", 1) * 7 + s)                 # 写真と文の割り付け。頁の面から 0.3 浮かせる
        x0, x1 = 0.12, 0.92
        cut = r.choice((0.45, 0.6, 1.0)) if s > 0 else r.choice((0.0, 0.35))

        def patch(u0, u1, t0, t1, mat):
            g = lambda a, t: (s * A / 2 * (u0 + (u1 - u0) * (a if s > 0 else 1 - a)), (t0 + (t1 - t0) * t - 0.5) * B, top(u0 + (u1 - u0) * (a if s > 0 else 1 - a)) + 0.3)
            m.grid(g, 14, 1, mat)
        if cut:
            patch(x0, x1, 0.95 - 0.88 * cut, 0.95, r.choice(("@刷り0", "@刷り1", "@刷り2")))
        t = 0.95 - 0.88 * cut - 0.04
        while t > 0.08:
            patch(x0, x1 if r.random() < 0.85 else 0.6, t - 0.007, t, "@刷り文字")
            t -= 0.021


def sheet(m, A, B, H, f, q):
    """重ねた紙・案内の冊子。"""
    r = random.Random(q.get("seed", 1))
    for k in range(q.get("count", 3)):
        x, y = r.uniform(-6, 6), r.uniform(-6, 6)
        h = H / q.get("count", 3)
        m.box((x - A / 2, y - B / 2, k * h), (x + A / 2, y + B / 2, (k + 1) * h - 0.1), "@紙" if k % 2 else f["main"])


def phone(m, A, B, H, f, q):
    m.pad((0, 0, H / 2), (A, B, H), min(H / 2.1, 4), "@黒")
    m.box((-A / 2 + 3, -B / 2 + 3, H), (A / 2 - 3, B / 2 - 3, H + 0.3), "@画面")


def remote(m, A, B, H, f, q):
    m.pad((0, 0, H / 2), (A, B, H), H / 2.3, "@黒")
    for i in range(3):
        for j in range(7):
            m.cyl(((i - 1) * A * 0.26, B * (0.36 - 0.1 * j)), A * 0.075, H - 0.5, H + 1.0, "@印", 12)


def mug(m, A, B, H, f, q):
    """取っ手つきの器。fill は中身の高さの割合で、drink は中身の材質。"""
    r, w = A / 2, 3.2
    m.lathe((0, 0), [(0, 0), (r * 0.80, 0), (r * 0.90, 4), (r * 0.98, H * 0.3), (r, H - 1.5), (r - 1, H), (r - w + 0.6, H - 0.6), (r - w, H * 0.3), (r * 0.7, 6), (0, 5)], f["main"], 48)
    if q.get("handle", True):
        m.tube([(r - 1 + 0.52 * r * math.sin(math.pi * k / 12), 0, H * (0.80 - 0.58 * k / 12)) for k in range(13)], 4.2, f["main"], 12)
    if q.get("fill", 0.75):
        z = H * q.get("fill", 0.75)
        m.lathe((0, 0), [(0, z), (r - w - 0.2, z)], q.get("drink", "@コーヒー"), 48)


def plate(m, A, B, H, f, q):
    r = A / 2
    m.lathe((0, 0), [(0, 0), (r * 0.55, 0), (r * 0.60, 3), (r * 0.97, H), (r, H + 1), (r * 0.96, H + 2), (r * 0.62, 6), (0, 5)], f["main"], 64)


def tray(m, A, B, H, f, q):
    """縁のある盆・乱れ箱。"""
    a, b, t = A / 2, B / 2, 9
    m.box((-a, -b, 0), (a, b, 8), f["main"], "x")
    for s in (-1, 1):
        m.box((-a, s * b, 8), (a, s * (b - t), H), f["main"], "x"), m.box((s * a, -b + t, 8), (s * (a - t), b - t, H), f["main"], "y")


def slippers(m, A, B, H, f, q):
    """脱いだ一足。左右で少しずれる。"""
    r = random.Random(q.get("seed", 1))
    for s in (-1, 1):
        n = len(m.v)
        w, L = A * 0.43, B * 0.94
        out = lambda t: w / 2 * (0.80 + 0.20 * math.cos(2 * math.pi * (t - 0.80))) * max(0, 1 - abs(2 * t - 1) ** 5) ** 0.5
        m.grid(lambda u, t: (out(t) * math.cos(2 * math.pi * u), (t - 0.5) * L, 7 + 7 * math.sin(2 * math.pi * u)), 24, 30, "@黒" if q.get("sole") else f["main"], close_u=True, size=(0.2, L / 1000))
        e = lambda t: 0.50 + 0.47 * t
        for d in (0, 1.0):
            m.grid(lambda u, t, d=d: (out(e(t)) * 1.03 * math.cos(math.pi * (u if d else 1 - u)) * (1 - 0.02 * d), (e(t) - 0.5) * L, 9 + (H - 9 - 4 * d) * (1 - 0.55 * t ** 1.6) * math.sin(math.pi * u) ** 0.7), 26, 16, f["main"], size=(0.2, 0.14))
        ang, dy, dx = r.uniform(-0.16, 0.16), r.uniform(-0.06, 0.06) * B, s * A * 0.26
        m.v[n:] = [(x * math.cos(ang) - y * math.sin(ang) + dx, x * math.sin(ang) + y * math.cos(ang) + dy, z) for x, y, z in m.v[n:]]


def tissue(m, A, B, H, f, q):
    m.pad((0, 0, H / 2), (A, B, H), 4, f["main"])
    m.grid(lambda s, t: ((s - 0.5) * 90 * (0.5 + 0.6 * t), 12 * math.sin(6 * s + 3 * t) * (0.4 + t), H - 2 + 62 * t * (0.8 + 0.25 * math.sin(5 * s))), 22, 12, "@白い布")


def monitor(m, A, B, H, f, q):
    """受付の端末。画面は +y。"""
    m.box((-A / 2, -8, H - A * 0.58), (A / 2, 10, H), "@黒"), m.box((-A / 2 + 8, 10, H - A * 0.58 + 8), (A / 2 - 8, 10.4, H - 8), "@画面")
    m.box((-22, -16, 8), (22, -6, H - A * 0.3), "@アルミ"), m.box((-A * 0.24, -B / 2, 0), (A * 0.24, B / 2, 8), "@アルミ")


def bell(m, A, B, H, f, q):
    r = A / 2
    m.lathe((0, 0), [(0, 0), (r, 0), (r, 8), (r * 0.9, 10), (0, 10)], "@黒", 40)
    m.lathe((0, 0), [(r * 0.88, 14), (r * 0.86, 20), (r * 0.74, H * 0.52), (r * 0.45, H * 0.74), (r * 0.12, H * 0.82), (r * 0.10, H * 0.95), (0, H)], "@真ちゅう", 40)


def rack(m, A, B, H, f, q):
    """案内の冊子を立てた台。"""
    n = max(2, round(A / 115))
    m.box((-A / 2, -B / 2, 0), (A / 2, B / 2, 8), f["main"], "x"), m.box((-A / 2, -B / 2, 8), (A / 2, -B / 2 + 6, H), f["main"], "x"), m.box((-A / 2, B / 2 - 5, 8), (A / 2, B / 2, 42), f["main"], "x")
    r = random.Random(q.get("seed", 3))
    for k in range(n):
        x = -A / 2 + A * (k + 0.5) / n
        d = r.uniform(5, 16)
        m.box((x - 49, -B / 2 + 9, 8), (x + 49, -B / 2 + 9 + d, min(H + 30, 218)), "@紙", "z")
        m.box((x - 48, -B / 2 + 9 + d, 9), (x + 48, -B / 2 + 9.6 + d, min(H + 29, 217)), f"@刷り{k % 3}", "z")
        m.box((x - 48, -B / 2 + 9.7 + d, min(H, 188) * 0.70), (x + 48, -B / 2 + 10 + d, min(H, 188) * 0.86), "@紙", "x")


def cart(m, A, B, H, f, q):
    """ホテルの荷物用の台車。"""
    a, b = A / 2 - 30, B / 2 - 30
    m.box((-A / 2, -B / 2, 170), (A / 2, B / 2, 200), f["main"], "x")
    m.box((-A / 2 - 8, -B / 2 - 8, 165), (A / 2 + 8, B / 2 + 8, 178), "@真ちゅう")
    for s in (-1, 1):
        R = b
        P = [(s * a, -b, 200), (s * a, -b, H - R)] + [(s * a, -R * math.cos(math.pi * k / 16), H - R + R * math.sin(math.pi * k / 16)) for k in range(1, 16)] + [(s * a, b, H - R), (s * a, b, 200)]
        m.tube(P, 15, "@真ちゅう", 18)
        for y in (-b, b):
            m.tube([(s * (a - 60) - 16, y, 75), (s * (a - 60) + 16, y, 75)], 75, "@黒", 28), m.cyl((s * (a - 60), y), 12, 90, 170, "@真ちゅう", 12)
    m.tube([(-a, 0, H - 2), (a, 0, H - 2)], 13, "@真ちゅう", 16)


def blocks(m, A, B, H, f, q):
    """子どもの積み木。A×B の範囲に散らし、いくつかは積む。"""
    r = random.Random(q.get("seed", 1))
    mats = q.get("colors", [f["main"]])
    c = H / 3
    for k in range(3):
        a = r.uniform(-0.2, 0.2)
        one(m, r, c, (-A * 0.22 + r.uniform(-4, 4), B * 0.12 + r.uniform(-4, 4), k * c), a, mats[k % len(mats)], 0)
    put = [(-A * 0.22, B * 0.12)]
    for k in range(q.get("count", 14)):
        for _ in range(40):
            x, y = r.gauss(0, A * 0.26), r.gauss(0, B * 0.26)
            if abs(x) < A / 2 and abs(y) < B / 2 and all(math.hypot(x - u, y - v) > c * 2.1 for u, v in put):
                put.append((x, y))
                one(m, r, c, (x, y, 0), r.uniform(0, math.pi), mats[k % len(mats)], k % 4)
                break


def one(m, r, c, at, a, mat, shape):
    n = len(m.v)
    if shape == 1:
        m.cyl((0, 0), c / 2, 0, c, mat, 28)
    elif shape == 2:
        m.box((-c, -c / 2, 0), (c, c / 2, c / 2), mat, "x")
    elif shape == 3:
        m.prism([(-c, -c / 2), (c, -c / 2), (0, c / 2)], 0, c / 2, mat)
    else:
        m.box((-c / 2, -c / 2, 0), (c / 2, c / 2, c), mat, "z")
    s, k = math.sin(a), math.cos(a)
    m.v[n:] = [(x * k - y * s + at[0], x * s + y * k + at[1], z + at[2]) for x, y, z in m.v[n:]]


def laundry(m, A, B, H, f, q):
    """物干し。竿に洗濯物を掛ける。cloths は [幅, 丈, 材質] の並び。"""
    for s in (-1, 1):
        x = s * (A / 2 - 90)
        m.tube([(x, 0, 25), (x, 0, H)], 13, "@アルミ", 14)
        for y in (-B / 2, B / 2):
            m.tube([(x, 0, 260), (x, y, 12)], 10, "@アルミ", 12)
    m.tube([(-A / 2, 0, H), (A / 2, 0, H)], 14, "@アルミ", 14)
    x, r = -A / 2 + 150, random.Random(q.get("seed", 1))
    for i, (w, d, mat) in enumerate(q["cloths"]):
        for side, long in ((1, d), (-1, d * r.uniform(0.7, 0.95))):       # 竿をまたいで前後に垂れる
            def fn(u, t, x=x, w=w, side=side, long=long, i=i):
                k = noise.noise(Vector((u * 2.2 + i * 9, t * 1.6, side)))
                over = min(1, t * long / 24)
                z = H + 15 * math.cos(math.pi / 2 * over) - max(0, t * long - 24)
                return (x + u * w + 10 * k * t, side * (16 * math.sin(math.pi / 2 * over) + 6 * t + 22 * t * k + 7 * t * math.sin(u * 17 + i)), z)
            g = fn if side > 0 else (lambda u, t, fn=fn: fn(1 - u, t))
            m.grid(g, 34, 34, mat, size=(w / 1000, long / 1000))
        x += w + r.uniform(35, 90)


def sweets(m, A, B, H, f, q):
    """まんじゅう。"""
    m.lathe((0, 0), [(0, 0), (A * 0.40, 0), (A * 0.49, H * 0.22), (A * 0.48, H * 0.5), (A * 0.38, H * 0.8), (A * 0.18, H * 0.97), (0, H)], f["main"], 40)


def flask(m, A, B, H, f, q):
    """徳利。"""
    r = A / 2
    m.lathe((0, 0), [(0, 0), (r * 0.8, 0), (r * 0.97, H * 0.12), (r, H * 0.3), (r * 0.86, H * 0.5), (r * 0.42, H * 0.72), (r * 0.33, H * 0.84), (r * 0.46, H * 0.97), (r * 0.42, H), (r * 0.26, H * 0.9), (0, H * 0.88)], f["main"], 48)


def puddle(m, A, B, H, f, q):
    """床にこぼれた湯の薄い膜。"""
    seed = q.get("seed", 1)

    def edge(a):
        c, d = math.cos(a), math.sin(a)
        return 0.72 + 0.42 * noise.noise(Vector((c * 1.1, d * 1.1, seed * 3.1))) + 0.16 * noise.noise(Vector((c * 4, d * 4, seed)))
    m.grid(lambda s, t: (A / 2 * edge(2 * math.pi * s) * t * math.cos(2 * math.pi * s), B / 2 * edge(2 * math.pi * s) * t * math.sin(2 * math.pi * s), H * (1 - t ** 14) + 0.05), 120, 14, f["main"], close_u=True)


def car(m, A, B, H, f, q):
    """遠景の車。前が +x。hatch（既定）と van。細部は作らないので、近景には使わない。"""
    van = q.get("body") == "van"
    a, b, low, paint = A / 2, B / 2, 190, f["main"]
    belt = H * (0.56 if van else 0.60)
    # 横から見た上端の線 [前からの割合, 高さ]。胴（腰の線まで）と、窓の部分
    hood = [(0, belt * 0.62), (0.03, belt * 0.80), (0.10, belt * 0.90), (0.22 if van else 0.30, belt), (0.9, belt * 1.02), (0.985, belt * 0.98), (1, belt * 0.80)]
    top = [(0.17 if van else 0.24, belt), (0.30 if van else 0.42, H * 0.97), (0.45 if van else 0.55, H), (0.80, H * 0.985), (0.93 if van else 0.88, H * 0.95), (0.985 if van else 0.97, belt)]

    def line(P, u):
        for (u0, z0), (u1, z1) in zip(P, P[1:]):
            if u <= u1:
                k = max(0, (u - u0) / (u1 - u0))
                return z0 + (z1 - z0) * (k * k * (3 - 2 * k) * 0.5 + k * 0.5)
        return P[-1][1]
    width = lambda u: b * (1 - 0.16 * abs(2 * u - 1) ** 5)

    def shell(u, t, grow=0.0):
        """胴の断面。t は左の裾から上を回って右の裾まで。"""
        z1, w = line(hood, u), width(u) + grow
        c, s = math.cos(math.pi * (1 - t)), math.sin(math.pi * t)
        y = math.copysign(abs(c) ** 0.28, c) * w * (0.955 + 0.045 * math.sin(math.pi * min(1, s ** 0.6)))
        return (a - A * u, y, low + (z1 + grow - low) * s ** 0.42)
    m.grid(lambda s, t: shell(s, t), 60, 40, paint)
    for e in (0, 1):                                                # 前と後ろの面を閉じる
        ring = [shell(e, k / 40) for k in range(41)]
        m.face(ring if e else ring[::-1], paint)
    m.box((-a + 90, -b + 110, 120), (a - 90, b - 110, low + 40), "@黒")

    def cabin(u, t, grow=0.0):
        z1 = line(top, u)
        k = (z1 - belt * 0.97) / (H - belt * 0.97)
        c, s = math.cos(math.pi * (1 - t)), math.sin(math.pi * t)
        lean = 1 - 0.17 * (s ** 0.42) * k
        return (a - A * u, math.copysign(abs(c) ** 0.22, c) * (width(u) * 0.955 + grow) * lean, belt * 0.97 + (z1 + grow - belt * 0.97) * s ** 0.42)
    u0, u1 = top[0][0], top[-1][0]
    m.grid(lambda s, t: cabin(u0 + (u1 - u0) * s, t), 50, 36, "@車の窓")
    m.grid(lambda s, t: cabin((0.31 if van else 0.43) + ((0.92 if van else 0.87) - (0.31 if van else 0.43)) * s, 0.13 + 0.74 * t, 5), 30, 24, paint)          # 屋根
    for p in ((0.44, 0.60, 0.78) if van else (0.585, 0.80)):         # 窓の間の柱
        for t0 in (0.0, 0.87):
            m.grid(lambda s, t, p=p, t0=t0: cabin(p + 0.018 * s, t0 + 0.13 * t, 4), 2, 10, "@黒" if p < 0.7 else paint)
    for u in (0.185, 0.815):                                        # 車輪と、その上の黒い縁
        for s in (-1, 1):
            x, y, r = a - A * u, s * (b - 12), H * 0.215 if not van else H * 0.18
            for r1, w, d, mat in ((r + 34, 60, 8, "@黒"), (r, 190, 10, "@タイヤ"), (r * 0.66, 60, 14, "@アルミ"), (r * 0.16, 40, 17, "@黒")):
                m.tube([(x, y - s * w, max(r, r1)), (x, y + s * d, max(r, r1))], r1, mat, 36)
            for k in range(5):
                t = 2 * math.pi * k / 5
                m.tube([(x + r * 0.36 * math.cos(t), y + s * 13, r + r * 0.36 * math.sin(t)), (x + r * 0.36 * math.cos(t), y + s * 15.5, r + r * 0.36 * math.sin(t))], r * 0.13, "@黒", 14)
    for s in (0.10, 0.80):
        m.grid(lambda i, t, s=s: shell(0.004 + 0.075 * i, s + 0.10 * t, 4), 8, 6, "@車の前照灯")
        m.grid(lambda i, t, s=s: shell(0.955 + 0.042 * i, s + 0.10 * t, 4), 6, 6, "@車の尾灯")
    m.box((a - 2, -b * 0.55, belt * 0.36), (a + 6, b * 0.55, belt * 0.52), "@黒"), m.box((a + 6, -165, 300), (a + 10, 165, 420), "@紙")
    m.box((-a - 6, -165, belt * 0.66), (-a - 1, 165, belt * 0.66 + 120), "@紙")
    for s in (-1, 1):
        m.pad((a - A * (0.27 if van else 0.36), s * (b + 60), belt + 60), (110, 150, 120), 30, paint)


KIND = {"curtain": curtain, "folded": folded, "suitcase": suitcase, "bag": bag, "pages": pages, "sheet": sheet, "phone": phone, "remote": remote, "mug": mug, "plate": plate,
        "tray": tray, "slippers": slippers, "tissue": tissue, "monitor": monitor, "bell": bell, "rack": rack, "cart": cart, "car": car, "blocks": blocks,
        "laundry": laundry, "sweets": sweets, "flask": flask, "puddle": puddle}
BEVEL = {"blocks": 1.5, "tray": 1.5, "monitor": 1, "rack": 1}
