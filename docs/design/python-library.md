# Python組み込みライブラリ（dot_editor_api）

> 目的: Python 版の編集機能を、他の Python プログラムから `import` して使えるように、公開APIを決めて文書化する。
> 状態: 実装済み（単体で動く。GUIは不要）
> 最終確認日: 2026-12-18
> 関連: [組み込みライブラリの設計](library-embedding.md)（C ABI・Unity・Godot の全体方針）、[CLI契約](../CLI契約.md)、[リリース配布](release-distribution.md)、[バッチAPI](cli-batch.md)（Rust CLI の JSON 形式。Python のバッチは別実装）

## 要約

Python 版の作品操作を、1つのモジュール `dot_editor_api` にまとめました。作成・描画・取り消し・保存読込・PNG書出に加え、レイヤーの操作と、複数の編集を全件成功か全件取消しで行うバッチを `Artwork` クラスで行えます。GUI（tkinter）は読み込みません。内部の処理は既存の `PixelCommandAPI` に委譲するため、検証の規則は GUI・CLI と同じです。

この Python 版は、C ABI の共有ライブラリを ctypes で呼ぶ層ではありません。Python 版の実装そのものを import して使います。C ABI 版（#197）とは別の成果物です。

## 使い方

```python
from dot_editor_api import Artwork

art = Artwork.new(16, layered=True)   # 16×16 のレイヤー付き作品（layered=False で単一作品）
art.paint(2, 3, (255, 0, 0, 255))     # RGBA の4つの整数で描く
art.fill(0, 0, (0, 0, 255, 255))      # 同色の連結領域を塗る
art.erase(2, 3)                       # 透明にする
color = art.sample(2, 3)              # 色を取得する
art.add_layer("線")                   # レイヤーを追加して選ぶ
art.set_layer_visibility(False, "線") # 表示を切る
art.apply_batch([                     # 全件成功か全件取消し。成功時は1回の取り消し単位
    {"op": "paint", "x": 1, "y": 1, "color": [0, 255, 0, 255]},
    {"op": "fill", "x": 0, "y": 0, "color": [0, 0, 255, 255]},
])
art.undo()                            # 直前の編集（バッチ全体を含む）を取り消す（redo() で戻す）
art.save("work.json")                 # 作品JSON v2 を原子的に保存する
art = Artwork.open("work.json")       # 読込（max_pixels で画素数の上限を指定できる）
image = art.render(128)               # PIL の RGBA 画像（任意の拡大サイズ）
art.export_png("work.png", 128)       # PNG 書出（拡張子で形式を選ぶ）
```

## 公開API

| 操作 | 形 | 戻り値 |
| --- | --- | --- |
| 作成 | `Artwork.new(width, height=None, *, layered=False)` | `Artwork` |
| 読込 | `Artwork.open(path, *, max_pixels=...)` | `Artwork` |
| 解像度 | `art.resolution` | `(横, 縦)` |
| 描画 | `art.paint(x, y, color)` | 変化したら `True` |
| 消去 | `art.erase(x, y)` | 変化したら `True` |
| 塗りつぶし | `art.fill(x, y, color)` | 変更した画素数 |
| 取得 | `art.sample(x, y)` | RGBA の組 |
| 取り消し・やり直し | `art.undo()` / `art.redo()` | 戻せたら `True` |
| バッチ | `art.apply_batch(operations)` | 実行した件数 |
| レイヤー一覧 | `art.layer_names()` | 名前の一覧（下層から上層。単一作品は空） |
| レイヤー追加 | `art.add_layer(name)` | `True` |
| レイヤー選択 | `art.select_layer(name)` | 選択が変わったら `True` |
| レイヤー削除 | `art.remove_layer(name=None)` | `True` |
| レイヤー改名 | `art.rename_layer(new_name, name=None)` | `True` |
| レイヤー移動 | `art.move_layer("up" / "down", name=None)` | 順序が変わったら `True` |
| 表示切替 | `art.set_layer_visibility(visible, name=None)` | 表示が変わったら `True` |
| 保存 | `art.save(path)` | なし |
| 描画（画像化） | `art.render(display_size=None)` | PIL の RGBA 画像 |
| PNG書出 | `art.export_png(path, export_size=None, *, output_resolution=None, lossy=False, quality=None)` | なし |

レイヤー系の操作は、レイヤー付き作品でだけ使えます。単一作品で呼ぶと `ValueError` になります。`name` を省略すると選択中のレイヤーを対象にします。

## バッチ（apply_batch）

- 入力は辞書の列です。各辞書は `"op"`（操作名）と、その操作の引数を持ちます。例: `{"op": "paint", "x": 1, "y": 2, "color": [255, 0, 0, 255]}`。
- 使える操作名は `paint`・`erase`・`fill`・`sample`・`discard_detail`・`split`・`split_region`・`collapse`・`set_resolution`・`upscale`・`add_layer`・`select_layer`・`remove_layer`・`rename_layer`・`move_layer`・`set_layer_visibility` です。保存・PNG書出・画像読込・検査は含みません（それぞれ個別のAPIを使います）。
- 件数は 0〜10,000 件（`MAX_BATCH_OPERATIONS`）です。操作名や形の誤りは、1件も実行する前に拒否します。
- 操作は順に実行します。途中で1件でも失敗したら、作品と取り消し履歴を実行前の状態へ戻し、`ValueError` を送出します。
- 成功時は、バッチ全体を1回の取り消し単位として記録します。`undo()` 1回で全件が戻ります。読み取りだけ（`sample`）のバッチは履歴を作りません。
- 戻り値は実行した件数です。

## エラー

- 座標が範囲外、色が不正、解像度が上限の外: `ValueError`
- バッチの件数超過、操作名・形の誤り、途中の操作の失敗: `ValueError`（失敗時は作品が変わらない）
- 単一作品へのレイヤー操作: `ValueError`
- 読めない・壊れた作品、画素数の上限超過: `ValueError`（上限超過は `PixelBudgetExceeded`。`ValueError` の下位）
- 書込の失敗: `OSError`

## 動作の確認範囲

- Python 3.12 の仮想環境で、全テスト（unittest discover）・xvfb 付きの全テスト・ruff を通しています。
- Python 3.10 は、この作業環境では確認できていません（`requires-python = ">=3.10"` のため、3.10 での確認は未決です）。

## 配布

`pyproject.toml` の `py-modules` に `dot_editor_api` を含みます。`tests/test_python_library_api.py` は、`src/` の全モジュールが `py-modules` に載っているかを検査し、載っていなければ失敗します（新しいモジュールの載せ忘れを防ぐため）。

## 範囲外（初版では入れない）

- 細部の分割・折りたたみ（`split`・`collapse` など）は、バッチ操作としては使えますが、単独の公開メソッドはまだ作っていません。
- 画像の読込（`import_image`）と、作品内容の検査（`inspect`）は、この公開APIには含みません。
- バッチのJSON形式（ファイルから読む入口）は、Python では作りません。Rust CLI の [バッチAPI](cli-batch.md) が正本です。
