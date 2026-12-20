"""画素の同一性・近似重複・分割間の漏洩を検査する。"""

from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from fractions import Fraction
from typing import Sequence

from ai.dataset.png import RgbaImage

NEAR_DUPLICATE_BITS = 5
HASH_GRID = 8


# {
#   責務: [LeakKey: 漏洩検査に使う1項目の識別情報を保持する]
#   フィールド: [
#     sample_id: 項目の識別子
#     split: train・validation・testのいずれか
#     author: 作者ID
#     work_id: 作品ID
#     pixel_sha256: 元画像の画素のSHA-256
#     average_hash: 平均ハッシュ（64ビット）
#   ]
# }
@dataclass(frozen=True)
class LeakKey:
    sample_id: str
    split: str
    author: str
    work_id: str
    pixel_sha256: str
    average_hash: int


# {
#   責務: [LeakFinding: 分割を跨いで共有された組の情報を保持する]
#   フィールド: [
#     kind: 共有の種類（work・author・pixels・near_duplicate）
#     first_id: 先に見つかった項目の識別子
#     second_id: 後に見つかった項目の識別子
#   ]
# }
@dataclass(frozen=True)
class LeakFinding:
    kind: str
    first_id: str
    second_id: str


# {
#   責務: [pixel_sha256: 画像の幅・高さと画素の内容からSHA-256を作る]
#   処理: [
#     1: 幅と高さを固定長の整数として先頭に置く
#     2: RGBA画素列を続けてハッシュする
#   ]
#   引数: [
#     image: 復号済みのRGBA画像
#   ]
#   戻り値: [16進数のSHA-256文字列]
# }
def pixel_sha256(image: RgbaImage) -> str:
    digest = hashlib.sha256()
    digest.update(struct.pack(">II", image.width, image.height))
    digest.update(image.pixels)
    return digest.hexdigest()


# {
#   責務: [average_hash: 画像の縮小輝度から64ビットの平均ハッシュを作る]
#   処理: [
#     1: 透明部分を白へ合成した輝度を整数で求める
#     2: 8×8の各格子の平均を分数で求める
#     3: 全格子の平均より明るい格子を1とする
#   ]
#   引数: [
#     image: 復号済みのRGBA画像
#   ]
#   戻り値: [64ビットの整数]
# }
def average_hash(image: RgbaImage) -> int:
    width, height, pixels = image.width, image.height, image.pixels
    cells: list[Fraction] = []
    for gy in range(HASH_GRID):
        y0 = (gy * height) // HASH_GRID
        y1 = max(y0 + 1, ((gy + 1) * height) // HASH_GRID)
        for gx in range(HASH_GRID):
            x0 = (gx * width) // HASH_GRID
            x1 = max(x0 + 1, ((gx + 1) * width) // HASH_GRID)
            total = 0
            count = 0
            for y in range(y0, y1):
                for x in range(x0, x1):
                    i = (y * width + x) * 4
                    r, g, b, a = pixels[i], pixels[i + 1], pixels[i + 2], pixels[i + 3]
                    # 輝度を a/255 で重み付けし、透明部分は白（255）とみなす。整数で誤差を出さない
                    luma = (299 * r + 587 * g + 114 * b) * a + 255 * 1000 * (255 - a)
                    total += luma
                    count += 1
            cells.append(Fraction(total, count))
    mean = sum(cells, Fraction(0)) / len(cells)
    bits = 0
    for value in cells:
        bits = (bits << 1) | (1 if value > mean else 0)
    return bits


# {
#   責務: [hamming_distance: 2つのハッシュの異なるビット数を数える]
#   処理: [
#     1: XORを取り、1のビット数を数える
#   ]
#   引数: [
#     first: 1つ目のハッシュ
#     second: 2つ目のハッシュ
#   ]
#   戻り値: [異なるビットの数]
# }
def hamming_distance(first: int, second: int) -> int:
    return bin(first ^ second).count("1")


# {
#   責務: [find_leaks: 分割を跨いで作品・作者・画素・近似画像を共有する組を列挙する]
#   処理: [
#     1: 作品ID・作者ID・画素ハッシュごとに分割が異なる組を集める
#     2: 全組の平均ハッシュの距離が閾値以下の組を集める
#   ]
#   引数: [
#     keys: 検査対象の項目（manifestの順）
#   ]
#   戻り値: [見つかった漏洩の一覧（見つかった順）]
# }
def find_leaks(keys: Sequence[LeakKey]) -> list[LeakFinding]:
    findings: list[LeakFinding] = []
    exact_fields = (
        ("work", lambda k: k.work_id),
        ("author", lambda k: k.author),
        ("pixels", lambda k: k.pixel_sha256),
    )
    for kind, key_of in exact_fields:
        groups: dict[str, list[LeakKey]] = {}
        for key in keys:
            groups.setdefault(key_of(key), []).append(key)
        for members in groups.values():
            for i, first in enumerate(members):
                for second in members[i + 1 :]:
                    if first.split != second.split:
                        findings.append(LeakFinding(kind, first.sample_id, second.sample_id))
    for i, first in enumerate(keys):
        for second in keys[i + 1 :]:
            if first.split == second.split:
                continue
            if hamming_distance(first.average_hash, second.average_hash) <= NEAR_DUPLICATE_BITS:
                findings.append(LeakFinding("near_duplicate", first.sample_id, second.sample_id))
    return findings
