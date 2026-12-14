"""作品サイズ性能計測（C1）の純粋な部分（引数の解釈・結果の整形・コマンドの組み立て）を検証する。

実際の計測は時間がかかるためCIでは回さない。ここではCLIを起動しない。
"""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import measure_canvas  # noqa: E402


# {
#   責務: [ParseSizeTests: parse_sizeの受理と拒否を検証する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class ParseSizeTests(unittest.TestCase):
    # {
    #   責務: [test_accepts_width_x_height: 幅x高さの形式を受理することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_accepts_width_x_height(self) -> None:
        self.assertEqual(measure_canvas.parse_size("2048x1024"), (2048, 1024))
        self.assertEqual(measure_canvas.parse_size("64X32"), (64, 32))

    # {
    #   責務: [test_rejects_bad_text_and_zero: 不正な文字列と0を拒否することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_rejects_bad_text_and_zero(self) -> None:
        for text in ("2048", "2048*2048", "0x10", "-4x4", "axb", ""):
            with self.subTest(text=text), self.assertRaises(ValueError):
                measure_canvas.parse_size(text)


# {
#   責務: [LimitTests: 現行の上限の判定を検証する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class LimitTests(unittest.TestCase):
    # {
    #   責務: [test_current_limit_accepts_4096_square_and_wide_shapes: 現行の上限内の大きさを受理することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_current_limit_accepts_4096_square_and_wide_shapes(self) -> None:
        measure_canvas.check_within_limit(2048, 2048, 256)
        measure_canvas.check_within_limit(4096, 1024, 1)

    # {
    #   責務: [test_rejects_square_4096_because_pixel_limit_is_2048_square: 4096正方形が総画素数で拒否されることを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_rejects_square_4096_because_pixel_limit_is_2048_square(self) -> None:
        with self.assertRaises(ValueError):
            measure_canvas.check_within_limit(4096, 4096, 1)

    # {
    #   責務: [test_rejects_8k_and_over_dimension: 8Kと辺の超過を拒否することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_rejects_8k_and_over_dimension(self) -> None:
        for width, height in ((7680, 4320), (4097, 1), (1, 4097)):
            with self.subTest(size=(width, height)), self.assertRaises(ValueError):
                measure_canvas.check_within_limit(width, height, 1)

    # {
    #   責務: [test_rejects_layer_count_out_of_range: レイヤー数の範囲外を拒否することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_rejects_layer_count_out_of_range(self) -> None:
        for layers in (0, 257):
            with self.subTest(layers=layers), self.assertRaises(ValueError):
                measure_canvas.check_within_limit(16, 16, layers)


# {
#   責務: [SummarizeTests: 結果の要約（中央値・範囲・ピークメモリ）を検証する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class SummarizeTests(unittest.TestCase):
    # {
    #   責務: [test_median_range_and_peak: 中央値・範囲・ピークメモリの要約を確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_median_range_and_peak(self) -> None:
        result = measure_canvas.summarize_runs([1.0, 3.0, 2.0], [10, 30, 20], 99)
        self.assertEqual(result["median_seconds"], 2.0)
        self.assertEqual(result["min_seconds"], 1.0)
        self.assertEqual(result["max_seconds"], 3.0)
        self.assertEqual(result["peak_bytes_median"], 20)
        self.assertEqual(result["output_bytes"], 99)
        self.assertEqual(result["runs"], 3)

    # {
    #   責務: [test_missing_peak_in_any_run_gives_none: 一部のピークが欠けたらNoneになることを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_missing_peak_in_any_run_gives_none(self) -> None:
        result = measure_canvas.summarize_runs([1.0, 2.0], [10, None], None)
        self.assertIsNone(result["peak_bytes_median"])

    # {
    #   責務: [test_empty_runs_are_rejected: 計測回数0を拒否することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_empty_runs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            measure_canvas.summarize_runs([], [], None)


# {
#   責務: [FormatTableTests: 結果の表の整形を検証する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class FormatTableTests(unittest.TestCase):
    # {
    #   責務: [test_table_shows_unmeasured_peak_and_output_size: 取れない値を未測定と表示することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_table_shows_unmeasured_peak_and_output_size(self) -> None:
        row = {
            "backend": "rust",
            "operation": "export",
            "median_seconds": 0.5,
            "min_seconds": 0.4,
            "max_seconds": 0.6,
            "peak_bytes_median": None,
            "output_bytes": 123,
            "runs": 3,
        }
        text = measure_canvas.format_table([row])
        lines = text.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertIn("| rust | 書き出し（PNG） | 0.5 | 0.4〜0.6 | 未測定 | 123 |", lines[2])

    # {
    #   責務: [test_table_converts_peak_to_mib: ピークメモリをMiBで表示することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_table_converts_peak_to_mib(self) -> None:
        row = {
            "backend": "python",
            "operation": "load",
            "median_seconds": 1.0,
            "min_seconds": 1.0,
            "max_seconds": 1.0,
            "peak_bytes_median": 2 * 1024 * 1024,
            "output_bytes": None,
            "runs": 1,
        }
        self.assertIn(
            "| python | 読込 | 1.0 | 1.0〜1.0 | 2.0 | - |", measure_canvas.format_table([row])
        )


