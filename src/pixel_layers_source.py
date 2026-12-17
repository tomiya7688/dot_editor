"""LayeredPixelSourceMixin を持つ。レイヤー付き作品の保存用辞書への変換と、辞書からの復元を受け持つ（pixel_layers から分割）。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from canvas_limits import DEFAULT_MAX_PIXELS, check_pixel_budget
from pixel_backend import PixelCanvas
from resolution_field import ResolutionField, resolution

if TYPE_CHECKING:
    from pixel_layers import LayeredPixelCanvas


# {
#   責務: [LayeredPixelSourceMixin: レイヤー付き作品の保存用辞書への変換と、辞書からの復元を受け持つ]
#   フィールド: [なし。LayeredPixelCanvasの属性を使う]
#   補足: [LayeredPixelCanvasへ継承させる部品。from_sourceはclassmethodのまま。pixel_layersをimportしない（循環importを作らない）]
# }
class LayeredPixelSourceMixin:
    # {
    #   責務: [to_source: レイヤー構成をversion 2のJSON互換辞書へ変換する]
    #   処理: [解像度・選択名と、全層の名前・可視状態・画素状態を合成順に書き出す]
    #   引数: []
    #   戻り値: [非表示層も含む保存用の作品辞書。編集履歴は含めない]
    # }
    def to_source(self) -> dict[str, Any]:
        return {
            "version": 2,
            "canvas_size": self.width,
            "resolution": list(self.resolution),
            "active_layer": self.active_layer,
            "layers": [
                {
                    "name": name,
                    "visible": self.layer_visibility.get(name, True),
                    "source": canvas.to_source(),
                }
                for name, canvas in self.layers.items()
            ],
        }

    # {
    #   責務: [from_source: version 1または2の辞書からレイヤー付き作品を復元する]
    #   処理: [
    #     1: 形式と層数を検証する,
    #     2: 各層の名前・可視状態・画素状態を検証し、共通解像度を確認する。max_pixelsがあれば、各層の画像を作る前に宣言された画素数で、作ると合計が上限を超える層を拒否する,
    #     3: 作品の寸法と選択名を確認して、履歴の空の作品へ復元する
    #   ]
    #   引数: [
    #     cls: LayeredPixelCanvas型,
    #     source: 復元元の作品辞書,
    #     max_pixels: 合計画素数の上限（省略時は判定しない。作品の読込では必ず渡す）
    #   ]
    #   戻り値: [復元したLayeredPixelCanvas。不正形式は例外になる]
    #   エラー: [ValueError（不正形式）、PixelBudgetExceeded（合計画素数の上限を超える）]
    # }
    @classmethod
    def from_source(
        cls, source: dict[str, Any], *, max_pixels: int | None = None
    ) -> LayeredPixelCanvas:
        if not isinstance(source, dict):
            raise ValueError("layered project must be a JSON object")
        version = source.get("version", 1)
        if type(version) is not int or version not in (1, 2):
            raise ValueError("unsupported layered project version")
        entries = source.get("layers")
        if not isinstance(entries, list) or not (1 <= len(entries) <= cls.MAX_LAYERS):
            raise ValueError("layer source must contain 1..256 layers")
        # 検証済みの層を一時辞書へ集め、異なる解像度や重複名を持つ作品を拒否する。
        layers: dict[str, PixelCanvas] = {}
        visibility: dict[str, bool] = {}
        expected = None
        # 復元済みの層の画素数の合計。上限の判定に使う（max_pixelsが無ければ数えない）。
        stored = 0
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("invalid layer entry")
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("layer name must not be empty")
            if name in layers:
                raise ValueError(f"duplicate layer name: {name}")
            visible = entry.get("visible", True)
            if type(visible) is not bool:
                raise ValueError("layer visible must be a boolean")
            layer_source = entry.get("source")
            if max_pixels is not None:
                # 画像を作る前に、この層を足した合計が上限を超えないか宣言された寸法で確かめる。
                declared_pixels = (
                    ResolutionField.declared_stored_pixels(layer_source.get("retained_field"))
                    if isinstance(layer_source, dict)
                    else 0
                )
                check_pixel_budget(stored + declared_pixels, max_pixels)
            layer = PixelCanvas.from_source(layer_source)
            if expected is None:
                expected = layer.resolution
            elif layer.resolution != expected:
                raise ValueError("all layers must use the same canvas size and resolution")
            stored += layer.stored_pixels()
            if max_pixels is not None:
                check_pixel_budget(stored, max_pixels)
            layers[name] = layer
            visibility[name] = visible
        # ルートの寸法と選択名を各層に照合し、整合した作品だけを返す。
        declared = source.get("canvas_size")
        if declared is not None and (type(declared) is not int or declared != expected[0]):
            raise ValueError("layered canvas_size does not match layer size")
        if version == 2:
            shape = source.get("resolution")
            if not isinstance(shape, list) or len(shape) != 2 or resolution(*shape) != expected:
                raise ValueError("layered resolution does not match layer resolution")
        active = source.get("active_layer", next(iter(layers)))
        if not isinstance(active, str) or active not in layers:
            raise ValueError("active_layer must reference an existing layer")
        model = cls(*expected, max_pixels=DEFAULT_MAX_PIXELS if max_pixels is None else max_pixels)
        model.layers = layers
        model.layer_visibility = visibility
        model.active_layer = active
        return model
