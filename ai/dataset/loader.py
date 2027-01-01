"""画像と文章のデータセットを読み込み、権利・画像・分割の検査で項目を除外する。"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from ai.dataset.png import MAX_DIMENSION, PngError, PngTooLargeError, RgbaImage, decode_png
from ai.dataset.preprocess import PREPROCESS_SPECS, PreprocessError, apply_preprocess
from ai.dataset.quality import LeakKey, average_hash, find_leaks, pixel_sha256

SPLIT_RANK = {"train": 0, "validation": 1, "test": 2}
REQUIRED_FIELDS = (
    "sample_id",
    "caption",
    "reference_image",
    "group",
    "source",
    "license",
    "usage_permitted",
    "privacy_reviewed",
    "author",
    "work_id",
    "split",
)
# 教師コマンド・正解軌跡・領域ごとの色ラベルを入力に混ぜない（設計書 5節）
FORBIDDEN_FIELDS = frozenset(
    {"commands", "command", "trajectory", "steps", "actions", "color_labels", "regions", "answer"}
)
UNKNOWN_LICENSES = frozenset({"", "unknown", "unverified", "unlicensed"})
DEFAULT_MAX_FILE_BYTES = 8 * 1024 * 1024
DEFAULT_MAX_CAPTION_CHARS = 500


# {
#   責務: [データセット全体の形式が読めないことを表す例外]
#   フィールド: [なし]
# }
class DatasetError(ValueError):
    """データセット全体の形式が読めないことを表す例外（項目単位の除外とは区別する）。"""


# {
#   責務: [1項目を除外すべきことを理由コード付きで伝える内部例外]
#   フィールド: [
#     なし（メッセージに理由コードを入れる）
#   ]
# }
class _EntryRejected(Exception):
    """1項目を除外すべきことを、理由コードと詳細で伝える内部例外。"""


# {
#   責務: [Rejection: 除外した項目と理由を記録する]
#   フィールド: [
#     sample_id: 除外された項目の識別子（不明な場合は #番号）
#     reason: 理由コード（rights_missing 等）
#     detail: 人が読むための補足
#   ]
# }
@dataclass(frozen=True)
class Rejection:
    sample_id: str
    reason: str
    detail: str


# {
#   責務: [Sample: 検査を通過した画像と文章の1組を保持する]
#   フィールド: [
#     sample_id: 項目の識別子
#     caption: 対応する説明文
#     reference_image: データセット内の相対パス（管理用）
#     group: 前処理仕様の名前（pixel64・highres）
#     split: train・validation・testのいずれか
#     source: 出典
#     license: 利用許諾の表示
#     author: 作者ID
#     work_id: 作品ID
#     image_width: 元画像の幅
#     image_height: 元画像の高さ
#     pixel_sha256: 元画像の画素のSHA-256
#     average_hash: 元画像の平均ハッシュ
#     preprocessed_sha256: 前処理後の画素と仕様のSHA-256
#   ]
# }
@dataclass(frozen=True)
class Sample:
    sample_id: str
    caption: str
    reference_image: str
    group: str
    split: str
    source: str
    license: str
    author: str
    work_id: str
    image_width: int
    image_height: int
    pixel_sha256: str
    average_hash: int
    preprocessed_sha256: str

    # {
    #   責務: [actor_view: Actorへ渡してよい内容（caption と制約）だけを返す]
    #   処理: [
    #     1: 説明文と前処理仕様の名前だけを辞書に入れる
    #   ]
    #   引数: []
    #   戻り値: [captionとconstraintsだけを持つ辞書]
    # }
    def actor_view(self) -> dict[str, Any]:
        return {"caption": self.caption, "constraints": {"group": self.group}}


# {
#   責務: [Dataset: 検査後のデータセットと除外の記録を保持する]
#   フィールド: [
#     samples: 採用した項目（manifestの順）
#     rejections: 除外した項目と理由（manifestの順）
#     checksum: 採用項目から作ったSHA-256（再現性の確認用）
#   ]
# }
@dataclass(frozen=True)
class Dataset:
    samples: tuple[Sample, ...]
    rejections: tuple[Rejection, ...]
    checksum: str


# {
#   責務: [_sample_id_of: 項目から識別子を取り出し、無ければ番号で代用する]
#   処理: [
#     1: 辞書で sample_id が文字列として存在すればそれを返す
#     2: そうでなければ #番号 を返す
#   ]
#   引数: [
#     entry: manifestの1項目
#     index: manifest内の番号（0始まり）
#   ]
#   戻り値: [項目の識別子]
# }
def _sample_id_of(entry: Any, index: int) -> str:
    if (
        isinstance(entry, dict)
        and isinstance(entry.get("sample_id"), str)
        and entry["sample_id"].strip()
    ):
        return entry["sample_id"]
    return f"#{index}"


# {
#   責務: [値が空でない文字列かを判定する]
#   処理: [
#     1: 文字列であるかを確かめる
#     2: 空白を除いた長さが1以上か確かめる
#   ]
#   引数: [
#     value: 判定する値
#   ]
#   戻り値: [文字列として空でないならTrue]
# }
def _nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


# {
#   責務: [_resolve_image: 相対パスをデータセットルート内の実ファイルへ解決する]
#   処理: [
#     1: 絶対パス・..・バックスラッシュを拒否する
#     2: 解決後のパスがルートの内側にあるか確かめる
#     3: 実ファイルが無ければ missing_image を投げる
#   ]
#   引数: [
#     root: データセットのルート（解決済み）
#     relative: manifestに書かれた相対パス
#   ]
#   戻り値: [読み込むファイルの絶対パス]
#   エラー: [パスが不正なら invalid_path、無ければ missing_image を投げる]
# }
def _resolve_image(root: Path, relative: Any) -> Path:
    if not _nonempty_text(relative) or "\\" in relative:
        raise _EntryRejected("invalid_path")
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts:
        raise _EntryRejected("invalid_path")
    target = (root / relative).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise _EntryRejected("invalid_path") from exc
    if not target.is_file():
        raise _EntryRejected("missing_image")
    return target


# {
#   責務: [_check_entry: 1項目を権利・文章・画像の順に検査し、通過したものを Sample にする]
#   処理: [
#     1: 禁止項目・必須項目・権利・出典・プライバシーを確かめる
#     2: 説明文・分割・前処理仕様を確かめる
#     3: 画像ファイルの大きさを確かめて読み、PNGとして復号する
#     4: 前処理を適用してハッシュを作る
#   ]
#   引数: [
#     root: データセットのルート（解決済み）
#     entry: manifestの1項目
#     max_file_bytes: 画像ファイルの上限バイト数
#     max_dimension: 画像の幅・高さの上限
#     max_caption_chars: 説明文の上限文字数
#   ]
#   戻り値: [検査を通過した Sample]
#   エラー: [除外すべき項目は _EntryRejected（理由コード付き）を投げる]
# }
def _check_entry(
    root: Path,
    entry: Any,
    max_file_bytes: int,
    max_dimension: int,
    max_caption_chars: int,
) -> Sample:
    if not isinstance(entry, dict):
        raise _EntryRejected("invalid_entry")
    if FORBIDDEN_FIELDS & entry.keys():
        raise _EntryRejected("forbidden_field")
    if any(name not in entry for name in REQUIRED_FIELDS):
        raise _EntryRejected("missing_field")
    if not _nonempty_text(entry["sample_id"]):
        raise _EntryRejected("invalid_entry")
    if not _nonempty_text(entry["source"]) or not _nonempty_text(entry["license"]):
        raise _EntryRejected("rights_missing")
    if str(entry["license"]).strip().lower() in UNKNOWN_LICENSES:
        raise _EntryRejected("rights_missing")
    if entry["usage_permitted"] is None or not isinstance(entry["usage_permitted"], bool):
        raise _EntryRejected("rights_missing")
    if entry["usage_permitted"] is False:
        raise _EntryRejected("rights_denied")
    if entry["privacy_reviewed"] is not True:
        raise _EntryRejected("privacy_not_cleared")
    if not _nonempty_text(entry["author"]) or not _nonempty_text(entry["work_id"]):
        raise _EntryRejected("provenance_missing")
    caption = entry["caption"]
    if not _nonempty_text(caption) or len(caption) > max_caption_chars:
        raise _EntryRejected("invalid_caption")
    if not isinstance(entry["split"], str) or entry["split"] not in SPLIT_RANK:
        raise _EntryRejected("invalid_split")
    if not isinstance(entry["group"], str) or entry["group"] not in PREPROCESS_SPECS:
        raise _EntryRejected("invalid_group")

    path = _resolve_image(root, entry["reference_image"])
    if path.stat().st_size > max_file_bytes:
        raise _EntryRejected("image_too_large")
    try:
        image: RgbaImage = decode_png(path.read_bytes())
    except PngTooLargeError as exc:
        raise _EntryRejected("image_too_large") from exc
    except PngError as exc:
        raise _EntryRejected("image_invalid") from exc
    if max(image.width, image.height) > max_dimension:
        raise _EntryRejected("image_too_large")

    spec = PREPROCESS_SPECS[entry["group"]]
    try:
        processed = apply_preprocess(image, spec)
    except PreprocessError as exc:
        raise _EntryRejected("preprocess_failed") from exc
    prep_digest = hashlib.sha256()
    prep_digest.update(spec.checksum().encode("ascii"))
    prep_digest.update(processed.pixels)

    return Sample(
        sample_id=entry["sample_id"],
        caption=caption,
        reference_image=entry["reference_image"],
        group=entry["group"],
        split=entry["split"],
        source=entry["source"],
        license=entry["license"],
        author=entry["author"],
        work_id=entry["work_id"],
        image_width=image.width,
        image_height=image.height,
        pixel_sha256=pixel_sha256(image),
        average_hash=average_hash(image),
        preprocessed_sha256=prep_digest.hexdigest(),
    )


# {
#   責務: [_resolve_leaks: 分割を跨ぐ共有を検出し、非 train 側の項目を除外する]
#   処理: [
#     1: find_leaks で作品・作者・画素・近似画像の組を列挙する
#     2: 組の中で分割の順位が高い（train から遠い）側を split_leak として除外する
#     3: 既に除外された項目を含む組は読み飛ばす
#   ]
#   引数: [
#     samples: 検査を通過した項目（manifestの順）
#   ]
#   戻り値: [残った項目と、除外の記録の組]
# }
def _resolve_leaks(samples: list[Sample]) -> tuple[list[Sample], list[Rejection]]:
    by_id = {s.sample_id: s for s in samples}
    keys = [
        LeakKey(
            sample_id=s.sample_id,
            split=s.split,
            author=s.author,
            work_id=s.work_id,
            pixel_sha256=s.pixel_sha256,
            average_hash=s.average_hash,
        )
        for s in samples
    ]
    dropped: dict[str, Rejection] = {}
    for finding in find_leaks(keys):
        if finding.first_id in dropped or finding.second_id in dropped:
            continue
        first, second = by_id[finding.first_id], by_id[finding.second_id]
        if SPLIT_RANK[first.split] > SPLIT_RANK[second.split]:
            loser, winner = first, second
        else:
            loser, winner = second, first
        dropped[loser.sample_id] = Rejection(
            loser.sample_id,
            "split_leak",
            f"{finding.kind}: {winner.sample_id} と分割を跨いで共有しています（{winner.split}）",
        )
    kept = [s for s in samples if s.sample_id not in dropped]
    return kept, [dropped[s.sample_id] for s in samples if s.sample_id in dropped]


# {
#   責務: [_dataset_checksum: 採用項目の内容から再現性の確認用SHA-256を作る]
#   処理: [
#     1: 識別子・分割・文章・ハッシュ・仕様名を項目ごとに辞書へ入れる
#     2: 識別子の順に並べたJSONをハッシュする
#   ]
#   引数: [
#     samples: 採用した項目
#   ]
#   戻り値: [16進数のSHA-256文字列]
# }
def _dataset_checksum(samples: list[Sample]) -> str:
    records = [
        {
            "sample_id": s.sample_id,
            "caption": s.caption,
            "split": s.split,
            "group": s.group,
            "author": s.author,
            "work_id": s.work_id,
            "pixel_sha256": s.pixel_sha256,
            "preprocessed_sha256": s.preprocessed_sha256,
        }
        for s in sorted(samples, key=lambda item: item.sample_id)
    ]
    text = json.dumps(records, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# {
#   責務: [load_dataset: manifest.json と画像からデータセットを読み込み、検査して返す]
#   処理: [
#     1: manifest.json を読み、samples の形式を確かめる
#     2: sample_id が重複する項目は全件 duplicate_sample_id として除外する
#     3: 残りの各項目を _check_entry で検査し、除外を記録する
#     4: 分割を跨ぐ共有を _resolve_leaks で除外する
#     5: 同じ画素の重複を後の項目から除外する
#     6: 採用項目の再現性チェックサムを作る
#   ]
#   引数: [
#     root: manifest.json と画像があるディレクトリ
#     max_file_bytes: 画像ファイルの上限バイト数
#     max_dimension: 画像の幅・高さの上限
#     max_caption_chars: 説明文の上限文字数
#   ]
#   戻り値: [採用項目・除外記録・チェックサムを持つ Dataset]
#   エラー: [manifestが読めない・形式が違う場合は DatasetError]
# }
def load_dataset(
    root: Path | str,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_dimension: int = MAX_DIMENSION,
    max_caption_chars: int = DEFAULT_MAX_CAPTION_CHARS,
) -> Dataset:
    base = Path(root).resolve()
    try:
        manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DatasetError("manifest.json を読めません") from exc
    if not isinstance(manifest, dict) or not isinstance(manifest.get("samples"), list):
        raise DatasetError("manifest.json に samples の配列がありません")

    accepted: list[Sample] = []
    rejections: list[Rejection] = []
    seen_pixels: dict[str, str] = {}
    ids = [_sample_id_of(entry, index) for index, entry in enumerate(manifest["samples"])]
    id_counts = Counter(ids)
    for index, entry in enumerate(manifest["samples"]):
        sample_id = ids[index]
        if id_counts[sample_id] > 1:
            rejections.append(
                Rejection(
                    sample_id,
                    "duplicate_sample_id",
                    f"sample_id が {id_counts[sample_id]} 件あるため、すべて除外しました",
                )
            )
            continue
        try:
            sample = _check_entry(base, entry, max_file_bytes, max_dimension, max_caption_chars)
        except _EntryRejected as exc:
            rejections.append(Rejection(sample_id, str(exc), "検査で除外しました"))
            continue
        accepted.append(sample)

    kept, leak_rejections = _resolve_leaks(accepted)
    rejections.extend(leak_rejections)
    final: list[Sample] = []
    for sample in kept:
        if sample.pixel_sha256 in seen_pixels:
            rejections.append(
                Rejection(
                    sample.sample_id,
                    "duplicate_pixels",
                    f"{seen_pixels[sample.pixel_sha256]} と同じ画素です",
                )
            )
            continue
        seen_pixels[sample.pixel_sha256] = sample.sample_id
        final.append(sample)
    return Dataset(
        samples=tuple(final),
        rejections=tuple(rejections),
        checksum=_dataset_checksum(final),
    )
