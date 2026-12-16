from __future__ import annotations

from fractions import Fraction
from typing import Any, Literal

from PIL import Image

from pixel_canvas_edit import PixelCanvasEditMixin
from pixel_canvas_render import PixelCanvasRenderMixin
from pixel_canvas_source import PixelCanvasSourceMixin
from pixel_image_export import (  # noqa: F401  既存の import 名を再エクスポートする
    DEFAULT_JPEG_QUALITY,
    DEFAULT_WEBP_QUALITY,
    GIF_MAX_COLORS,
    UnsupportedImageError,
    _composite_on_white,
    _encode_bmp,
    _encode_gif,
    _rgba_tuples,
    validate_export_options,
    write_image_file,
)
from resolution_field import (
    MAX_DIMENSION,
    MAX_PIXELS,
    Box,
    ResolutionField,
    cell_box,
    decoded_color,
    encoded_color,
    intersection,
    resolution,
)

Color = tuple[int, int, int, int]
ChildCoordinate = tuple[int, int]
DetailPolicy = Literal["preserve", "discard"]
RefinedCells = dict[tuple[int, int], list[list[Color]]]
SplitKey = tuple[int, int, int, int]  # width, height, parent x, parent y
SplitState = tuple[Color, bool]  # retained parent value, expanded at this grid
CanvasState = tuple[tuple[int, int], ResolutionField, dict[SplitKey, SplitState]]


