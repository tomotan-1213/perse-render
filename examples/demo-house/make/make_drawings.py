"""デモ図面（架空の平屋）を作る。出力は ../drawings の PDF と DXF。

ここの数値は図面を描くためだけのもの。寸法データ building.yaml は、このファイルを見ずに
PDF・DXF から読み取って作る（同じ数値を使い回すと、照合が必ず合格して意味が無くなる）。

  python examples/demo-house/make/make_drawings.py
"""
from pathlib import Path

import pypdfium2 as pdfium
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from sheet import Sheet

OUT = Path(__file__).resolve().parent.parent / "drawings"
PROJECT = "南庭の平屋 新築工事"

# 壁の芯。原点は X1 と Y1 の交点、X は東、Y は北
X = [0, 6370, 8190, 12740]
Y = [0, 1820, 5460, 8190]
OUTER, INNER = 95, 65        # 壁の芯から外壁の仕上げ面、内壁の仕上げ面まで
GL_FL, CH_LDK, CH = 550, 2500, 2400
PORCH, DOMA, PORCH_CH = 350, 370, 2900      # GL から
EAVE, SLOPE, ROOF_T, EAVE_OUT, VERGE_OUT = 3400, 0.4, 200, 900, 450
RIDGE_Y = Y[3] / 2
RIDGE = EAVE + RIDGE_Y * SLOPE
SITE = (-1500, -5310, 14500, 9690)
ROAD = 6000
DECK = (910, -1915, 4550, -95)
DECK_H = 500

INTERIOR = [((6370, 1820), (6370, 8190)), ((8190, 1820), (8190, 8190)), ((0, 5460), (6370, 5460)),
            ((8190, 5460), (12740, 5460)), ((1820, 5460), (1820, 8190)), ((4550, 5460), (4550, 8190)),
            ((6370, 6370), (8190, 6370)), ((8190, 4550), (12740, 4550))]

# 記号, 中心, 壁の向き(h=東西に延びる壁), 幅, 高さ, 下端(FL から), 開き方
OPENINGS = [
    ("AW1", (2730, 0), "h", 3510, 2200, 0, "slide4"), ("AW2", (5460, 0), "h", 780, 2200, 0, "fix"),
    ("AW3", (0, 4250), "v", 780, 1170, 1030, "case"), ("AW4", (10465, 0), "h", 1690, 1800, 400, "slide2"),
    ("AW5", (12740, 2275), "v", 780, 1170, 1030, "case"), ("AW5", (12740, 6825), "v", 780, 1170, 1030, "case"),
    ("AW6", (10465, 8190), "h", 1690, 1170, 1030, "slide2"), ("AW7", (910, 8190), "h", 730, 570, 1430, "case"),
    ("AW7", (3185, 8190), "h", 730, 570, 1430, "case"), ("AW8", (7280, 8190), "h", 360, 770, 1230, "case"),
    ("AD1", (7280, 1820), "h", 940, 2330, DOMA - GL_FL, "door-e-s"),
    ("WD1", (6370, 4550), "v", 780, 2000, 0, "door-n-w"), ("WD2", (2275, 5460), "h", 780, 2000, 0, "pocket+"),
    ("WD2", (5685, 5460), "h", 780, 2000, 0, "pocket-"), ("WD3", (8190, 4095), "v", 780, 2000, 0, "door-s-e"),
    ("WD3", (7280, 6370), "h", 780, 2000, 0, "door-w-s"), ("WD4", (8190, 5915), "v", 730, 2000, 0, "door-n-e"),
    ("WD5", (1820, 6825), "v", 650, 2000, 0, "fold"), ("WD6", (9555, 4550), "h", 1650, 2000, 0, "fold"),
    ("WD6", (11375, 4550), "h", 1650, 2000, 0, "fold"),
]

# 名前, 中心, 東西の長さ, 南北の長さ, 高さ
FURNITURE = [
    ("TVボード", (265, 1750), 400, 1800, 450), ("ローテーブル", (1700, 1750), 550, 1000, 380),
    ("ソファ", (2900, 1750), 900, 2100, 750), ("ダイニングテーブル", (4900, 1500), 1600, 850, 720),
    ("アイランドキッチン", (3950, 3595), 2400, 900, 850), ("背面カウンター", (3950, 5170), 2400, 450, 850),
    ("ベッド", (11650, 2275), 2050, 1600, 450), ("机", (11000, 7825), 1200, 600, 720),
]
CHAIRS = [(4500, 850), (5300, 850), (4500, 2150), (5300, 2150)]

# 記号, 位置
LIGHTS = [("DL1", p) for p in [(1300, 900), (1300, 2600), (3000, 900), (3000, 2600), (3000, 4500), (4900, 4500)]] + \
         [("DL1", p) for p in [(9500, 1200), (11500, 1200), (9500, 3300), (11500, 3300), (7280, 3900), (7280, 5500)]] + \
         [("DL2", p) for p in [(7280, 900), (7280, 2500), (910, 6825), (3185, 6825), (5460, 6825), (7280, 7280)]] + \
         [("PD1", p) for p in [(4500, 1500), (5300, 1500)]] + [("PD2", p) for p in [(3350, 3595), (4550, 3595)]] + \
         [("CL1", (10465, 6825))]


def wall_shape():
    line = Polygon([(X[0], Y[0]), (X[1], Y[0]), (X[1], Y[1]), (X[2], Y[1]), (X[2], Y[0]), (X[3], Y[0]), (X[3], Y[3]), (X[0], Y[3])])
    ring = line.buffer(OUTER, join_style="mitre").difference(line.buffer(-INNER, join_style="mitre"))
    inner = [box(min(a[0], b[0]) - INNER, min(a[1], b[1]) - INNER, max(a[0], b[0]) + INNER, max(a[1], b[1]) + INNER) for a, b in INTERIOR]
    # 外壁の外へはみ出す端を落とす
    body = unary_union([ring] + [i.intersection(line.buffer(0)) for i in inner])
    holes = []
    for _, (cx, cy), way, w, *_ in OPENINGS:
        holes.append(box(cx - w / 2, cy - 200, cx + w / 2, cy + 200) if way == "h" else box(cx - 200, cy - w / 2, cx + 200, cy + w / 2))
    return body.difference(unary_union(holes))


