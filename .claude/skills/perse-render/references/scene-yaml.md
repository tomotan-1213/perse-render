# 見た目のデータ scene.yaml の書き方

寸法データに無い見た目の決めごとを書く。長さは mm。実例は `examples/demo-house/scene.yaml`（平屋）と `examples/demo-hotel/scene.yaml`（7階建て）。

## patterns: 板やタイルの割り付け

仕上げの名前ごとに書く。図面の幅・大きさ・目地に合わせる。

| kind | 使う所 | 項目 |
|---|---|---|
| planks | 床板 | width、length、gap、along（x・y。木目が延びる向き） |
| tiles | 床・壁のタイル、ブロック | width、height、gap、depth（目地のへこみ） |
| boards | 羽目板 | width、gap、depth、along（v は縦張り、u は横張り） |
| deck | デッキの板 | width、gap、thickness |

## opened: 障子・襖の開け具合

`"5F 03 S1*": 0.92` のように、「階 部屋番号 建具の id」と 0（閉）〜1（全開）で書く。`*` が使える。書かなければ閉じている。`same_as` で繰り返す階は形を共有するので、同じ位置の部屋は、ほかの階でも同じ開け具合になる。

## materials: 仕上げの見た目

`building.yaml` の仕上げの名前すべてに要る。戸は `戸 <建具の color>`、サッシは `サッシ <建具の color>` という名前で書く。足りなければ、描画のときに名前の一覧が出て止まる。

| 項目 | 意味 |
|---|---|
| color | 平均の色 `"#rrggbb"`。写真の素材を使っても、平均はこの色になる |
| tex | [Poly Haven](https://polyhaven.com/textures)（CC0）の素材の名前。濃淡と凹凸だけを使う |
| res | 素材の解像度。2k が既定、近くで見る面は 4k |
| size | 素材1枚の実寸（m）。省くと素材の実寸 |
| rotate | true で 90 度回す。木目は、素材の写真で縦なら true、横なら書かない |
| mono・contrast | 素材の色みを捨てる割合（0〜1）、濃淡の強さ（1 が元のまま） |
| rough | つや。0.05 は磨いたガラス、0.4 は半つや、0.9 はつや消し |
| metal・coat・sheen | 金属（1）、上塗りのつや、布の毛羽 |
| var | 板・タイル1枚ごとの明るさの差（0.1 で ±10%） |
| mottle・mottle_scale | 大きなむらの強さ、細かさ |
| grain・trowel | `[大きさ mm, 深さ mm]`。砂目、コテのうねり |
| relief | 素材の凹凸の深さ（mm） |
| bevel | 角の丸み（mm）。見た目だけで、寸法は変わらない |
| joint | 目地の色 |
| world | true で、面の境目を越えて模様をつなげる（道路・土間） |

`@` で始まる名前は、図面に指定の無い細かい部品（取っ手、パッキンなど）。値は `tools/blender/materials.py` の `BASE` にあり、同じ名前を書けば変えられる。

## cameras: 視点

```yaml
LDKの北西から: {at: [780, 4650, 1350], look: [2750, 1000], lens: 22, horizon: 0.6}
```

| 項目 | 意味 |
|---|---|
| at | 目の位置 [x 東, y 北, 高さ]。高さは床（FL）から。`from: GL` を足すと地面から、`storey: 5F` を足すとその階の床から |
| look | 見る先 [x, y]。カメラは常に水平で、縦の線は垂直に写る |
| lens | 焦点距離 mm。室内 20〜24、外観 24〜35、寄り 50 |
| horizon | 目の高さが画面の下から何割に来るか。0.5 が中央、大きいほど床が増える |
| f・focus | 絞り（既定 8）と、ピントの距離 mm（既定は look まで） |

## shots: 1枚ずつの画像

| 項目 | 意味 |
|---|---|
| story | その場面にいる人と、今いない理由。記録の「状況」に残る（[life.md](life.md)） |
| camera | cameras の名前 |
| time | 建設地の日時 `"2026-11-03 10:40"`。太陽の位置を緯度・経度から計算する |
| sky | Poly Haven の空（HDRI）の名前。地面の写らない `puresky` の付く物を使う。省くと一様な空 |
| cloud | 0 は快晴、1 は薄曇り |
| sky_lux | 日没後だけ書く。空の明るさ（lx）。日没 15 分後で 100 前後、夜に近いと 10 |
| lights | true で全部の照明、`[LDK, 廊下]` で部屋を選ぶ、false で消灯。複数階では `[1F, "5F 03 *"]` のように階や客室でも選べる。見えない部屋は点けない方がざらつかない |
| ev | 露出。晴れた外 13〜14、昼の室内 8.5〜9.5、夜の室内 5〜6、夕方の外 5.5〜6.5 |
| white・tint | 白の基準の色温度と、緑〜赤紫の補正 |
| look | 階調。`AgX - Base Contrast`、強めは `AgX - Medium High Contrast` |
| samples_scale | 計算回数の倍率。ざらつく画像だけ増やす。時間もほぼ同じ倍率で延びる。昼の外観は 3 がよい |

`preview:`・`final:` に `width`・`height`・`samples`・`noise` を書くと、試し描き・本番の大きさと計算の量を変えられる。

## props: 小物

```yaml
- {name: 食卓の花器, model: ceramic_vase_02, at: [4900, 1500], rotate: 10, scale: 0.8}
```

- **置く高さは書かない。** `drop`（地面からの高さ。既定は床から 1300）から真下へ下ろし、当たった面に置く。棚の上に置くときは、`drop` を棚より上にする。
- `model` は [Poly Haven の 3D 素材](https://polyhaven.com/models)（CC0）の名前。`objects` は、素材の中の一部だけを使うときの名前。間違えると一覧に無いと出て止まる。
- `flat: true` は寝かせる（本）、`pot: [半径, 高さ]` は鉢に入れる、`kind: cushion` は `size`・`finish`・`lean` でクッションを作る。
- `storey: 5F` を書くと、`drop` はその階の床からの高さになる。
- `kind` には家具と同じ形も使える（`rock` 自然石、`stool` 風呂の腰掛け、`bucket` 桶、`paint` 白線など）。`size: [左右, 奥行, 高さ]`、`finish`、並べるなら `row: {count: 8, step: [1000, 0]}`、地面に埋めるなら `sink`。
- 布・カーテン・かばん・開いた雑誌など、人の気配を作る形は [life.md](life.md)。`shots: [客室]` でその場面だけに、`ats: [[x, y], …]` で何か所にも置ける。
- `moved: {椅子 南東: {by: [70, -190], rotate: 17}}` は、人が引いた椅子など。描くときだけ動かす。

## plants・leaves・ground・neighbors: 庭と周辺

- `plants` は、`building.yaml` にある木・低木の名前ごとに素材を決める。大きさは図面の値に合わせて伸び縮みする。`count` で株を重ねる。
- `leaves` は、葉の色の寄せ方 [色相, 鮮やかさ, 明るさ]。
- `ground` は、芝の下の土、周囲の地面、芝の葉の色、砂利の色。
- `neighbors` は敷地の外。`houses` はこの建物の外側だけを向きと色を変えて並べ、`hedges` は生垣、`trees` は木と遠くの木立ちで、`hills` を書くと木に覆われた丘が遠くを囲む。**実際の周辺ではない**ので、渡すときに伝える。

外部の素材を足すときは、CC0 の物だけにする。取得した素材の一覧は `assets/出典.md` に残る。
