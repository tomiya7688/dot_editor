"""PixelCanvasSourceMixin を持つ。作品の保存用辞書への変換と、辞書からの復元を受け持つ（PixelCanvasから分割）。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from resolution_field import (
    ResolutionField,
    decoded_color,
    encoded_color,
    image_source,
    resolution,
    source_image,
)

if TYPE_CHECKING:
    from pixel_backend import PixelCanvas


# {
#   責務: [PixelCanvasSourceMixin: 作品の保存用辞書への変換と、辞書からの復元を受け持つ]
#   フィールド: [なし。PixelCanvasの属性を使う]
#   補足: [PixelCanvasへ継承させる部品。from_sourceはclassmethodのまま]
# }
class PixelCanvasSourceMixin:
    # {
    #   責務: [to_source: 作品と保持細部をversion 2 JSON互換辞書へ変換する]
    #   処理: [
    #     1: 論理解像度・表示画素・空間フィールド・分割状態を構成する,
    #     2: 現在解像度に属する子画素情報があれば追加する
    #   ]
    #   引数: []
    #   戻り値: [保存可能な作品状態の辞書]
    # }
    def to_source(self) -> dict[str, Any]:
        # Store both a compatibility preview and the retained spatial representation.
        source: dict[str, Any] = {
            "version": 2,
            "canvas_size": self.width,
            "resolution": list(self.resolution),
            "pixels": image_source(self.image),
            "retained_field": self._field.to_source(),
            "retained_splits": [
                {
                    "resolution": [w, h],
                    "x": x,
                    "y": y,
                    "base": encoded_color(base),
                    "expanded": expanded,
                }
                for (w, h, x, y), (base, expanded) in sorted(self._splits.items())
            ],
        }
        cells = self._refined_cells
        if cells:
            # Emit child colors as an explicit compatibility view for current splits.
            source["refined_cells"] = [
                {
                    "x": x,
                    "y": y,
                    "expanded": self.is_split(x, y),
                    "children": [[encoded_color(c) for c in row] for row in children],
                }
                for (x, y), children in sorted(cells.items())
            ]
        return source

    # {
    #   責務: [from_source: version 1または2の辞書から作品状態を復元する]
    #   処理: [
    #     1: 形式バージョンと画素・分割入力を検証する,
    #     2: version 1の子画素形式を移行するかversion 2の細部状態を復元する,
    #     3: 表示画素と保持フィールドの一致を確認して返す
    #   ]
    #   引数: [cls: PixelCanvas型, source: 読み込む作品辞書]
    #   戻り値: [復元したPixelCanvas]
    # }
    @classmethod
    def from_source(cls, source: dict[str, Any]) -> PixelCanvas:
        if not isinstance(source, dict):
            raise ValueError("pixel project must be a JSON object")
        version = source.get("version", 1)
        if type(version) is not int or version not in (1, 2):
            raise ValueError("unsupported pixel project version")
        if version == 1:
            # Migrate the legacy square preview and its optional 2x2 child images.
            size = source.get("canvas_size")
            model = cls(size)
            image = source_image(source.get("pixels"), size, size)
            field = ResolutionField.from_image(image)
            cells = source.get("refined_cells", [])
            if not isinstance(cells, list) or len(cells) > cls.MAX_SPLITS:
                raise ValueError("invalid refined_cells")
            for cell in cells:
                if not isinstance(cell, dict):
                    raise ValueError("invalid refined cell")
                x, y = cell.get("x"), cell.get("y")
                if not model._in_bounds(x, y) or model._key(x, y) in model._splits:
                    raise ValueError("invalid or duplicate refined cell coordinate")
                expanded = cell.get("expanded", True)
                if type(expanded) is not bool:
                    raise ValueError("refined cell expanded must be a boolean")
                children = source_image(cell.get("children"), 2, 2)
                if expanded:
                    resolution(2 * size, 2 * size)
                model._splits[model._key(x, y)] = (image.getpixel((x, y)), expanded)
                for cy in range(2):
                    for cx in range(2):
                        field = field.replace(
                            model._box(x, y, (cx, cy)), children.getpixel((cx, cy))
                        )
            model._field = field
            return model
        # Version 2 stores the logical size and retained field separately.
        shape = source.get("resolution")
        if not isinstance(shape, list) or len(shape) != 2:
            raise ValueError("invalid project resolution")
        model = cls(*resolution(*shape))
        if type(source.get("canvas_size")) is not int or source["canvas_size"] != model.width:
            raise ValueError("canvas_size does not match resolution width")
        model._field = ResolutionField.from_source(source.get("retained_field"))
        splits = source.get("retained_splits")
        if not isinstance(splits, list) or len(splits) > cls.MAX_SPLITS:
            raise ValueError("invalid retained split list")
        for entry in splits:
            if not isinstance(entry, dict):
                raise ValueError("invalid retained split")
            dims = entry.get("resolution")
            if not isinstance(dims, list) or len(dims) != 2:
                raise ValueError("invalid split resolution")
            w, h = resolution(*dims)
            x, y = entry.get("x"), entry.get("y")
            if type(x) is not int or type(y) is not int or not (0 <= x < w and 0 <= y < h):
                raise ValueError("invalid retained split coordinate")
            expanded = entry.get("expanded")
            if type(expanded) is not bool:
                raise ValueError("invalid retained split expansion state")
            if expanded:
                resolution(2 * w, 2 * h)
            key = (w, h, x, y)
            if key in model._splits:
                raise ValueError("duplicate retained split")
            model._splits[key] = (decoded_color(entry.get("base")), expanded)
        # Reject files whose redundant preview disagrees with the authoritative field.
        preview = source_image(source.get("pixels"), *model.resolution)
        if preview.tobytes() != model.image.tobytes():
            raise ValueError("project pixels disagree with retained field")
        expected = model.to_source().get("refined_cells", [])
        if source.get("refined_cells", []) != expected:
            raise ValueError("project refined_cells disagree with retained field")
        return model
