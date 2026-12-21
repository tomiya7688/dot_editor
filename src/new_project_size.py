"""新規作品ダイアログの大きさ入力を検査する純粋関数を置く（画面を使わない）。"""

from __future__ import annotations

import re

from resolution_field import MAX_DIMENSION, MAX_PIXELS

# 半角数字のみ（任意の先頭マイナス可）の整数表記。int()の "1_6"・"+16"・全角数字を弾くため使う。
_INTEGER_TEXT = re.compile(r"-?[0-9]+")


# {
#   責務: [parse_new_size: 入力欄の文字から新規作品の幅と高さを検査して返す]
#   処理: [
#     1: 幅・高さが半角数字のみ（先頭に任意の "-"）の整数か確認する（空・小数・記号・全角・文字は理由を返す）
#     2: 各辺が1〜MAX_DIMENSIONか確認する
#     3: 総画素数がMAX_PIXELS以下か確認する
#   ]
#   引数: [width_text: 幅の入力文字, height_text: 高さの入力文字]
#   戻り値: [(幅, 高さ, 理由) の組。成功時は理由が空文字、失敗時は幅と高さがNone]
# }
def parse_new_size(width_text, height_text):
    values = []
    for name, text in (("幅", width_text), ("高さ", height_text)):
        # 前後の空白は許し、半角数字以外が混じる入力は int() に渡す前に拒否する。
        candidate = str(text).strip()
        if not _INTEGER_TEXT.fullmatch(candidate):
            return None, None, f"{name}は整数で入力してください。"
        values.append(int(candidate))
    width, height = values
    for name, value in (("幅", width), ("高さ", height)):
        if not 1 <= value <= MAX_DIMENSION:
            return None, None, f"{name}は1〜{MAX_DIMENSION}の範囲で入力してください。"
    if width * height > MAX_PIXELS:
        return (
            None,
            None,
            f"総画素数は{MAX_PIXELS:,}以下にしてください（現在 {width * height:,}）。",
        )
    return width, height, ""
