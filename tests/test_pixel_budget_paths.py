"""拡大・新規作成・読込の経路が合計画素数の上限を判定することを確かめる。"""

import unittest
from unittest.mock import patch

from canvas_limits import PixelBudgetExceeded
from pixel_backend import PixelCanvas
from pixel_commands import PixelCommandAPI, canvas_from_source
from pixel_layers import LayeredPixelCanvas


# {
#   責務: [PixelBudgetPathTests: 上限を超える拡大・作成・読込が拒否され、作品が変わらないことを検証する]
#   フィールド: []
# }
class PixelBudgetPathTests(unittest.TestCase):
    # {
    #   責務: [test_layered_enlarge_is_rejected: 全層の拡大が上限を超える場合に拒否することを検証する]
    #   処理: [3操作それぞれで例外と、作品データ・履歴が変わらないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_layered_enlarge_is_rejected(self):
        model = LayeredPixelCanvas(4, max_pixels=100)
        model.add_layer("上")
        before = model.to_source()
        history = len(model._history)
        for action in (
            lambda: model.set_resolution(8),
            lambda: model.resize(8),
            model.upscale,
            PixelCommandAPI(model).upscale,
        ):
            with self.assertRaises(PixelBudgetExceeded):
                action()
            self.assertEqual(model.to_source(), before)
            self.assertEqual(len(model._history), history)

    # {
    #   責務: [test_layered_shrink_is_allowed: 上限を下げた後でも縮小できることを検証する]
    #   処理: [上限を超える作品を縮小し、解像度が変わることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_layered_shrink_is_allowed(self):
        model = LayeredPixelCanvas(8)
        model.max_pixels = 1
        self.assertTrue(model.set_resolution(4))

    # {
    #   責務: [test_single_enlarge_uses_configured_limit: 単一作品の拡大が設定の上限で判定されることを検証する]
    #   処理: [拒否時に作品が変わらないことと、上限ちょうどは通ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_single_enlarge_uses_configured_limit(self):
        api = PixelCommandAPI(PixelCanvas(4), max_pixels=64)
        before = api.canvas.to_source()
        for action in (lambda: api.set_resolution(9), api.upscale):
            api.max_pixels = 63
            with self.assertRaises(PixelBudgetExceeded):
                action()
            self.assertEqual(api.canvas.to_source(), before)
        api.max_pixels = 64
        self.assertTrue(api.upscale())

    # {
    #   責務: [test_new_applies_limit: newに渡した上限が作成と作品に効くことを検証する]
    #   処理: [単一・レイヤー付きで超過を拒否し、作成後の拡大も拒否することを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_new_applies_limit(self):
        for layered in (False, True):
            with self.subTest(layered=layered):
                with self.assertRaises(PixelBudgetExceeded):
                    PixelCommandAPI.new(4, layered=layered, max_pixels=15)
                api = PixelCommandAPI.new(4, layered=layered, max_pixels=40)
                with self.assertRaises(PixelBudgetExceeded):
                    api.upscale()

    # {
    #   責務: [test_single_load_rejects_before_allocation: 単一作品の読込が画像を作る前に拒否することを検証する]
    #   処理: [from_sourceが呼ばれないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_single_load_rejects_before_allocation(self):
        source = {"retained_field": [{"resolution": [8, 8]}]}
        with patch.object(PixelCanvas, "from_source") as restore:
            with self.assertRaises(PixelBudgetExceeded):
                canvas_from_source(source, max_pixels=63)
        restore.assert_not_called()


if __name__ == "__main__":
    unittest.main()