# {
#   責務: [CommandTests: CLI呼び出しの組み立てを検証する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class CommandTests(unittest.TestCase):
    # {
    #   責務: [test_rust_commands_use_json_and_project_flags: Rust版の引数（--jsonと-p）を確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_rust_commands_use_json_and_project_flags(self) -> None:
        tool = Path("/bin/pixel-cli")
        project = Path("/w/a.json")
        cmd = measure_canvas.cli_command("rust", tool, "python3", project, "load")
        self.assertEqual(cmd, [str(tool), "--json", "-p", str(project), "project", "validate"])
        cmd = measure_canvas.cli_command("rust", tool, "python3", project, "save", color="#112233")
        self.assertEqual(cmd[-5:], ["pixel", "paint", "0", "0", "#112233"])

    # {
    #   責務: [test_python_commands_run_through_the_interpreter: Python版をインタプリタ経由で呼ぶことを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_python_commands_run_through_the_interpreter(self) -> None:
        tool = Path("/src/pixel_cli.py")
        project = Path("/w/a.json")
        png = Path("/w/a.png")
        cmd = measure_canvas.cli_command("python", tool, "py", project, "export", output=png)
        self.assertEqual(
            cmd, ["py", str(tool), "export", "--project", str(project), "--output", str(png)]
        )
        cmd = measure_canvas.cli_command("python", tool, "py", project, "import", image=png)
        self.assertEqual(cmd[:2], ["py", str(tool)])
        self.assertIn("--import-image", cmd)

    # {
    #   責務: [test_unknown_backend_is_rejected: 未知のバックエンドを拒否することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_unknown_backend_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            measure_canvas.cli_command("go", Path("x"), "py", Path("a.json"), "load")

    # {
    #   責務: [test_sample_commands_fill_each_layer_once: 見本の作成コマンドが各層を1回ずつ塗ることを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_sample_commands_fill_each_layer_once(self) -> None:
        rust = measure_canvas.sample_commands("rust", Path("pc"), "py", Path("s.json"), 8, 4, 3)
        # 作成と1層目の塗りつぶし、2層目と3層目はそれぞれ追加と塗りつぶし。
        self.assertEqual(len(rust), 2 + 2 * 2)
        self.assertEqual(rust[0][-6:], ["project", "new", "--resolution", "8", "4", "--force"])
        self.assertEqual(sum(1 for cmd in rust if "fill" in cmd), 3)
        python = measure_canvas.sample_commands(
            "python", Path("pc.py"), "py", Path("s.json"), 8, 4, 3
        )
        # 作成、1層目の塗り、2層目と3層目の追加と塗り。
        self.assertEqual(len(python), 2 + 2)
        self.assertIn("--layered", python[0])
        self.assertIn("--add-layer", python[2])

    # {
    #   責務: [test_sample_commands_with_one_layer_have_no_layer_add: 1層の見本では層を追加しないことを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_sample_commands_with_one_layer_have_no_layer_add(self) -> None:
        rust = measure_canvas.sample_commands("rust", Path("pc"), "py", Path("s.json"), 16, 16, 1)
        self.assertFalse(any("add" in cmd for cmd in rust))


# {
#   責務: [ArgumentTests: 引数の既定値と範囲の検査を検証する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class ArgumentTests(unittest.TestCase):
    # {
    #   責務: [test_defaults_are_the_baseline_sizes: 既定値が基準の大きさと回数であることを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_defaults_are_the_baseline_sizes(self) -> None:
        args = measure_canvas.parse_arguments([])
        self.assertEqual(args.size, (2048, 2048))
        self.assertEqual(args.layers, 1)
        self.assertEqual((args.repeat, args.warmup), (5, 1))

    # {
    #   責務: [test_8k_is_rejected_until_the_limit_changes: 8Kが現行の上限で拒否されることを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_8k_is_rejected_until_the_limit_changes(self) -> None:
        with self.assertRaises(SystemExit):
            measure_canvas.parse_arguments(["--size", "7680x4320"])

    # {
    #   責務: [test_invalid_counts_are_rejected: 回数の不正値を拒否することを確認する]
    #   処理: [
    #     1: 対象の関数を呼び、期待する結果と比べる
    #   ]
    #   引数: [self: unittest.TestCaseのインスタンス]
    #   戻り値: [なし。失敗時はアサーションが例外を投げる]
    # }
    def test_invalid_counts_are_rejected(self) -> None:
        with self.assertRaises(SystemExit):
            measure_canvas.parse_arguments(["--repeat", "0"])
        with self.assertRaises(SystemExit):
            measure_canvas.parse_arguments(["--warmup", "-1"])


if __name__ == "__main__":
    unittest.main()
