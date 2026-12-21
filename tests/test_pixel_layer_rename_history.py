"""層の改名が取り消し履歴の見積もり（新規パッチのバイト数）を変えないことを検証する。"""

import unittest

from pixel_layers import LayeredPixelCanvas, created_patch_bytes


# {
#   責務: [LayerRenameHistoryTests: 改名で既存パッチが新規と数えられないことを確認する]
#   フィールド: []
# }
class LayerRenameHistoryTests(unittest.TestCase):
    # {
    #   責務: [test_rename_creates_no_new_patch_bytes: 編集後に改名しても新規パッチのバイト数が0になることを確認する]
    #   処理: [層を作って画素を塗り、塗った後の状態を基準にして改名し、前後の状態のバイト数を比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_rename_creates_no_new_patch_bytes(self):
        canvas = LayeredPixelCanvas(4)
        canvas.add_layer("人物")
        canvas.paint(1, 1, (255, 0, 0, 255))
        before_rename = canvas._state()
        self.assertTrue(canvas.rename_layer("人物レイヤー"))
        after_rename = canvas._state()
        # 既存のパッチは改名の前後で同じ画像のため、新しく作られたバイトはない。
        self.assertEqual(created_patch_bytes(before_rename, after_rename), 0)

    # {
    #   責務: [test_rename_of_background_creates_no_new_patch_bytes: 既定の背景層を改名しても新規バイトが0になることを確認する]
    #   処理: [背景層に画素を塗ってから背景以外の名前へ改名し、前後の状態のバイト数を比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_rename_of_background_creates_no_new_patch_bytes(self):
        canvas = LayeredPixelCanvas(4)
        canvas.paint(0, 0, (1, 2, 3, 255))
        canvas.add_layer("上")
        before_rename = canvas._state()
        self.assertTrue(canvas.rename_layer("下地", "背景"))
        after_rename = canvas._state()
        # 背景の既存パッチは改名後も同じ画像のため、新しく作られたバイトはない。
        self.assertEqual(created_patch_bytes(before_rename, after_rename), 0)

    # {
    #   責務: [test_edit_after_rename_still_counts_new_patch_bytes: 改名の後の編集で増えたバイトは従来どおり数えることを確認する]
    #   処理: [改名後に画素を塗り、改名後の状態を基準にした新規バイト数が正であることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_edit_after_rename_still_counts_new_patch_bytes(self):
        canvas = LayeredPixelCanvas(4)
        canvas.add_layer("人物")
        canvas.rename_layer("人物レイヤー")
        before_paint = canvas._state()
        canvas.paint(2, 2, (0, 255, 0, 255))
        after_paint = canvas._state()
        # 塗った分は新しいパッチとして数える（0より大きい）。
        self.assertGreater(created_patch_bytes(before_paint, after_paint), 0)


if __name__ == "__main__":
    unittest.main()
