"""Windows署名検査テストの共通処理（一時配布ディレクトリと検査スクリプトの実行）。"""

import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_windows_signatures.ps1"
WORKER = ROOT / "scripts" / "verify_windows_signatures_worker.ps1"
BOUNDED_PROCESS = ROOT / "scripts" / "invoke_bounded_process.ps1"
SIGNATURE_JOB = ROOT / "scripts" / "enter_signature_job.ps1"


# {
#   責務: [SignatureTestSupport: 署名検査テストで共通に使う一時領域の準備と検査スクリプトの実行を提供する]
#   フィールド: [temporary: 自動削除する一時領域, directory: 検査対象ディレクトリ]
# }
class SignatureTestSupport:
    # {
    #   責務: [setUp: 検査する一時配布ディレクトリを準備する]
    #   処理: [1: 指定された一時領域の下に作業領域を作る, 2: 自動削除を登録する]
    #   引数: [self: テストインスタンス]
    #   戻り値: [なし]
    # }
    def setUp(self):
        # 開発者環境ではEドライブの専用領域を渡し、Cドライブへ作業物を置かない。
        self.temporary = tempfile.TemporaryDirectory(dir=os.environ.get("DOT_EDITOR_TEST_TEMP"))
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    # {
    #   責務: [run_verifier: 子PowerShellで配布物の検査を実行する]
    #   処理: [1: 検査対象を引数として渡す, 2: 終了値と診断を返す]
    #   引数: [self: テストインスタンス]
    #   戻り値: [終了値と標準出力・標準エラー]
    # }
    def run_verifier(self):
        # 対象名をシェル文字列に連結せず、引数としてそのまま渡す。
        return subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-File", str(SCRIPT), str(self.directory)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