def draw_walls(s, fill=0.8):
    shape = wall_shape()
    for g in getattr(shape, "geoms", [shape]):
        assert not g.interiors, "壁が輪のまま残っている"
        s.poly(list(g.exterior.coords)[:-1], "壁", True, fill)


def draw_opening(s, o, label=True):
    mark, (cx, cy), way, w, _, _, kind = o
    ext = mark[0] == "A"
    lo, hi = -INNER, INNER
    if ext:   # 外側の面を求める
        lo, hi = {(0, "v"): (-OUTER, INNER), (12740, "v"): (-INNER, OUTER)}.get((cx, way), (-OUTER, INNER) if cy < 5000 else (-INNER, OUTER))
    T = (lambda u, v: (cx + u, cy + v)) if way == "h" else (lambda u, v: (cx + v, cy + u))
    h = w / 2
    L = lambda a, b: s.line(T(*a), T(*b), "建具")
    L((-h, lo), (h, lo)), L((-h, hi), (h, hi))
    if kind.startswith("slide"):
        n = int(kind[5])
        for i in range(n):
            v = 12 if (i in (1, 2) if n == 4 else i == 0) else -12
            L((-h + w * i / n - (20 if i else 0), v), (-h + w * (i + 1) / n, v))
    elif kind in ("fix", "case"):
        L((-h, 0), (h, 0))
    elif kind.startswith("pocket"):
        g = 1 if kind[-1] == "+" else -1
        L((-h, 0), (h, 0))
        s.line(T(g * h, 0), T(g * (h + w), 0), "隠れ線")
    elif kind == "fold":
        for i in range(-1, 2, 2):
            if w > 1000:
                L((i * h, 0), (i * h * 0.75, 180)), L((i * h * 0.75, 180), (i * h * 0.5, 0))
        if w < 1000:
            L((-h, 0), (-h / 2, 160)), L((-h / 2, 160), (0, 0))
    elif kind.startswith("door"):
        _, hinge, side = kind.split("-")   # 吊元の方角, 開く側の方角
        u = h if hinge in "en" else -h
        v = 1 if side in "en" else -1
        L((u, 0), (u, v * w))
        a, b = T(u, 0), T(-u, 0)
        import math
        a0 = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360
        q = T(u, v * w)
        a1 = math.degrees(math.atan2(q[1] - a[1], q[0] - a[0])) % 360
        lo_a, hi_a = sorted((a0, a1))
        if hi_a - lo_a > 180:
            lo_a, hi_a = hi_a, lo_a + 360
        s.arc(a, w, lo_a, hi_a)
    if label:
        if way == "h":
            up = (cy > 5000) if ext else True
            s.text((cx, cy + (150 if up else -230)), mark, 2.0, "c")
        else:
            s.text((cx + (-130 if cx < 100 or not ext else 230), cy), mark, 2.0, "c", 90)


def grid(s, x_top, y_left, x0=-600, y0=-600):
    for i, x in enumerate(X):
        s.line((x, y0), (x, x_top), "通り芯")
        s.bubble((x, x_top + 3.5 * s.s), f"X{i + 1}")
    for i, y in enumerate(Y):
        s.line((y_left, y), (X[3] + 600, y), "通り芯")
        s.bubble((y_left - 3.5 * s.s, y), f"Y{i + 1}")


def north(s, x, y):
    s.at(0, 0)
    k = s.s
    s.circle((x * k, y * k), 6 * k, "外形")
    s.poly([(x * k, (y + 9) * k), ((x - 2.5) * k, (y - 5) * k), (x * k, (y - 2) * k), ((x + 2.5) * k, (y - 5) * k)], "外形", True, 0.2)
    s.text((x * k, (y + 10) * k), "N", 3, "c")


