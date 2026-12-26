"""Checks for the total stored-pixel budget, canvas_limits.json, and CLI precedence (#214 C5)."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import canvas_limits
from canvas_limits import (
    DEFAULT_MAX_PIXELS,
    PIXELS_PER_MIB,
    CanvasLimitsError,
    PixelBudgetExceeded,
    check_pixel_budget,
)
from pixel_backend import PixelCanvas
from pixel_cli import main
from pixel_commands import PixelCommandAPI, canvas_from_source
from pixel_layers import LayeredPixelCanvas
from resolution_field import ResolutionField

# 8K（7680×4320）1枚分。総量の判定の境界を作るための値。
AREA_8K = 33_177_600


# {
#   責務: [BudgetNumberTests: 既定値・換算・範囲の数字がRust版と同じかを検証する]
#   フィールド: []
# }
class BudgetNumberTests(unittest.TestCase):
    # {
    #   責務: [test_default_is_8192_mib_in_pixels: 既定の上限が8192 MiB（2,147,483,648画素）であることを検証する]
    #   処理: [既定値のMiBと画素数を期待値と照合する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_default_is_8192_mib_in_pixels(self):
        self.assertEqual(canvas_limits.DEFAULT_MAX_MEMORY_MIB, 8192)
        self.assertEqual(DEFAULT_MAX_PIXELS, 2_147_483_648)
        self.assertEqual(canvas_limits.max_pixels_for_mib(8192), 2_147_483_648)
        self.assertEqual(PIXELS_PER_MIB, 262_144)

    # {
    #   責務: [test_range_boundaries: 下限・上限ちょうどは通り、1つ外れると拒否することを検証する]
    #   処理: [128・16384は通し、127・16385・0・負の値・真偽値・小数を拒否する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_range_boundaries(self):
        self.assertEqual(canvas_limits.validate_max_memory_mib(128), 128)
        self.assertEqual(canvas_limits.validate_max_memory_mib(16384), 16384)
        for value in (127, 16385, 0, -1):
            with self.subTest(value=value), self.assertRaises(CanvasLimitsError) as caught:
                canvas_limits.validate_max_memory_mib(value)
            self.assertEqual(caught.exception.reason, "out_of_range")
        for value in (True, 4160.0, "4160"):
            with self.subTest(value=value), self.assertRaises(CanvasLimitsError) as caught:
                canvas_limits.validate_max_memory_mib(value)
            self.assertEqual(caught.exception.reason, "invalid_value")

    # {
    #   責務: [test_parse_mib_text_accepts_only_plain_integers: 入力欄の文字は数字だけを受け付けることを検証する]
    #   処理: [空白の除去は許し、符号・小数点・16進・空を拒否する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_parse_mib_text_accepts_only_plain_integers(self):
        self.assertEqual(canvas_limits.parse_mib_text(" 256 "), 256)
        for text in ("4.5", "-1", "+128", "0x10", "", "abc", "1e3"):
            with self.subTest(text=text), self.assertRaises(CanvasLimitsError):
                canvas_limits.parse_mib_text(text)

    # {
    #   責務: [test_check_pixel_budget_boundaries: 上限ちょうどは通し、1画素超過で拒否することを検証する]
    #   処理: [既定上限と同じ値は通し、1つ超えると PixelBudgetExceeded にして必要なMiBを示す]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_check_pixel_budget_boundaries(self):
        check_pixel_budget(DEFAULT_MAX_PIXELS, DEFAULT_MAX_PIXELS)
        with self.assertRaises(PixelBudgetExceeded) as caught:
            check_pixel_budget(DEFAULT_MAX_PIXELS + 1, DEFAULT_MAX_PIXELS)
        message = str(caught.exception)
        self.assertIn("必要: 8193 MiB", message)
        self.assertIn("現在の上限: 8192 MiB", message)
        self.assertIsInstance(caught.exception, ValueError)


# {
#   責務: [SettingsFileTests: canvas_limits.jsonの読込・保存・壊れた時の扱いを検証する]
#   フィールド: []
# }
class SettingsFileTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダに設定ファイルの場所を用意する]
    #   処理: [一時フォルダを作り、その中のcanvas_limits.jsonを対象にする]
    #   引数: [self: テストケース]
    #   戻り値: [なし、後始末はtearDownで行う]
    # }
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "canvas_limits.json"

    # {
    #   責務: [tearDown: 一時フォルダを片付ける]
    #   処理: [一時フォルダを消す]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def tearDown(self):
        self.temp.cleanup()

    # {
    #   責務: [test_missing_file_gives_default_without_creating_file: ファイルが無い時は既定値を返し、ファイルは作らないことを検証する]
    #   処理: [存在しないパスで読み、既定値と「作られていないこと」を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_missing_file_gives_default_without_creating_file(self):
        self.assertEqual(canvas_limits.read_canvas_limits(self.path), 8192)
        self.assertFalse(self.path.exists())

    # {
    #   責務: [test_parse_accepts_valid_and_rejects_broken: 正しい形式を受け、壊れた値を既定に戻さず拒否することを検証する]
    #   処理: [正しい文字列は値を返し、形式・版・キー・範囲・型の誤りはエラーにする]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_parse_accepts_valid_and_rejects_broken(self):
        valid = '{"format":"dot-editor-limits","version":1,"max_memory_mib":8192}'
        self.assertEqual(canvas_limits.parse_canvas_limits(valid), 8192)
        broken = {
            "not json": "{",
            "wrong format": '{"format":"other","version":1,"max_memory_mib":4160}',
            "extra key": '{"format":"dot-editor-limits","version":1,"max_memory_mib":4160,"x":1}',
            "missing key": '{"format":"dot-editor-limits","version":1}',
            "out of range": '{"format":"dot-editor-limits","version":1,"max_memory_mib":127}',
            "float value": '{"format":"dot-editor-limits","version":1,"max_memory_mib":4160.0}',
            "string value": '{"format":"dot-editor-limits","version":1,"max_memory_mib":"4160"}',
            "duplicate key": '{"format":"dot-editor-limits","version":1,"version":1,"max_memory_mib":4160}',
            "nan": '{"format":"dot-editor-limits","version":1,"max_memory_mib":NaN}',
        }
        for label, text in broken.items():
            with self.subTest(case=label), self.assertRaises(CanvasLimitsError):
                canvas_limits.parse_canvas_limits(text)
        with self.assertRaises(CanvasLimitsError) as caught:
            canvas_limits.parse_canvas_limits(
                '{"format":"dot-editor-limits","version":2,"max_memory_mib":4160}'
            )
        self.assertEqual(caught.exception.reason, "unsupported_version")

    # {
    #   責務: [test_broken_file_is_error_not_default: 壊れたファイルは既定値にせず失敗し、保存もそのファイルを上書きしないことを検証する]
    #   処理: [壊れた内容を書き、読込と保存が失敗し、内容が変わらないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_broken_file_is_error_not_default(self):
        broken = '{"format": "dot-editor-limits", "version": 1, "max_memory_mib": 64}'
        self.path.write_text(broken, encoding="utf-8")
        with self.assertRaises(CanvasLimitsError):
            canvas_limits.read_canvas_limits(self.path)
        with self.assertRaises(CanvasLimitsError):
            canvas_limits.save_canvas_limits(256, self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), broken)

    # {
    #   責務: [test_oversized_and_non_utf8_files_are_rejected: 64 KiBを超えるファイルと、UTF-8でないファイルを拒否することを検証する]
    #   処理: [大きいファイルとバイト列の誤りを書き、読込がinvalid_fileになることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_oversized_and_non_utf8_files_are_rejected(self):
        self.path.write_bytes(b" " * (64 * 1024 + 1))
        with self.assertRaises(CanvasLimitsError) as caught:
            canvas_limits.read_canvas_limits(self.path)
        self.assertEqual(caught.exception.reason, "invalid_file")
        self.path.write_bytes(b"\xff\xfe\x00")
        with self.assertRaises(CanvasLimitsError) as caught:
            canvas_limits.read_canvas_limits(self.path)
        self.assertEqual(caught.exception.reason, "invalid_file")

    # {
    #   責務: [test_save_then_read_round_trips: 保存した値を読み戻せ、ファイルの中身が整形された形式であることを検証する]
    #   処理: [8192を保存して読み戻し、ファイルの文字列が既定の形式と一致するかを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_save_then_read_round_trips(self):
        canvas_limits.save_canvas_limits(8192, self.path)
        self.assertEqual(canvas_limits.read_canvas_limits(self.path), 8192)
        expected = (
            '{\n  "format": "dot-editor-limits",\n  "version": 1,\n  "max_memory_mib": 8192\n}\n'
        )
        self.assertEqual(self.path.read_text(encoding="utf-8"), expected)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["version"], 1)

    # {
    #   責務: [test_save_rejects_out_of_range_without_writing: 範囲外の値は保存せず、ファイルも作らないことを検証する]
    #   処理: [127を保存しようとして失敗し、ファイルが作られていないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_save_rejects_out_of_range_without_writing(self):
        with self.assertRaises(CanvasLimitsError):
            canvas_limits.save_canvas_limits(127, self.path)
        self.assertFalse(self.path.exists())


# {
#   責務: [PrecedenceTests: CLI引数・設定ファイル・既定値の優先順位を検証する]
#   フィールド: []
# }
class PrecedenceTests(unittest.TestCase):
    # {
    #   責務: [setUp: 設定ファイルの場所を一時フォルダへ差し替える]
    #   処理: [一時フォルダの中のcanvas_limits.jsonを既定の場所として扱うよう差し替える]
    #   引数: [self: テストケース]
    #   戻り値: [なし、後始末はtearDownで行う]
    # }
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "canvas_limits.json"
        patcher = patch.object(canvas_limits, "default_canvas_limits_path", return_value=self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    # {
    #   責務: [tearDown: 一時フォルダを片付ける]
    #   処理: [一時フォルダを消す]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def tearDown(self):
        self.temp.cleanup()

    # {
    #   責務: [write_limit: 設定ファイルへ指定のMiBを書く]
    #   処理: [canvas_limits.save_canvas_limits で保存する]
    #   引数: [self: テストケース, mib: 書くMiB値]
    #   戻り値: [なし]
    # }
    def write_limit(self, mib):
        canvas_limits.save_canvas_limits(mib, self.path)

    # {
    #   責務: [test_cli_wins_over_file_and_default: CLI引数が設定ファイルと既定値より優先されることを検証する]
    #   処理: [設定ファイルを256にして、CLIの128は128を、CLI無しは256を使うことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_cli_wins_over_file_and_default(self):
        self.write_limit(256)
        self.assertEqual(canvas_limits.resolve_max_pixels(128), 128 * PIXELS_PER_MIB)
        self.assertEqual(canvas_limits.resolve_max_pixels(None), 256 * PIXELS_PER_MIB)
        self.path.unlink()
        self.assertEqual(canvas_limits.resolve_max_pixels(None), DEFAULT_MAX_PIXELS)

    # {
    #   責務: [test_cli_value_skips_broken_file: CLI引数があれば壊れた設定ファイルを読まないことを検証する]
    #   処理: [壊れた設定ファイルがあっても、CLI引数の値で成功することを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_cli_value_skips_broken_file(self):
        self.path.write_text("{", encoding="utf-8")
        self.assertEqual(canvas_limits.resolve_max_pixels(200), 200 * PIXELS_PER_MIB)
        with self.assertRaises(CanvasLimitsError):
            canvas_limits.resolve_max_pixels(None)

    # {
    #   責務: [test_cli_rejects_out_of_range_as_usage_error: 範囲外の--max-memory-mibは使い方の誤り（終了値2）になることを検証する]
    #   処理: [127・16385・数字でない値を渡し、終了値2とSystemExitになることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_cli_rejects_out_of_range_as_usage_error(self):
        for value in ("127", "16385", "abc", "4.5"):
            with self.subTest(value=value), contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as caught:
                    main(["inspect", "--project", "missing.json", "--max-memory-mib", value])
                self.assertEqual(caught.exception.code, 2)
                self.assertIn("--max-memory-mib needs an integer from 128 to 16384", err.getvalue())

    # {
    #   責務: [test_cli_rejects_duplicate_option: --max-memory-mibの重複指定を使い方の誤りにすることを検証する]
    #   処理: [同じオプションを2回渡して終了値2になることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_cli_rejects_duplicate_option(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                main(
                    [
                        "inspect",
                        "--project",
                        "missing.json",
                        "--max-memory-mib",
                        "256",
                        "--max-memory-mib",
                        "512",
                    ]
                )
        self.assertEqual(caught.exception.code, 2)

    # {
    #   責務: [test_broken_config_is_resource_or_config_failure: 壊れた設定ファイルは終了値1（invalid_config）になることを検証する]
    #   処理: [壊れた設定で作品を読むコマンドを実行し、終了値1とエラーの種別名を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_broken_config_is_resource_or_config_failure(self):
        self.path.write_text("{", encoding="utf-8")
        project = Path(self.temp.name) / "art.json"
        PixelCommandAPI.new(16, 16).save(project)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = main(["inspect", "--project", str(project)])
        self.assertEqual(code, 1)
        self.assertIn("error: invalid_config:", err.getvalue())


# {
#   責務: [LayeredBudgetTests: 追加・取込・読込の判定が上限ちょうどと1画素超過で正しく働くかを検証する]
#   フィールド: []
# }
class LayeredBudgetTests(unittest.TestCase):
    # {
    #   責務: [test_add_layer_boundary_exact_and_one_over: レイヤー追加が上限ちょうどは通り、1画素超過で何も変えずに拒否されることを検証する]
    #   処理: [背景1画素＋追加256画素の合計257を境界にし、257は通り256は拒否されて層が増えないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_add_layer_boundary_exact_and_one_over(self):
        model = LayeredPixelCanvas(16, max_pixels=257)
        self.assertEqual(model.stored_pixels(), 1)
        model.add_layer("上")
        self.assertEqual(len(model.layers), 2)
        over = LayeredPixelCanvas(16, max_pixels=256)
        with self.assertRaises(PixelBudgetExceeded):
            over.add_layer("上")
        self.assertEqual(list(over.layers), ["背景"])
        self.assertEqual(over.stored_pixels(), 1)

    # {
    #   責務: [test_import_checks_before_reading_the_file: 取込は画像を読む前に上限を確かめることを検証する]
    #   処理: [存在しない画像を指定し、上限超過ならFileNotFoundErrorではなくPixelBudgetExceededになることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_import_checks_before_reading_the_file(self):
        model = LayeredPixelCanvas(16, max_pixels=256)
        with self.assertRaises(PixelBudgetExceeded):
            model.import_image("/nonexistent/picture.png")
        self.assertEqual(list(model.layers), ["背景"])

    # {
    #   責務: [test_load_checks_total_including_detail: 読込が背景の画素数の上限を判定し、上限ちょうどは通すことを検証する]
    #   処理: [16×16の背景を持つ作品を読み、上限が背景の画素数なら読め、1少ないと拒否されることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_load_checks_total_including_detail(self):
        model = LayeredPixelCanvas(16)
        model.add_layer("上")
        model.layers["上"].paint(0, 0, (255, 0, 0, 255))
        source = model.to_source()
        # 背景（16×16）は作成時に上限と比べる。保持細部（数画素）は読込時の合計に入る。
        background = 16 * 16
        self.assertEqual(
            LayeredPixelCanvas.from_source(source, max_pixels=background).max_pixels, background
        )
        with self.assertRaises(PixelBudgetExceeded):
            LayeredPixelCanvas.from_source(source, max_pixels=background - 1)
        with self.assertRaises(PixelBudgetExceeded):
            canvas_from_source(source, max_pixels=background - 1)

    # {
    #   責務: [test_load_rejects_declared_size_before_decoding: 画像を作る前に、宣言された保持画素数で拒否することを検証する]
    #   処理: [保持細部の宣言寸法を上限より大きくし、画素データが不正でも検証エラーではなく上限超過で拒否されることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_load_rejects_declared_size_before_decoding(self):
        source = LayeredPixelCanvas(16).to_source()
        layer = source["layers"][0]["source"]
        # 寸法は1〜8192の範囲内にし、保持画素数（8192×4000）だけを上限超過にする。
        layer["retained_field"][0]["resolution"] = [8192, 4000]
        with self.assertRaises(PixelBudgetExceeded):
            LayeredPixelCanvas.from_source(source, max_pixels=16 * 16)

    # {
    #   責務: [test_flat_load_and_import_use_the_same_budget: 単一作品の読込と取込も同じ上限で判定することを検証する]
    #   処理: [単一作品の合計（1画素）で読込の境界を確かめ、取込は解像度1枚分が上限を超えると拒否されることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_flat_load_and_import_use_the_same_budget(self):
        source = PixelCanvas(16).to_source()
        self.assertIsInstance(canvas_from_source(source, max_pixels=1), PixelCanvas)
        with self.assertRaises(PixelBudgetExceeded):
            canvas_from_source(source, max_pixels=0)
        api = PixelCommandAPI(PixelCanvas(16), max_pixels=255)
        with self.assertRaises(PixelBudgetExceeded):
            api.import_image("/nonexistent/picture.png")

    # {
    #   責務: [test_stored_pixels_counts_detail_patches: 保持画素数が保持細部の寸法の積の合計になることを検証する]
    #   処理: [新しいフィールドは1画素として数え、宣言された寸法の積の合計と一致することを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_stored_pixels_counts_detail_patches(self):
        self.assertEqual(ResolutionField().stored_pixels(), 1)
        self.assertEqual(
            ResolutionField.declared_stored_pixels(
                [{"resolution": [4, 5]}, {"resolution": [2, 2]}]
            ),
            24,
        )
        self.assertEqual(ResolutionField.declared_stored_pixels("bad"), 0)


# {
#   責務: [CliBudgetWiringTests: CLIが決めた上限が作品へ渡り、超える追加は保存せずに終了値1にすることを検証する]
#   フィールド: []
# }
class CliBudgetWiringTests(unittest.TestCase):
    # {
    #   責務: [setUp: 設定ファイルの場所を一時フォルダへ差し替える]
    #   処理: [既定の場所を一時フォルダの中のcanvas_limits.jsonにする]
    #   引数: [self: テストケース]
    #   戻り値: [なし、後始末はtearDownで行う]
    # }
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "canvas_limits.json"
        patcher = patch.object(canvas_limits, "default_canvas_limits_path", return_value=self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    # {
    #   責務: [tearDown: 一時フォルダを片付ける]
    #   処理: [一時フォルダを消す]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def tearDown(self):
        self.temp.cleanup()

    # {
    #   責務: [run_add_layer: 小さい作品に1層追加するCLIを実行し、作品へ渡された上限と結果を返す]
    #   処理: [読込を差し替えて作品の上限を記録させ、保存は差し替えて呼ばれたかだけを見る]
    #   引数: [self: テストケース, extra: 追加の引数, patched_limit: 指定があれば解決後の上限を差し替える（画素数）]
    #   戻り値: [(終了値, 作品に渡された上限, 層名の一覧, 保存が呼ばれたか, 標準エラー)]
    # }
    def run_add_layer(self, extra, patched_limit=None):
        model = LayeredPixelCanvas(16)
        seen = {}

        # {
        #   責務: [fake_load: 読込を置き換え、CLIが決めた上限を記録して作品を返す]
        #   処理: [受け取った上限を記録し、作品の上限にも入れて同じ作品を返す]
        #   引数: [path: 読むパス, max_pixels: CLIが決めた上限（画素数）]
        #   戻り値: [同じ作品モデル]
        # }
        def fake_load(path, *, max_pixels=DEFAULT_MAX_PIXELS):
            seen["max_pixels"] = max_pixels
            model.max_pixels = max_pixels
            return model

        patches = [patch("pixel_commands.load_project", side_effect=fake_load)]
        if patched_limit is not None:
            patches.append(patch("pixel_cli.resolve_max_pixels", return_value=patched_limit))
        with contextlib.ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            save = stack.enter_context(patch("pixel_cli.save_project"))
            err = stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            code = main(["edit", "--project", "art.json", "--add-layer", "上", *extra])
        return code, seen.get("max_pixels"), list(model.layers), save.called, err.getvalue()

    # {
    #   責務: [test_cli_argument_sets_the_budget_for_the_work: CLI引数の上限が作品へ渡ることを検証する]
    #   処理: [--max-memory-mib 128を渡し、作品の上限が128 MiBの画素数になり、小さい追加が保存されることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_cli_argument_sets_the_budget_for_the_work(self):
        code, budget, layers, saved, _ = self.run_add_layer(["--max-memory-mib", "128"])
        self.assertEqual(budget, 128 * PIXELS_PER_MIB)
        self.assertEqual(code, 0)
        self.assertTrue(saved)
        self.assertEqual(layers, ["背景", "上"])

    # {
    #   責務: [test_budget_exceeded_is_exit_1_and_not_saved: 上限を超える追加は保存せず終了値1（resource_limit）になることを検証する]
    #   処理: [解決後の上限を1画素にして追加を拒否させ、終了値1・保存なし・層が増えないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_budget_exceeded_is_exit_1_and_not_saved(self):
        code, _, layers, saved, stderr = self.run_add_layer([], patched_limit=1)
        self.assertEqual(code, 1)
        self.assertIn("error: resource_limit:", stderr)
        self.assertFalse(saved)
        self.assertEqual(layers, ["背景"])

    # {
    #   責務: [test_config_file_applies_without_cli_argument: CLI引数が無ければ設定ファイルの値が作品へ渡ることを検証する]
    #   処理: [設定ファイルを128にして、CLI無しで作品の上限が128 MiBになることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_config_file_applies_without_cli_argument(self):
        canvas_limits.save_canvas_limits(128, self.path)
        code, budget, _, saved, _ = self.run_add_layer([])
        self.assertEqual(budget, 128 * PIXELS_PER_MIB)
        self.assertEqual(code, 0)
        self.assertTrue(saved)

    # {
    #   責務: [test_cli_argument_beats_the_config_file: 設定ファイルの値よりCLI引数が優先して作品へ渡ることを検証する]
    #   処理: [設定ファイルを128にして、CLIの256が作品へ渡ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_cli_argument_beats_the_config_file(self):
        canvas_limits.save_canvas_limits(128, self.path)
        code, budget, _, _, _ = self.run_add_layer(["--max-memory-mib", "256"])
        self.assertEqual(budget, 256 * PIXELS_PER_MIB)
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
