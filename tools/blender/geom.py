"""形を作る小さな部品。単位は mm で書き、Blender のメッシュにするときに m へ直す。

面ごとに、材質（仕上げ名）・模様の位置（uv は m、u が木目の向き）・色のむら（tone、0〜1）を持つ。
"""
import math
import random

import bpy
from mathutils import Vector

RNG = random.Random(7)      # 同じ入力から同じモデルができるように固定


class Mesh:
    def __init__(self, seed=None):
        self.v, self.f, self.uv, self.m, self.tone, self.smooth = [], [], [], [], [], []
        self.rng = random.Random(seed) if seed is not None else RNG

    def piece(self):
        """部材1つ分の、模様のずらしと色のむら。"""
        return (self.rng.uniform(0, 20), self.rng.uniform(0, 20)), self.rng.random()

    def face(self, pts, mat, grain=None, off=(0, 0), tone=0.5, smooth=False, uv=None):
        """grain は木目の向き（'x'・'y'・'z'）。uv を渡さなければ、面の向きから実寸で決める。"""
        i = len(self.v)
        self.v += [tuple(p) for p in pts]
        self.f.append(tuple(range(i, i + len(pts))))
        if uv is None:
            n = Vector((0, 0, 0))
            for a, b in zip(pts, list(pts[1:]) + [pts[0]]):
                n += Vector(a).cross(Vector(b))
            k = max(range(3), key=lambda q: abs(n[q]))
            axes = [q for q in range(3) if q != k]
            g = "xyz".index(grain) if grain else axes[0]
            if g not in axes:
                g = axes[0]
            o = axes[0] if axes[1] == g else axes[1]
            uv = [(p[g] / 1000 + off[0], p[o] / 1000 + off[1]) for p in pts]
        self.uv.append(uv)
        self.m.append(mat)
        self.tone.append(tone)
        self.smooth.append(smooth)

    def box(self, a, b, mat, grain=None, skip="", piece=None):
        """skip に書いた面を作らない（例: "-z" は底）。"""
        (x0, y0, z0), (x1, y1, z1) = [[min(p, q) for p, q in zip(a, b)], [max(p, q) for p, q in zip(a, b)]]
        if grain is None:
            d = [x1 - x0, y1 - y0, z1 - z0]
            grain = "xyz"[d.index(max(d))]
        off, tone = piece or self.piece()
        F = {"-z": [(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)], "+z": [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
             "-y": [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], "+y": [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)],
             "-x": [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], "+x": [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]}
        for k, pts in F.items():
            if k not in skip:
                self.face(pts, mat, grain, off, tone)

    def prism(self, ring, z0, z1, mat, tris=None, grain=None, top=True, bottom=True, piece=None):
        """平面の輪郭 ring（左回り）を z0 から z1 まで立ち上げる。"""
        off, tone = piece or self.piece()
        for a, b in zip(ring, ring[1:] + ring[:1]):
            self.face([(*a, z0), (*b, z0), (*b, z1), (*a, z1)], mat, grain, off, tone)
        for t in tris or [ring]:
            if top:
                self.face([(*p[:2], z1) for p in ccw(t)], mat, grain, off, tone)
            if bottom:
                self.face([(*p[:2], z0) for p in ccw(t)[::-1]], mat, grain, off, tone)

    def grid(self, fn, nu, nv, mat, smooth=True, close_u=False, close_v=False, tone=0.5, size=(1, 1), off=(0, 0)):
        """fn(s, t)（0〜1）で決まる曲面。size は模様の実寸 m。"""
        base = len(self.v)
        mu, mv = nu + (not close_u), nv + (not close_v)
        for j in range(mv):
            for i in range(mu):
                self.v.append(tuple(fn(i / nu, j / nv)))
        for j in range(nv):
            for i in range(nu):
                a, b = i, (i + 1) % mu
                c, d = j, (j + 1) % mv
                self.f.append((base + c * mu + a, base + c * mu + b, base + d * mu + b, base + d * mu + a))
                self.uv.append([(off[0] + size[0] * p, off[1] + size[1] * q) for p, q in ((i / nu, j / nv), ((i + 1) / nu, j / nv), ((i + 1) / nu, (j + 1) / nv), (i / nu, (j + 1) / nv))])
                self.m.append(mat)
                self.tone.append(tone)
                self.smooth.append(smooth)

    def tube(self, path, r, mat, n=16, cap=True, tone=0.5):
        """path に沿った丸い棒。r は数か、点ごとの一覧。"""
        P = [Vector(p) for p in path]
        rs = r if isinstance(r, (list, tuple)) else [r] * len(P)
        rings, up = [], None
        for i, p in enumerate(P):
            d = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
            if up is None:
                up = d.orthogonal().normalized()
            up = (up - d * up.dot(d)).normalized()
            side = d.cross(up)
            rings.append([p + (up * math.cos(a) + side * math.sin(a)) * rs[i] for a in (2 * math.pi * k / n for k in range(n))])
        base = len(self.v)
        self.v += [tuple(q) for ring in rings for q in ring]
        length = 0
        for i in range(len(P) - 1):
            step = (P[i + 1] - P[i]).length / 1000
            for k in range(n):
                k1 = (k + 1) % n
                self.f.append((base + i * n + k, base + i * n + k1, base + (i + 1) * n + k1, base + (i + 1) * n + k))
                c = 2 * math.pi * rs[i] / 1000 / n
                self.uv.append([(length, k * c), (length, (k + 1) * c), (length + step, (k + 1) * c), (length + step, k * c)])
                self.m.append(mat), self.tone.append(tone), self.smooth.append(True)
            length += step
        if cap:
            self.face([rings[0][k] for k in range(n)][::-1], mat, tone=tone)
            self.face([rings[-1][k] for k in range(n)], mat, tone=tone)

    def cyl(self, c, r, z0, z1, mat, n=32, tone=0.5, cap=True):
        self.tube([(c[0], c[1], z0), (c[0], c[1], z1)], r, mat, n, cap, tone)

    def lathe(self, c, prof, mat, n=48, tone=0.5):
        """(半径, 高さ) の並びを軸のまわりに回す。"""
        L = len(prof) - 1

        def fn(s, t):
            k = t * L
            i = min(int(round(k)), L)
            r, z = prof[i]
            a = 2 * math.pi * s
            return (c[0] + r * math.cos(a), c[1] + r * math.sin(a), z)
        self.grid(fn, n, L, mat, close_u=True, tone=tone, size=(2 * math.pi * max(p[0] for p in prof) / 1000, sum(math.dist(a, b) for a, b in zip(prof, prof[1:])) / 1000))

    def cushion(self, c, size, mat, puff=0.35, nu=40, axis="z", sag=0.0, wrinkle=2.5, seed=0):
        """角の丸い、ふくらんだクッション。size は外形の寸法。axis は薄い向き。"""
        from mathutils import noise
        order = {"z": (0, 1, 2), "x": (1, 2, 0), "y": (0, 2, 1)}[axis]
        A, B, C = (size[k] / 2 for k in order)
        off, tone = self.piece()
        for sign in (1, -1):
            def fn(s, t, sign=sign):
                p, q = 2 * s - 1, 2 * t - 1
                edge = max(0.0, (1 - abs(p) ** 5)) ** 0.5 * max(0.0, (1 - abs(q) ** 5)) ** 0.5
                h = C * ((1 - puff) * min(1, edge * 1.6) + puff * edge * (1 - 0.35 * (p * p + q * q)))
                a = A * p * (1 - 0.02 * q * q)
                b = B * q * (1 - 0.02 * p * p)
                w = noise.noise(Vector((a / 90 + seed * 7.1, b / 90, sign * 3))) * wrinkle + noise.noise(Vector((a / 260, b / 260 + seed * 3.3, sign))) * wrinkle * 1.8
                h = max(0, h + w * min(1, edge * 1.5) - (sag * (1 - p * p) * (1 - q * q) if sign > 0 else 0))
                out = [0, 0, 0]
                out[order[0]], out[order[1]], out[order[2]] = a, b, sign * h
                return tuple(c[k] + out[k] for k in range(3))
            flip = (sign > 0) == (axis != "y")
            f = fn if flip else (lambda s, t, g=fn: g(1 - s, t))
            self.grid(f, nu, nu, mat, tone=tone, size=(2 * A / 1000, 2 * B / 1000), off=off)

    def pad(self, c, size, r, mat, puff=0, axis=2, n=14, seed=0):
        """角を半径 r で丸めた詰め物。axis の向きの両面が puff だけふくらむ。外形は size に収まる。"""
        from mathutils import noise
        h = [size[k] / 2 - (puff if k == axis else 0) for k in range(3)]
        off, tone = self.piece()

        def steps(a):              # 角の丸い所は細かく、平らな所は粗く
            e = [a - r * (1 - math.sin(math.pi / 2 * k / 6)) for k in range(6)]
            return sorted({round(x, 3) for x in [-q for q in e] + [(-1 + 2 * k / n) * (a - r) for k in range(n + 1)] + e + [-a, a]})

        def at(p):
            q = Vector([max(-(h[k] - r), min(h[k] - r, p[k])) for k in range(3)])
            d = Vector(p) - q
            v = q + d.normalized() * r if d.length > 1e-6 else q
            b = math.prod(max(0, 1 - (p[k] / h[k]) ** 2) ** 0.6 for k in range(3) if k != axis)
            f = max(-1, min(1, v[axis] / h[axis]))
            v[axis] += f * puff * b * (0.9 + 0.1 * noise.noise(v / 140 + Vector((seed * 5.3, 0, 0))))
            return tuple(c[k] + v[k] for k in range(3))
        for k in range(3):
            a, b = [q for q in range(3) if q != k]
            A, B = steps(h[a]), steps(h[b])
            for s in (-1, 1):
                base = len(self.v)
                for y in B:
                    for x in A:
                        p = [0, 0, 0]
                        p[a], p[b], p[k] = x, y, s * h[k]
                        self.v.append(at(p))
                w = len(A)
                for j in range(len(B) - 1):
                    for i in range(w - 1):
                        q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                        if (s > 0) != (k != 1):
                            q.reverse()
                        self.f.append(tuple(base + y * w + x for x, y in q))
                        self.uv.append([(off[0] + A[x] / 1000, off[1] + B[y] / 1000) for x, y in q])
                        self.m.append(mat), self.tone.append(tone), self.smooth.append(True)

    def build(self, name, collection, bevel=0, tag="", move=None):
        """メッシュを Blender の物として置く。tag は照合で使う種類。"""
        me = bpy.data.meshes.new(name)
        me.from_pydata([(x / 1000, y / 1000, z / 1000) for x, y, z in self.v], [], self.f)
        names = list(dict.fromkeys(self.m))
        for n in names:
            me.materials.append(bpy.data.materials.get(n) or bpy.data.materials.new(n))
        me.polygons.foreach_set("material_index", [names.index(m) for m in self.m])
        me.polygons.foreach_set("use_smooth", self.smooth)
        layer = me.uv_layers.new(name="UVMap")
        layer.data.foreach_set("uv", [c for uv in self.uv for p in uv for c in p])
        tone = me.attributes.new("tone", "FLOAT", "FACE")
        tone.data.foreach_set("value", self.tone)
        me.update()
        ob = bpy.data.objects.new(name, me)
        ob["tag"] = tag
        collection.objects.link(ob)
        if move:
            ob.location = [c / 1000 for c in move]
        if bevel:
            mod = ob.modifiers.new("bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel / 1000, 2, "ANGLE", math.radians(40)
            mod.harden_normals = True
            weld = ob.modifiers.new("weld", "WELD")
            weld.merge_threshold = 0.00001
            ob.modifiers.move(1, 0)
        return ob


def ccw(t):
    a = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(t, list(t[1:]) + [t[0]]))
    return list(t) if a > 0 else list(t)[::-1]


