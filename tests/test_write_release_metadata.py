"""Tests for scripts/write_release_metadata.py."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import write_release_metadata


# {
#   責務: [WriteReleaseMetadataTest: write_release_metadata の出力を確認するテストの集まり]
#   処理: [一時ディレクトリに仮のアーカイブを作り、SHA-256とメタデータの内容を期待値と比べる]
#   フィールド: []
# }
class WriteReleaseMetadataTest(unittest.TestCase):
    # {
    #   責務: [test_writes_sha256_and_metadata: SHA-256ファイルとメタデータが正しい値で書かれることを確認する]
    #   処理: [一時アーカイブを作り、write_metadataの出力を期待値と比べる]
    #   引数: [self: テストの実行状態]
    #   戻り値: [なし。不一致ならテスト失敗]
    # }
    def test_writes_sha256_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "hyper-dot-cli-1.2.3-x.tar.gz"
            archive.write_bytes(b"abc")
            sha_file, meta_file = write_release_metadata.write_metadata(archive, "1.2.3", "x")
            expected = hashlib.sha256(b"abc").hexdigest()
            self.assertEqual(sha_file.read_text(encoding="utf-8"), f"{expected}  {archive.name}\n")
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            self.assertEqual(meta["version"], "1.2.3")
            self.assertEqual(meta["target"], "x")
            self.assertEqual(meta["sha256"], expected)
            self.assertEqual(meta["size"], 3)


if __name__ == "__main__":
    unittest.main()
