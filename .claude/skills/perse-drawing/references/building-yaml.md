# 寸法データ building.yaml の書き方

建物の寸法の正本。3D モデルはここから組み立てられる。

## 共通の決まり

- 長さは mm、角度は度。x は東（図面の右）、y は北（図面の上）、z は上。
- 平面の原点は通り芯の左下の交点（例: X1 と Y1）。高さは項目ごとに「GL から」「FL から」を下の表で決めている。
- 平面の位置は、断りが無ければ壁の芯で書く。
- **図面に書かれた数字を使う。** 線の長さを測って得た値は `assumptions` に書く。
- 図面どうしで食い違うときは、勝手に選ばず `conflicts` に両方を書く。

## 項目

```yaml
name: 建物の名前
site:
  latitude: 35.0
  longitude: 137.0
  north: 0                 # 図面の上から真北までの角度。時計回りが正
  boundary: [[x, y], ...]  # 敷地
levels: {FL: 550}          # 1階の床。GL を 0 とする
grid:
  x: {X1: 0, X2: 3640}
  y: {Y1: 0, Y2: 2730}

walls:
  exterior:
    path: [[x, y], ...]    # 外壁の芯。閉じた多角形、左回り。最後に最初の点を繰り返さない。くぼみ（ポーチなど）も形どおりに
    outside: 95            # 芯から外の仕上げ面まで
    inside: 65             # 芯から内の仕上げ面まで
  interior:                # 間仕切り
    - {from: [x, y], to: [x, y], thickness: 130}
  hanging:                 # くぼみの上に下がる垂れ壁（あれば）
    - {from: [x, y], to: [x, y], bottom: 2900}   # bottom は GL から

openings:                  # 壁の穴。1か所に1行（同じ記号でも分ける）
  - id: AW1-1              # 重ならない名前
    mark: AW1              # 建具表の記号
    center: [x, y]         # 壁の芯の上の点
    along: x               # 壁が延びる向き。x か y
    width: 1690
    height: 1170
    sill: 1030             # 穴の下端。その階の FL から（下がった土間なら負）
    kind: sliding          # 下の表
    panels: 2              # sliding の枚数
    color: 黒              # 図面の言葉のまま
    glass: clear           # clear・frosted。ガラスが無ければ書かない
    hinge: north           # 開き戸の吊元の方角（図面の扇形の中心がある側）
    swing: east            # 開き戸が開いていく側の方角
    slide: east            # 引き戸が開くときに動く方角
    note: 備考

rooms:
  - name: LDK
    area: [x0, y0, x1, y1]   # 壁の芯（または段差の線）で囲む長方形
    floor: 0                 # 床の高さ。FL から
    ceiling: 2500            # 天井の高さ。FL から（床が下がっていても FL から）
    finish: {floor: 仕上げ名, base: 仕上げ名, wall: 仕上げ名, ceiling: 仕上げ名}
  - name: ポーチ
    outdoor: true            # 屋根の下の外部。floor と ceiling は同じく FL から
    ...

roof:
  kind: gable              # 切妻。ほかの形は extra.py で作る
  ridge_along: x           # 棟が延びる向き
  eave_height: 3400        # 壁の芯の位置での屋根の仕上げ面。GL から
  slope: 0.4               # 4/10 なら 0.4
  thickness: 200           # 鉛直方向
  eaves: 900               # 壁の芯から軒先まで（水平）
  verges: 450              # 壁の芯からけらばの先まで
  seam: 455                # 金属屋根の働き幅（あれば）
  finish: {top: 仕上げ名, fascia: 仕上げ名, soffit: 仕上げ名}
  gutter: {width: 105, pipe: 60, finish: 仕上げ名}
foundation: {top: 400, finish: 仕上げ名}     # 立ち上がりの上端。GL から
exterior_finish: 仕上げ名                    # 外壁

outdoor:                   # 外構。高さは GL から
  - {name: ウッドデッキ, kind: deck, area: [x0, y0, x1, y1], top: 500, finish: 仕上げ名}
  # kind: deck・slab（段・ポーチの床・土間）・paving（アプローチ・駐車場）・lawn・gravel・road・fence・post・tree・shrub・car
  # post は庇を支える独立した柱。centers: [[x, y], ...]、size: [東西, 南北, 高さ]
  # fence は path: [[x, y], ...]（境界線）, height, thickness, side: inside
  # tree・shrub・car は center: [x, y], size: [東西, 南北, 高さ]。同じ物が並ぶときは centers: [[x, y], ...]

fixtures:                  # 工事に含む設備。center は平面の中心、bottom は FL から
  - {name: 流し台, kind: counter, center: [x, y], size: [東西, 南北, 高さ], bottom: 0, facing: south, room: LDK, finish: {top: 仕上げ名, front: 仕上げ名}, note: 備考}
  # kind: island・counter・hood・shelf・vanity・washer_pan・bathtub・toilet・その他の短い英語
  # 宿の設備: reception（受付。top・front）・bookcase（books: true で本を並べる）・tokonoma・pool（大浴場の浴槽。water: 湯の面が縁の何 mm 下か）・rock_pool（岩風呂）・wash_station（洗い場。seats: 人数）
furniture:                 # 工事に含まない物。書き方は fixtures と同じ
  - {name: ソファ, kind: sofa, center: [x, y], size: [東西, 南北, 高さ], bottom: 0, facing: west, room: LDK, finish: {main: 仕上げ名}, note: 備考}
  # kind: sofa・low_table・dining_table・chair・rug・tv・tv_board・bed・desk・fridge・zaisu（座椅子）・armchair・round_table・nightstand・その他の短い英語

light_types:
  DL1: {kind: downlight, diameter: 100, lumen: 540, kelvin: 2700}   # downlight・pendant・ceiling・lantern（紙の筒の吊り下げ灯。height を省くと直径の半分）
  PD1: {kind: pendant, diameter: 300, lumen: 810, kelvin: 2700, bottom: 1450}   # bottom は FL から
lights:
  - {type: DL1, at: [x, y]}

electrical:
  - {kind: outlet, at: [x, y], face: east, height: 250}   # at は壁の仕上げ面の点、face は部屋の側の方角、height は中心（FL から）
details: {baseboard: [60, 9], casing: [25, 10], window_frame: 40}   # 巾木の高さと厚さ、木枠の見付と壁からの出、サッシ枠の見付

finishes:                  # 仕上げ名と、図面に書かれた言葉
  オークの床: オーク複合フローリング 幅150

views:                     # 図面のどこに何が描かれているか。照合に使う
  - sheet: A-03_平面図     # work/ の JSON の名前
    kind: plan             # plan・elevation・section・interior
    origin: [u, v]         # モデルの原点が、その用紙のどこに当たるか（図面の読み取り.md の u・v）
    u: +x                  # 用紙の右が指すモデルの向き。+x・-x・+y・-y
    v: +y                  # 用紙の上が指すモデルの向き。平面図は +y、立面図などは +z（z の 0 は GL）
    range: [u0, v0, u1, v1]   # この図が占める範囲。寸法線も含める。1枚に1つなら省く
    at: 0                  # 省略可。立面・断面・展開で、見ている面の座標（例: 南の外壁なら y）

sources:                   # 値の出どころ。項目の道筋: {sheet: 図面, how: 記載・計算・仮定, note: 説明}
  walls.exterior.path: {sheet: A-03, how: 記載, note: 通り芯の寸法}
assumptions:               # 図面に無く、仮に決めたこと。必ず人に見せる
  - {item: 何を, value: いくつに, why: 理由}
conflicts:                 # 図面どうしの食い違い
  - {item: 何が, values: それぞれの値と図面}
```

