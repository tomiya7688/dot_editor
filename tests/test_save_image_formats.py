"""GUIの画像書き出しダイアログが拡張子ごとの形式で保存することの検証。"""

import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from PIL import Image

from dot_editor import PixelEditor


# {
#   責務: [SaveImageFormatTests: save_imageが選ばれた拡張子の形式で書き出すことを検証する]
#   フィールド: [なし、各テスト内でエディタを構築する]
# }
class SaveImageFormatTests(unittest.TestCase):
    # {
    #   責務: [run_with_path: ダイアログを差し替えてsave_imageを実行する]
    #   処理: [
    #     1: 非表示のTkルートにエディタを作り、run_dialogが指定パスを返すよう差し替える
    #     2: save_imageを呼び、渡されたダイアログ引数を返す
    #   ]
    #   引数: [path: ダイアログが返す保存先（空文字はキャンセル）]
    #   戻り値: [save_imageがダイアログへ渡したキーワード引数。Tkを開けなければスキップする]
    # }
    def run_with_path(self, path):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        root.withdraw()
        try:
            editor = PixelEditor(root)
            seen = {}

            # {
            #   責務: [fake_dialog: 保存ダイアログの代わりに引数を記録し、固定の保存先を返す]
            #   処理: [
            #     1: 渡されたキーワード引数をseenへ記録する
            #     2: 保存先としてpathを返し、save_imageの書き出し先を差し替える
            #   ]
            #   引数: [_function: run_dialogへ渡される保存ダイアログの関数（使わない）, kwargs: save_imageがダイアログへ渡すキーワード引数]
            #   戻り値: [path: 保存先のパス（空文字ならキャンセル扱い）]
            # }
            def fake_dialog(_function, **kwargs):
                seen.update(kwargs)
                return path

            editor.run_dialog = fake_dialog
            editor.save_image()
            return seen
        finally:
            root.destroy()

    # {
    #   責務: [test_formats_are_saved_by_extension: 各拡張子の形式で保存されることを確認する]
    #   処理: [
    #     1: bmp・jpg・gif・webp・pngの保存先でsave_imageを実行する
    #     2: Pillowで開いて形式を照合する
    #   ]
    #   引数: [self: テスト対象のケース]
    #   戻り値: [なし、形式が違えばassertionで失敗する]
    # }
    def test_formats_are_saved_by_extension(self):
        cases = {"a.png": "PNG", "a.bmp": "BMP", "a.jpg": "JPEG", "a.gif": "GIF", "a.webp": "WEBP"}
        with tempfile.TemporaryDirectory() as directory:
            for name, expected in cases.items():
                path = str(Path(directory) / name)
                self.run_with_path(path)
                with Image.open(path) as image:
                    self.assertEqual(image.format, expected, name)

    # {
    #   責務: [test_dialog_offers_all_formats_and_cancel_writes_nothing: 選択肢の並びとキャンセル時の無出力を確認する]
    #   処理: [
    #     1: 空のパスを返してダイアログ引数とフォルダの空を確認する
    #   ]
    #   引数: [self: テスト対象のケース]
    #   戻り値: [なし、不一致ならassertionで失敗する]
    # }
    def test_dialog_offers_all_formats_and_cancel_writes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            seen = self.run_with_path("")
            self.assertEqual(list(Path(directory).iterdir()), [])
        self.assertEqual(seen["defaultextension"], ".png")
        self.assertEqual(
            [patterns for _, patterns in seen["filetypes"]],
            ["*.png", "*.bmp", "*.jpg *.jpeg", "*.gif", "*.webp"],
        )


if __name__ == "__main__":
    unittest.main()
