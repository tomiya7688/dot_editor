"""起動引数の解析・結果ファイル・一時ファイル経由の書き出し・読込の単体テスト（画面を使わない）。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import launch_args
from launch_args import LaunchArgsError, parse_launch_args
from pixel_commands import PixelCommandAPI
from pixel_layers import LayeredPixelCanvas


# {
#   責務: [ParseTests: 起動引数の解析の正常系と誤りを検証する]
#   フィールド: []
# }
class ParseTests(unittest.TestCase):
    # {
    #   責務: [test_all_options: 全引数を指定した解析結果を確認する]
    #   処理: [全引数を渡し、各フィールドの値を比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_all_options(self):
        args = parse_launch_args(
            "--open a.png --canvas 8 --export o.png --export-size 16 32 --overwrite --result r.json".split()
        )
        self.assertEqual(args.open_path, "a.png")
        self.assertEqual(args.canvas, (8, 8))
        self.assertEqual(args.export_path, "o.png")
        self.assertEqual(args.export_size, (16, 32))
        self.assertTrue(args.overwrite)
        self.assertEqual(args.result_path, "r.json")

    # {
    #   責務: [test_minimal_and_project: --openだけと作品JSONの解析を確認する]
    #   処理: [最小の引数と.JSON（大文字）を解析する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_minimal_and_project(self):
        args = parse_launch_args(["--open", "a.JPG"])
        self.assertEqual(args, launch_args.LaunchArgs(open_path="a.JPG"))
        self.assertIsNone(parse_launch_args(["--open", "w.json"]).canvas)
        self.assertEqual(
            parse_launch_args(["--open", "a.png", "--canvas", "4", "6"]).canvas, (4, 6)
        )

    # {
    #   責務: [test_rejects_invalid: 誤りの引数がすべてLaunchArgsErrorになることを確認する]
    #   処理: [不明な引数・--open無し・値の誤り・上限超え・組合せの誤りを順に渡す]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_rejects_invalid(self):
        bad = [
            [],
            ["--bogus"],
            ["--export", "o.png"],
            ["--result", "r.json"],
            ["--open"],
            ["--open", "a.png", "b.png"],
            ["--open", "a.txt"],
            ["--open", "a.png", "--open", "b.png"],
            ["--open", "a.png", "--canvas"],
            ["--open", "a.png", "--canvas", "0"],
            ["--open", "a.png", "--canvas", "-3"],
            ["--open", "a.png", "--canvas", "x"],
            ["--open", "a.png", "--canvas", "1", "2", "3"],
            ["--open", "a.png", "--canvas", "8193"],
            ["--open", "a.png", "--canvas", "8192", "8192"],
            ["--open", "a.png", "--export-size", "8"],
            ["--open", "a.png", "--overwrite"],
            ["--open", "a.png", "--export", "o.jpg"],
            ["--open", "a.png", "--export", "o.png", "--export-size", "9000"],
            ["--open", "a.png", "--overwrite", "yes", "--export", "o.png"],
        ]
        for argv in bad:
            with self.subTest(argv=argv), self.assertRaises(LaunchArgsError):
                parse_launch_args(argv)

    # {
    #   責務: [test_export_size_square_flag: --export-sizeのNとW Hの違い（正方形の指定か）を解析結果で確認する]
    #   処理: [N・W Hを解析し、export_size_is_squareを比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_export_size_square_flag(self):
        square = parse_launch_args(["--open", "a.png", "--export", "o.png", "--export-size", "8"])
        self.assertTrue(square.export_size_is_square)
        rect = parse_launch_args(
            ["--open", "a.png", "--export", "o.png", "--export-size", "8", "6"]
        )
        self.assertFalse(rect.export_size_is_square)

    # {
    #   責務: [test_canvas_ignored_for_project: 作品JSONと--canvasを一緒に指定しても、--canvasは無視されることを確認する]
    #   処理: [作品JSONを--canvas 8付きで解析して読み、作品の大きさが保存どおりであることを調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_canvas_ignored_for_project(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / "w.json"
            PixelCommandAPI(LayeredPixelCanvas(3, 3)).save(project)
            args = parse_launch_args(["--open", str(project), "--canvas", "8"])
            self.assertEqual(launch_args.load_launch_backend(args, 10**6).resolution, (3, 3))

    # {
    #   責務: [test_export_size_square_not_below_canvas: 正方形のN--export-sizeが作品より小さければ開始前に誤りにすることを確認する]
    #   処理: [4x2の画像で、N=2は誤り、N=4は通り、W H=2 2は通る（CLIの--resolutionと同じく縮小可）ことを調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_export_size_square_not_below_canvas(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "a.png"
            Image.new("RGBA", (4, 2), (255, 0, 0, 255)).save(source)
            target = str(Path(folder) / "o.png")
            small = launch_args.LaunchArgs(
                str(source), export_path=target, export_size=(2, 2), export_size_is_square=True
            )
            with self.assertRaises(LaunchArgsError):
                launch_args.load_launch_backend(small, 10**6)
            same = launch_args.LaunchArgs(
                str(source), export_path=target, export_size=(4, 4), export_size_is_square=True
            )
            self.assertEqual(launch_args.load_launch_backend(same, 10**6).resolution, (4, 2))
            rect = launch_args.LaunchArgs(
                str(source), export_path=target, export_size=(2, 2), export_size_is_square=False
            )
            self.assertEqual(launch_args.load_launch_backend(rect, 10**6).resolution, (4, 2))

    # {
    #   責務: [test_find_result_path: 誤った引数でも--resultの値を探せることを確認する]
    #   処理: [値あり・値なし・無しを試す]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_find_result_path(self):
        self.assertEqual(launch_args.find_result_path(["--x", "--result", "r.json"]), "r.json")
        self.assertIsNone(launch_args.find_result_path(["--result"]))
        self.assertIsNone(launch_args.find_result_path(["--result", "--open"]))


# {
#   責務: [FileTests: 結果ファイル・書き出し・読込のファイル操作を検証する]
#   フィールド: [temp: 一時フォルダ, folder: そのパス]
# }
class FileTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダを用意する]
    #   処理: [一時フォルダを作り、終了時に消す]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    # {
    #   責務: [test_result_file_contents: 結果ファイルの内容と一時ファイルが残らないことを確認する]
    #   処理: [exported・cancelled・errorを書き、JSONと日本語・フォルダ内の残骸を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_result_file_contents(self):
        path = self.folder / "r.json"
        launch_args.write_result_file(path, "exported", output="o.png", width=4, height=5)
        self.assertEqual(
            json.loads(path.read_text(encoding="utf-8")),
            {"version": 1, "status": "exported", "output": "o.png", "width": 4, "height": 5},
        )
        launch_args.write_result_file(path, "cancelled")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((data["status"], data["output"], data["width"]), ("cancelled", None, None))
        launch_args.write_result_file(path, "error", message="読めません")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((data["status"], data["message"]), ("error", "読めません"))
        self.assertIn("読めません", path.read_text(encoding="utf-8"))
        self.assertEqual([item.name for item in self.folder.iterdir()], ["r.json"])

    # {
    #   責務: [test_result_write_failure_keeps_old: 置換前に失敗したとき元の結果を壊さないことを確認する]
    #   処理: [os.replaceを失敗させ、元の内容と残骸の無さを調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_result_write_failure_keeps_old(self):
        path = self.folder / "r.json"
        path.write_text("old", encoding="utf-8")
        with patch("launch_args.os.replace", side_effect=OSError("x")):
            with self.assertRaises(OSError):
                launch_args.write_result_file(path, "cancelled")
        self.assertEqual(path.read_text(encoding="utf-8"), "old")
        self.assertEqual([item.name for item in self.folder.iterdir()], ["r.json"])

    # {
    #   責務: [test_check_export_target: 既存の書き出し先を--overwriteの有無で扱い分けることを確認する]
    #   処理: [既存ファイルで拒否・--overwriteで許可・存在しなければ許可を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_check_export_target(self):
        target = self.folder / "o.png"
        args = launch_args.LaunchArgs("a.png", export_path=str(target))
        launch_args.check_export_target(args)
        target.write_bytes(b"x")
        with self.assertRaises(LaunchArgsError):
            launch_args.check_export_target(args)
        launch_args.check_export_target(
            launch_args.LaunchArgs("a.png", export_path=str(target), overwrite=True)
        )

    # {
    #   責務: [test_export_atomic: 書き出しが一時ファイル経由で置換され、失敗時に元を壊さないことを確認する]
    #   処理: [新規の書き出し・上書き・拒否・書き出し失敗を順に確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_export_atomic(self):
        api = PixelCommandAPI(LayeredPixelCanvas(2, 3))
        target = self.folder / "o.png"
        self.assertEqual(launch_args.export_png_atomic(api, target, None, False), (2, 3))
        self.assertEqual([item.name for item in self.folder.iterdir()], ["o.png"])
        self.assertEqual(launch_args.export_png_atomic(api, target, (4, 6), True), (4, 6))
        with self.assertRaises(LaunchArgsError):
            launch_args.export_png_atomic(api, target, None, False)
        with Image.open(target) as image:
            self.assertEqual(image.size, (4, 6))
        with patch.object(api, "export_png", side_effect=ValueError("bad")):
            with self.assertRaises(ValueError):
                launch_args.export_png_atomic(api, target, None, True)
        with Image.open(target) as image:
            self.assertEqual(image.size, (4, 6))
        self.assertEqual([item.name for item in self.folder.iterdir()], ["o.png"])

    # {
    #   責務: [test_load_image: 画像の読込（画像の大きさ・--canvas・最上位レイヤー）を確認する]
    #   処理: [4x2の画像を既定と--canvas 8で読み、レイヤーと解像度を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_load_image(self):
        source = self.folder / "a.png"
        Image.new("RGBA", (4, 2), (255, 0, 0, 255)).save(source)
        backend = launch_args.load_launch_backend(launch_args.LaunchArgs(str(source)), 10**6)
        self.assertEqual(backend.resolution, (4, 2))
        self.assertEqual(list(backend.layers), ["背景", "画像"])
        self.assertEqual(backend.layers["画像"].sample(0, 0), (255, 0, 0, 255))
        sized = launch_args.LaunchArgs(str(source), canvas=(8, 8))
        self.assertEqual(launch_args.load_launch_backend(sized, 10**6).resolution, (8, 8))

    # {
    #   責務: [test_load_project_and_errors: 作品JSONの読込と読めない対象の誤りを確認する]
    #   処理: [保存した作品を読み、無いファイル・壊れた画像・壊れたJSON・予算超えを拒否する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_load_project_and_errors(self):
        project = self.folder / "w.json"
        PixelCommandAPI(LayeredPixelCanvas(3, 3)).save(project)
        backend = launch_args.load_launch_backend(launch_args.LaunchArgs(str(project)), 10**6)
        self.assertEqual(backend.resolution, (3, 3))
        broken = self.folder / "b.png"
        broken.write_bytes(b"not png")
        bad_json = self.folder / "b.json"
        bad_json.write_text("{", encoding="utf-8")
        big = self.folder / "big.png"
        Image.new("RGBA", (10, 10)).save(big)
        for name in (str(self.folder / "none.png"), str(broken), str(bad_json)):
            with self.subTest(name=name), self.assertRaises(LaunchArgsError):
                launch_args.load_launch_backend(launch_args.LaunchArgs(name), 10**6)
        with self.assertRaises(LaunchArgsError):
            launch_args.load_launch_backend(launch_args.LaunchArgs(str(big)), 50)


if __name__ == "__main__":
    unittest.main()
