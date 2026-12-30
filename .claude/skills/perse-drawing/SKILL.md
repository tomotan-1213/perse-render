---
name: perse-drawing
description: 建築図面（PDF・DXF）を読み取り、建物の寸法データ building.yaml を作る手順。平面図・立面図・断面図・展開図・建具表・仕上表から寸法を拾い、検算し、仮定と食い違いを一覧にする。「図面を読んで」「寸法を拾って」「building.yaml を作って」「寸法データを直して」「図面が変わった」と言われたときに読む。
---

# 図面から寸法データを作る

## 1. 図面から線と文字を抜き出す

```
.venv/Scripts/python tools/drawing.py projects/<案件>     # Windows
.venv/bin/python tools/drawing.py projects/<案件>         # Linux
```

`work/` に、図面ごとの JSON（線・文字・寸法）、画像、`図面の読み取り.md` ができる。DXF と PDF の両方があれば、寸法の食い違いも出る。元の図面は書き換えない。

## 2. 全部の図面を画像で見る

`work/<図面>.png` を1枚ずつ開き、何がどこに描いてあるかをつかむ。小さい字は拡大して読む。文字の一覧だけで判断しない（扉の開く向き、家具の向きは絵にしか無い）。

## 3. `building.yaml` を書く

書き方は [references/building-yaml.md](references/building-yaml.md)。例は `examples/demo-house/building.yaml`。

- **図面に書かれた数字を使う。** 線の長さを測って得た値や標準的な寸法は、`assumptions` に理由と一緒に書く。
- 値の出どころを `sources` に書く（どの図面か、記載・計算・仮定のどれか）。
- 図面どうしで食い違うときは、勝手に選ばず `conflicts` に両方を書く。
- 仕上げの名前と色は、仕上表・建具表の言葉のまま書く。戸とサッシの `color` も同じ。**色と素材は自動の照合にかからない**ので、ここで必ず表と見比べる。
- `views` に、図面のどこに何の図があるかを書く。無いと照合できない。
- 家具・車・植栽は、図面にあるものだけを書く。無いものは `scene.yaml` の `props` に置く。

例題で練習するときは、`examples/demo-house/make/`（図面を作ったスクリプト）を読まない。図面だけから読み取らないと、照合の意味が無くなる。

## 4. 検算する

`python tools/run.py model projects/<案件>` を動かすと、最初に検算が走る。部屋の重なり・すき間、壁に載っていない建具、名前の抜けが文章で出る。無くなるまで直す。

## 5. 人に見せる

仮定（`assumptions`）と食い違い（`conflicts`）を表にして見せ、決めてもらう。見た目に大きく効くもの（窓の位置、天井の高さ、仕上げの色）を先に聞く。