def a01():
    s = Sheet(OUT, "A-01", "仕上表・建具表", 1, PROJECT)
    s.title(18, 277, "建物の概要")
    s.table(18, 273, [32, 150], [
        ["項目", "内容"], ["用途・構造", "専用住宅（架空）、木造平屋建て"], ["方位・緯度", "図面の上が真北、北緯 35.0°・東経 137.0°"],
        ["基準", "寸法は壁の芯。GL は敷地の地面、FL は床の仕上げ面。FL＝GL+550"],
        ["壁の厚さ", "外壁 160（芯から外 95・内 65）、間仕切り 130（芯から 65 ずつ）"],
        ["屋根", "切妻、勾配 4/10、軒の出 900、けらばの出 450（いずれも壁の芯から）、厚さ 200（鉛直）"]])
    s.title(18, 228, "外部仕上表")
    s.table(18, 224, [32, 150], [
        ["部位", "仕上げ"], ["屋根", "ガルバリウム鋼板 立平葺き、働き幅 455、黒に近い灰色（つや消し）"],
        ["外壁", "塗り壁（細かい砂目のコテ仕上げ）、白に近い明るい灰色"], ["ポーチの壁3面・天井", "レッドシダー羽目板、幅 105、縦張り（天井は東西方向）"],
        ["軒裏・破風・鼻隠し", "軒裏: 白の塗装板、破風・鼻隠し: 屋根と同色、見付 200"], ["樋", "軒樋: 半丸 105、竪樋: φ60、いずれも屋根と同色"],
        ["基礎の立ち上がり", "モルタル金ゴテ、灰色、GL+400 まで"], ["ポーチ・アプローチ", "磁器質タイル 600×600、灰色、目地 5"],
        ["ウッドデッキ", "木材 幅 120・厚さ 30、すき間 5、濃い茶"], ["駐車場", "コンクリート金ゴテ"], ["庭", "芝、砂利（建物まわり 300）"]])
    s.title(18, 146, "内部仕上表")
    s.table(18, 142, [30, 52, 26, 44, 38, 22], [
        ["室名", "床", "巾木", "壁", "天井", "天井高"],
        ["LDK", "オーク複合フローリング 幅150", "木製白 H60", "白の塗り壁（薄塗り）", "白のクロス", "2,500"],
        ["主寝室", "オーク複合フローリング 幅150", "木製白 H60", "白のクロス", "白のクロス", "2,400"],
        ["洋室", "オーク複合フローリング 幅150", "木製白 H60", "白のクロス", "白のクロス", "2,400"],
        ["廊下", "オーク複合フローリング 幅150", "木製白 H60", "白のクロス", "白のクロス", "2,400"],
        ["玄関", "磁器質タイル 600×600 灰色", "タイル H60", "白のクロス", "白のクロス", "2,400"],
        ["洗面室", "磁器質タイル 300×600 白", "木製白 H60", "白のクロス", "白のクロス", "2,400"],
        ["トイレ", "磁器質タイル 300×600 白", "木製白 H60", "白のクロス", "白のクロス", "2,400"],
        ["パントリー", "オーク複合フローリング 幅150", "木製白 H60", "白のクロス", "白のクロス", "2,400"],
        ["浴室", "磁器質タイル 300×300 灰色", "—", "磁器質タイル 300×600 白", "白のパネル", "2,200"]], 5.6, 2.1)
    s.text((18, 80), "・玄関の天井高は FL から測る。玄関の土間は FL-180（GL+370）", 2.2)
    s.text((18, 75), "・LDK の背面カウンターの壁: 白の磁器質タイル 100×100、目地 3、カウンターの天板から FL+1,450 まで", 2.2)
    s.text((18, 70), "・収納の内部は主寝室と同じ仕上げ", 2.2)
    s.title(238, 277, "建具表")
    kinds = {"AW1": ("引違い4枚建て", "黒", "網戸なし"), "AW2": ("はめ殺し", "黒", ""), "AW3": ("縦すべり出し", "黒", ""),
             "AW4": ("引違い", "黒", ""), "AW5": ("縦すべり出し", "黒", ""), "AW6": ("引違い", "黒", ""),
             "AW7": ("すべり出し", "黒", "型ガラス"), "AW8": ("縦すべり出し", "黒", "型ガラス"),
             "AD1": ("片開き戸（断熱）", "木目（濃い茶）", "縦の取っ手 L1,200"), "WD1": ("片開き戸（ガラス入り）", "オーク", "透明ガラス"),
             "WD2": ("引込み戸", "オーク", ""), "WD3": ("片開き戸", "オーク", ""), "WD4": ("片開き戸", "オーク", ""),
             "WD5": ("浴室の折れ戸", "白", "樹脂の面材"), "WD6": ("折れ戸（両側へ）", "白", "")}
    rows = [["記号", "種類", "幅 W", "高さ H", "下端", "数", "色", "備考"]]
    for m, (k, col, note) in kinds.items():
        o = [q for q in OPENINGS if q[0] == m]
        rows.append([m, k, f"{o[0][3]:,}", f"{o[0][4]:,}", "土間" if m == "AD1" else f"FL+{o[0][5]:,}", str(len(o)), col, note])
    s.table(238, 273, [12, 38, 14, 15, 18, 8, 26, 34], rows, 6, 2.1)
    s.text((238, 171), "・W と H は壁に開ける穴の寸法。窓はアルミ樹脂複合サッシ、枠の見付 40、Low-E 複層ガラス", 2.2)
    s.text((238, 166), "・室内側の窓と戸の枠は木製（オーク）、見付 25、壁から 10 出す", 2.2)
    s.title(238, 152, "図面の一覧")
    s.table(238, 148, [18, 70, 20], [["番号", "図面名", "縮尺"], ["A-01", "仕上表・建具表", "—"], ["A-02", "配置図", "1/100"], ["A-03", "平面図", "1/50"],
            ["A-04", "立面図", "1/100"], ["A-05", "断面図", "1/50"], ["A-06", "LDK 展開図", "1/50"], ["A-07", "天井伏図・照明", "1/50"], ["A-08", "家具・設備の配置表", "—"]])
    s.save()


