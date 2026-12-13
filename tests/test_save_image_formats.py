"""GUIの画像書き出しダイアログが拡張子ごとの形式で保存することの検証。"""

import tempfile
import tkinter as tk
import unittest
from unittest import mock
from pathlib import Path

from PIL import Image

from dot_editor import PixelEditor
from pixel_commands import PixelCommandAPI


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
            #     2: 非可逆の確認にはFalseを返し、保存先としてpathを返し、save_imageの書き出し先を差し替える
            #   ]
            #   引数: [_function: run_dialogへ渡される保存ダイアログの関数（使わない）, _args: 位置引数（使わない）, kwargs: save_imageがダイアログへ渡すキーワード引数]
            #   戻り値: [path: 保存先のパス（空文字ならキャンセル扱い）]
            # }
            def fake_dialog(_function, *_args, **kwargs):
                # WebPの非可逆の確認には「いいえ」（可逆）と答える
                if getattr(_function, "__name__", "") == "askyesno":
                    return False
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

    # {
    #   責務: [run_webp_flow: 対話と書き出しを差し替えて、保存先ごとのsave_imageの呼び出しを記録する]
    #   処理: [
    #     1: run_dialogを関数ごとに分岐する偽物にし、export_pngを記録用の偽物にする
    #     2: save_imageを実行し、聞かれた対話の関数と書き出しの引数を返す
    #   ]
    #   引数: [path: 保存先, lossy_answer: 非可逆の確認への回答, quality_answer: 品質入力への回答（Noneはキャンセル）]
    #   戻り値: [(askされた関数名の一覧, export_pngの呼び出し一覧)。Tkを開けなければスキップする]
    # }
    def run_webp_flow(self, path, lossy_answer, quality_answer):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        root.withdraw()
        try:
            editor = PixelEditor(root)
            asked = []
            exported = []

            # {
            #   責務: [fake_dialog: 対話関数ごとに固定の回答を返す]
            #   処理: [
            #     1: 保存ダイアログは保存先、askyesnoとaskintegerは用意した回答を返す
            #   ]
            #   引数: [function: run_dialogへ渡される関数, _args: 位置引数（使わない）, _kwargs: キーワード引数（使わない）]
            #   戻り値: [対話の回答]
            # }
            def fake_dialog(function, *_args, **_kwargs):
                asked.append(function.__name__)
                if function.__name__ == "asksaveasfilename":
                    return path
                if function.__name__ == "askyesno":
                    return lossy_answer
                return quality_answer

            # {
            #   責務: [fake_export: export_pngの引数を記録する]
            #   処理: [1: 保存先とキーワード引数を記録する]
            #   引数: [target: 保存先, kwargs: lossyとquality]
            #   戻り値: [なし]
            # }
            def fake_export(target, **kwargs):
                exported.append((target, kwargs))

            editor.run_dialog = fake_dialog
            # commandsは都度生成されるため、クラス側の書き出しを差し替える
            with mock.patch.object(
                PixelCommandAPI,
                "export_png",
                lambda _self, target, **kwargs: fake_export(target, **kwargs),
            ):
                editor.save_image()
            return asked, exported
        finally:
            root.destroy()

    # {
    #   責務: [test_webp_lossy_passes_quality: 非可逆と品質40が書き出しへ渡ることを確認する]
    #   処理: [1: 非可逆を選び品質40を答える]
    #   引数: [self: テスト対象のケース]
    #   戻り値: [なし、不一致ならassertionで失敗する]
    # }
    def test_webp_lossy_passes_quality(self):
        asked, exported = self.run_webp_flow("a.webp", True, 40)
        self.assertEqual(asked, ["asksaveasfilename", "askyesno", "askinteger"])
        self.assertEqual(exported, [("a.webp", {"lossy": True, "quality": 40})])

    # {
    #   責務: [test_webp_no_keeps_lossless: 「いいえ」なら可逆で品質を聞かないことを確認する]
    #   処理: [1: 非可逆の確認にFalseを答える]
    #   引数: [self: テスト対象のケース]
    #   戻り値: [なし、不一致ならassertionで失敗する]
    # }
    def test_webp_no_keeps_lossless(self):
        asked, exported = self.run_webp_flow("a.webp", False, 40)
        self.assertEqual(asked, ["asksaveasfilename", "askyesno"])
        self.assertEqual(exported, [("a.webp", {"lossy": False, "quality": None})])

    # {
    #   責務: [test_webp_quality_cancel_saves_nothing: 品質入力のキャンセルで保存しないことを確認する]
    #   処理: [1: 非可逆を選び品質入力でNoneを返す]
    #   引数: [self: テスト対象のケース]
    #   戻り値: [なし、不一致ならassertionで失敗する]
    # }
    def test_webp_quality_cancel_saves_nothing(self):
        _asked, exported = self.run_webp_flow("a.webp", True, None)
        self.assertEqual(exported, [])

    # {
    #   責務: [test_png_asks_nothing_extra: PNGでは追加の対話が出ないことを確認する]
    #   処理: [1: PNGの保存先で実行し、保存ダイアログ以外が呼ばれないことを見る]
    #   引数: [self: テスト対象のケース]
    #   戻り値: [なし、不一致ならassertionで失敗する]
    # }
    def test_png_asks_nothing_extra(self):
        asked, exported = self.run_webp_flow("a.png", True, 40)
        self.assertEqual(asked, ["asksaveasfilename"])
        self.assertEqual(exported, [("a.png", {"lossy": False, "quality": None})])


if __name__ == "__main__":
    unittest.main()
