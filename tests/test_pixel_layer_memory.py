"""層ごとの履歴を合計画素数の上限に数えることと、背景サイズの上限検査を検証する。"""

import unittest

from PIL import Image

from canvas_limits import PixelBudgetExceeded
from pixel_layers import LayeredPixelCanvas


# {
#   責務: [LayerMemoryBudgetTests: 履歴の画素を上限に数え、背景サイズの上限を確かめる]
#   フィールド: []
# }
class LayerMemoryBudgetTests(unittest.TestCase):
    # {
    #   責務: [test_constructor_rejects_background_over_budget: 背景サイズが上限を超えるとコンストラクタが拒否することを確認する]
    #   処理: [4×4の背景は上限15では拒否し、上限16では作れることを確かめる。長方形も同様に確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_constructor_rejects_background_over_budget(self):
        with self.assertRaises(PixelBudgetExceeded) as caught:
            LayeredPixelCanvas(4, max_pixels=15)
        self.assertEqual(caught.exception.needed_pixels, 16)
        self.assertEqual(caught.exception.max_pixels, 15)
        # 上限ちょうどは通す（上限内の作成は変えない）。
        self.assertEqual(LayeredPixelCanvas(4, max_pixels=16).size, 4)
        # 長方形（8×4＝32画素）も、上限31では拒否し、上限32では通す。
        with self.assertRaises(PixelBudgetExceeded):
            LayeredPixelCanvas(8, 4, max_pixels=31)
        self.assertEqual(LayeredPixelCanvas(8, 4, max_pixels=32).resolution, (8, 4))

    # {
    #   責務: [test_layer_history_counts_toward_budget: 層ごとの履歴の画素が合計に入り、上限の判定を変えることを確認する]
    #   処理: [
    #     1: 同じ画素を2回塗り、作品の履歴を消しても層ごとの履歴が残ることを確かめる,
    #     2: 層ごとの履歴を含む合計が現在の層だけの合計より大きいことを確かめる,
    #     3: 合計ちょうどの上限では層の追加を拒否し、1画素分の余裕があれば通すことを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_layer_history_counts_toward_budget(self):
        canvas = LayeredPixelCanvas(4, max_pixels=10**9)
        canvas.add_layer("人物")
        canvas.paint(1, 1, (255, 0, 0, 255))
        canvas.paint(1, 1, (0, 255, 0, 255))
        # 作品の履歴を消し、層ごとの履歴だけが残る状態にする。
        canvas._history.clear()
        canvas._future.clear()
        self.assertTrue(canvas.layers["人物"]._history)
        current_only = sum(layer.stored_pixels() for layer in canvas.layers.values())
        total = canvas.stored_pixels()
        self.assertGreater(total, current_only)
        # 合計ちょうどの上限では、16画素の層の追加を拒否する（層も履歴も変わらない）。
        canvas.max_pixels = total
        with self.assertRaises(PixelBudgetExceeded):
            canvas.add_layer("背景2")
        self.assertNotIn("背景2", canvas.layers)
        # 16画素の余裕があれば通す。
        canvas.max_pixels = total + 16
        canvas.add_layer("背景2")
        self.assertIn("背景2", canvas.layers)

    # {
    #   責務: [test_import_within_budget_keeps_new_layer_history_empty: 上限内の画像取込は通り、取り込んだ層に履歴を残さないことを確認する]
    #   処理: [4×4の画像を上限内で取り込み、層の履歴が空で、上限を超える取込は作品を変えないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_import_within_budget_keeps_new_layer_history_empty(self):
        # 上限31は、1枚目は通り、2枚目（合計が31を超える）は拒否するように選ぶ。
        canvas = LayeredPixelCanvas(4, max_pixels=31)
        image = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
        name = canvas.import_image(image)
        self.assertEqual(name, "画像")
        self.assertEqual(canvas.layers[name]._history, [])
        # 取り込んだ層は画像の16画素のほか、空の層の既定の1画素を持つ（既存の数え方）。履歴は数えない。
        self.assertEqual(
            canvas.stored_pixels(), sum(layer.stored_pixels() for layer in canvas.layers.values())
        )
        # もう1枚の取込は上限超過で拒否し、作品は変わらない。
        before_layers = list(canvas.layers)
        with self.assertRaises(PixelBudgetExceeded):
            canvas.import_image(image)
        self.assertEqual(list(canvas.layers), before_layers)


if __name__ == "__main__":
    unittest.main()