def a02():
    s = Sheet(OUT, "A-02", "配置図", 100, PROJECT)
    s.at(130, 145)
    x0, y0, x1, y1 = SITE
    s.rect(x0, y0, x1, y1, "敷地")
    s.line((x0 - 1500, y0 - ROAD), (x1 + 1500, y0 - ROAD), "外形")
    s.line((x0 - 1500, y0), (x1 + 1500, y0), "外形")
    s.rect(X[0] - VERGE_OUT, Y[0] - EAVE_OUT, X[3] + VERGE_OUT, Y[3] + EAVE_OUT, "隠れ線")
    s.line((X[0] - VERGE_OUT, RIDGE_Y), (X[3] + VERGE_OUT, RIDGE_Y), "隠れ線")
    line = Polygon([(X[0], Y[0]), (X[1], Y[0]), (X[1], Y[1]), (X[2], Y[1]), (X[2], Y[0]), (X[3], Y[0]), (X[3], Y[3]), (X[0], Y[3])])
    s.poly(list(line.buffer(OUTER, join_style="mitre").exterior.coords)[:-1], "壁", True, 0.92)
    s.rect(*DECK)
    s.rect(6370, -600, 8190, -300), s.rect(6370, -300, 8190, 0)
    s.rect(6580, y0, 7980, -600), s.rect(9740, y0, 12740, -310)
    s.rect(10340, -5010, 12140, -410, "家具")
    s.circle((5300, -2900), 1100, "家具"), s.circle((5300, -2900), 80, "家具")
    for x in range(200, 4600, 700):
        s.circle((x, -4800), 300, "家具")
    s.poly([(x0, y0 + 3000), (x0, y1), (x1, y1), (x1, y0 + 3000), (x1 - 120, y0 + 3000), (x1 - 120, y1 - 120), (x0 + 120, y1 - 120), (x0 + 120, y0 + 3000)], fill=0.85)
    for p, t in (((6370, 4500), "南庭の平屋（木造平屋建て）"), ((6370, 3700), "FL＝GL+550")):
        s.text(p, t, 3, "c")
    for p, t in (((2730, -1100), "ウッドデッキ"), ((2730, -1500), "GL+500"), ((7280, -3500), "アプローチ"), ((7280, -260), "ポーチ GL+350"), ((7280, -540), "段 GL+175"),
                 ((11240, -1300), "駐車場"), ((11240, -2800), "普通車"), ((5000, -4250), "株立ちの木 H3,500"), ((2300, -4000), "低木 H600（7株）"),
                 ((1500, -2900), "芝"), ((6500, y0 - 3100), "前面道路　アスファルト舗装　幅 6,000"), ((6500, y1 - 420), "ブロック塀 H1,200・厚さ 120（東・北・西）")):
        s.text(p, t, 2.2, "c")
    s.text((-1000, -400), "GL±0", 2.2), s.text((14700, 2000), "隣地", 2.6), s.text((x0 - 900, 2000), "隣地", 2.6), s.text((5900, y1 + 300), "隣地", 2.6)
    s.dims([x0, X[0], X[3], x1], y1 + 900), s.dims([x0, x1], y1 + 1700)
    s.dims([y0 - ROAD, y0, Y[0], Y[3], y1], x0 - 2100, True), s.dims([y0, y1], x0 - 2900, True)
    s.dims([X[0], 5300, 6580, 7980, 9740, 12740], y0 - 700), s.dims([X[0], DECK[0], DECK[2]], -2300)
    s.dims([y0, -2900, 0], 6480, True, 1.6), s.dims([y0, -310], 13100, True), s.dims([DECK[1], DECK[3], 0], 200, True, 1.6)
    s.at(0, 0)
    for i, t in enumerate(["・敷地面積 240.00 m²（16.0 × 15.0 m）", "・敷地は平ら。前面道路は GL-50", "・塀は南の端から 3,000 控える", "・破線は屋根の外形と棟"]):
        s.text((31500, 9000 - i * 600), t, 2.4)
    north(s, 385, 255)
    s.save()


def a03():
    s = Sheet(OUT, "A-03", "平面図", 50, PROJECT)
    s.at(80, 82)
    s.rect(*DECK)
    for y in range(DECK[1] + 120, DECK[3], 125):
        s.line((DECK[0], y), (DECK[2], y), "家具")
    s.rect(6370, -600, 8190, -300)
    s.poly([(6370, 0), (6370, -300), (8190, -300), (8190, 0)], closed=False)
    s.line((6435, 2730 + 455), (8125, 2730 + 455))
    draw_walls(s)
    for o in OPENINGS:
        draw_opening(s, o)
    for n, (cx, cy), w, d, _ in FURNITURE:
        s.rect(cx - w / 2, cy - d / 2, cx + w / 2, cy + d / 2, "家具")
    for cx, cy in CHAIRS:
        s.rect(cx - 225, cy - 225, cx + 225, cy + 225, "家具")
    s.rect(2585, 7575, 3785, 8125, "家具"), s.circle((3185, 7850), 200, "家具"), s.rect(3845, 5525, 4485, 6165, "家具")
    s.rect(100, 7280, 1720, 8090, "家具"), s.rect(7080, 7425, 7480, 8125, "家具")
    s.rect(4615, 7425, 5315, 8125, "家具")
    for p, t in (((3000, 400), "LDK"), ((7280, 3500), "廊下"), ((7280, 2350), "玄関"), ((7280, 620), "ポーチ"), ((9500, 2300), "主寝室"), ((10465, 4950), "収納"),
                 ((9300, 6900), "洋室"), ((910, 6300), "浴室"), ((3500, 6700), "洗面室"), ((5460, 6700), "パントリー"), ((7280, 6900), "トイレ"), ((2730, -1100), "ウッドデッキ")):
        s.text(p, t, 2.8, "c")
    for p, t in (((3000, 200), "FL±0"), ((7280, 2130), "FL-180"), ((7280, 400), "FL-200"), ((2730, -1350), "FL-50"), ((2900, 1700), "ソファ"), ((4900, 1450), "食卓"),
                 ((3950, 3550), "アイランドキッチン"), ((3950, 5120), "背面カウンター"), ((11650, 2230), "ベッド"), ((11000, 7780), "机"), ((4965, 7730), "冷蔵庫")):
        s.text(p, t, 1.8, "c")
    grid(s, 9300, -1150)
    s.dims(X, 9100), s.dims(Y, -900, True)
    s.dims([0, 1820, 4550, 6370], 8840), s.dims([0, 545, 1275], 8580, size=1.6)
    s.dims([1820, 2820, 3550, 4550], 8580, size=1.7), s.dims([6370, 7100, 7460, 8190], 8580, size=1.6), s.dims([8190, 9620, 11310, 12740], 8580)
    s.dims([0, 975, 4485, 5070, 5850, 6370], -2150), s.dims([8190, 9620, 11310, 12740], -400), s.dims([6370, 8190], -900)
    s.dims([0, 3860, 4640, 5460], -520, True, 1.8)
    s.dims([0, 1885, 2665, 5460, 6435, 7215, 8190], 13150, True, 1.8), s.dims([0, 4550, 5460, 6370, 8190], 13600, True), s.dims([0, 8190], 14050, True)
    # 間仕切りの開口の位置
    s.dims([0, 1885, 2665], 5830, size=1.6), s.dims([4550, 5295, 6075, 6370], 5830, size=1.5)
    s.dims([8190, 8730, 10380, 10550, 12200, 12740], 4300, size=1.5)
    s.dims([1820, 3185, 4160, 4940, 5460], 6620, True, 1.5), s.dims([1820, 3705, 4485, 5550, 6280], 7760, True, 1.5)
    s.dims([5460, 6500, 7150, 8190], 2800, True, 1.5), s.dims([6370, 6890, 7670, 8190], 6150, size=1.5), s.dims([6370, 6810, 7750, 8190], 1300, size=1.5)
    s.dims([-600, -300, 0], 8350, True, 1.5)
    s.at(0, 0)
    for i, t in enumerate(["・寸法は壁の芯と、壁に開ける穴の端", "・窓は高さに関わらずすべて表す", "・A-A' は断面図の位置", "・家具は工事に含まない（A-08）"]):
        s.text((18200, 5200 - i * 230), t, 2.0)
    s.at(80, 82)
    for y, t in ((-2550, "A"), (8330, "A'")):
        s.text((2760, y), t, 3.2)
    s.line((2730, -2550), (2730, -2300), "外形"), s.line((2730, 8480), (2730, 8300), "外形")
    north(s, 390, 262)
    s.save()


