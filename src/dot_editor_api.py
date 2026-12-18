"""Python組み込み向けの公開API。作品の作成・描画・取り消し・保存読込・PNG書出を1つのクラスにまとめる。

GUI（tkinter）には依存しない。内部の処理は PixelCommandAPI に委譲し、検証の規則を重複させない。
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PIL import Image

from canvas_limits import DEFAULT_MAX_PIXELS
from pixel_commands import PixelCommandAPI
from pixel_layers import LayeredPixelCanvas
from resolution_field import resolution

__all__ = ["DEFAULT_MAX_PIXELS", "Artwork"]

Color = tuple[int, int, int, int]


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
