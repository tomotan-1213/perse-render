"""図面（PDF・DXF）から、線・文字・寸法を実寸 mm で抜き出す。元の図面は書き換えない。

  python tools/drawing.py <案件>            <案件>/drawings/ を読み、<案件>/work/ に書く

出力（図面1枚ごと）: 番号.json（線・文字・寸法）と 番号.png（見る用）。
全体で: 図面の読み取り.md（文字と寸法の一覧、DXF と PDF の食い違い）。
座標は用紙の左下が原点で、縮尺を戻した実寸 mm。u が右、v が上。
"""
import argparse
import collections
import ctypes
import json
import math
import re
import sys
from pathlib import Path

import ezdxf
import pypdfium2 as pdfium
import pypdfium2.raw as raw

MM = 25.4 / 72
NUMBER = re.compile(r"^\d{1,3}(,\d{3})+$|^\d+(\.\d+)?$")


def find_scale(texts):
    """文字の中の「1/50」のような縮尺で、一番多いもの。無ければ None。"""
    hits = collections.Counter(m for t in texts for m in re.findall(r"S\s*[=＝]?\s*1\s*[/:：]\s*(\d+)", t["text"]))
    return int(hits.most_common(1)[0][0]) if hits else None


def merge_texts(texts):
    """1文字ずつに分かれた PDF のために、同じ行で隣り合う文字をつなぐ。"""
    out = []
    for t in texts:
        p = out[-1] if out else None
        if p and p["rot"] == t["rot"] and len(t["text"]) <= 2:
            size = max(p["h"], t["h"], 0.1)
            if t["rot"] == 0 and abs(p["v"] - t["v"]) < size * 0.3 and -size * 0.3 < t["u"] - p["u1"] < size * 0.4:
                p["text"] += t["text"]
                p["u1"] = t["u1"]
                continue
        out.append(t)
    return out


def read_pdf(path, page_no=0, scale=None):
    page = pdfium.PdfDocument(path)[page_no]
    tp = page.get_textpage()
    lines, texts = [], []
    for obj in page.get_objects(max_depth=4):
        m = obj.get_matrix()
        if obj.type == raw.FPDF_PAGEOBJ_PATH:
            width = ctypes.c_float()
            raw.FPDFPageObj_GetStrokeWidth(obj, width)
            pts, start = None, None
            for i in range(raw.FPDFPath_CountSegments(obj)):
                seg = raw.FPDFPath_GetPathSegment(obj, i)
                x, y = ctypes.c_float(), ctypes.c_float()
                raw.FPDFPathSegment_GetPoint(seg, x, y)
                q = [round(c * MM, 4) for c in m.on_point(x.value, y.value)]
                kind = raw.FPDFPathSegment_GetType(seg)
                if kind == raw.FPDF_SEGMENT_MOVETO:
                    start = q
                elif kind == raw.FPDF_SEGMENT_LINETO and pts:
                    lines.append([*pts, *q, round(width.value * MM, 2)])
                pts = q
                if raw.FPDFPathSegment_GetClose(seg) and start and start != q:
                    lines.append([*q, *start, round(width.value * MM, 2)])
        elif obj.type == raw.FPDF_PAGEOBJ_TEXT:
            n = raw.FPDFTextObj_GetText(obj, tp, None, 0)
            buf = ctypes.create_string_buffer(n)
            raw.FPDFTextObj_GetText(obj, tp, ctypes.cast(buf, ctypes.POINTER(raw.FPDF_WCHAR)), n)
            s = buf.raw[:n].decode("utf-16-le").rstrip("\0").strip()
            if s:
                l, b, r, t = [c * MM for c in obj.get_bounds()]
                rot = round(math.degrees(math.atan2(m.b, m.a))) % 360
                texts.append({"text": s, "u": l, "v": b, "u1": r, "v1": t, "rot": rot, "h": (r - l) if rot in (90, 270) else (t - b)})
    texts = merge_texts(texts)
    scale = scale or find_scale(texts) or 1
    k = scale
    lines = [[*(round(c * k, 2) for c in ln[:4]), ln[4]] for ln in lines]
    for t in texts:
        for key in ("u", "v", "u1", "v1", "h"):
            t[key] = round(t[key] * k, 1)
    return {"file": Path(path).name, "scale": scale, "lines": lines, "texts": texts, "dims": pdf_dims(lines, texts, scale)}


