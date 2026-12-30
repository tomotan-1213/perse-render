"""図面とモデルの照合。図面の寸法を1つずつ、モデルの頂点から測った値と比べる。

  python tools/check.py <案件>

比べるもの:
  1. 図面に書かれた寸法の全件（差 1 mm 以内）
  2. 壁と建具の穴の輪郭が、図面の線の上にあるか（差 1 mm 以内）
  3. 建具・照明の数（図面の読み取りではなく、寸法データとモデルの間）
出力: work/照合.md、work/照合_<図面>.png（黒が図面、赤がモデル）、work/check.json（合否。本番の描画が見る）
"""
import hashlib
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import building

TOL = 1.0
AX = {"x": 0, "y": 1, "z": 2}


class Model:
    """モデルの実測値から、寸法の端になりうる位置を集める。階のある物には階の名前を付ける。"""

    def __init__(self, d, measured):
        self.b, self.S, self.roofs = d["building"], [q["building"] for q in d["storeys"]], d["roofs"]
        self.o = measured["objects"]
        self.err, self.f = [], {"x": [], "y": [], "z": [(0.0, "GL", None, False)]}
        self.wall, self.span = {}, {}
        for q in self.o.values():
            if q["tag"] == "wall":
                self.wall[q["storey"]] = q["faces"]
                self.span[q["storey"]] = np.array([[[min(p[k] for p in f), max(p[k] for p in f)] for k in range(3)] for f in q["faces"]])
        self.span[None] = np.concatenate(list(self.span.values()))
        self.hole = {}
        self.flat = {}                     # 軸に垂直な面だけを抜き出した控え
        for s in self.S:
            self.walls(s), self.holes(s)
        self.roof(), self.parts()

    def add(self, axis, v, label, storey=None, face=False):
        self.f[axis].append((float(v), label, storey, face))

    def planes(self, axis, at=None, storey=None):
        """axis に垂直な壁の面の位置。at={軸: 値} を通る面だけに絞れる。"""
        k = AX[axis]
        if (k, storey) not in self.flat:
            F = self.span[storey]
            self.flat[k, storey] = F[F[:, k, 1] - F[:, k, 0] < 0.01]
        F = self.flat[k, storey]
        ok = np.ones(len(F), bool)
        for a, v in (at or {}).items():
            ok &= (F[:, AX[a], 0] - 0.5 <= v) & (v <= F[:, AX[a], 1] + 0.5)
        return sorted(set(np.round(F[ok, k, 0], 2).tolist()))

    def walls(self, s):
        segs = [(p, q, None, e) for e in s["walls"]["exterior"] for p, q in zip(e["path"], e["path"][1:] + e["path"][:1])]
        segs += [(w["from"], w["to"], w["thickness"] / 2, None) for w in s["walls"].get("interior") or []]
        have = {a: self.planes(a, storey=s["name"]) for a in "xy"}
        for p, q, t, e in segs:
            axis = "x" if p[0] == q[0] else "y"
            c = p[AX[axis]]
            if t is None:            # 左回りの芯では、外は進む向きの右側
                out = 1 if ((q[1] > p[1]) if axis == "x" else (q[0] < p[0])) else -1
                want = [(c + out * e["outside"], -out * e["outside"]), (c - out * e["inside"], out * e["inside"])]
            else:
                want = [(c - t, t), (c + t, -t)]
            got = [min(have[axis], key=lambda v: abs(v - w)) + back for w, back in want]
            if max(abs(g - c) for g in got) > TOL:
                self.err.append(f"{s['pre']}壁の面が芯 {axis}={c} から正しい位置に無い: {got}")
            self.add(axis, sum(got) / 2, "壁の芯", s["name"])
        for axis in "xy":
            for v in have[axis]:
                self.add(axis, v, "壁の面", s["name"], True)

    def holes(self, s):
        floors = [v for v in self.o.values() if v["tag"] == "floor" and v["storey"] == s["name"]]
        for o in s.get("openings") or []:
            a, n = ("x", "y") if o["along"] == "x" else ("y", "x")
            c = dict(zip("xy", o["center"]))
            name, zm = s["pre"] + o["id"], s["fl"] + o["sill"] + o["height"] / 2
            us = self.planes(a, {n: c[n], "z": zm})
            zs = self.planes("z", {n: c[n], a: c[a]})
            lo, hi = [v for v in us if v < c[a]], [v for v in us if v > c[a]]
            floor = max((v["max"][2] for v in floors if v["max"][2] < zm and all(v["min"][k] - 1 <= c["xy"[k]] <= v["max"][k] + 1 for k in (0, 1))), default=s["fl"])
            z0, z1 = max([v for v in zs if s["fl"] + min(0, o["sill"]) - 1 <= v < zm] or [floor]), min([v for v in zs if v > zm] or [1e9])
            if not lo or not hi:
                self.err.append(f"{name}: 穴が見つからない")
                continue
            h = self.hole[name] = (a, max(lo), min(hi), z0, z1, c[n], s["name"])
            for v in h[1:3]:
                self.add(a, v, f"{name} の穴の端", s["name"])
            self.add("z", z0, f"{name} の下端", s["name"]), self.add("z", z1, f"{name} の上端", s["name"])
            if abs(h[2] - h[1] - o["width"]) > TOL or abs(z1 - z0 - o["height"]) > TOL:
                self.err.append(f"{name}: 穴の大きさ {h[2] - h[1]:.0f}×{z1 - z0:.0f} が寸法データ {o['width']}×{o['height']} と違う")

    def roof(self):
        for n, q in self.o.items():
            if q["tag"] == "roof":
                for a, k in AX.items():
                    for v in q["axes"][k]:
                        self.add(a, v, n + (" の端" if a != "z" else " の高さ"))
        for r in self.roofs:                 # 壁の芯の位置での、屋根の仕上げ面の高さ
            q = self.o[("屋根 " + r["name"]).strip()]
            for p, c in zip(r["area"], r["area"][1:] + r["area"][:1]):
                for z in tops(q["faces"], (p[0] + c[0]) / 2, (p[1] + c[1]) / 2):
                    self.add("z", z, f"壁の芯での屋根{r['name']}の高さ")

    def parts(self):
        for n, q in self.o.items():
            t, s = q["tag"], q["storey"]
            if t in ("floor", "ceiling"):
                self.add("z", q["max" if t == "floor" else "min"][2], n, s)
            elif t in ("fixtures", "furniture", "outdoor", "electrical", "light", "railing", "balcony", "stairs"):
                for a, k in AX.items():
                    if t in ("electrical", "light"):
                        self.add(a, (q["min"][k] + q["max"][k]) / 2, n + " の中心", s)
                    elif t == "stairs":
                        for v in q["axes"][k]:
                            self.add(a, v, n, s)
                    else:
                        self.add(a, q["min"][k], n, s), self.add(a, q["max"][k], n, s)
        for n, q in self.o.items():             # 独立した柱の芯
            if any(n.startswith(f"外構 {p['name']} ") for p in self.b.get("outdoor") or [] if p["kind"] == "post"):
                for a, k in (("x", 0), ("y", 1)):
                    self.add(a, (q["min"][k] + q["max"][k]) / 2, n + " の芯")
        for p in self.b["site"].get("boundary") or []:      # 境界線には物が無いので、寸法データの値を使う
            for a, v in zip("xy", p):
                self.add(a, v, "敷地の境界（データの値）")
        # 植栽と車は描画のときに置くので、寸法データの値を使う
        for q in self.b.get("outdoor") or []:
            if q["kind"] in ("tree", "shrub", "car"):
                for c in q.get("centers") or [q["center"]]:
                    for a, v in zip("xy", c):
                        self.add(a, v, q["name"] + "（データの値）")
        # 段差の線
        for s in self.S:
            for r in s["rooms"]:
                q = self.o.get("床 " + s["pre"] + r["name"])
                for a, k in (("x", 0), ("y", 1)) if q else ():
                    for c in {p[k] for p in r["ring"]}:
                        for v in [v for v in q["axes"][k] if abs(v - c) < 0.5][:1]:
                            self.add(a, v, "床の端 " + s["pre"] + r["name"], s["name"])