def collection(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def boards(m, o, u, v, W, H, mat, pattern, seed=0, backing=None):
    """長方形の面を、板やタイル1枚ずつの面に分ける。o は隅、u・v は単位ベクトル、W・H は大きさ。

    pattern: {kind: boards, width, gap, depth, along: u|v} か {kind: tiles, width, height, gap, depth, shift}
    面の高さは変えず、目地だけを depth へこませる。
    """
    o, u, v = Vector(o), Vector(u), Vector(v)
    n = u.cross(v)
    gap, depth = pattern.get("gap", 3), pattern.get("depth", 3)
    along = pattern.get("along", "v")
    if pattern["kind"] == "boards":
        pw, ph = (pattern["width"], pattern.get("length", 1e9)) if along == "v" else (pattern.get("length", 1e9), pattern["width"])
    else:
        pw, ph = pattern["width"], pattern["height"]
    u0, v0 = pattern.get("from", (0, 0))
    grain = max(range(3), key=lambda k: abs((v if along == "v" else u)[k]))
    m.face([o + u * a + v * b - n * depth for a, b in ((0, 0), (W, 0), (W, H), (0, H))], backing or mat + "#目地")
    i = math.floor((0 - u0) / pw) if pw < 1e8 else 0
    while u0 + i * pw < W - 0.5 and (pw < 1e8 or i == 0):
        a0, a1 = (u0 + i * pw + gap / 2, u0 + (i + 1) * pw - gap / 2) if pw < 1e8 else (0, W)
        a0, a1 = max(a0, 0), min(a1, W)
        shift = (pattern.get("shift", 0) * (i % 2)) * ph if ph < 1e8 else 0
        j = math.floor((0 - v0 - shift) / ph) if ph < 1e8 else 0
        while a1 - a0 > 0.5 and (ph < 1e8 or j == 0) and v0 + shift + j * ph < H - 0.5:
            b0, b1 = (v0 + shift + j * ph + gap / 2, v0 + shift + (j + 1) * ph - gap / 2) if ph < 1e8 else (0, H)
            b0, b1 = max(b0, 0), min(b1, H)
            if b1 - b0 > 0.5:
                r = random.Random(f"{seed}/{i}/{j}")
                off, tone = (r.uniform(0, 20), r.uniform(0, 20)), r.random()
                q = [o + u * a + v * b for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))]
                m.face(q, mat, "xyz"[grain], off, tone)
                for a, b in zip(q, q[1:] + q[:1]):
                    m.face([b, a, a - n * depth, b - n * depth], mat, "xyz"[grain], off, tone)
            j += 1
        i += 1