def sash(s, x0, y0, x1, y1, kind):
    """立面に建具を描く。"""
    s.rect(x0, y0, x1, y1, "建具", 1.0 if kind != "door" else 0.9)
    if kind == "door":
        return
    n = {"slide4": 4, "slide2": 2}.get(kind, 1)
    w = (x1 - x0 - 80) / n
    for i in range(n):
        s.rect(x0 + 40 + w * i, y0 + 40, x0 + 40 + w * (i + 1), y1 - 40, "建具")
    if kind == "case":
        s.line((x0 + 40, y0 + 40), (x1 - 40, (y0 + y1) / 2), "隠れ線"), s.line((x0 + 40, y1 - 40), (x1 - 40, (y0 + y1) / 2), "隠れ線")


def eave_view(s, south):
    f = (lambda x: x) if south else (lambda x: X[3] - x)
    R = lambda a, y0, b, y1, *r: s.rect(min(f(a), f(b)), y0, max(f(a), f(b)), y1, *r)
    tip = EAVE - EAVE_OUT * SLOPE
    R(-VERGE_OUT, tip - ROOF_T, X[3] + VERGE_OUT, RIDGE, "外形")
    s.line((f(-VERGE_OUT), tip), (f(X[3] + VERGE_OUT), tip))
    x = -VERGE_OUT + 455
    while x < X[3] + VERGE_OUT:
        s.line((f(x), tip), (f(x), RIDGE), "家具")
        x += 455
    R(-OUTER, 0, X[3] + OUTER, tip - ROOF_T, "外形")
    s.line((f(-OUTER), 400), (f(X[3] + OUTER), 400))
    for x in (-50, X[3] + 50):
        R(x - 30, 0, x + 30, tip - ROOF_T)
    if south:
        s.rect(X[1] + OUTER, PORCH, X[2] - OUTER, tip - ROOF_T, "外形", 0.9)
        for x in range(X[1] + OUTER + 105, X[2] - OUTER, 105):
            s.line((x, PORCH), (x, tip - ROOF_T), "家具")
        s.rect(X[1], 175, X[2], PORCH, "外形", 1.0), s.rect(X[1], 0, X[2], 175, "外形", 1.0)
        s.rect(DECK[0], 0, DECK[2], DECK_H, "外形", 1.0), s.line((DECK[0], DECK_H - 30), (DECK[2], DECK_H - 30))
    for m, (cx, cy), way, w, h, sill, kind in OPENINGS:
        if m[0] == "A" and way == "h" and (cy < 5000) == south:
            z = GL_FL + sill
            sash(s, f(cx) - w / 2, z, f(cx) + w / 2, z + h, "door" if m == "AD1" else kind)
            s.text((f(cx), z + h / 2 - 100 if w > 700 and h > 700 else z - 280), m, 1.8, "c")
    s.line((-1500, 0), (X[3] + 1500, 0), "図枠")
    for i, x in enumerate(X):
        s.line((f(x), -500), (f(x), 0), "通り芯"), s.bubble((f(x), -850), f"X{i + 1}")


def gable_view(s, east):
    f = (lambda y: y) if east else (lambda y: -y)
    pts = lambda dz, e: [(f(-e), EAVE - e * SLOPE - dz), (f(RIDGE_Y), RIDGE - dz), (f(Y[3] + e), EAVE - e * SLOPE - dz)]
    top, bot = pts(0, EAVE_OUT), pts(ROOF_T, EAVE_OUT)
    s.poly(top + bot[::-1], "外形")
    z = EAVE + OUTER * -SLOPE - ROOF_T
    s.poly([(f(-OUTER), z), (f(-OUTER), 0), (f(Y[3] + OUTER), 0), (f(Y[3] + OUTER), z)], "外形", False)
    s.line((f(-OUTER), 400), (f(Y[3] + OUTER), 400))
    side = X[3] if east else X[0]
    for m, (cx, cy), way, w, h, sill, kind in OPENINGS:
        if m[0] == "A" and way == "v" and cx == side:
            z = GL_FL + sill
            sash(s, f(cy) - w / 2, z, f(cy) + w / 2, z + h, kind)
            s.text((f(cy), z + h / 2 - 100), m, 1.8, "c")
    if not east:
        s.rect(f(DECK[3]), 0, f(DECK[1]), DECK_H)
    s.line((f(-2300), 0), (f(Y[3] + 1500), 0), "図枠")
    for i, y in enumerate(Y):
        s.line((f(y), -500), (f(y), 0), "通り芯"), s.bubble((f(y), -850), f"Y{i + 1}")


