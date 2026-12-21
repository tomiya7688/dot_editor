"""PixelCanvasEditMixin を持つ。画素の分割・描画・塗りつぶし・解像度変更・Undo/Redoを受け持つ（PixelCanvasから分割）。"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, UnidentifiedImageError

from resolution_field import ResolutionField, intersection, resolution

if TYPE_CHECKING:
    from pixel_backend import ChildCoordinate, Color, DetailPolicy, SplitKey, SplitState


# {
#   責務: [PixelCanvasEditMixin: 画素の分割・描画・塗りつぶし・解像度変更・履歴操作を受け持つ]
#   フィールド: [なし。PixelCanvasの属性（_field・_splits・_history等）を使う]
#   補足: [PixelCanvasへ継承させる部品。メソッドの本文は分割前のpixel_backend.pyと同じ。投影はPixelCanvasRenderMixinを使う]
# }
class PixelCanvasEditMixin:
    # {
    #   責務: [split_cell: 指定した論理画素を4つの子画素へ分割する]
    #   処理: [座標・解像度・分割上限を確認し、親色を保存して履歴付きで確定する]
    #   引数: [x: 横座標, y: 縦座標]
    #   戻り値: [分割状態が変化した場合はTrue、それ以外はFalse]
    # }
    def split_cell(self, x: int, y: int) -> bool:
        if not self._in_bounds(x, y) or self.is_split(x, y):
            return False
        resolution(2 * self.width, 2 * self.height)
        key = self._key(x, y)
        if key not in self._splits and len(self._splits) >= self.MAX_SPLITS:
            raise ValueError("too many retained split cells")
        splits = dict(self._splits)
        base = splits[key][0] if key in splits else self.sample(x, y)
        splits[key] = (base, True)
        self._commit(self._field, splits)
        return True

    # {
    #   責務: [split_region: 矩形領域に含まれる画素をまとめて4分割する]
    #   処理: [引数・境界・全分割予算を検証し、変更があれば一度の履歴操作で確定する]
    #   引数: [x: 左上の横座標, y: 左上の縦座標, width: 領域幅, height: 領域高さ]
    #   戻り値: [新たに分割した画素数]
    # }
    def split_region(self, x: int, y: int, width: int, height: int) -> int:
        # 型・範囲・子セル描画の予算を、画像や履歴の更新前に検証する。
        if any(type(value) is not int for value in (x, y, width, height)):
            raise ValueError("split region coordinates and dimensions must be integers")
        if width <= 0 or height <= 0:
            raise ValueError("split region dimensions must be positive")
        if x < 0 or y < 0 or x + width > self.width or y + height > self.height:
            raise ValueError("split region must fit entirely inside the canvas")
        resolution(2 * self.width, 2 * self.height)

        # 候補だけを編集し、予算超過や色の参照失敗で部分更新を残さない。
        splits = None
        changed = 0
        for row in range(y, y + height):
            for column in range(x, x + width):
                if self.is_split(column, row):
                    continue
                if splits is None:
                    # 全セルが展開済みなら、辞書の複製も履歴の追加も行わない。
                    splits = dict(self._splits)
                key = self._key(column, row)
                if key not in splits and len(splits) >= self.MAX_SPLITS:
                    raise ValueError("too many retained split cells")
                # 折りたたみ済みの親色は再利用し、既存の子画素を保持する。
                base = splits[key][0] if key in splits else self.sample(column, row)
                splits[key] = (base, True)
                changed += 1
        if splits is None:
            return 0
        # 領域全体を1回のUndoで戻せるよう、成功した候補を一度だけ確定する。
        self._commit(self._field, splits)
        return changed

    # {
    #   責務: [collapse_cell: 指定画素の分割表示を折りたたむ]
    #   処理: [必要なら細部を破棄し、通常は分割親色を保ったまま展開状態を解除する]
    #   引数: [x: 横座標, y: 縦座標, discard_detail: 細部も破棄するか]
    #   戻り値: [状態が変化した場合はTrue、それ以外はFalse]
    # }
    def collapse_cell(self, x: int, y: int, discard_detail: bool = False) -> bool:
        if not self._in_bounds(x, y):
            return False
        if discard_detail:
            return self.discard_detail(x, y) > 0
        key = self._key(x, y)
        if not self.is_split(x, y):
            return False
        splits = dict(self._splits)
        splits[key] = (splits[key][0], False)
        self._commit(self._field, splits)
        return True

    # {
    #   責務: [new: 空の作品を指定または現在の解像度で作り直す]
    #   処理: [変更前を履歴へ記録し、空の空間フィールドと分割記録へ置き換える]
    #   引数: [size: 任意の横幅, height: 任意の縦幅]
    #   戻り値: [なし。空の作品に置き換わる]
    # }
    def new(self, size: int | None = None, height: int | None = None) -> None:
        target = self.resolution if size is None else resolution(size, height)
        self._snapshot()
        self._resolution = target
        self._field = ResolutionField()
        self._splits.clear()
        self._view_cache = None

    # {
    #   責務: [_edited: 細部方針に従って画素領域と分割親色を編集する]
    #   処理: [
    #     1: 対象領域で保持・破棄の適用範囲を決める,
    #     2: preserveでは色差分を保持し、関連する親色へ反映する,
    #     3: discardでは重なる分割記録を除去または置換する
    #   ]
    #   引数: [field: 編集元フィールド, splits: 編集元分割状態, x: 横座標, y: 縦座標, replacement: 置換色, child: 任意の子座標, policy: 細部方針]
    #   戻り値: [編集後の空間フィールドと分割状態]
    # }
    def _edited(
        self,
        field: ResolutionField,
        splits: dict[SplitKey, SplitState],
        x: int,
        y: int,
        replacement: Color,
        child: ChildCoordinate | None,
        policy: DetailPolicy,
    ) -> tuple[ResolutionField, dict[SplitKey, SplitState]]:
        box = self._box(x, y, child)
        key = self._key(x, y)
        # Preserve the legacy explicit-parent/child override contract. Children
        # remain independently editable; a parent-only write changes its base.
        if child is None and key in splits and policy == "preserve":
            splits[key] = (replacement, splits[key][1])
            return field, splits
        if policy == "preserve" and field.has_detail(box):
            reference = field.sample_raw(*self._center(box))
            delta = tuple(new - old for new, old in zip(replacement, reference))
            field = field.shift(box, delta)
            # Keep parent values at other stored grids consistent with the tint.
            for split_key, (base, expanded) in list(splits.items()):
                # A child write must not alter its independently saved parent.
                # The parent's center lies on the bottom-right child's edge.
                if child is not None and split_key == key:
                    continue
                center = self._center(self._key_box(split_key))
                if box[0] <= center[0] < box[2] and box[1] <= center[1] < box[3]:
                    splits[split_key] = (
                        tuple(max(0, min(255, v + d)) for v, d in zip(base, delta)),
                        expanded,
                    )
        else:
            field = field.replace(box, replacement)
            if policy == "discard":
                for split_key in list(splits):
                    if child is not None and split_key == key:
                        continue
                    split_box = self._key_box(split_key)
                    overlap = intersection(split_box, box)
                    if overlap == split_box:
                        del splits[split_key]
                    elif overlap is not None:
                        # Partially intersecting metadata must not expose an old
                        # base at a discarded sample position. Exterior child
                        # samples remain in the exact clipped spatial field.
                        center = self._center(split_box)
                        if box[0] <= center[0] < box[2] and box[1] <= center[1] < box[3]:
                            splits[split_key] = (replacement, splits[split_key][1])
        return field, splits

    # {
    #   責務: [paint: 指定画素または子画素を描画色で置き換える]
    #   処理: [
    #     1: 方針・色・座標・子画素指定を検証する,
    #     2: 変更不要なら履歴を作らず、必要なら編集結果を一度で確定する
    #   ]
    #   引数: [x: 横座標, y: 縦座標, color: 描画色, erase: 透明色で消すか, child: 任意の子座標, detail_policy: 細部方針]
    #   戻り値: [画素が変化した場合はTrue、それ以外はFalse]
    # }
    def paint(
        self,
        x: int,
        y: int,
        color: tuple[int, ...],
        erase: bool = False,
        child: ChildCoordinate | None = None,
        detail_policy: DetailPolicy = "preserve",
    ) -> bool:
        # Validate every option before building a replacement model state.
        policy = self._validate_detail_policy(detail_policy)
        replacement = (0, 0, 0, 0) if erase else self._normalize_color(color)
        if not self._in_bounds(x, y):
            return False
        if child is not None:
            self._validate_child(child)
            if not self.is_split(x, y):
                raise ValueError("child painting requires a split cell")
        current = self.sample(x, y, child)
        has_detail = (
            self.has_detail_at(x, y)
            if child is None
            else self._field.has_detail(self._box(x, y, child))
        )
        if current == replacement and not (policy == "discard" and has_detail):
            return False
        field, splits = self._edited(
            self._field, dict(self._splits), x, y, replacement, child, policy
        )
        self._commit(field, splits)
        return True

    # {
    #   責務: [sample: 親画素または保持された子画素のRGBA色を取得する]
    #   処理: [座標を検証し、親色記録または空間フィールドの対象中心を読む]
    #   引数: [x: 横座標, y: 縦座標, child: 任意の子画素横・縦座標]
    #   戻り値: [取得したRGBA色]
    # }
    def sample(self, x: int, y: int, child: ChildCoordinate | None = None) -> Color:
        if not self._in_bounds(x, y):
            raise IndexError("pixel coordinate out of range")
        # A retained parent override is authoritative for parent-level reads.
        if child is None and self._key(x, y) in self._splits:
            return self._splits[self._key(x, y)][0]
        if child is not None:
            self._validate_child(child)
            if not self.has_detail_at(x, y):
                raise ValueError("child sampling requires preserved child detail")
        return self._field.sample(*self._center(self._box(x, y, child)))

    # {
    #   責務: [fill: 4近傍で連結する同色領域を指定色へ置き換える]
    #   処理: [
    #     1: 表示画像を基準に領域を幅優先探索する,
    #     2: 方針に応じて細部を保持・破棄し、全体置換は単色フィールドへまとめる,
    #     3: 編集結果全体を一度の履歴操作で確定する
    #   ]
    #   引数: [x: 起点の横座標, y: 起点の縦座標, color: 置換色, erase: 透明色で消すか, detail_policy: 細部方針]
    #   戻り値: [変更した論理画素数]
    # }
    def fill(
        self,
        x: int,
        y: int,
        color: tuple[int, ...],
        erase: bool = False,
        detail_policy: DetailPolicy = "preserve",
    ) -> int:
        policy = self._validate_detail_policy(detail_policy)
        replacement = (0, 0, 0, 0) if erase else self._normalize_color(color)
        if not self._in_bounds(x, y):
            return 0
        # Determine connectivity from one immutable preview before editing cells.
        view = self.image
        original = view.getpixel((x, y))
        if original == replacement and policy == "preserve":
            return 0
        points = []
        pending = deque([(x, y)])
        visited = {(x, y)}
        # Mark neighbors when queued so each canvas coordinate is visited once.
        while pending:
            px, py = pending.popleft()
            if view.getpixel((px, py)) != original:
                continue
            if original != replacement or self.has_detail_at(px, py):
                points.append((px, py))
            for nx, ny in ((px - 1, py), (px + 1, py), (px, py - 1), (px, py + 1)):
                if self._in_bounds(nx, ny) and (nx, ny) not in visited:
                    visited.add((nx, ny))
                    pending.append((nx, ny))
        if not points:
            return 0
        # A uniform whole-canvas result needs no per-cell refinement patches.
        if len(points) == self.width * self.height and (policy == "discard" or not self.has_detail):
            self._commit(ResolutionField.from_image(Image.new("RGBA", (1, 1), replacement)), {})
            return len(points)
        # Apply all selected cells to local state and publish them in one history step.
        field, splits = self._field, dict(self._splits)
        for px, py in points:
            field, splits = self._edited(field, splits, px, py, replacement, None, policy)
        self._commit(field, splits)
        return len(points)

    # {
    #   責務: [discard_detail: 矩形領域内の保持細部を親色へ置き換えて破棄する]
    #   処理: [寸法と境界を検証し、細部を持つ画素だけを集めて一括確定する]
    #   引数: [x: 左上の横座標, y: 左上の縦座標, width: 領域幅, height: 領域高さ]
    #   戻り値: [細部を破棄した画素数]
    # }
    def discard_detail(self, x: int, y: int, width: int = 1, height: int = 1) -> int:
        if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
            raise ValueError("detail discard region must have positive integer width and height")
        if not self._in_bounds(x, y) or x + width > self.width or y + height > self.height:
            raise IndexError("detail discard region must fit inside the canvas")
        # Snapshot target colors before changing any overlapping retained detail.
        targets = [
            (px, py, self.sample(px, py))
            for py in range(y, y + height)
            for px in range(x, x + width)
            if self.has_detail_at(px, py)
        ]
        if not targets:
            return 0
        # Prepare every replacement locally, then create only one undo entry.
        field, splits = self._field, dict(self._splits)
        for px, py, color in targets:
            field, splits = self._edited(field, splits, px, py, color, None, "discard")
        self._commit(field, splits)
        return len(targets)

    # {
    #   責務: [fit_image: 画像を指定解像度へ縮小・中央配置で合わせたRGBA画像にする]
    #   処理: [
    #     1: 画像ファイルまたは画像オブジェクトをRGBAへ変換する,
    #     2: 拡大せず縦横比を保って最近傍で縮小し、透明なキャンバスの中央へ置く
    #   ]
    #   引数: [source: 画像オブジェクトまたはファイルパス, size: 合わせ先の横幅と縦幅]
    #   戻り値: [指定解像度のRGBA画像]
    #   エラー: [ValueError（画像として読めない・壊れている・大きすぎる。PILの例外は変換して送出する）。ファイルが無い・開けない等のOSErrorはそのまま送出する]
    #   補足: [画像ファイルの読込失敗だけをValueErrorへ変換し、呼び出し側の既存のValueError・OSError処理を保つ]
    # }
    @staticmethod
    def fit_image(source: str | Path | Image.Image, size: tuple[int, int]) -> Image.Image:
        # Convert both accepted input forms before fitting them to the canvas.
        if isinstance(source, Image.Image):
            loaded = source.convert("RGBA")
        else:
            try:
                with Image.open(source) as opened:
                    loaded = opened.convert("RGBA")
            except (UnidentifiedImageError, SyntaxError, Image.DecompressionBombError) as error:
                # 形式を判別できない・壊れた・大きすぎる画像は、利用者の入力の誤りとしてValueErrorにする。
                raise ValueError("image file cannot be read") from error
            except OSError as error:
                # errnoを持つOSError（ファイルが無い・権限がない等）は環境の問題なので変換しない。
                # errnoを持たないOSError（切れたファイルなど、PILの復号失敗）は画像の誤りとしてValueErrorにする。
                if error.errno is not None:
                    raise
                raise ValueError("image file cannot be read") from error
        width, height = size
        # Preserve aspect ratio, avoid enlarging small images, and center the result.
        ratio = min(1.0, width / loaded.width, height / loaded.height)
        target = max(1, round(loaded.width * ratio)), max(1, round(loaded.height * ratio))
        fitted = Image.new("RGBA", size)
        resized = loaded.resize(target, Image.Resampling.NEAREST)
        fitted.paste(resized, ((width - target[0]) // 2, (height - target[1]) // 2))
        return fitted

    # {
    #   責務: [import_image: 画像ファイルまたは画像オブジェクトをこの1枚の画素へ読み込む]
    #   処理: [fit_imageで合わせた結果で画素を置き換え、履歴付きで確定する（レイヤーを足す操作はLayeredPixelCanvas.import_image）]
    #   引数: [source: 読み込む画像オブジェクトまたはファイルパス]
    #   戻り値: [なし。このキャンバスの画像が置き換わる]
    # }
    def import_image(self, source: str | Path | Image.Image) -> None:
        fitted = self.fit_image(source, self.resolution)
        self._commit(ResolutionField.from_image(fitted), {})

    # {
    #   責務: [set_resolution: 作品の論理解像度を変更する]
    #   処理: [
    #     1: 解像度と細部方針を検証し、同一解像度は保持・破棄とも変化なしとして終了する,
    #     2: discardなら現在の投影画像を新しい解像度へ焼き込む,
    #     3: 履歴を記録して解像度・フィールド・分割状態を更新する
    #   ]
    #   引数: [width: 新しい横幅, height: 新しい縦幅, detail_policy: 細部の保持・破棄方針]
    #   戻り値: [解像度または細部状態が変化した場合はTrue]
    # }
    def set_resolution(
        self, width: int, height: int | None = None, detail_policy: DetailPolicy = "preserve"
    ) -> bool:
        target = resolution(width, height)
        policy = self._validate_detail_policy(detail_policy)
        # 解像度が同じなら保持・破棄のどちらでも変化なしとして履歴を積まない。
        if target == self.resolution:
            return False
        field = self._field
        if policy == "discard":
            # An explicit global discard bakes only the requested coarse view.
            field = ResolutionField.from_image(self._projection(*target))
        # Record the old field before replacing dimensions or clearing split metadata.
        self._snapshot()
        self._resolution = target
        self._field = field
        if policy == "discard":
            self._splits.clear()
        self._view_cache = None
        return True

    # {
    #   責務: [resize: 旧APIとの互換性を保って解像度を変更する]
    #   処理: [引数をset_resolutionへそのまま委譲する]
    #   引数: [target: 新しい横幅, height: 新しい縦幅, detail_policy: 細部の保持・破棄方針]
    #   戻り値: [解像度が変化した場合はTrue、それ以外はFalse]
    # }
    def resize(
        self, target: int, height: int | None = None, detail_policy: DetailPolicy = "preserve"
    ) -> bool:
        """Compatibility alias: resolution changes now preserve detail by default."""
        return self.set_resolution(target, height, detail_policy)

    # {
    #   責務: [upscale: 現在の論理解像度を縦横2倍へ拡大する]
    #   処理: [上限検証に失敗した場合はFalseを返し、適合時はset_resolutionへ委譲する]
    #   引数: []
    #   戻り値: [解像度が変更された場合はTrue、それ以外はFalse]
    # }
    def upscale(self) -> bool:
        try:
            target = resolution(self.width * 2, self.height * 2)
        except ValueError:
            return False
        return self.set_resolution(*target)

    # {
    #   責務: [undo: 直前の作品状態へ戻す]
    #   処理: [現在状態をRedo側へ移してからUndo履歴の状態を復元する]
    #   引数: []
    #   戻り値: [復元した場合はTrue、履歴がなければFalse]
    # }
    def undo(self) -> bool:
        if not self._history:
            return False
        self._future.append(self._state())
        self._restore_state(self._history.pop())
        return True

    # {
    #   責務: [redo: Undoで戻した作品状態を再適用する]
    #   処理: [現在状態をUndo履歴へ追加し、Redo側の状態を復元する]
    #   引数: []
    #   戻り値: [再適用した場合はTrue、履歴がなければFalse]
    # }
    def redo(self) -> bool:
        if not self._future:
            return False
        self._history.append(self._state())
        del self._history[: -self.HISTORY_LIMIT]
        self._restore_state(self._future.pop())
        return True
