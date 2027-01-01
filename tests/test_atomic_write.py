"""一時ファイルへ書いてから置き換える保存処理の失敗時の挙動を確かめる。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import atomic_file
import canvas_limits
import pixel_image_export
import ui_prefs
from canvas_limits import CanvasLimitsError
from ui_prefs import UiPrefsError


# {
#   責務: [AtomicWriteFailureTests: 置換や同期が失敗しても元のファイルが残り、一時ファイルが残らないことを検証する]
#   フィールド: []
# }
class AtomicWriteFailureTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダと保存先のパスを用意する]
    #   処理: [一時フォルダを作り、その中に保存先のパスを決める]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)

    # {
    #   責務: [tearDown: 一時フォルダを消す]
    #   処理: [一時フォルダを片付ける]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def tearDown(self):
        self.temp.cleanup()

    # {
    #   責務: [leftover_temporaries: フォルダに残った一時ファイルの名前を返す]
    #   処理: [拡張子が.tmpのファイルを列挙する]
    #   引数: [self: テストケース]
    #   戻り値: [一時ファイル名のリスト]
    # }
    def leftover_temporaries(self):
        return [p.name for p in self.folder.iterdir() if p.suffix == ".tmp"]

    # {
    #   責務: [test_canvas_replace_failure_keeps_original: 上限設定の置換が失敗したら元の内容が残り、一時ファイルも残らないことを検証する]
    #   処理: [
    #     1: 8192を保存する
    #     2: os.replaceを失敗させて別の値を保存し、io例外になることを確かめる
    #     3: 元の値と一時ファイルの有無を確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_canvas_replace_failure_keeps_original(self):
        path = self.folder / "canvas_limits.json"
        canvas_limits.save_canvas_limits(8192, path)
        before = path.read_bytes()
        with patch("os.replace", side_effect=OSError("置換できない")):
            with self.assertRaises(CanvasLimitsError) as caught:
                canvas_limits.save_canvas_limits(4096, path)
        self.assertEqual(caught.exception.reason, "io")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.leftover_temporaries(), [])

    # {
    #   責務: [test_canvas_sync_failure_keeps_original: 上限設定の同期が失敗しても元の内容と後始末が保たれることを検証する]
    #   処理: [
    #     1: 8192を保存する
    #     2: os.fsyncを失敗させて保存し、io例外になることを確かめる
    #     3: 元の値と一時ファイルの有無を確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_canvas_sync_failure_keeps_original(self):
        path = self.folder / "canvas_limits.json"
        canvas_limits.save_canvas_limits(8192, path)
        before = path.read_bytes()
        with patch("os.fsync", side_effect=OSError("同期できない")):
            with self.assertRaises(CanvasLimitsError) as caught:
                canvas_limits.save_canvas_limits(4096, path)
        self.assertEqual(caught.exception.reason, "io")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.leftover_temporaries(), [])

    # {
    #   責務: [test_ui_prefs_replace_failure_keeps_original: 画面設定の置換が失敗したら元の内容が残り、一時ファイルも残らないことを検証する]
    #   処理: [
    #     1: 既定の開閉を保存する
    #     2: os.replaceを失敗させて別の開閉を保存し、io例外になることを確かめる
    #     3: 元の内容と一時ファイルの有無を確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_ui_prefs_replace_failure_keeps_original(self):
        path = self.folder / "ui_prefs.json"
        ui_prefs.save_ui_prefs(ui_prefs.DEFAULT_GROUPS_OPEN, path=path)
        before = path.read_bytes()
        changed = dict(ui_prefs.DEFAULT_GROUPS_OPEN, color=False)
        with patch("os.replace", side_effect=OSError("置換できない")):
            with self.assertRaises(UiPrefsError) as caught:
                ui_prefs.save_ui_prefs(changed, path=path)
        self.assertEqual(caught.exception.reason, "io")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.leftover_temporaries(), [])

    # {
    #   責務: [test_ui_prefs_sync_failure_keeps_original: 画面設定の同期が失敗しても元の内容と後始末が保たれることを検証する]
    #   処理: [
    #     1: 既定の開閉を保存する
    #     2: os.fsyncを失敗させて保存し、io例外になることを確かめる
    #     3: 元の内容と一時ファイルの有無を確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_ui_prefs_sync_failure_keeps_original(self):
        path = self.folder / "ui_prefs.json"
        ui_prefs.save_ui_prefs(ui_prefs.DEFAULT_GROUPS_OPEN, path=path)
        before = path.read_bytes()
        changed = dict(ui_prefs.DEFAULT_GROUPS_OPEN, color=False)
        with patch("os.fsync", side_effect=OSError("同期できない")):
            with self.assertRaises(UiPrefsError) as caught:
                ui_prefs.save_ui_prefs(changed, path=path)
        self.assertEqual(caught.exception.reason, "io")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.leftover_temporaries(), [])

    # {
    #   責務: [test_non_bytes_data_removes_temporary_and_reraises: bytes以外の内容で書けなくても一時ファイルが残らず、TypeErrorがそのまま送り直されることを検証する]
    #   処理: [
    #     1: 文字列を内容にして共通の保存処理を呼ぶ
    #     2: TypeErrorが送り直されることを確かめる
    #     3: 保存先が作られず、一時ファイルも残らないことを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_non_bytes_data_removes_temporary_and_reraises(self):
        path = self.folder / "atomic.json"
        with self.assertRaises(TypeError):
            atomic_file.write_atomic_bytes(path, "bytesではない文字列")
        self.assertFalse(path.exists())
        self.assertEqual(self.leftover_temporaries(), [])

    # {
    #   責務: [test_success_leaves_no_temporary_and_creates_parent: 成功時は一時ファイルが残らず、無い親フォルダも作られることを検証する]
    #   処理: [存在しない親フォルダの下へ上限設定を保存し、ファイルができて一時ファイルが無いことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_success_leaves_no_temporary_and_creates_parent(self):
        path = self.folder / "nested" / "canvas_limits.json"
        canvas_limits.save_canvas_limits(8192, path)
        self.assertTrue(path.exists())
        self.assertEqual(list(path.parent.glob("*.tmp")), [])
        self.assertEqual(canvas_limits.read_canvas_limits(path), 8192)

    # {
    #   責務: [test_image_export_replace_failure_keeps_original: 画像の書き出しの置換が失敗したら既存の画像が残り、一時ファイルも残らないことを検証する]
    #   処理: [
    #     1: 既存の画像ファイルを用意する
    #     2: os.replaceを失敗させて同じ先へ書き出し、OSErrorになることを確かめる
    #     3: 既存の画像のバイト列と一時ファイルの有無を確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_image_export_replace_failure_keeps_original(self):
        path = self.folder / "out.bmp"
        pixel_image_export.write_image_file(Image.new("RGBA", (2, 2), (255, 0, 0, 255)), path)
        before = path.read_bytes()
        with patch("os.replace", side_effect=OSError("置換できない")):
            with self.assertRaises(OSError):
                pixel_image_export.write_image_file(
                    Image.new("RGBA", (2, 2), (0, 0, 255, 255)), path
                )
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.leftover_temporaries(), [])


if __name__ == "__main__":
    unittest.main()