def tops(faces, x, y):
    """その点の真上から見える、上向きの面の高さ。"""
    out = []
    for f in faces:
        nx, ny, nz = np.cross(np.subtract(f[1], f[0]), np.subtract(f[2], f[1]))
        if nz <= 1e-6 * (abs(nx) + abs(ny) + abs(nz)):
            continue
        side = [(c[0] - a[0]) * (y - a[1]) - (c[1] - a[1]) * (x - a[0]) for a, c in zip(f, f[1:] + f[:1])]
        if min(side) >= -1:
            out.append(f[0][2] - (nx * (x - f[0][0]) + ny * (y - f[0][1])) / nz)
    return out


def to_model(view, u, v):
    out = {}
    for spec, val, org in ((view["u"], u, view["origin"][0]), (view["v"], v, view["origin"][1])):
        out[spec[1]] = (val - org) * (1 if spec[0] == "+" else -1)
    return out


def in_view(view, u, v):
    r = view.get("range")
    return not r or (r[0] - 1 <= u <= r[2] + 1 and r[1] - 1 <= v <= r[3] + 1)


def storeys_of(view, M):
    """この図が表す階。平面図に階が書いてなければ、比べようがない。"""
    s = view.get("storey")
    if s is None:
        return [M.S[0]["name"]] if len(M.S) == 1 or view["kind"] != "plan" else []
    return s if isinstance(s, list) else [s]


