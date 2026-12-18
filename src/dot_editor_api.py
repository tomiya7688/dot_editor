"""Python組み込み向けの公開API。作品の作成・描画・取り消し・保存読込・PNG書出を1つのクラスにまとめる。

GUI（tkinter）には依存しない。内部の処理は PixelCommandAPI に委譲し、検証の規則を重複させない。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from PIL import Image

from canvas_limits import DEFAULT_MAX_PIXELS
from pixel_commands import PixelCommandAPI
from pixel_layers import LayeredPixelCanvas
from resolution_field import resolution

__all__ = ["DEFAULT_MAX_PIXELS", "MAX_BATCH_OPERATIONS", "Artwork"]

Color = tuple[int, int, int, int]
# 1回のバッチで受け付ける操作の件数の上限（docs/design/python-library.md の値）。
MAX_BATCH_OPERATIONS = 10000
# バッチで実行できる編集と取得の操作名。保存・画像読込・検査はファイルや別の入口を使うため含めない。
BATCH_OPERATION_NAMES = frozenset(
    {
        "set_resolution",
        "upscale",
        "split",
        "split_region",
        "collapse",
        "paint",
        "erase",
        "fill",
        "sample",
        "discard_detail",
        "add_layer",
        "select_layer",
        "remove_layer",
        "rename_layer",
        "move_layer",
        "set_layer_visibility",
    }
)


# {
#   責務: [Artwork: 他のPythonプログラムから使う作品1点を表す公開API]
#   フィールド: [
#     _api: 作品操作を委譲する PixelCommandAPI（検証と処理の正本）
#   ]
#   補足: [作成は Artwork.new、読込は Artwork.open を使う。GUIには依存しない]
# }
class Artwork:
    """Public library handle for one pixel artwork (single or layered)."""

    # {
    #   責務: [__init__: 共有の作品操作APIから公開Artworkを作る]
    #   処理: [受け取ったAPIを保持する。通常は new または open を使う]
    #   引数: [api: 作品操作を行う PixelCommandAPI]
    #   戻り値: [なし。作品を操作できる Artwork になる]
    # }
    def __init__(self, api: PixelCommandAPI) -> None:
        self._api = api

    # {
    #   責務: [new: 指定解像度の空の作品を作る]
    #   処理: [解像度を検証して、単一画素の作品またはレイヤー付き作品を作る]
    #   引数: [
    #     width: 横解像度,
    #     height: 縦解像度。省略時は横解像度と同じ,
    #     layered: レイヤー付き作品にするか（既定は単一の作品）
    #   ]
    #   戻り値: [新規作品の Artwork]
    #   エラー: [ValueError（解像度が上限の外または不正）]
    # }
    @classmethod
    def new(cls, width: int = 16, height: int | None = None, *, layered: bool = False) -> Artwork:
        return cls(PixelCommandAPI.new(width, height, layered=layered))

    # {
    #   責務: [open: 保存済みの作品JSONを読み込む]
    #   処理: [厳密な読込処理で作品を復元し、画素数の上限を判定する]
    #   引数: [
    #     path: 作品JSONファイルのパス,
    #     max_pixels: 保持している全レイヤーの画素数の合計の上限（画素数）
    #   ]
    #   戻り値: [読み込んだ作品の Artwork]
    #   エラー: [ValueError（読めない・壊れている。上限超過も含む）]
    # }
    @classmethod
    def open(cls, path: str | Path, *, max_pixels: int = DEFAULT_MAX_PIXELS) -> Artwork:
        return cls(PixelCommandAPI.load(path, max_pixels=max_pixels))

    # {
    #   責務: [resolution: 作品の論理解像度を返す]
    #   処理: [委譲先の現在解像度をそのまま返す]
    #   引数: []
    #   戻り値: [(横解像度, 縦解像度) の組]
    # }
    @property
    def resolution(self) -> tuple[int, int]:
        return self._api.resolution

    # {
    #   責務: [paint: 1画素を指定色で描く]
    #   処理: [座標と色を検証し、選択中の画素へ描画する]
    #   引数: [x: 横座標, y: 縦座標, color: RGBA色の4つの整数]
    #   戻り値: [画素が変わった場合はTrue、変わらなければFalse]
    #   エラー: [ValueError（座標が範囲外、または色が不正）]
    # }
    def paint(self, x: int, y: int, color: Sequence[int]) -> bool:
        return self._api.paint(x, y, color)

    # {
    #   責務: [erase: 1画素を透明にする]
    #   処理: [座標を検証し、透明色で描画する]
    #   引数: [x: 横座標, y: 縦座標]
    #   戻り値: [画素が変わった場合はTrue、変わらなければFalse]
    #   エラー: [ValueError（座標が範囲外）]
    # }
    def erase(self, x: int, y: int) -> bool:
        return self._api.erase(x, y)

    # {
    #   責務: [fill: 起点と同じ色の連結領域を指定色で塗る]
    #   処理: [座標と色を検証し、連結領域を塗りつぶす]
    #   引数: [x: 起点の横座標, y: 起点の縦座標, color: RGBA色の4つの整数]
    #   戻り値: [変更した画素数]
    #   エラー: [ValueError（座標が範囲外、または色が不正）]
    # }
    def fill(self, x: int, y: int, color: Sequence[int]) -> int:
        return self._api.fill(x, y, color)

    # {
    #   責務: [sample: 1画素の色を取得する]
    #   処理: [座標を検証し、選択中の画素の色を返す]
    #   引数: [x: 横座標, y: 縦座標]
    #   戻り値: [RGBA色の4つの整数の組]
    #   エラー: [ValueError（座標が範囲外）]
    # }
    def sample(self, x: int, y: int) -> Color:
        return self._api.sample(x, y)

    # {
    #   責務: [undo: 直前の編集を取り消す]
    #   処理: [作品の履歴から1段階戻す。履歴がなければ何もしない]
    #   引数: []
    #   戻り値: [戻せた場合はTrue、履歴がなければFalse]
    # }
    def undo(self) -> bool:
        return self._api.canvas.undo()

    # {
    #   責務: [redo: 取り消した編集を再適用する]
    #   処理: [作品の履歴から1段階進める。取り消しがなければ何もしない]
    #   引数: []
    #   戻り値: [再適用できた場合はTrue、なければFalse]
    # }
    def redo(self) -> bool:
        return self._api.canvas.redo()

    # {
    #   責務: [save: 作品を作品JSONファイルへ原子的に保存する]
    #   処理: [一時ファイルへ書いてから置き換える（既存の保存処理へ委譲する）]
    #   引数: [path: 保存先のパス]
    #   戻り値: [なし。失敗時は例外になる]
    #   エラー: [OSError（書込の失敗）]
    # }
    def save(self, path: str | Path) -> None:
        self._api.save(path)

    # {
    #   責務: [render: 作品を表示用のRGBA画像にする]
    #   処理: [レイヤー付きは表示中の層を合成し、単一は保持細部を含む画像を作る。指定時は最近傍で拡大する]
    #   引数: [display_size: 任意の正方形サイズ、または (横, 縦) の組。省略時は論理解像度]
    #   戻り値: [RGBA の PIL 画像]
    #   エラー: [ValueError（出力寸法が不正）]
    # }
    def render(self, display_size: int | tuple[int, int] | None = None) -> Image.Image:
        canvas = self._api.canvas
        image = canvas.composite() if isinstance(canvas, LayeredPixelCanvas) else canvas.render()
        if display_size is None:
            return image
        target = (
            resolution(*display_size)
            if isinstance(display_size, tuple)
            else resolution(display_size)
        )
        return image.resize(target, Image.Resampling.NEAREST)

    # {
    #   責務: [export_png: 作品を画像ファイルへ書き出す（拡張子で形式を選ぶ。既定はPNG）]
    #   処理: [出力寸法の指定を検証し、既存の画像出力へ委譲する]
    #   引数: [
    #     path: 保存先のパス,
    #     export_size: 任意の正方形の出力サイズ（論理解像度以上）,
    #     output_resolution: 任意の横幅・縦幅の出力寸法,
    #     lossy: 非可逆WebPにするか,
    #     quality: 非可逆WebPの品質（1から100）
    #   ]
    #   戻り値: [なし。失敗時は例外になる]
    #   エラー: [ValueError（出力寸法の指定が重複・不正）、OSError（書込の失敗）]
    # }
    def export_png(
        self,
        path: str | Path,
        export_size: int | None = None,
        *,
        output_resolution: tuple[int, int] | None = None,
        lossy: bool = False,
        quality: int | None = None,
    ) -> None:
        self._api.export_png(
            path,
            export_size,
            output_resolution=output_resolution,
            lossy=lossy,
            quality=quality,
        )

    # {
    #   責務: [layer_names: レイヤー付き作品のレイヤー名を合成順（下から上）に返す]
    #   処理: [レイヤー付きなら辞書の挿入順を一覧にし、単一作品なら空の一覧を返す]
    #   引数: []
    #   戻り値: [レイヤー名の一覧。単一作品は空]
    # }
    def layer_names(self) -> list[str]:
        canvas = self._api.canvas
        if not isinstance(canvas, LayeredPixelCanvas):
            return []
        return list(canvas.layers)

    # {
    #   責務: [add_layer: 新しい空のレイヤーを最上層へ追加して選択する]
    #   処理: [レイヤー操作を共有APIへ委譲する（単一作品では拒否される）]
    #   引数: [name: 新しいレイヤー名]
    #   戻り値: [追加できた場合はTrue]
    #   エラー: [ValueError（単一作品、名前の誤り、上限超過）]
    # }
    def add_layer(self, name: str) -> bool:
        return self._api.add_layer(name)

    # {
    #   責務: [select_layer: 編集対象のレイヤーを選ぶ]
    #   処理: [レイヤー操作を共有APIへ委譲する]
    #   引数: [name: 選択するレイヤー名]
    #   戻り値: [選択が変わった場合はTrue]
    #   エラー: [ValueError（単一作品、存在しないレイヤー名）]
    # }
    def select_layer(self, name: str) -> bool:
        return self._api.select_layer(name)

    # {
    #   責務: [remove_layer: レイヤーを削除する]
    #   処理: [レイヤー操作を共有APIへ委譲する（最後の1層は残す等の判定は共有APIに従う）]
    #   引数: [name: 削除するレイヤー名。省略時は選択中のレイヤー]
    #   戻り値: [削除できた場合はTrue]
    #   エラー: [ValueError（単一作品、存在しないレイヤー名、削除できない状態）]
    # }
    def remove_layer(self, name: str | None = None) -> bool:
        return self._api.remove_layer(name)

    # {
    #   責務: [rename_layer: レイヤー名を変える]
    #   処理: [レイヤー操作を共有APIへ委譲する]
    #   引数: [new_name: 新しい名前, name: 対象のレイヤー名。省略時は選択中のレイヤー]
    #   戻り値: [改名できた場合はTrue]
    #   エラー: [ValueError（単一作品、名前の誤り・重複）]
    # }
    def rename_layer(self, new_name: str, name: str | None = None) -> bool:
        return self._api.rename_layer(new_name, name)

    # {
    #   責務: [move_layer: レイヤーを上または下へ1段動かす]
    #   処理: [レイヤー操作を共有APIへ委譲する]
    #   引数: [direction: "up"（上層側）または "down"（下層側）, name: 対象のレイヤー名。省略時は選択中]
    #   戻り値: [順序が変わった場合はTrue]
    #   エラー: [ValueError（単一作品、方向の誤り、存在しないレイヤー名）]
    # }
    def move_layer(self, direction: str, name: str | None = None) -> bool:
        return self._api.move_layer(direction, name)

    # {
    #   責務: [set_layer_visibility: レイヤーの表示・非表示を切り替える]
    #   処理: [レイヤー操作を共有APIへ委譲する]
    #   引数: [visible: 表示するか, name: 対象のレイヤー名。省略時は選択中]
    #   戻り値: [表示状態が変わった場合はTrue]
    #   エラー: [ValueError（単一作品、存在しないレイヤー名）]
    # }
    def set_layer_visibility(self, visible: bool, name: str | None = None) -> bool:
        return self._api.set_layer_visibility(visible, name)

    # {
    #   責務: [apply_batch: 複数の編集操作を全件成功か全件取消しで実行し、成功時は1回の取り消し単位として記録する]
    #   処理: [
    #     1: 件数・列の形・操作名を実行前に検証する,
    #     2: 作品の現在状態と履歴を控え、操作を順に実行する,
    #     3: 途中で失敗したら控えた状態と履歴へ戻して例外を送出する,
    #     4: 全件成功なら履歴を控えた時点へ戻し、編集前の状態を1件分として記録する
    #   ]
    #   引数: [operations: 操作の辞書の列。各辞書は "op"（操作名）と、その操作の引数を持つ]
    #   戻り値: [実行した操作の件数]
    #   エラー: [ValueError（件数・形・操作名の誤り、または操作の失敗。失敗時は作品と履歴が変わらない）]
    # }
    def apply_batch(self, operations: Sequence[Mapping[str, Any]]) -> int:
        plan = self._plan_batch(operations)
        canvas = self._api.canvas
        # 失敗時に戻せるよう、編集前の状態と履歴を控える。
        before = canvas._state()
        restore = (
            canvas._restore if isinstance(canvas, LayeredPixelCanvas) else canvas._restore_state
        )
        saved_history = list(canvas._history)
        saved_future = list(canvas._future)
        changed = False
        try:
            for name, params in plan:
                result = self._api.execute(name, **params)
                changed = changed or (name != "sample" and bool(result))
        except Exception as error:
            restore(before)
            canvas._history[:] = saved_history
            canvas._future[:] = saved_future
            if isinstance(error, TypeError):
                raise ValueError(f"invalid batch operation: {error}") from error  # noqa: TRY004 引数の誤りはValueErrorにする
            raise
        # 操作ごとの履歴を捨て、バッチ全体を編集前の1段として記録する。
        canvas._history[:] = saved_history
        canvas._future[:] = saved_future
        if changed:
            canvas._history.append(before)
            del canvas._history[: -canvas.HISTORY_LIMIT]
            canvas._future.clear()
        return len(plan)

    # {
    #   責務: [_plan_batch: バッチの件数と各操作の形・操作名を実行前に検証し、実行する組の列にする]
    #   処理: [
    #     1: 列であることと件数の上限を確かめる,
    #     2: 各項目が辞書で、操作名が許可された名前かを確かめる,
    #     3: 操作名と、"op" を除いた引数の辞書の組を作る
    #   ]
    #   引数: [operations: 操作の辞書の列]
    #   戻り値: [(操作名, 引数の辞書) の列]
    #   エラー: [ValueError（列でない・件数超過・項目の形や操作名の誤り）]
    # }
    @staticmethod
    def _plan_batch(operations: Sequence[Mapping[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
        if isinstance(operations, (str, bytes)) or not isinstance(operations, Sequence):
            raise ValueError("batch operations must be a list")  # noqa: TRY004 共有APIと同じく入力の形の誤りはValueErrorにする
        if len(operations) > MAX_BATCH_OPERATIONS:
            raise ValueError(f"batch has too many operations (maximum {MAX_BATCH_OPERATIONS})")
        plan: list[tuple[str, dict[str, Any]]] = []
        for operation in operations:
            if not isinstance(operation, Mapping):
                raise ValueError("batch operation must be an object")  # noqa: TRY004 共有APIと同じく入力の形の誤りはValueErrorにする
            name = operation.get("op")
            if not isinstance(name, str) or name not in BATCH_OPERATION_NAMES:
                raise ValueError(f"unsupported batch operation: {name}")
            plan.append((name, {key: value for key, value in operation.items() if key != "op"}))
        return plan