# {
#   責務: [PixelCanvas: 画素・細部・分割状態を保持し、描画と履歴操作を提供する]
#   フィールド: [
#     _resolution: 現在の論理解像度,
#     _field: 解像度をまたいで細部を保持する空間フィールド,
#     _splits: 解像度別の分割親色と展開状態,
#     _history: Undo用の過去状態,
#     _future: Redo用の未来状態,
#     _view_cache: 現在解像度で投影した画像のキャッシュ
#   ]
# }
class PixelCanvas(PixelCanvasEditMixin, PixelCanvasRenderMixin, PixelCanvasSourceMixin):
    """GUI-independent canvas with an independent, non-destructive spatial field.

    ``size`` remains a width alias for square-canvas clients. New code should
    use ``resolution`` or ``width``/``height``. ``image`` is a read-only projected
    copy; mutate the document through paint/fill/import_image instead.
    """

    SUPPORTED_SIZES = (2, 4, 8, 16, 32, 64, 128, 256)  # presets, not a whitelist
    MAX_DIMENSION = MAX_DIMENSION
    MAX_PIXELS = MAX_PIXELS
    HISTORY_LIMIT = 50
    MAX_SPLITS = 4096

    # {
    #   責務: [__init__: 解像度と空の画素・履歴状態で作品を初期化する]
    #   処理: [解像度を検証し、細部フィールド・分割記録・履歴・表示キャッシュを用意する]
    #   引数: [size: 横幅, height: 縦幅。省略時は横幅と同じ]
    #   戻り値: [なし。初期化済みのPixelCanvasになる]
    # }
    def __init__(self, size: int = 16, height: int | None = None) -> None:
        self._resolution = resolution(size, height)
        self._field = ResolutionField()
        self._splits: dict[SplitKey, SplitState] = {}
        self._history: list[CanvasState] = []
        self._future: list[CanvasState] = []
        self._view_cache: Image.Image | None = None

    # {
    #   責務: [_validate_size: 解像度指定がバックエンドの上限内か検証する]
    #   処理: [共通解像度検証へ横幅を渡し、不正値ならValueErrorにする]
    #   引数: [cls: PixelCanvas型, size: 検証する横幅]
    #   戻り値: [なし。検証失敗時はValueErrorになる]
    # }
    @classmethod
    def _validate_size(cls, size: int) -> None:
        resolution(size)

    # {
    #   責務: [resolution: 横幅と縦幅からなる現在の論理解像度を返す]
    #   処理: [保持中の解像度タプルを返す]
    #   引数: []
    #   戻り値: [横幅と縦幅の組]
    # }
    @property
    def resolution(self) -> tuple[int, int]:
        return self._resolution

    # {
    #   責務: [width: 現在の論理画素の横幅を返す]
    #   処理: [保持中の解像度から横幅を取り出す]
    #   引数: []
    #   戻り値: [横方向の画素数]
    # }
    @property
    def width(self) -> int:
        return self._resolution[0]

    # {
    #   責務: [height: 現在の論理画素の縦幅を返す]
    #   処理: [保持中の解像度から縦幅を取り出す]
    #   引数: []
    #   戻り値: [縦方向の画素数]
    # }
    @property
    def height(self) -> int:
        return self._resolution[1]

    # {
    #   責務: [size: 互換API向けに現在の横幅を返す]
    #   処理: [widthプロパティへ委譲する]
    #   引数: []
    #   戻り値: [現在の横幅]
    # }
    @property
    def size(self) -> int:
        return self.width

    # {
    #   責務: [_key: 座標を現在の解像度付き分割キーへ変換する]
    #   処理: [横幅・縦幅・画素座標を順に組み合わせる]
    #   引数: [x: 横座標, y: 縦座標]
    #   戻り値: [解像度と座標を含む分割キー]
    # }
    def _key(self, x: int, y: int) -> SplitKey:
        return self.width, self.height, x, y

    # {
    #   責務: [_key_box: 分割キーが表す画素領域を取得する]
    #   処理: [キーから解像度と座標を取り出して共通領域計算へ渡す]
    #   引数: [key: 解像度と親座標を含む分割キー]
    #   戻り値: [分割画素の空間領域]
    # }
    @staticmethod
    def _key_box(key: SplitKey) -> Box:
        width, height, x, y = key
        return cell_box(x, y, width, height)

    # {
    #   責務: [_box: 親画素または子画素に対応する空間領域を求める]
    #   処理: [親座標を使い、子座標があれば検証して2倍解像度の領域へ変換する]
    #   引数: [x: 親画素の横座標, y: 親画素の縦座標, child: 任意の0または1の子座標]
    #   戻り値: [対象画素の空間領域]
    # }
    def _box(self, x: int, y: int, child: ChildCoordinate | None = None) -> Box:
        if child is None:
            return cell_box(x, y, self.width, self.height)
        cx, cy = self._validate_child(child)
        return cell_box(2 * x + cx, 2 * y + cy, 2 * self.width, 2 * self.height)

    # {
    #   責務: [_center: 空間領域の中心座標を正確な分数で求める]
    #   処理: [左右端と上下端の中点をそれぞれ計算する]
    #   引数: [box: 中心を求める空間領域]
    #   戻り値: [横・縦の中心座標]
    # }
    @staticmethod
    def _center(box: Box) -> tuple[Fraction, Fraction]:
        return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2

    # {
    #   責務: [_normalize_color: RGBまたはRGBA入力を検証済みRGBA色へ正規化する]
    #   処理: [RGBには不透明度を補い、各成分が整数の0から255か確認する]
    #   引数: [color: 検証・正規化する色成分]
    #   戻り値: [4成分のRGBA色]
    # }
    @staticmethod
    def _normalize_color(color: tuple[int, ...]) -> Color:
        values = tuple(color)
        if len(values) == 3:
            values += (255,)
        if len(values) != 4 or any(type(v) is not int or not 0 <= v <= 255 for v in values):
            raise ValueError("color must contain 3 or 4 integers in the range 0..255")
        return values

    # {
    #   責務: [_validate_detail_policy: 細部の保持・破棄方針を検証する]
    #   処理: [preserveまたはdiscardだけを受け入れ、それ以外をValueErrorにする]
    #   引数: [detail_policy: 適用する細部方針]
    #   戻り値: [検証済みの細部方針]
    # }
    @staticmethod
    def _validate_detail_policy(detail_policy: str) -> DetailPolicy:
        if detail_policy not in ("preserve", "discard"):
            raise ValueError("detail_policy must be 'preserve' or 'discard'")
        return detail_policy

    # {
    #   責務: [_validate_child: 子画素座標が0または1の組か検証する]
    #   処理: [要素数と厳密な整数値を確認し、不正値をIndexErrorにする]
    #   引数: [child: 検証する子画素の横・縦座標]
    #   戻り値: [検証済みの子画素座標]
    # }
    @staticmethod
    def _validate_child(child: ChildCoordinate) -> ChildCoordinate:
        if len(child) != 2 or any(type(v) is not int or v not in (0, 1) for v in child):
            raise IndexError("child coordinate must be 0 or 1")
        return tuple(child)

    # {
    #   責務: [_in_bounds: 座標が整数でキャンバス内にあるか判定する]
    #   処理: [型と横・縦それぞれの下限・上限を確認する]
    #   引数: [x: 判定する横座標, y: 判定する縦座標]
    #   戻り値: [有効な座標ならTrue、それ以外はFalse]
    # }
    def _in_bounds(self, x: int, y: int) -> bool:
        return type(x) is int and type(y) is int and 0 <= x < self.width and 0 <= y < self.height

    # {
    #   責務: [_state: Undo・Redo用に現在状態のスナップショットを作る]
    #   処理: [解像度とフィールドを保持し、分割辞書を複製する]
    #   引数: []
    #   戻り値: [解像度・空間フィールド・分割状態の組]
    # }
    def _state(self) -> CanvasState:
        return self.resolution, self._field, dict(self._splits)

    # {
    #   責務: [_restore_state: 履歴スナップショットから作品状態を復元する]
    #   処理: [解像度・フィールド・分割状態を戻し、表示キャッシュを無効化する]
    #   引数: [state: 復元する作品状態]
    #   戻り値: [なし。作品状態が更新される]
    # }
    def _restore_state(self, state: CanvasState) -> None:
        self._resolution, self._field, splits = state
        self._splits = dict(splits)
        self._view_cache = None

    # {
    #   責務: [_snapshot: Undo用の状態を記録してRedo履歴を破棄する]
    #   処理: [現在状態を追加し、履歴上限を適用して未来状態を消去する]
    #   引数: []
    #   戻り値: [なし。Undo履歴が更新される]
    # }
    def _snapshot(self) -> None:
        self._history.append(self._state())
        del self._history[: -self.HISTORY_LIMIT]
        self._future.clear()

    # {
    #   責務: [_commit: 編集済みフィールドと分割状態を履歴付きで確定する]
    #   処理: [編集前状態を記録してから新状態を設定し、表示キャッシュを消去する]
    #   引数: [field: 確定する空間フィールド, splits: 確定する分割状態]
    #   戻り値: [なし。作品状態が更新される]
    # }
    def _commit(self, field: ResolutionField, splits: dict[SplitKey, SplitState]) -> None:
        self._snapshot()
        self._field = field
        self._splits = splits
        self._view_cache = None

    # {
    #   責務: [_expanded_cells: 現在の解像度で展開済みの親画素座標を集める]
    #   処理: [分割記録を現在の解像度で絞り、展開状態の座標だけを集合化する]
    #   引数: []
    #   戻り値: [展開済み親画素の座標集合]
    # }
    @property
    def _expanded_cells(self) -> set[tuple[int, int]]:
        return {
            (x, y)
            for (w, h, x, y), (_, expanded) in self._splits.items()
            if (w, h) == self.resolution and expanded
        }

    # {
    #   責務: [_refined_cells: 現在の解像度に属する分割画素の子色を構成する]
    #   処理: [各分割画素の4子領域中心を空間フィールドから読み取る]
    #   引数: []
    #   戻り値: [親座標から子色2次元配列への辞書]
    # }
    @property
    def _refined_cells(self) -> RefinedCells:
        return {
            (x, y): [
                [self._field.sample(*self._center(self._box(x, y, (cx, cy)))) for cx in range(2)]
                for cy in range(2)
            ]
            for w, h, x, y in self._splits
            if (w, h) == self.resolution
        }

    # {
    #   責務: [has_refinements: 現在の解像度に展開済みの細分画素があるか調べる]
    #   処理: [展開済み座標集合が空でないか判定する]
    #   引数: []
    #   戻り値: [展開済みセルがあればTrue]
    # }
    @property
    def has_refinements(self) -> bool:
        return bool(self._expanded_cells)

    # {
    #   責務: [has_detail: 作品内に現在解像度より細かい保持情報があるか調べる]
    #   処理: [分割記録・高解像度フィールド・画素境界にまたがる細部を確認する]
    #   引数: []
    #   戻り値: [保持中の細部があればTrue]
    # }
    @property
    def has_detail(self) -> bool:
        rw, rh = self._field.retained_resolution
        return (
            bool(self._splits)
            or rw > self.width
            or rh > self.height
            or any(
                (v * (self.width if i % 2 == 0 else self.height)).denominator != 1
                for tile in self._field.tiles
                for i, v in enumerate(tile.clip)
            )
        )

    # {
    #   責務: [retained_resolution: 空間フィールドが保持する解像度を返す]
    #   処理: [ResolutionFieldの保持解像度をそのまま公開する]
    #   引数: []
    #   戻り値: [保持フィールドの横幅と縦幅]
    # }
    @property
    def retained_resolution(self) -> tuple[int, int]:
        return self._field.retained_resolution

    # {
    #   責務: [retained_patch_count: 空間フィールドが保持する局所パッチ数を返す]
    #   処理: [保持中のタイル一覧の要素数を数える]
    #   引数: []
    #   戻り値: [局所パッチ数]
    # }
    @property
    def retained_patch_count(self) -> int:
        return len(self._field.tiles)

    # {
    #   責務: [stored_pixels: この作品が保持している画素数の合計（保持細部を含む）を返す]
    #   処理: [空間フィールドの保持画素数をそのまま返す]
    #   引数: [self: 対象の作品]
    #   戻り値: [保持している画素数の合計]
    #   補足: [合計画素数の上限（canvas_limits）の判定に使う]
    # }
    def stored_pixels(self) -> int:
        return self._field.stored_pixels()

    # {
    #   責務: [detail_cells: 現在の解像度に属する細部セルを一覧化する]
    #   処理: [分割記録を座標順に並べ、座標と展開状態を辞書へ変換する]
    #   引数: []
    #   戻り値: [細部セルの座標・展開状態を持つ辞書のリスト]
    # }
    def detail_cells(self) -> list[dict[str, Any]]:
        return [
            {"x": x, "y": y, "expanded": expanded}
            for (w, h, x, y), (_, expanded) in sorted(self._splits.items())
            if (w, h) == self.resolution
        ]

    # {
    #   責務: [native_resolution: 分割状態を含む自然な出力解像度を返す]
    #   処理: [展開済み細部があれば縦横を2倍し、なければ論理解像度を使う]
    #   引数: []
    #   戻り値: [自然な出力の横幅と縦幅]
    # }
    @property
    def native_resolution(self) -> tuple[int, int]:
        return (2 * self.width, 2 * self.height) if self.has_refinements else self.resolution

    # {
    #   責務: [native_size: 互換API向けに自然な出力の横幅を返す]
    #   処理: [native_resolutionから横幅を取り出す]
    #   引数: []
    #   戻り値: [自然な出力の横幅]
    # }
    @property
    def native_size(self) -> int:
        return self.native_resolution[0]

    # {
    #   責務: [is_split: 指定画素が現在の解像度で分割済みか判定する]
    #   処理: [解像度付きキーから展開状態を取得する]
    #   引数: [x: 横座標, y: 縦座標]
    #   戻り値: [分割済みならTrue、それ以外はFalse]
    # }
    def is_split(self, x: int, y: int) -> bool:
        return self._splits.get(self._key(x, y), (None, False))[1]

    # {
    #   責務: [has_detail_at: 指定画素に破棄対象となる細部があるか調べる]
    #   処理: [座標を検証し、直接の細部・空間フィールド・重なる親色記録を確認する]
    #   引数: [x: 横座標, y: 縦座標]
    #   戻り値: [細部または影響する分割記録があればTrue]
    # }
    def has_detail_at(self, x: int, y: int) -> bool:
        if not self._in_bounds(x, y):
            return False
        box = self._box(x, y)
        if self._key(x, y) in self._splits or self._field.has_detail(box):
            return True
        # A split at another grid can retain a parent override even when the
        # raster field is uniform. Include metadata that discard would remove
        # or change, otherwise same-color edits can resurrect the old parent.
        for key, (base, _) in self._splits.items():
            split_box = self._key_box(key)
            overlap = intersection(split_box, box)
            if overlap is None:
                continue
            if overlap == split_box:
                return True
            center = self._center(split_box)
            if (
                box[0] <= center[0] < box[2]
                and box[1] <= center[1] < box[3]
                and base != self._field.sample(*center)
            ):
                return True
        return False

    _color_to_source = staticmethod(encoded_color)
    _color_from_source = staticmethod(decoded_color)