def a04():
    s = Sheet(OUT, "A-04", "立面図", 100, PROJECT)
    tip = EAVE - EAVE_OUT * SLOPE
    for ox, oy, name, draw, arg, a, b in ((40, 185, "南立面図", eave_view, True, -1700, 14300), (225, 185, "北立面図", eave_view, False, -1700, 14300),
                                          (62, 70, "東立面図", gable_view, True, -2600, 9900), (330, 70, "西立面図", gable_view, False, -9900, 2600)):
        s.at(ox, oy)
        draw(s, arg)
        s.dims([0, GL_FL, EAVE, RIDGE], b, True, 1.8)
        s.dims([0, tip - ROOF_T, tip], b - 700, True, 1.6)
        for z, t in ((0, "GL"), (GL_FL, "FL"), (EAVE, "軒高"), (RIDGE, "棟高")):
            s.text((b + 300, z - 80), t, 2.0)
        if draw is gable_view:
            g = 1 if arg else -1
            s.dims([g * -EAVE_OUT, 0], 2500, size=1.8), s.dims([g * Y[3], g * (Y[3] + EAVE_OUT)], 2500, size=1.8)
            cx = g * 1500
            s.line((cx, 5050), (cx + g * 1000, 5450)), s.line((cx, 5050), (cx + g * 1000, 5050)), s.line((cx + g * 1000, 5050), (cx + g * 1000, 5450))
            s.text((cx + g * 500, 4800), "10", 1.8, "c"), s.text((cx + g * 1200, 5150), "4", 1.8, "c")
        else:
            s.dims([-VERGE_OUT, 0], 5350, size=1.8), s.dims([X[3], X[3] + VERGE_OUT], 5350, size=1.8)
        s.title(ox + 35 if draw is eave_view else (ox + 25 if arg else ox - 55), oy - 20, name)
    s.at(0, 0)
    s.text((2500, 27500), "・高さは GL から", 2.2), s.text((2500, 27050), "・軒高は壁の芯での屋根仕上げ面", 2.2), s.text((2500, 26600), "・仕上げは A-01", 2.2)
    s.save()


def a05():
    s = Sheet(OUT, "A-05", "断面図", 50, PROJECT)
    s.at(120, 120)
    top = [(-EAVE_OUT, EAVE - EAVE_OUT * SLOPE), (RIDGE_Y, RIDGE), (Y[3] + EAVE_OUT, EAVE - EAVE_OUT * SLOPE)]
    s.poly(top + [(y, z - ROOF_T) for y, z in top[::-1]], "壁", True, 0.8)
    under = lambda y: EAVE + (y if y < RIDGE_Y else Y[3] - y) * SLOPE - ROOF_T
    head = GL_FL + 2200
    s.poly([(-OUTER, head), (INNER, head), (INNER, under(INNER)), (-OUTER, under(-OUTER))], "壁", True, 0.8)
    s.rect(-OUTER, 0, INNER, GL_FL, "壁", 0.8)
    s.poly([(8190 - INNER, 0), (8190 + OUTER, 0), (8190 + OUTER, under(8285)), (8190 - INNER, under(8125))], "壁", True, 0.8)
    s.rect(5460 - INNER, GL_FL, 5460 + INNER, GL_FL + CH_LDK, "壁", 0.8)
    s.rect(INNER, GL_FL - 100, 8190 - INNER, GL_FL, "壁", 0.8)
    s.rect(INNER, GL_FL + CH_LDK, 5460 - INNER, GL_FL + CH_LDK + 60, "壁", 0.8)
    s.rect(5460 + INNER, GL_FL + CH, 8190 - INNER, GL_FL + CH + 60, "壁", 0.8)
    s.line((-15, GL_FL), (-15, head), "建具"), s.line((15, GL_FL), (15, head), "建具")
    sash(s, 4250 - 390, GL_FL + 1030, 4250 + 390, head, "case")
    s.line((INNER, GL_FL + 60), (5460 - INNER, GL_FL + 60)), s.line((5460 + INNER, GL_FL + 60), (8190 - INNER, GL_FL + 60))
    s.rect(DECK[1], DECK_H - 30, DECK[3], DECK_H, "外形")
    for y in (DECK[1] + 60, -900):
        s.rect(y, 0, y + 90, DECK_H - 30)
    s.line((-2600, 0), (9800, 0), "図枠")
    for i, y in ((0, 0), (2, 5460), (3, 8190)):
        s.line((y, -900), (y, 5600), "通り芯"), s.bubble((y, -1100), f"Y{i + 1}")
    s.dims([0, 5460, 8190], -700), s.dims([-EAVE_OUT, 0], 2450), s.dims([8190, 8190 + EAVE_OUT], 2450)
    s.dims([DECK[1], DECK[3]], -300)
    s.dims([0, GL_FL, EAVE, RIDGE], 10100, True), s.dims([0, RIDGE], 10600, True)
    s.dims([GL_FL, GL_FL + 2200], 500, True), s.dims([GL_FL, GL_FL + CH_LDK], 1500, True), s.dims([GL_FL, GL_FL + CH], 6500, True), s.dims([0, DECK_H], -2300, True)
    s.dims([GL_FL, GL_FL + 1030, head], 3500, True)
    for z, t in ((0, "GL±0"), (GL_FL, "FL（GL+550）"), (EAVE, "軒高（GL+3,400）"), (RIDGE, f"棟高（GL+{RIDGE:,.0f}）")):
        s.level(9200, 10800, z, t)
    for p, t in (((2700, 1700), "LDK"), ((7300, 1700), "洗面室"), ((2730, 3700), "小屋裏"), ((-1000, 620), "ウッドデッキ")):
        s.text(p, t, 2.8, "c")
    s.text((2700, 1450), "天井高 2,500", 2.0, "c"), s.text((7300, 1450), "天井高 2,400", 2.0, "c")
    s.title(150, 82, "A-A' 断面図（西を見る）")
    s.at(0, 0)
    for i, t in enumerate(["・屋根の厚さは鉛直方向に 200（仕上げ面から軒裏まで）", "・ポーチの天井は GL+2,900 の水平、ポーチ前面の垂れ壁の下端も同じ", "・床下と小屋裏の構造は省略"]):
        s.text((14000, 4000 - i * 260), t, 2.2)
    s.save()


