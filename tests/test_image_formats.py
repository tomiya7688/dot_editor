"""BMP・JPEG・GIF・WebPの取込と、拡張子で選ぶ書き出しの回帰テスト。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from pixel_backend import UnsupportedImageError, write_image_file
from pixel_cli import save_project
from pixel_layers import LayeredPixelCanvas

ROOT = Path(__file__).resolve().parents[1] / "src"
RED = (255, 0, 0, 255)
BLUE = (0, 0, 255, 255)


# {
#   責務: [make_picture: 左右で赤と青に分かれた4x4のRGBA画像を作る]
#   処理: [左半分を赤、右半分を青で塗る]
#   引数: [なし]
#   戻り値: [4x4のRGBA画像]
# }
def make_picture() -> Image.Image:
    image = Image.new("RGBA", (4, 4), RED)
    for x in (2, 3):
        for y in range(4):
            image.putpixel((x, y), BLUE)
    return image


# {
#   責務: [ImageFormatTests: 各形式の取込と書き出し、失敗時の挙動を検証する]
#   フィールド: [directory: テスト用一時ディレクトリ、root: 一時作業場所]
# }
class ImageFormatTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時ディレクトリを用意する]
    #   処理: [一時ディレクトリを作り、後片付けを登録する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    # {
    #   責務: [run_cli: pixel_cli.pyを実行して結果を返す]
    #   処理: [一時ディレクトリを作業場所に起動し、期待終了値とTraceback非表示を確認する]
    #   引数: [self: テストケース, arguments: CLI引数列, code: 期待終了値]
    #   戻り値: [CompletedProcess]
    # }
    def run_cli(self, *arguments: object, code: int = 0) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [sys.executable, str(ROOT / "pixel_cli.py"), *(str(a) for a in arguments)],
            cwd=self.root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1"},
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stdout + result.stderr)
        return result

    # {
    #   責務: [make_project: 4x4のレイヤー付きプロジェクトを作り、2色を塗る]
    #   処理: [newで作り、左上を赤、右上を青にする]
    #   引数: [self: テストケース]
    #   戻り値: [プロジェクトのパス]
    # }
    def make_project(self) -> Path:
        project = self.root / "p.json"
        self.run_cli("new", "--size", 4, "--layered", "--output", project)
        self.run_cli("edit", "--project", project, "--paint", 0, 0, "#FF0000")
        self.run_cli("edit", "--project", project, "--paint", 3, 0, "#0000FF")
        return project

    # {
    #   責務: [test_import_adds_normal_layer: 4形式の取込が通常レイヤーの追加になることを確認する]
    #   処理: [各形式をPillowで作り、LayeredPixelCanvas.import_imageで取り込んで層数と画素を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_import_adds_normal_layer(self) -> None:
        picture = make_picture()
        for suffix, exact in ((".bmp", True), (".gif", True), (".webp", True), (".jpg", False)):
            with self.subTest(suffix=suffix):
                path = self.root / f"in{suffix}"
                if suffix == ".webp":
                    picture.save(path, lossless=True)
                else:
                    picture.convert("RGB").save(path) if suffix == ".jpg" else picture.save(path)
                canvas = LayeredPixelCanvas(4)
                canvas.paint(0, 0, (0, 255, 0, 255))
                before = canvas.composite().tobytes()
                self.assertEqual(canvas.import_image(path), "画像")
                self.assertEqual(len(canvas.layers), 2)
                self.assertEqual(list(canvas.layers)[-1], "画像")
                self.assertEqual(canvas.active_layer, "背景")
                top = canvas.layers["画像"].render_resolution(4, 4)
                if exact:
                    self.assertEqual(top.getpixel((0, 0)), RED)
                    self.assertEqual(top.getpixel((3, 3)), BLUE)
                else:
                    red, green, blue, alpha = top.getpixel((0, 0))
                    self.assertGreater(red, 200)
                    self.assertLess(green, 60)
                    self.assertEqual(alpha, 255)
                self.assertTrue(canvas.undo())
                self.assertEqual(len(canvas.layers), 1)
                self.assertEqual(canvas.composite().tobytes(), before)

    # {
    #   責務: [test_import_cli: edit --import-imageが4形式で通常レイヤーを追加することを確認する]
    #   処理: [各形式を取り込み、inspectでレイヤー数が増えたことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_import_cli(self) -> None:
        import json

        project = self.root / "p.json"
        self.run_cli("new", "--size", 4, "--layered", "--output", project)
        for count, suffix in enumerate((".bmp", ".jpg", ".gif", ".webp"), start=2):
            path = self.root / f"in{suffix}"
            make_picture().convert("RGB").save(path)
            self.run_cli("edit", "--project", project, "--import-image", path)
            report = json.loads(self.run_cli("inspect", "--project", project).stdout)
            self.assertEqual(len(report["layers"]), count, report)

    # {
    #   責務: [test_import_broken_fails: 破損入力が失敗し作品を変えないことを確認する]
    #   処理: [各形式の先頭だけを残した入力を取り込み、例外とレイヤー数不変を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_import_broken_fails(self) -> None:
        for suffix in (".bmp", ".jpg", ".gif", ".webp"):
            with self.subTest(suffix=suffix):
                good = self.root / f"good{suffix}"
                make_picture().convert("RGB").save(good)
                broken = self.root / f"broken{suffix}"
                broken.write_bytes(good.read_bytes()[:12])
                canvas = LayeredPixelCanvas(4)
                with self.assertRaises(Exception):
                    canvas.import_image(broken)
                self.assertEqual(len(canvas.layers), 1)
                project = self.make_project()
                self.run_cli("edit", "--project", project, "--import-image", broken, code=2)

    # {
    #   責務: [test_export_formats: 拡張子で選ぶ書き出しが各形式で読み戻せることを確認する]
    #   処理: [CLIのexportで各拡張子へ書き、Pillowで形式と画素を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_export_formats(self) -> None:
        project = self.make_project()
        for name, fmt in (
            ("a.bmp", "BMP"),
            ("a.JPG", "JPEG"),
            ("a.jpeg", "JPEG"),
            ("a.gif", "GIF"),
            ("a.webp", "WEBP"),
            ("a.png", "PNG"),
        ):
            with self.subTest(name=name):
                out = self.root / name
                self.run_cli("export", "--project", project, "--output", out)
                with Image.open(out) as image:
                    self.assertEqual(image.format, fmt)
                    pixels = image.convert("RGBA")
                self.assertEqual(pixels.size, (4, 4))
                if fmt in ("BMP", "GIF", "WEBP", "PNG"):
                    self.assertEqual(pixels.getpixel((0, 0)), RED)
                    self.assertEqual(pixels.getpixel((3, 0)), BLUE)
                    self.assertEqual(pixels.getpixel((1, 1))[3], 0)

    # {
    #   責務: [test_jpeg_composite_rounding: 半透明の白合成が四捨五入であることを確認する]
    #   処理: [alpha=128の赤を書き出し、式(c*a+255*(255-a)+127)//255の値と近いか比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_jpeg_composite_rounding(self) -> None:
        from pixel_backend import _composite_on_white

        image = Image.new("RGBA", (1, 1), (255, 0, 0, 128))
        self.assertEqual(_composite_on_white(image).getpixel((0, 0)), (255, 127, 127))
        out = self.root / "x.jpg"
        write_image_file(image, out)
        with Image.open(out) as saved:
            self.assertEqual(saved.format, "JPEG")

    # {
    #   責務: [test_gif_limits: GIFの256色超・半透明が失敗し、ファイルを作らないことを確認する]
    #   処理: [関数とCLIの両方で検査し、CLIの終了値が1であることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_gif_limits(self) -> None:
        many = Image.new("RGBA", (17, 16))
        many.putdata([(i % 256, i // 256, 0, 255) for i in range(17 * 16)])
        with self.assertRaises(UnsupportedImageError):
            write_image_file(many, self.root / "m.gif")
        self.assertFalse((self.root / "m.gif").exists())
        # 256色ちょうどは書ける。透明を足すと257番号になり失敗する。
        exact = Image.new("RGBA", (16, 16))
        exact.putdata([(i, 0, 0, 255) for i in range(256)])
        write_image_file(exact, self.root / "e.gif")
        exact.putpixel((0, 0), (0, 0, 0, 0))
        write_image_file(exact, self.root / "t.gif")
        over = Image.new("RGBA", (257, 1))
        over.putdata([(i % 256, i // 256, 0, 255) for i in range(256)] + [(0, 0, 0, 0)])
        with self.assertRaises(UnsupportedImageError):
            write_image_file(over, self.root / "t2.gif")
        half = Image.new("RGBA", (2, 2), (1, 2, 3, 128))
        with self.assertRaises(UnsupportedImageError):
            write_image_file(half, self.root / "h.gif")
        # 完全透明はそのまま透明で往復する。
        with Image.open(self.root / "t.gif") as saved:
            self.assertEqual(saved.convert("RGBA").getpixel((0, 0))[3], 0)
        # CLI: 半透明は終了値1でファイルを作らない。
        project = self.root / "p.json"
        canvas = LayeredPixelCanvas(2)
        canvas.paint(0, 0, (17, 34, 51, 128))
        save_project(canvas, project)
        result = self.run_cli(
            "export", "--project", project, "--output", self.root / "c.gif", code=1
        )
        self.assertIn("unsupported_image", result.stderr)
        self.assertFalse((self.root / "c.gif").exists())

    # {
    #   責務: [test_webp_modes: WebPの可逆・非可逆と品質指定の使い方の誤りを確認する]
    #   処理: [可逆は画素一致（透明のRGBも保持）、非可逆はアルファ保持を確認し、不正な組み合わせの終了値2を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_webp_modes(self) -> None:
        image = Image.new("RGBA", (8, 8))
        image.putdata([(x * 30, y * 30, 90, 255 if x else 0) for y in range(8) for x in range(8)])
        write_image_file(image, self.root / "l.webp")
        with Image.open(self.root / "l.webp") as saved:
            self.assertEqual(saved.convert("RGBA").tobytes(), image.tobytes())
        write_image_file(image, self.root / "y.webp", lossy=True, quality=50)
        with Image.open(self.root / "y.webp") as saved:
            lossy = saved.convert("RGBA")
        self.assertEqual(lossy.tobytes()[3::4], image.tobytes()[3::4])
        project = self.make_project()
        out = self.root / "q.webp"
        self.run_cli("export", "--project", project, "--output", out, "--lossy", "--quality", 100)
        self.assertTrue(out.exists())
        bad = (
            ["--quality", "50"],
            ["--lossy", "--quality", "0"],
            ["--lossy", "--quality", "101"],
            ["--lossy", "--quality", "abc"],
        )
        for extra in bad:
            with self.subTest(extra=extra):
                target = self.root / "bad.webp"
                self.run_cli("export", "--project", project, "--output", target, *extra, code=2)
                self.assertFalse(target.exists())
        target = self.root / "bad.png"
        self.run_cli("export", "--project", project, "--output", target, "--lossy", code=2)
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
