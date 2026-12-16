"""PixelCanvasRenderMixin を持つ。作品の投影・表示画像・描画・画像ファイルへの保存を受け持つ（PixelCanvasから分割）。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from pixel_image_export import write_image_file
from resolution_field import resolution


# {
#   責務: [PixelCanvasRenderMixin: 保持フィールドの投影・表示画像・描画・画像保存を受け持つ]
#   フィールド: [なし。PixelCanvasの属性（_field・_splits・_view_cache等）を使う]
#   補足: [PixelCanvasへ継承させる部品。メソッドの本文は分割前のpixel_backend.pyと同じ]
# }
class PixelCanvasRenderMixin:
    # {
    #   責務: [_projection: 指定解像度へ空間フィールドと分割親色を投影する]
    #   処理: [フィールド画像を描画し、同じ解像度の親色記録を上書きする]
    #   引数: [width: 出力横幅, height: 出力縦幅]
    #   戻り値: [投影したRGBA画像]
    # }
    def _projection(self, width: int, height: int) -> Image.Image:
        output = self._field.render(width, height)
        for (w, h, x, y), (base, _) in self._splits.items():
            if (w, h) == (width, height):
                output.putpixel((x, y), base)
        return output

    # {
    #   責務: [image: 現在の作品画像を独立した読み取り用コピーとして返す]
    #   処理: [未生成なら投影をキャッシュし、返却時に画像を複製する]
    #   引数: []
    #   戻り値: [現在の論理解像度のRGBA画像コピー]
    # }
    @property
    def image(self) -> Image.Image:
        if self._view_cache is None:
            self._view_cache = self._projection(*self.resolution)
        return self._view_cache.copy()

    # {
    #   責務: [_native_image: 分割表示を反映した自然な出力画像を作る]
    #   処理: [必要なら最近傍拡大し、展開済みセルの子画素色を反映する]
    #   引数: []
    #   戻り値: [自然な出力解像度のRGBA画像]
    # }
    def _native_image(self) -> Image.Image:
        view = self.image
        if not self.has_refinements:
            return view
        # Scale the parent view first, then overlay independently stored children.
        output = view.resize(self.native_resolution, Image.Resampling.NEAREST)
        for x, y in self._expanded_cells:
            for cy in range(2):
                for cx in range(2):
                    output.putpixel((2 * x + cx, 2 * y + cy), self.sample(x, y, (cx, cy)))
        return output

    # {
    #   責務: [render: 現在の作品を必要な表示解像度へ描画する]
    #   処理: [自然な画像を作り、表示寸法が指定された場合だけ最近傍拡大・縮小する]
    #   引数: [display_size: 任意の正方形サイズまたは横幅・縦幅]
    #   戻り値: [描画したRGBA画像]
    # }
    def render(self, display_size: int | tuple[int, int] | None = None) -> Image.Image:
        """Nearest-neighbour display of the current logical view, including splits."""
        output = self._native_image()
        if display_size is None:
            return output
        target = (
            resolution(*display_size)
            if isinstance(display_size, tuple)
            else resolution(display_size)
        )
        return output.resize(target, Image.Resampling.NEAREST)

    # {
    #   責務: [render_resolution: 保持中の細部を指定解像度へ直接描画する]
    #   処理: [寸法を検証して空間フィールドの描画へ渡す]
    #   引数: [width: 出力横幅, height: 出力縦幅]
    #   戻り値: [指定解像度のRGBA画像]
    # }
    def render_resolution(self, width: int, height: int | None = None) -> Image.Image:
        """Project retained detail directly at an explicit output resolution."""
        return self._field.render(*resolution(width, height))

    # {
    #   責務: [save_png: 現在の作品を画像ファイルへ保存する（拡張子で形式を選ぶ。既定はPNG）]
    #   処理: [
    #     1: 出力寸法の指定方法が重複していないか確認する,
    #     2: 指定解像度または自然な画像を選び必要なら最近傍拡大する,
    #     3: 拡張子に応じた形式で保存する
    #   ]
    #   引数: [path: 保存先, export_size: 任意の正方形サイズ, output_resolution: 任意の横幅・縦幅, lossy: 非可逆WebP, quality: 非可逆WebPの品質]
    #   戻り値: [なし。保存失敗時は例外になる]
    # }
    def save_png(
        self,
        path: str | Path,
        export_size: int | None = None,
        *,
        output_resolution: tuple[int, int] | None = None,
        lossy: bool = False,
        quality: int | None = None,
    ) -> None:
        if export_size is not None and output_resolution is not None:
            raise ValueError("choose export size or output resolution, not both")
        if output_resolution is not None:
            output = self.render_resolution(*output_resolution)
        else:
            output = self._native_image()
            if export_size is not None:
                target = resolution(export_size)
                if export_size < max(output.size):
                    raise ValueError("export size cannot be smaller than native canvas size")
                output = output.resize(target, Image.Resampling.NEAREST)
        write_image_file(output, path, lossy=lossy, quality=quality)