def a06():
    s = Sheet(OUT, "A-06", "LDK展開図", 50, PROJECT)
    xw, yw = (INNER, 6370 - INNER), (INNER, 5460 - INNER)
    views = [("A 面（北を見る）", 35, 175, xw, 1, "h", 5460), ("B 面（東を見る）", 235, 175, yw, -1, "v", 6370),
             ("C 面（南を見る）", 35, 60, xw, -1, "h", 0), ("D 面（西を見る）", 235, 60, yw, 1, "v", 0)]
    for name, ox, oy, (a, b), sign, way, at in views:
        s.at(ox, oy)
        u = (lambda v: v - a) if sign > 0 else (lambda v: b - v)
        W = b - a
        s.rect(0, 0, W, CH_LDK, "壁")
        s.line((0, 60), (W, 60))
        cuts = [0, W]
        for m, (cx, cy), wy, w, h, sill, kind in OPENINGS:
            c, k = (cx, cy) if way == "h" else (cy, cx)
            if wy != way or k != at or not a < c < b:
                continue
            m_ = u(c)
            if m[0] == "A":
                sash(s, m_ - w / 2, sill, m_ + w / 2, sill + h, kind)
            else:
                s.rect(m_ - w / 2 - 25, 0, m_ + w / 2 + 25, h + 25, "建具", 1.0), s.rect(m_ - w / 2, 0, m_ + w / 2, h, "建具")
                if m == "WD1":
                    s.rect(m_ - w / 2 + 110, 110, m_ + w / 2 - 110, h - 110, "建具")
            s.text((m_, sill + h / 2), m, 2.0, "c")
            cuts += [m_ - w / 2, m_ + w / 2]
            if sill:
                s.dims([0, sill, sill + h, CH_LDK], m_ + w / 2 + 250, True, 1.8)
        s.dims(cuts, -350, size=1.8), s.dims([0, W], -650), s.dims([0, CH_LDK], -650 if name[0] == "A" else -300, True)
        if name[0] == "A":
            x0 = u(2750)
            s.rect(x0, 0, x0 + 2400, 850, "外形", 1.0), s.line((x0, 820), (x0 + 2400, 820)), s.line((x0, 80), (x0 + 2400, 80))
            for i in range(1, 4):
                s.line((x0 + 600 * i, 80), (x0 + 600 * i, 820))
            s.rect(u(4650) - 450, 1700, u(4650) + 450, 2500, "外形", 1.0)
            s.rect(x0, 1450, x0 + 1300, 1480, "外形", 1.0)
            s.text((x0 + 600, 400), "背面カウンター", 1.8, "c"), s.text((u(4650), 2050), "レンジフード", 1.8, "c"), s.text((x0 + 650, 1340), "木の棚 奥行 250・厚さ 30", 1.8, "c")
            s.text((u(4650), 900), "IH", 1.8, "c"), s.text((x0 + 650, 1080), "白タイル 100×100", 1.8, "c")
            s.dims([0, 850, 1450, 1480, CH_LDK], -300, True, 1.6)
            s.dims([u(4650) - 450, u(4650) + 450], 1600, size=1.6), s.dims([x0, x0 + 1300], 1660, size=1.6)
            s.dims([1700, 2500], u(4650) + 600, True, 1.6), s.dims([0, x0, x0 + 2400], -150, size=1.6)
        if name[0] == "D":
            s.rect(u(850), 0, u(2650), 450, "家具", 1.0), s.text((u(1750), 200), "TVボード", 1.8, "c")
            s.rect(u(1750) - 720, 600, u(1750) + 720, 1420, "家具"), s.text((u(1750), 980), "テレビ 65型（壁掛け）", 1.8, "c")
            s.rect(u(2850) - 35, 190, u(2850) + 35, 310), s.text((u(2850) + 60, 215), "コンセント", 1.6)
            s.dims([0, u(2850)], 2150, size=1.6)
        if name[0] == "B":
            s.rect(u(1500) - 35, 190, u(1500) + 35, 310), s.text((u(1500) + 60, 215), "コンセント", 1.6)
            s.rect(u(3900) - 35, 1140, u(3900) + 35, 1260), s.text((u(3900) + 60, 1165), "スイッチ", 1.6)
            s.dims([u(3900), u(1500)], 1500, size=1.6), s.dims([0, 1200], u(3900) + 850, True, 1.6), s.dims([0, 250], u(1500) + 900, True, 1.4)
        s.title(ox + 45, oy - 20, name)
    s.at(0, 0)
    s.text((900, 1450), "・幅は壁の仕上げ面どうしの寸法。高さは FL から。巾木は高さ 60・厚さ 9。コンセントは中心の高さ 250、スイッチは中心の高さ 1,200", 2.2)
    s.save()


