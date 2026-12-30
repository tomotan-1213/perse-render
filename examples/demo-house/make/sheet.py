"""1枚の図面を DXF（実寸 mm）と PDF（A3 横）へ同時に描く。デモ図面を作るためだけに使う。"""
import math
from pathlib import Path

import ezdxf
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONTS = [("C:/Windows/Fonts/BIZ-UDGothicR.ttc", 0), ("C:/Windows/Fonts/YuGothM.ttc", 0),
         ("/usr/share/fonts/truetype/fonts-japanese-gothic.ttf", 0)]
font = next((f for f in FONTS if Path(f[0]).exists()), None)
if font is None:
    raise SystemExit(f"日本語フォントが見つかりません。sheet.py の FONTS に TrueType の場所を足してください: {FONTS}")
pdfmetrics.registerFont(TTFont("JP", font[0], subfontIndex=font[1]))

# 画層: 線の太さ mm, 灰色の濃さ(0=黒), 破線, DXF の色番号
LAYERS = {
    "図枠": (0.5, 0, None, 7), "通り芯": (0.1, 0.45, (6, 1, 1, 1), 1), "壁": (0.5, 0, None, 7),
    "外形": (0.3, 0, None, 7), "見えがかり": (0.13, 0.25, None, 8), "建具": (0.2, 0, None, 4),
    "寸法": (0.1, 0.1, None, 3), "文字": (0.1, 0, None, 7), "家具": (0.13, 0.45, None, 9),
    "隠れ線": (0.13, 0.35, (2, 1), 8), "敷地": (0.4, 0, (8, 1.5, 1, 1.5), 6), "照明": (0.25, 0, None, 2),
}


