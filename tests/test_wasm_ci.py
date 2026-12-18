"""Core の wasm32 ビルド検査がCIに入っていることを確認する（Issue #196 W-1）。"""

from pathlib import Path
import unittest

CI = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"


# {
#   責務: [WasmCiTests: CoreのWebAssemblyビルド検査がCIにあることを保証する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class WasmCiTests(unittest.TestCase):
    # {
    #   責務: [test_core_wasm_build_step: wasm32向けのCoreビルドがCIにあることを検査する]
    #   処理: [
    #     1: ci.ymlを読む
    #     2: wasm32のターゲット追加とCoreのビルド手順を探す
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、無ければ失敗]
    # }
    def test_core_wasm_build_step(self):
        text = CI.read_text(encoding="utf-8")
        self.assertIn("rustup target add wasm32-unknown-unknown", text)
        self.assertIn("-p hyper-dot-core --target wasm32-unknown-unknown", text)


if __name__ == "__main__":
    unittest.main()