def pdf_dims(lines, texts, scale):
    """数字のすぐ下（縦書きなら右）にあり、長さが数字と一致する線を寸法とみなす。"""
    out, used = [], set()
    flat = [ln for ln in lines if abs(ln[1] - ln[3]) < 0.02 * scale]
    tall = [ln for ln in lines if abs(ln[0] - ln[2]) < 0.02 * scale]
    for t in texts:
        if not NUMBER.match(t["text"]):
            continue
        value = float(t["text"].replace(",", ""))
        up = t["rot"] in (90, 270)
        mid = (t["v"] + t["v1"]) / 2 if up else (t["u"] + t["u1"]) / 2
        base = t["u1"] if up else t["v"]
        best = None
        for i, ln in enumerate(tall if up else flat):
            a, b = sorted((ln[1], ln[3]) if up else (ln[0], ln[2]))
            at = ln[0] if up else ln[1]
            gap = abs(at - base)
            if (up, i) not in used and abs(b - a - value) <= max(1.0, value * 0.002) and abs((a + b) / 2 - mid) < 1.0 * scale and gap < 2.5 * scale:
                if best is None or gap < best[0]:
                    best = (gap, i, a, b, at)
        if best:
            used.add((up, best[1]))
            out.append({"value": value, "axis": "v" if up else "u", "a": best[2], "b": best[3], "at": best[4]})
    return out


def read_dxf(path):
    doc = ezdxf.readfile(path)
    unit = {4: 1.0, 5: 10.0, 6: 1000.0, 1: 25.4}.get(doc.units, 1.0)
    r = lambda c: round(c * unit, 3)
    lines, texts, dims = [], [], []
    for e in doc.modelspace():
        kind, layer = e.dxftype(), e.dxf.layer
        if kind == "LINE":
            lines.append([r(e.dxf.start.x), r(e.dxf.start.y), r(e.dxf.end.x), r(e.dxf.end.y), layer])
        elif kind == "LWPOLYLINE":
            pts = [(r(p[0]), r(p[1])) for p in e.get_points("xy")]
            for a, b in zip(pts, pts[1:] + (pts[:1] if e.closed else [])):
                lines.append([*a, *b, layer])
        elif kind in ("TEXT", "MTEXT"):
            s = e.plain_text().strip() if kind == "MTEXT" else e.dxf.text.strip()
            p = e.dxf.insert
            if kind == "TEXT" and e.dxf.hasattr("align_point") and e.dxf.halign:
                p = e.dxf.align_point
            h = r(e.dxf.height if kind == "TEXT" else e.dxf.char_height)
            if s:
                texts.append({"text": s, "u": r(p.x), "v": r(p.y), "u1": r(p.x), "v1": r(p.y) + h, "rot": round(e.dxf.rotation) % 360, "h": h, "layer": layer})
        elif kind == "DIMENSION":
            if e.dimtype not in (0, 1):
                continue
            a, b, base = e.dxf.defpoint2, e.dxf.defpoint3, e.dxf.defpoint
            up = abs(math.sin(math.radians(e.dxf.angle if e.dimtype == 0 else math.degrees(math.atan2(b.y - a.y, b.x - a.x))))) > 0.5
            lo, hi = sorted((r(a.y), r(b.y)) if up else (r(a.x), r(b.x)))
            shown = re.sub(r"[^\d.]", "", e.dxf.text) if e.dxf.text not in ("", "<>") else ""
            dims.append({"value": float(shown) if shown else round(e.get_measurement() * unit), "axis": "v" if up else "u", "a": lo, "b": hi, "at": r(base.x if up else base.y)})
    scale = find_scale(texts)
    return {"file": Path(path).name, "scale": scale, "lines": lines, "texts": texts, "dims": dims}


def compare(d, p):
    """同じ図面の DXF と PDF で、寸法の値と位置が食い違うものを返す。"""
    key = lambda q: (q["axis"], round(q["value"]))
    a, b = collections.Counter(map(key, d["dims"])), collections.Counter(map(key, p["dims"]))
    return {"DXF だけ": [f"{k[1]:,}({k[0]})×{n}" for k, n in (a - b).items()], "PDF だけ": [f"{k[1]:,}({k[0]})×{n}" for k, n in (b - a).items()]}


def rows(texts, scale):
    """文字を行にまとめる。表がそのまま読める。"""
    out = []
    for t in sorted((t for t in texts if t["rot"] == 0), key=lambda t: (-t["v"], t["u"])):
        if out and abs(out[-1][0]["v"] - t["v"]) < 1.0 * scale:
            out[-1].append(t)
        else:
            out.append([t])
    return [sorted(r, key=lambda t: t["u"]) for r in out]