class Sheet:
    def __init__(self, folder, no, name, scale, project):
        self.s, self.o, self.path = scale, (0, 0), Path(folder) / f"{no}_{name}"
        self.c = canvas.Canvas(str(self.path) + ".pdf", pagesize=(420 * mm, 297 * mm))
        self.c.setTitle(f"{no} {name}")
        self.c.setAuthor("demo")
        self.d = ezdxf.new("R2010", setup=True)
        self.d.units = ezdxf.units.MM
        self.m = self.d.modelspace()
        self.d.styles.new("JP", dxfattribs={"font": "msgothic.ttc"})
        for k, v in LAYERS.items():
            self.d.layers.add(k, color=v[3], lineweight=round(v[0] * 100) if round(v[0] * 100) in (13, 20, 30, 40, 50) else 9,
                              linetype="CENTER" if k in ("通り芯", "敷地") else "DASHED" if k == "隠れ線" else "CONTINUOUS")
        self.d.header["$LTSCALE"] = scale / 5
        self.d.dimstyles.duplicate_entry("EZDXF", "JP")
        st = self.d.dimstyles.get("JP").dxf
        st.dimtxt, st.dimasz, st.dimexe, st.dimexo = 2.0 * scale, 1.2 * scale, 1 * scale, 1 * scale
        st.dimgap, st.dimscale, st.dimdec, st.dimlfac, st.dimtxsty = 0.6 * scale, 1, 0, 1, "JP"
        self.frame(no, name, project)

    def frame(self, no, name, project):
        self.at(0, 0)
        p = lambda x, y: (x * self.s, y * self.s)
        self.poly([p(10, 10), p(410, 10), p(410, 287), p(10, 287)], "図枠")
        self.line(p(10, 22), p(410, 22), "図枠")
        for x in (150, 265, 305, 360):
            self.line(p(x, 10), p(x, 22), "図枠")
        scale = f"S=1/{self.s}（A3）" if self.s > 1 else "S=NON"
        for x, t in ((13, project), (153, "架空の建物。実在しない（デモ用）"), (268, scale), (308, name), (363, f"図面番号  {no}")):
            self.text(p(x, 14.5), t, 3.0)

    def at(self, ox, oy):
        """次に描く図の原点を、紙の上の位置(mm)で決める。"""
        self.o = (ox, oy)

    def P(self, p):
        return (self.o[0] + p[0] / self.s) * mm, (self.o[1] + p[1] / self.s) * mm

    def D(self, p):
        return self.o[0] * self.s + p[0], self.o[1] * self.s + p[1]

    def pen(self, layer):
        w, g, dash, _ = LAYERS[layer]
        self.c.setLineWidth(w * mm)
        self.c.setStrokeGray(g)
        self.c.setDash([x * mm for x in dash] if dash else [])

    def line(self, p, q, layer="見えがかり"):
        self.pen(layer)
        self.c.line(*self.P(p), *self.P(q))
        self.m.add_line(self.D(p), self.D(q), dxfattribs={"layer": layer})

    def poly(self, pts, layer="見えがかり", closed=True, fill=None):
        self.pen(layer)
        path = self.c.beginPath()
        path.moveTo(*self.P(pts[0]))
        for q in pts[1:]:
            path.lineTo(*self.P(q))
        if closed:
            path.close()
        if fill is not None:
            self.c.setFillGray(fill)
        self.c.drawPath(path, fill=int(fill is not None), stroke=1)
        self.m.add_lwpolyline([self.D(q) for q in pts], close=closed, dxfattribs={"layer": layer})

    def rect(self, x0, y0, x1, y1, layer="見えがかり", fill=None):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, True, fill)

    def circle(self, p, r, layer="見えがかり"):
        self.pen(layer)
        self.c.circle(*self.P(p), r / self.s * mm)
        self.m.add_circle(self.D(p), r, dxfattribs={"layer": layer})

    def arc(self, p, r, a0, a1, layer="建具"):
        self.pen(layer)
        x, y = self.P(p)
        k = r / self.s * mm
        self.c.arc(x - k, y - k, x + k, y + k, a0, a1 - a0)
        self.m.add_arc(self.D(p), r, a0, a1, dxfattribs={"layer": layer})

    def text(self, p, t, h=2.2, align="l", rot=0, layer="文字"):
        """h は紙の上の文字の高さ mm。align は l・c・r。"""
        x, y = self.P(p)
        c, size = self.c, h * mm * 1.25
        c.saveState()
        c.setFillGray(0)
        c.translate(x, y)
        c.rotate(rot)
        c.setFont("JP", size)
        {"l": c.drawString, "c": c.drawCentredString, "r": c.drawRightString}[align](0, 0, t)
        c.restoreState()
        a = {"l": "BOTTOM_LEFT", "c": "BOTTOM_CENTER", "r": "BOTTOM_RIGHT"}[align]
        self.m.add_text(t, height=h * self.s, rotation=rot, dxfattribs={"layer": layer, "style": "JP"}).set_placement(
            self.D(p), align=ezdxf.enums.TextEntityAlignment[a])

    def dims(self, vals, at, vertical=False, size=2.0):
        """vals の間を1つずつ測る寸法の列。at は寸法線の位置（縦なら x、横なら y）。"""
        vals = sorted(vals)
        pt = (lambda v, off=0: (at + off, v)) if vertical else (lambda v, off=0: (v, at + off))
        k = self.s
        for v in vals:
            self.line(pt(v, -1.2 * k), pt(v, 1.2 * k), "寸法")
            self.c.setFillGray(0)
            self.c.circle(*self.P(pt(v)), 0.4 * mm, fill=1, stroke=0)
        for a, b in zip(vals, vals[1:]):
            self.pen("寸法")
            self.c.line(*self.P(pt(a)), *self.P(pt(b)))
            t = f"{b - a:,.0f}"
            narrow = (b - a) / k < len(t) * size * 0.72
            m = (a + b) / 2
            if vertical:
                pos = (at - 0.8 * k, m)
            else:
                pos = (m, at + 0.8 * k)
            x, y = self.P(pos)
            self.c.saveState()
            self.c.translate(x, y)
            if vertical:
                self.c.rotate(90)
            self.c.setFont("JP", size * mm * (0.95 if narrow else 1.25))
            self.c.setFillGray(0)
            self.c.drawCentredString(0, 0, t)
            self.c.restoreState()
            self.m.add_linear_dim(base=self.D(pt(a)), p1=self.D(pt(a)), p2=self.D(pt(b)), angle=90 if vertical else 0,
                                  dimstyle="JP", dxfattribs={"layer": "寸法"}).render()

    def bubble(self, p, t):
        self.circle(p, 3.5 * self.s)
        self.text((p[0], p[1] - 1.2 * self.s), t, 2.6, "c")

    def level(self, x0, x1, y, t, right=True):
        self.line((x0, y), (x1, y), "通り芯")
        self.text((x1 + 1 * self.s, y - 1 * self.s) if right else (x0 - 1 * self.s, y - 1 * self.s), t, 2.2, "l" if right else "r")

    def table(self, x, y, widths, rows, h=6.0, size=2.3):
        """紙の座標(mm)で左上 (x, y) から表を描く。"""
        self.at(0, 0)
        k = self.s
        for i in range(len(rows) + 1):
            self.line((x * k, (y - i * h) * k), ((x + sum(widths)) * k, (y - i * h) * k), "外形" if i < 2 or i == len(rows) else "見えがかり")
        for j in range(len(widths) + 1):
            xx = (x + sum(widths[:j])) * k
            self.line((xx, y * k), (xx, (y - len(rows) * h) * k), "外形" if j in (0, len(widths)) else "見えがかり")
        for i, row in enumerate(rows):
            for j, t in enumerate(row):
                limit = widths[j] - 2
                w = pdfmetrics.stringWidth(t, "JP", size * mm * 1.25) / mm
                if w > limit:
                    print(f"  表の文字が枠を超過: {t} ({w:.0f} > {limit:.0f} mm)")
                self.text(((x + sum(widths[:j]) + 1.2) * k, (y - i * h - h + (h - size) / 2 + 0.2) * k), t, size)

    def title(self, x, y, t):
        """図の題名。紙の座標(mm)。"""
        self.at(0, 0)
        k = self.s
        self.text((x * k, y * k), t, 3.2)
        self.line((x * k, (y - 1.5) * k), ((x + pdfmetrics.stringWidth(t, "JP", 4 * mm) / mm) * k, (y - 1.5) * k), "外形")

    def save(self):
        self.c.showPage()
        self.c.save()
        self.d.saveas(str(self.path) + ".dxf")