def site(view):
    return view["kind"] == "site" or any(n in view["sheet"] for n in ("配置", "site"))


def check_dims(views, sheets, M):
    rows = []
    for name, sh in sheets.items():
        here = [q for q in views if q["sheet"] == name]
        for d in sh["dims"]:
            ends = [((d["a"], d["at"]), (d["b"], d["at"])) if d["axis"] == "u" else ((d["at"], d["a"]), (d["at"], d["b"]))][0]
            view = next((q for q in here if in_view(q, *ends[0]) and in_view(q, *ends[1])), None)
            if view is None:
                rows.append({"sheet": name, "value": d["value"], "ok": False, "why": "どの図の範囲にも入らない（views を確かめる）"})
                continue
            axis = view["u" if d["axis"] == "u" else "v"][1]
            want = [to_model(view, *e)[axis] for e in ends]
            if site(view) or (view["kind"] != "plan" and "storey" not in view):
                which = [None]                # 建物の全体を見る図
            else:
                which = storeys_of(view, M)
            if not which:
                rows.append({"sheet": name, "value": d["value"], "ok": False, "why": "この平面図の階が分からない（views に storey を書く）"})
            for s in which:
                pool = [f for f in M.f[axis] if (s is None or f[2] in (None, s)) and (not f[3] or view["kind"] in ("interior", "plan", "section"))]
                got = [min(pool, key=lambda f: abs(f[0] - w)) for w in want]
                size = abs(got[1][0] - got[0][0])
                off = max(abs(g[0] - w) for g, w in zip(got, want))
                ok = abs(size - d["value"]) <= TOL and off <= TOL
                rows.append({"sheet": name + (f"（{s}）" if s else ""), "value": d["value"], "axis": axis, "model": round(size, 2), "off": round(off, 2), "from": got[0][1], "to": got[1][1], "at": [round(w) for w in want], "ok": ok,
                             "why": "" if ok else f"図面の端 {axis}={want[0]:.0f}・{want[1]:.0f} に、モデルの部分が無い（一番近いのは {got[0][1]} {got[0][0]:.0f}、{got[1][1]} {got[1][0]:.0f}）"})
    return rows


def index(lines):
    """縦横の線を、位置で引けるようにする。"""
    out = {}
    for ln in lines:
        for k in (0, 1):
            if abs(ln[1 - k] - ln[3 - k]) <= TOL:
                out.setdefault((k, round(ln[1 - k])), []).append(ln)
    return out


def cover(p, q, lines):
    """線分 p→q のうち、図面の線に重ならない長さ。lines は index の結果。"""
    k = 0 if abs(p[0] - q[0]) > abs(p[1] - q[1]) else 1
    lo, hi = sorted((p[k], q[k]))
    at = p[1 - k]
    spans = []
    for ln in (x for d in (-1, 0, 1) for x in lines.get((k, round(at) + d), [])):
        a, c = (ln[0], ln[1]), (ln[2], ln[3])
        if abs(a[1 - k] - at) <= TOL and abs(c[1 - k] - at) <= TOL:
            s, e = sorted((a[k], c[k]))
            if e > lo and s < hi:
                spans.append((s - TOL, e + TOL))
    left, x = 0.0, lo
    for s, e in sorted(spans):
        if s > x:
            left += s - x
        x = max(x, e)
    return left + max(0, hi - x)


def outlines(view, M):
    """この図に現れるはずのモデルの線（用紙の座標）。"""
    def back(m):
        return tuple((m[s[1]] * (1 if s[0] == "+" else -1)) + o for s, o in ((view["u"], view["origin"][0]), (view["v"], view["origin"][1])))
    out = []
    if view["kind"] == "plan":
        for s in [] if site(view) else [q for q in M.S if q["name"] in storeys_of(view, M)]:
            for f in M.wall[s["name"]]:
                z = [p[2] for p in f]
                if s["fl"] <= min(z) and max(z) <= s["fl"] + 2000.5 and max(z) - min(z) > 1:
                    c = sorted({(p[0], p[1]) for p in f})
                    if len(c) == 2 and abs(c[0][0] - c[1][0]) + abs(c[0][1] - c[1][1]) > 10:     # 目地の側面は比べない
                        out.append((s["pre"] + "壁", back(dict(zip("xy", c[0]))), back(dict(zip("xy", c[1])))))
    else:
        h, n = view["u"][1], "y" if view["u"][1] == "x" else "x"
        for i, (a, u0, u1, z0, z1, at, s) in M.hole.items():
            if view.get("storey") and s not in storeys_of(view, M):
                continue
            if a != h or view.get("at") is None or abs(at - view["at"]) > 200:
                continue
            pts = [back({h: u, "z": z, n: at}) for u, z in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))]
            if all(in_view(view, *p) for p in pts):
                out += [(i, p, q) for p, q in zip(pts, pts[1:] + pts[:1])]
    return out


