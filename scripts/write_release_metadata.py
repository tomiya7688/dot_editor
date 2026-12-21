"""Write the SHA-256 file and a version/target metadata file next to a release archive."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


# {
#   責務: [sha256_of: ファイルのSHA-256を16進文字列で返す]
#   処理: [1MiBずつ読み込んでハッシュを更新する]
#   引数: [path: 対象ファイル]
#   戻り値: [小文字16進のSHA-256]
# }
def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# {
#   責務: [write_metadata: アーカイブの隣へ.sha256と.metadata.jsonを書く]
#   処理: [
#     1: アーカイブのSHA-256と大きさを求める
#     2: sha256sum互換の1行を<アーカイブ名>.sha256へ書く
#     3: 版・target・SHA-256・大きさを<アーカイブ名>.metadata.jsonへ書く
#   ]
#   引数: [archive: アーカイブのパス, version: 版, target: Rustのtarget]
#   戻り値: [(sha256ファイル, metadataファイル)]
# }
def write_metadata(archive: Path, version: str, target: str) -> tuple[Path, Path]:
    digest = sha256_of(archive)
    sha_file = archive.with_name(archive.name + ".sha256")
    sha_file.write_text(f"{digest}  {archive.name}\n", encoding="utf-8", newline="\n")
    meta_file = archive.with_name(archive.name + ".metadata.json")
    meta = {
        "archive": archive.name,
        "version": version,
        "target": target,
        "sha256": digest,
        "size": archive.stat().st_size,
    }
    meta_file.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n")
    return sha_file, meta_file


# {
#   責務: [main: 引数を読み、メタデータを書いて内容を表示する]
#   処理: [アーカイブの存在を確認し、write_metadataを呼ぶ]
#   引数: [argv: CLI引数、Noneならsys.argvを使用する]
#   戻り値: [正常0]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--target", required=True)
    args = parser.parse_args(argv)
    if not args.archive.is_file():
        raise SystemExit(f"archive not found: {args.archive.name}")
    for written in write_metadata(args.archive, args.version, args.target):
        print(written.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
