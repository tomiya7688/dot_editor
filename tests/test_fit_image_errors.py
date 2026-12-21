"""fit_image が画像として読めない入力を ValueError に統一することの回帰テスト。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from pixel_backend import PixelCanvas
from pixel_layers import LayeredPixelCanvas


# {
#   責務: [write_bytes: テスト用の一時ファイルへ任意のバイト列を書く]
#   処理: [一時ディレクトリ内に指定の名前でバイト列を書き、そのパスを返す]
#   引数: [directory: 一時ディレクトリ, name: ファイル名, data: 書くバイト列]
#   戻り値: [書いたファイルのパス]
# }
def write_bytes(directory: Path, name: str, data: bytes) -> Path:
    path = directory / name
    path.write_bytes(data)
    return path


# {
#   責務: [FitImageErrorTests: fit_imageと層への画像取込のエラー変換と正常系を確かめる]
#   処理: [テストごとに一時ディレクトリを作り、不正な画像と正常な画像を入力する]
#   フィールド: [directory: テスト用の一時ディレクトリ]
#   副作用: [テストごとに一時ディレクトリへファイルを書く]
#   補足: [読めない画像はValueError、存在しないファイルはOSErrorのままであることを確かめる]
# }
class FitImageErrorTests(unittest.TestCase):
    # {
    #   責務: [setUp: テストごとに一時ディレクトリを用意する]
    #   処理: [TemporaryDirectoryを開き、tearDownで閉じられるよう保持する]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [一時ディレクトリを作る]
    # }
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.directory = Path(self._temp.name)

    # {
    #   責務: [tearDown: テストで作った一時ディレクトリを削除する]
    #   処理: [TemporaryDirectoryを閉じる]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [一時ディレクトリを削除する]
    # }
    def tearDown(self) -> None:
        self._temp.cleanup()

    # {
    #   責務: [test_non_image_file_raises_value_error: 画像でないファイルがValueErrorになることを確かめる]
    #   処理: [画像でないバイト列をfit_imageへ渡し、ValueErrorを期待する]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_non_image_file_raises_value_error(self) -> None:
        path = write_bytes(self.directory, "notes.png", b"this is not an image")
        with self.assertRaises(ValueError):
            PixelCanvas.fit_image(path, (4, 4))

    # {
    #   責務: [test_truncated_png_raises_value_error: 途中で切れたPNGがValueErrorになることを確かめる]
    #   処理: [正しいPNGの前半だけを書き、fit_imageへ渡してValueErrorを期待する]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_truncated_png_raises_value_error(self) -> None:
        good = self.directory / "good.png"
        Image.new("RGBA", (16, 16), (255, 0, 0, 255)).save(good, format="PNG")
        data = good.read_bytes()
        path = write_bytes(self.directory, "truncated.png", data[: len(data) // 2])
        with self.assertRaises(ValueError):
            PixelCanvas.fit_image(path, (4, 4))

    # {
    #   責務: [test_empty_file_raises_value_error: 空ファイルがValueErrorになることを確かめる]
    #   処理: [0バイトのファイルをfit_imageへ渡し、ValueErrorを期待する]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_empty_file_raises_value_error(self) -> None:
        path = write_bytes(self.directory, "empty.png", b"")
        with self.assertRaises(ValueError):
            PixelCanvas.fit_image(path, (4, 4))

    # {
    #   責務: [test_layer_import_of_unreadable_image_keeps_project: 層への取込で読めない画像を拒否し作品を変えないことを確かめる]
    #   処理: [読めないファイルを取り込み、ValueErrorと作品の不変を確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_layer_import_of_unreadable_image_keeps_project(self) -> None:
        path = write_bytes(self.directory, "bad.png", b"broken")
        canvas = LayeredPixelCanvas(4, 4)
        before = canvas.to_source()
        with self.assertRaises(ValueError):
            canvas.import_image(path)
        self.assertEqual(canvas.to_source(), before)

    # {
    #   責務: [test_missing_file_still_raises_os_error: 存在しないファイルが従来どおりOSErrorのままであることを確かめる]
    #   処理: [存在しないパスをfit_imageへ渡し、OSErrorかつValueErrorでないことを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_missing_file_still_raises_os_error(self) -> None:
        with self.assertRaises(OSError) as context:
            PixelCanvas.fit_image(self.directory / "missing.png", (4, 4))
        self.assertNotIsInstance(context.exception, ValueError)

    # {
    #   責務: [test_valid_file_result_is_unchanged: 正常な画像ファイルの結果が変わらないことを確かめる]
    #   処理: [2x2のPNGを4x4へ合わせ、大きさ・中央配置・同一の画素を確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_valid_file_result_is_unchanged(self) -> None:
        source = Image.new("RGBA", (2, 2), (0, 0, 255, 255))
        path = self.directory / "valid.png"
        source.save(path, format="PNG")
        fitted = PixelCanvas.fit_image(path, (4, 4))
        self.assertEqual(fitted.size, (4, 4))
        self.assertEqual(fitted.mode, "RGBA")
        self.assertEqual(fitted.getpixel((1, 1)), (0, 0, 255, 255))
        self.assertEqual(fitted.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertEqual(
            fitted.tobytes(),
            PixelCanvas.fit_image(source, (4, 4)).tobytes(),
        )

    # {
    #   責務: [test_image_object_input_is_unchanged: 画像オブジェクトの入力が従来どおり動くことを確かめる]
    #   処理: [8x4のRGB画像を4x4へ縮小し、中央の画素を確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_image_object_input_is_unchanged(self) -> None:
        source = Image.new("RGB", (8, 4), (10, 20, 30))
        fitted = PixelCanvas.fit_image(source, (4, 4))
        self.assertEqual(fitted.size, (4, 4))
        self.assertEqual(fitted.getpixel((2, 1)), (10, 20, 30, 255))


if __name__ == "__main__":
    unittest.main()
