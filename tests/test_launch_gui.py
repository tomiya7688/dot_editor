"""起動引数つきのGUI（書き出して終了・閉じる操作・終了値）のテスト（xvfb-runなど画面が必要）。"""

import io
import json
import tempfile
import tkinter as tk
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import dot_editor
import launch_args


# {
#   責務: [LaunchGuiTests: 起動引数つきの画面の動作と終了値・結果ファイルを検証する]
#   フィールド: [folder: 一時フォルダ, source: 開く画像, result: 結果ファイル]
# }
class LaunchGuiTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダと開く画像を用意し、Tkを開けなければ飛ばす]
    #   処理: [4x4の画像を作り、画面が使えるかを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = self.folder / "in.png"
        Image.new("RGBA", (4, 4), (0, 255, 0, 255)).save(self.source)
        self.result = self.folder / "result.json"
        self.output = self.folder / "out.png"
        try:
            probe = tk.Tk()
            probe.destroy()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")

    # {
    #   責務: [open_editor: 起動引数からエディタを作る]
    #   処理: [引数を解析し、隠したルートでPixelEditorを作る]
    #   引数: [self: テストケース, argv: 引数のリスト]
    #   戻り値: [PixelEditor]
    # }
    def open_editor(self, argv):
        args = launch_args.parse_launch_args(argv)
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(lambda: dot_editor.widget_exists(root) and root.destroy())
        return dot_editor.PixelEditor(root, launch_args=args)

    # {
    #   責務: [read_result: 結果ファイルを読む]
    #   処理: [UTF-8のJSONとして読む]
    #   引数: [self: テストケース]
    #   戻り値: [辞書]
    # }
    def read_result(self):
        return json.loads(self.result.read_text(encoding="utf-8"))

    # {
    #   責務: [test_export_and_exit: 書き出して終了で終了値0・結果exported・PNGが出ることを確認する]
    #   処理: [項目の見出しを確かめ、実行して終了値・画像・結果・残骸を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_export_and_exit(self):
        editor = self.open_editor(
            ["--open", str(self.source), "--export", str(self.output), "--result", str(self.result)]
        )
        file_menu = editor.editor_menus["ファイル (F)"]
        labels = [
            file_menu.entrycget(i, "label")
            for i in range(file_menu.index(tk.END) + 1)
            if file_menu.type(i) == "command"
        ]
        self.assertTrue(any(label.startswith("out.png へ書き出して終了") for label in labels))
        editor.export_and_exit()
        self.assertEqual(editor.launch_exit_code, 0)
        data = self.read_result()
        self.assertEqual(
            (data["status"], data["output"], data["width"], data["height"]),
            ("exported", str(self.output), 4, 4),
        )
        with Image.open(self.output) as image:
            self.assertEqual(image.size, (4, 4))
        self.assertEqual(
            sorted(item.name for item in self.folder.iterdir()),
            ["in.png", "out.png", "result.json"],
        )

    # {
    #   責務: [test_no_export_item_without_export: --exportが無い起動では書き出しの項目が出ないことを確認する]
    #   処理: [ファイルメニューの見出しに「書き出して終了」が無いことを調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_no_export_item_without_export(self):
        editor = self.open_editor(["--open", str(self.source)])
        file_menu = editor.editor_menus["ファイル (F)"]
        for i in range(file_menu.index(tk.END) + 1):
            if file_menu.type(i) == "command":
                self.assertNotIn("書き出して終了", file_menu.entrycget(i, "label"))

    # {
    #   責務: [test_close_is_cancelled: 書き出さずに閉じると終了値3・cancelledで、書き出し先は作られないことを確認する]
    #   処理: [on_closeを呼び、終了値・結果・画像の有無を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_close_is_cancelled(self):
        editor = self.open_editor(
            ["--open", str(self.source), "--export", str(self.output), "--result", str(self.result)]
        )
        editor.on_close()
        self.assertEqual(editor.launch_exit_code, 3)
        self.assertEqual(self.read_result()["status"], "cancelled")
        self.assertFalse(self.output.exists())

    # {
    #   責務: [test_close_asks_when_dirty: 未保存なら既存の確認を出し、閉じない選択なら終了しないことを確認する]
    #   処理: [描画で未保存にし、確認を「キャンセル」にして閉じず、「いいえ」で終了値3になるかを調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_close_asks_when_dirty(self):
        editor = self.open_editor(
            ["--open", str(self.source), "--export", str(self.output), "--result", str(self.result)]
        )
        editor.perform_edit(editor.commands.paint, 0, 0, (1, 2, 3, 255))
        self.assertTrue(editor.is_dirty())
        with patch("editor_files.messagebox.askyesnocancel", return_value=None):
            editor.on_close()
        self.assertFalse(self.result.exists())
        self.assertTrue(dot_editor.widget_exists(editor.master))
        with patch("editor_files.messagebox.askyesnocancel", return_value=False):
            editor.on_close()
        self.assertEqual(editor.launch_exit_code, 3)
        self.assertEqual(self.read_result()["status"], "cancelled")

    # {
    #   責務: [test_export_failure_then_close_is_error: 書き出し失敗では終了せず、閉じると終了値2・errorになることを確認する]
    #   処理: [存在しないフォルダへの書き出しを失敗させ、エラー表示・生存・閉じた後の結果を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_export_failure_then_close_is_error(self):
        missing = self.folder / "no_such" / "out.png"
        editor = self.open_editor(
            ["--open", str(self.source), "--export", str(missing), "--result", str(self.result)]
        )
        with patch("editor_dialogs.messagebox.showerror") as shown:
            editor.export_and_exit()
        shown.assert_called_once()
        self.assertTrue(dot_editor.widget_exists(editor.master))
        self.assertFalse(self.result.exists())
        editor.on_close()
        self.assertEqual(editor.launch_exit_code, 2)
        data = self.read_result()
        self.assertEqual(data["status"], "error")
        self.assertTrue(data["message"])

    # {
    #   責務: [test_overwrite_replaces_existing: --overwrite付きで既存の書き出し先が置き換わることを確認する]
    #   処理: [既存ファイルを作って書き出し、PNGへ置き換わったことを調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_overwrite_replaces_existing(self):
        self.output.write_bytes(b"old")
        editor = self.open_editor(
            [
                "--open",
                str(self.source),
                "--export",
                str(self.output),
                "--overwrite",
                "--export-size",
                "8",
            ]
        )
        editor.export_and_exit()
        self.assertEqual(editor.launch_exit_code, 0)
        with Image.open(self.output) as image:
            self.assertEqual(image.size, (8, 8))

    # {
    #   責務: [test_main_exit_codes: mainが開始前の誤りで終了値2を返し、結果ファイルへerrorを書くことを確認する]
    #   処理: [不明な引数・既存の書き出し先・読めない対象でmainを呼ぶ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_main_exit_codes(self):
        self.output.write_bytes(b"old")
        cases = [
            ["--bogus", "--result", str(self.result)],
            [
                "--open",
                str(self.source),
                "--export",
                str(self.output),
                "--result",
                str(self.result),
            ],
            ["--open", str(self.folder / "none.png"), "--result", str(self.result)],
        ]
        for argv in cases:
            self.result.unlink(missing_ok=True)
            with self.subTest(argv=argv):
                err = io.StringIO()
                with patch("sys.argv", ["dot_editor.py", *argv]), redirect_stderr(err):
                    self.assertEqual(dot_editor.main(), 2)
                self.assertTrue(err.getvalue())
                data = self.read_result()
                self.assertEqual((data["status"], data["output"]), ("error", None))
                self.assertTrue(data["message"])
        self.assertEqual(self.output.read_bytes(), b"old")

    # {
    #   責務: [test_plain_launch_unchanged: 引数なしのエディタに「書き出して終了」が無く、終了が従来どおりであることを確認する]
    #   処理: [引数なしでエディタを作り、項目の有無とon_closeの終了を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_plain_launch_unchanged(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(lambda: dot_editor.widget_exists(root) and root.destroy())
        editor = dot_editor.PixelEditor(root)
        self.assertIsNone(editor.launch_export_name())
        editor.on_close()
        self.assertFalse(dot_editor.widget_exists(root))


if __name__ == "__main__":
    unittest.main()