def check_lines(views, sheets, M):
    bad, n = [], 0
    for view in views:
        sh = sheets.get(view["sheet"])
        if not sh:
            continue
        have = index(sh["lines"])
        for label, p, q in outlines(view, M):
            n += 1
            miss = cover(p, q, have)
            if miss > 2 * TOL:
                m0, m1 = to_model(view, *p), to_model(view, *q)
                bad.append(f"{view['sheet']}: {label} の線 {m0}→{m1} のうち {miss:.0f} mm が図面に無い")
    return n, bad


def overlay(name, sh, views, M, out):
    if not sh["lines"]:
        return
    us = [c for ln in sh["lines"] for c in (ln[0], ln[2])]
    vs = [c for ln in sh["lines"] for c in (ln[1], ln[3])]
    k = 2600 / (max(us) - min(us))
    P = lambda p: ((p[0] - min(us)) * k, (max(vs) - p[1]) * k)
    im = Image.new("RGB", (2600, int((max(vs) - min(vs)) * k) + 1), "white")
    dr = ImageDraw.Draw(im)
    lines = [q for v in views if v["sheet"] == name for q in outlines(v, M)]
    for _, p, q in lines:
        dr.line([P(p), P(q)], fill=(255, 90, 90), width=9)
    for ln in sh["lines"]:
        dr.line([P(ln[:2]), P(ln[2:4])], fill="black", width=2)
    if lines:
        im.save(out / f"照合_{name}.png")


def main(project):
    project = Path(project)
    work = project / "work"
    d = json.loads((work / "shapes.json").read_text(encoding="utf-8"))
    measured = json.loads((work / "measured.json").read_text(encoding="utf-8"))
    b = d["building"]
    now = building.digest(project / "building.yaml")
    if not now == d["building_sha256"] == measured["building_sha256"]:
        sys.exit("寸法データを直した後、モデルを作り直していません。先に model を実行してください。")
    sheets = {}
    for f in sorted(work.glob("*.json")):
        q = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(q, dict) and "lines" in q:
            sheets[f.stem] = q
    M = Model(d, measured)
    rows = check_dims(b["views"], sheets, M)
    n, bad = check_lines(b["views"], sheets, M)
    ng = [r for r in rows if not r["ok"]]
    counts = {"建具": (sum(len(s.get("openings") or []) for s in M.S), sum(q["tag"] == "opening" for q in measured["objects"].values())),
              "照明": (sum(len(s.get("lights") or []) for s in M.S), sum(q["tag"] == "light" for q in measured["objects"].values()))}
    wrong = [f"{k}: 寸法データ {a}、モデル {c}" for k, (a, c) in counts.items() if a != c]
    ok = bool(rows) and not (ng or bad or M.err or wrong)
    for name, sh in sheets.items():
        overlay(name, sh, b["views"], M, work)
    worst = max((abs(r["model"] - r["value"]) for r in rows if r["ok"]), default=0)
    md = [f"# 図面とモデルの照合: {'合格' if ok else '不合格'}", "",
          f"- 図面の寸法 {len(rows)} か所のうち、{len(rows) - len(ng)} か所が一致（差 {TOL:.0f} mm 以内、最大の差 {worst:.2f} mm）",
          f"- 壁と建具の線 {n} 本のうち、{n - len(bad)} 本が図面の線と一致", *[f"- {k}の数: 寸法データ {a}、モデル {c}" for k, (a, c) in counts.items()], ""]
    if not ok:
        md += ["## 合わない所", ""] + [f"- {r['sheet']}: 寸法 {r['value']:,.0f}: {r['why']}" for r in ng] + [f"- {x}" for x in bad + M.err + wrong] + [""]
    md += ["## 寸法の全件", "", "| 図面 | 図面の寸法 | モデル | 測った所 |", "|---|---|---|---|"]
    md += [f"| {r['sheet']} | {r['value']:,.0f} | {r.get('model', '—')} | {r.get('from', '')} → {r.get('to', '')} |" for r in rows]
    (work / "照合.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (work / "check.json").write_text(json.dumps({"ok": ok, "building_sha256": now, "model_sha256": hashlib.sha256((project / "model" / "model.blend").read_bytes()).hexdigest(), "dims": len(rows), "failed": len(ng) + len(bad) + len(M.err) + len(wrong)}, ensure_ascii=False), encoding="utf-8")
    print("\n".join(md[: 40 if not ok else 6]))
    return ok


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("project", type=Path)
    sys.exit(0 if main(p.parse_args().project) else 1)
