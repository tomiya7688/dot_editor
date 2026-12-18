# Python組み込みライブラリ（dot_editor_api）

> 目的: Python 版の編集機能を、他の Python プログラムから `import` して使えるように、公開APIを決めて文書化する。
> 状態: 実装済み（単体で動く。GUIは不要）
> 最終確認日: 2026-12-18
> 関連: [組み込みライブラリの設計](library-embedding.md)（C ABI・Unity・Godot の全体方針）、[CLI契約](../CLI契約.md)、[リリース配布](release-distribution.md)

## 要約

Python 版の作品操作を、1つのモジュール `dot_editor_api` にまとめました。作成・描画・取り消し・保存読込・PNG書出を `Artwork` クラスで行えます。GUI（tkinter）は読み込みません。内部の処理は既存の `PixelCommandAPI` に委譲するため、検証の規則は GUI・CLI と同じです。

この Python 版は、C ABI の共有ライブラリを ctypes で呼ぶ層ではありません。Python 版の実装そのものを import して使います。C ABI 版（#197）とは別の成果物です。

## 使い方

```python
from dot_editor_api import Artwork

art = Artwork.new(16)                 # 16×16 の単一作品（layered=True でレイヤー付き）
art.paint(2, 3, (255, 0, 0, 255))     # RGBA の4つの整数で描く
art.fill(0, 0, (0, 0, 255, 255))      # 同色の連結領域を塗る
art.erase(2, 3)                       # 透明にする
color = art.sample(2, 3)              # 色を取得する
art.undo()                            # 直前の編集を取り消す（redo() で戻す）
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
| 保存 | `art.save(path)` | なし |
| 描画（画像化） | `art.render(display_size=None)` | PIL の RGBA 画像 |
| PNG書出 | `art.export_png(path, export_size=None, *, output_resolution=None, lossy=False, quality=None)` | なし |

## エラー

- 座標が範囲外、色が不正、解像度が上限の外: `ValueError`
- 読めない・壊れた作品、画素数の上限超過: `ValueError`（上限超過は `PixelBudgetExceeded`。`ValueError` の下位）
- 書込の失敗: `OSError`

## 配布

`pyproject.toml` の `py-modules` に `dot_editor_api` を含みます。`tests/test_python_library_api.py` は、`src/` の全モジュールが `py-modules` に載っているかを検査し、載っていなければ失敗します（新しいモジュールの載せ忘れを防ぐため）。

## 範囲外（初版では入れない）

- レイヤーの操作（追加・削除・並び替え）と細部の分割・折りたたみは、`PixelCommandAPI.execute` で扱える。公開APIの対象は、作成・描画・取り消し・保存読込・PNG書出とする。
- 1画素ずつ以外の一括編集（バッチ）は、[バッチAPI](cli-batch.md)の後で決める。
