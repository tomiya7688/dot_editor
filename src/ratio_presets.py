"""新規作品の比率プリセットの表と、比率ラベルから大きさを求める関数を置く。

規則は docs/design/canvas-size-8k.md の3.8節に従う。画像の読込はこの表を使わない。
"""

from __future__ import annotations

from typing import NamedTuple


# {
#   責務: [RatioPreset: 比率のラベルと、その比率で上限内に収まる大きさの組を表す]
#   フィールド: [
#     label: 比率の表示（例: 16:9）,
#     width: 作品の幅（セル数）,
#     height: 作品の高さ（セル数）
#   ]
#   補足: [画素数は width × height で求める。上限の判定は resolution_field の定数を使う]
# }
class RatioPreset(NamedTuple):
    label: str
    width: int
    height: int


# {
#   責務: [RATIO_PRESETS: 新規作品の比率プリセットの5行（1:1・16:9・9:16・3:2・2:3）を固定する]
#   処理: [上限（1辺8192・総画素33,177,600）内で各比率の最大となる大きさを並べる]
#   フィールド: [RatioPreset の不変なタプル。並び順は画面の表示順に対応する]
#   副作用: [なし]
#   エラー: [なし]
#   補足: [値は設計書3.8節の表に合わせる。3:2と2:3は設計書の旧表（6912×4608）より大きい上限内最大の値]
# }
RATIO_PRESETS = (
    RatioPreset("1:1", 5760, 5760),
    RatioPreset("16:9", 7680, 4320),
    RatioPreset("9:16", 4320, 7680),
    RatioPreset("3:2", 7053, 4702),
    RatioPreset("2:3", 4702, 7053),
)


# {
#   責務: [preset_size: 比率ラベルに対応する新規作品の幅と高さを返す]
#   処理: [
#     1: RATIO_PRESETSからラベルが一致する行を探す
#     2: 見つかった行の幅と高さを組にして返す
#   ]
#   引数: [label: 比率のラベル（例: "16:9"）]
#   戻り値: [(幅, 高さ) のタプル]
#   副作用: [なし]
#   エラー: [表にないラベルなら ValueError を投げる]
# }
def preset_size(label):
    for preset in RATIO_PRESETS:
        if preset.label == label:
            return preset.width, preset.height
    raise ValueError(f"未対応の比率です: {label}")