def a07():
    s = Sheet(OUT, "A-07", "天井伏図・照明", 50, PROJECT)
    s.at(60, 60)
    draw_walls(s, 0.9)
    for o in OPENINGS:
        draw_opening(s, o, False)
    for m, (x, y) in LIGHTS:
        r = {"DL1": 50, "DL2": 50, "PD1": 150, "PD2": 100, "CL1": 250}[m]
        s.circle((x, y), r, "照明")
        s.line((x - r * 1.5, y), (x + r * 1.5, y), "照明"), s.line((x, y - r * 1.5), (x, y + r * 1.5), "照明")
        s.text((x + r + 50, y + 60), m, 1.9)
    for p, t in (((2150, 2000), "LDK CH=2,500"), ((9000, 2200), "主寝室 CH=2,400"), ((9100, 7300), "洋室 CH=2,400"), ((7280, 4600), "廊下 CH=2,400"), ((7280, 2150), "玄関 CH=2,400"),
                 ((910, 6300), "浴室 CH=2,200"), ((3185, 6300), "洗面室 CH=2,400"), ((5460, 6300), "パントリー 2,400"), ((7280, 6800), "トイレ 2,400"), ((7280, 400), "ポーチ GL+2,900"), ((10465, 4950), "収納 CH=2,400")):
        s.text(p, t, 2.0, "c")
    grid(s, 8800, -750)
    s.dims(X, 8620), s.dims(Y, -550, True)
    s.table(335, 283, [11, 27, 13, 12, 9], [["記号", "種類", "明るさ", "色温度", "数"]] + [
        [m, k, l, "2,700K", str(sum(q[0] == m for q in LIGHTS))] for m, k, l in
        (("DL1", "埋込 φ100", "540 lm"), ("DL2", "埋込 φ100 防湿", "540 lm"), ("PD1", "ペンダント φ300", "810 lm"), ("PD2", "ペンダント φ200", "540 lm"), ("CL1", "天井直付け φ500", "3,200 lm"))], 6, 1.9)
    s.text((335 * 50, 241.5 * 50), "照明の位置（X1・Y1 からの芯）", 2.4)
    s.table(335, 239, [14, 29, 29], [["記号", "X", "Y"]] + [[m, f"{x:,}", f"{y:,}"] for m, (x, y) in LIGHTS], 6, 2.1)
    s.text((335 * 50, 89 * 50), "・吊り下げの下端 PD1: FL+1,450", 2.0), s.text((335 * 50, 84 * 50), "・吊り下げの下端 PD2: FL+1,700", 2.0)
    s.save()


def a08():
    s = Sheet(OUT, "A-08", "家具・設備の配置表", 1, PROJECT)
    s.title(18, 277, "家具（工事に含まない）")
    note = {"TVボード": "LDK 西の壁付け、オーク", "ローテーブル": "LDK、オーク", "ソファ": "LDK、西向き、灰色の布張り", "ダイニングテーブル": "LDK、オーク", "ベッド": "主寝室、枕は東、寝具は白と灰色", "机": "洋室、北の壁付け、オーク"}
    hdr = ["名前", "東西", "南北", "高さ", "中心 X", "中心 Y", "備考"]
    w = [42, 18, 18, 18, 20, 20, 72]
    row = lambda n, p, a, b, h, t: [n, f"{a:,}", f"{b:,}", f"{h:,}", f"{p[0]:,}", f"{p[1]:,}", t]
    s.table(18, 273, w, [hdr] + [row(n, p, a, b, h, note[n]) for n, p, a, b, h in FURNITURE if n in note]
            + [row("椅子", p, 450, 450, 780, "LDK、食卓に向ける、座面の高さ 430") for p in CHAIRS]
            + [row("ラグ", (1750, 1750), 2000, 2400, 10, "LDK、生成り")])
    s.title(18, 185, "設備（工事に含む）")
    s.table(18, 181, w, [hdr] + [
        row("アイランドキッチン", (3950, 3595), 2400, 900, 850, "天板: 灰色の人造大理石 厚さ 30、面材: オーク"),
        row("背面カウンター", (3950, 5170), 2400, 450, 850, "天板: 同上、面材: オーク、IH は中心 X4,650"),
        row("レンジフード", (4650, 5145), 900, 500, 800, "ステンレス、下端 FL+1,700"), row("木の棚", (3400, 5270), 1300, 250, 30, "オーク、下端 FL+1,450"),
        row("洗面台", (3185, 7850), 1200, 550, 800, "白、北の窓の下、面材: 白"), row("洗濯機置き場", (4165, 5845), 640, 640, 60, "防水パン"),
        row("浴槽", (910, 7685), 1620, 810, 550, "白"), row("便器", (7280, 7775), 400, 700, 750, "白"), row("冷蔵庫（別途）", (4965, 7775), 700, 700, 1820, "工事に含まない")])
    s.title(18, 110, "外構")
    s.table(18, 106, w, [hdr, row("株立ちの木", (5300, -2900), 2200, 2200, 3500, "シマトネリコ程度の常緑、幹 3〜4 本"), ["低木（7株）", "600", "600", "600", "200〜4,400", "-4,800", "700 間隔、常緑"],
            row("普通車", (11240, -2710), 1800, 4600, 1500, "工事に含まない"), ["ブロック塀", "—", "—", "1,200", "—", "—", "東・北・西の境界の内側、厚さ 120、灰色"]])
    s.text((235, 270), "・単位 mm。位置は X1・Y1 の交点から、東と北を正とする", 2.4)
    s.text((235, 264), "・高さは FL から（外構は GL から）", 2.4), s.text((235, 258), "・蛇口・家電・食器・本などの小物は指定なし", 2.4)
    s.save()


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for f in (a01, a02, a03, a04, a05, a06, a07, a08):
        f()
    # 1冊にまとめた PDF も作る
    book = pdfium.PdfDocument.new()
    for p in sorted(OUT.glob("A-0*.pdf")):
        book.import_pages(pdfium.PdfDocument(p))
    book.save(OUT / "全図面.pdf")
    print("作成:", len(book), "枚", OUT)