def report(sheets):
    md = ["# 図面の読み取り", "", "位置は用紙の左下からの実寸 mm（u 右・v 上）。", ""]
    for name, s in sheets.items():
        k = s["scale"] or 1
        md += [f"## {name}（縮尺 1/{k}、元: {s['source']}）", ""]
        if s.get("diff") and any(s["diff"].values()):
            md += [f"- **DXF と PDF の食い違い**: {s['diff']}"]
        md += ["### 文字（行ごと）", ""]
        md += [f"- v={r[0]['v']:.0f}: " + " ｜ ".join(f"{t['text']} (u={t['u']:.0f})" for t in r) for r in rows(s["texts"], k)]
        side = [t for t in s["texts"] if t["rot"] != 0 and not NUMBER.match(t["text"])]
        if side:
            md += ["- 縦書き: " + " ｜ ".join(f"{t['text']} (u={t['u']:.0f}, v={t['v']:.0f})" for t in side)]
        if s["dims"]:
            md += ["", "### 寸法（同じ寸法線ごと）", ""]
            chains = collections.defaultdict(list)
            for d in s["dims"]:
                chains[(d["axis"], round(d["at"] / (0.2 * k)))].append(d)
            for (axis, _), ds in sorted(chains.items()):
                ds.sort(key=lambda d: d["a"])
                kind = "横" if axis == "u" else "縦"
                md += [f"- {kind}（{'v' if axis == 'u' else 'u'}={ds[0]['at']:.0f}）: " + ", ".join(f"{d['a']:.0f}→{d['b']:.0f} = **{d['value']:,.0f}**" for d in ds)]
        md += [""]
    return "\n".join(md)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("project", type=Path)
    p.add_argument("--scale", type=int, help="図面に縮尺が書かれていないとき（例: 50）")
    a = p.parse_args()
    src, out = a.project / "drawings", a.project / "work"
    out.mkdir(exist_ok=True)
    files = sorted(f for f in src.glob("*") if f.suffix.lower() in (".pdf", ".dxf"))
    if not files:
        sys.exit(f"{src} に PDF・DXF がありません。DWG・JWW は、元の CAD で DXF に保存してください。")
    sheets = {}
    for f in files:
        if f.suffix.lower() == ".dxf":
            d = read_dxf(f)
            sheets.setdefault(f.stem, {})["dxf"] = d
        else:
            doc = pdfium.PdfDocument(f)
            for i in range(len(doc)):
                name = f.stem if len(doc) == 1 else f"{f.stem}_{i + 1}"
                sheets.setdefault(name, {})["pdf"] = read_pdf(f, i, a.scale)
                doc[i].render(scale=2.0).to_pil().convert("L").save(out / f"{name}.png")
    # 1枚ごとの PDF があるとき、同じ内容をまとめた PDF は読まない
    single = {json.dumps([t["text"] for t in s["pdf"]["texts"]]) for n, s in sheets.items() if "pdf" in s and s["pdf"]["file"] == n + ".pdf"}
    result = {}
    for name, s in sheets.items():
        if "pdf" in s and s["pdf"]["file"] != name + ".pdf" and json.dumps([t["text"] for t in s["pdf"]["texts"]]) in single:
            (out / f"{name}.png").unlink()
            continue
        best = s.get("dxf") or s["pdf"]
        best["source"] = "DXF" if "dxf" in s else "PDF"
        if "dxf" in s and "pdf" in s:
            best["diff"] = compare(s["dxf"], s["pdf"])
            best["scale"] = best["scale"] or s["pdf"]["scale"]
        if not best["texts"]:
            print(f"注意: {name} は文字を読めません（スキャンか、文字が線になった図面）。{name}.png を見て、書かれた数字だけを使ってください。")
        result[name] = best
        (out / f"{name}.json").write_text(json.dumps(best, ensure_ascii=False), encoding="utf-8")
        bad = best.get("diff") and any(best["diff"].values())
        print(f"{name}: 縮尺 1/{best['scale']}、線 {len(best['lines'])}、文字 {len(best['texts'])}、寸法 {len(best['dims'])}" + (f"、DXF と PDF の食い違い {best['diff']}" if bad else ""))
    (out / "図面の読み取り.md").write_text(report(result), encoding="utf-8")
    print("一覧:", out / "図面の読み取り.md")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