## 建具の kind

| kind | 中身 | 要る項目 |
|---|---|---|
| sliding | 引違いの窓 | panels、glass |
| fixed | はめ殺し | glass |
| casement・awning | 縦すべり出し・すべり出し | glass |
| entrance | 玄関ドア | hinge、swing |
| hinged | 片開き戸 | hinge、swing |
| pocket | 引込み戸 | slide |
| folding | 折れ戸（収納） | |
| bath_fold | 浴室の折れ戸 | |
| curtain | 大きなガラス面（カーテンウォール・連窓） | cols（列の数）、rows（無目の高さ。穴の下端から）、glass |
| auto | 引分け自動ドア | glass |
| double | 両開き戸 | swing |
| elevator | エレベーターの扉 | face（乗り場の側の方角） |
| shoji・fusuma | 障子・襖 | panels、grid（障子の組子 [横, 縦]） |
| open | 戸の無い、枠だけの開口 | |

## 複数階の書き方

`levels`・`walls`・`openings`・`rooms`・`fixtures`・`furniture`・`lights`・`electrical` を階ごとに `storeys` に、屋根を `roofs` に書く。ほかの項目は平屋と同じ。10階まで。

```yaml
units:                     # 客室の型。位置は型の南西の隅から。1回だけ書く
  A:
    size: [7000, 7400]
    walls: [{from: [x, y], to: [x, y], thickness: 130}]     # 型の中の間仕切りだけ。客室の境と廊下の壁は階に書く
    openings: [...]        # rooms・fixtures・furniture・lights も同じ書き方
storeys:                   # 下の階から順に
  - name: 1F
    fl: 300                # この階の床。GL から。階の中の高さは、すべてこの fl から
    exterior_finish: 仕上げ名                 # 階ごとに変わるとき
    walls:
      exterior:            # 棟が離れている階は、多角形を複数書く。重ねない
        - {path: [[x, y], ...], outside: 120, inside: 100, finish: 仕上げ名}   # finish は、この多角形だけ違うとき
      interior: [...]
    openings: [...]        # 2階分の高さの窓は、下の階に1つだけ書く
    rooms:
      - {name: ロビー, area: [...], floor: 0, ceiling: 2700, open: true, finish: {...}}     # 上が吹き抜け。天井を作らない（ceiling は書く）
    columns: [{at: [x, y], size: [600, 600], finish: 仕上げ名}]
    stairs:                # この階から上の階へ上る階段
      - {name: 階段, area: [x0, y0, x1, y1], up: north, kind: return, steps: 24, landing: 1300, gap: 100, turn: east, rail: both, rail_kind: glass, finish: {tread: 仕上げ名, side: 仕上げ名}}
      # kind は straight か return（折り返し）。up は上り始めに進む方角、turn は折り返して移る側、steps は蹴上げの数
  - name: 2F
    fl: 4500
    rooms:
      - {name: 吹き抜け, area: [...], void: true, floor: 0, ceiling: 2600, finish: {wall: 仕上げ名, ceiling: 仕上げ名}}   # 床を作らない。下の階の open と同じ範囲にする
    railings: [{path: [[x, y], [x, y]], height: 1100, kind: glass}]   # kind は glass・bars・wall。wall は thickness と finish も書く
    balconies: [{name: バルコニー, area: [x0, y0, x1, y1], top: 0, thickness: 200, finish: {top: 仕上げ名, side: 仕上げ名}}]   # area は外壁の面から
  - name: 3F
    fl: 8500
    place:                 # 客室の型を置く。as は部屋番号、at は置いた後の南西の隅、mirror は x（東西に裏返す）・y・xy
      - {unit: A, as: "01", at: [0, 0]}
      - {unit: A, as: "02", at: [7000, 0], mirror: x}
  - {name: 4F, fl: 11800, same_as: 3F}        # 3階と同じ。違う項目だけ書き足すと、その項目が丸ごと置き換わる
roofs:                     # 何枚でも。storey は、その屋根が載る階
  - {name: 本館, storey: 7F, kind: flat, area: [x0, y0, x1, y1], top: 25100, parapet: 800, thickness: 200, finish: {top: 仕上げ名, coping: 仕上げ名}}
```

屋根の `area` は外壁の芯で囲む長方形（陸屋根だけ、直角の多角形も可）。`kind` ごとに要る項目は次のとおり。

| kind | 形 | 要る項目（ほかに finish の top・fascia・soffit） |
|---|---|---|
| gable | 切妻 | eave_height、slope、thickness、ridge_along、eaves、verges |
| hip | 寄棟 | eave_height、slope、thickness、eaves |
| irimoya | 入母屋 | eave_height、slope、thickness、eaves、ridge_along、gable: {inset: 外壁の芯から破風の壁まで, verge: 破風の出} |
| shed | 片流れ・下屋・庇 | eave_height（低い側の芯の位置）、slope、thickness、high（高い側の方角）、eaves、verges |
| flat | 陸屋根 | top（仕上げ面。GL から）、parapet（笠木の上端まで）、thickness |

瓦は `tile: [幅, 長さ]`、金属の立てはぜは `seam: 働き幅`。上の階や隣の屋根に当たる所は自動で切り取る。

`views` の平面図・天井伏図には `storey: 1F`、基準階の図には `storey: [3F, 4F]` を書く。配置図は `kind: site`。
