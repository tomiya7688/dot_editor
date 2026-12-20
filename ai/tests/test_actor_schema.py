"""Actor入出力スキーマと行動allowlistの単体テスト。

画像・パス・base64・画素・視覚トークンの負のテストと、
許可コマンド・引数形式・範囲の正のテストを含む。
"""

from __future__ import annotations

import ast
import copy
import re
import unittest
from pathlib import Path

from ai import actor_schema as schema
from ai.actor_schema import ActorSchemaError

REPO_ROOT = Path(__file__).resolve().parents[2]
RUST_COMMAND_TABLE = REPO_ROOT / "rust" / "crates" / "hyper-dot-cli" / "src" / "command_table.rs"


# {
#   責務: [正しいActor入力の見本を作る。]
#   処理: [
#     1: 設計書4節の形に沿った辞書を返す。
#   ]
#   引数: [
#     なし。
#   ]
#   戻り値: [検証を通る入力辞書。]
# }
def valid_input() -> dict:
    """
    責務: 正しいActor入力の見本を作る。
    処理: 設計書4節の形に沿った辞書を返す。
    引数: なし。
    戻り値: 検証を通る入力辞書。
    """
    return {
        "schema_version": 1,
        "prompt": "白い背景に赤いりんご",
        "mode": "pixel64",
        "allowed_commands_version": "1",
        "stage": "silhouette",
        "stage_budget": {"max_actions": 500, "max_evaluations": 4},
        "own_command_history": ["pixel.paint x=4 y=5"],
        "runner_feedback": {"ok": True, "exit_code": 0},
        "reward_feedback": {"overall": 0.42, "shape": 0.38, "text_match": 0.56},
    }


# {
#   責務: [正しい行動プログラムの見本を作る。]
#   処理: [
#     1: 許可された全種類のコマンドを含む辞書を返す。
#   ]
#   引数: [
#     なし。
#   ]
#   戻り値: [検証を通るプログラム辞書。]
# }
def valid_program() -> dict:
    """
    責務: 正しい行動プログラムの見本を作る。
    処理: 許可された全種類のコマンドを含む辞書を返す。
    引数: なし。
    戻り値: 検証を通るプログラム辞書。
    """
    return {
        "schema_version": 1,
        "ops": [
            {"cmd": "canvas.resolution.set", "args": {"width": 16, "height": 16}},
            {"cmd": "layer.add", "args": {"name": "背景"}},
            {"cmd": "layer.select", "args": {"name": "背景"}},
            {"cmd": "pixel.fill", "args": {"x": 0, "y": 0, "color": "#FFFFFF"}},
            {"cmd": "pixel.paint", "args": {"x": 4, "y": 5, "color": "#E33F45"}},
            {"cmd": "pixel.erase", "args": {"x": 4, "y": 5, "child": [1, 0]}},
            {"cmd": "detail.split", "args": {"x": 1, "y": 1}},
            {"cmd": "detail.split_region", "args": {"x": 2, "y": 2, "width": 4, "height": 4}},
            {"cmd": "detail.discard", "args": {"x": 1, "y": 1}},
            {"cmd": "layer.rename", "args": {"new_name": "前景", "layer": "背景"}},
            {"cmd": "layer.move", "args": {"direction": "up"}},
            {"cmd": "layer.visibility", "args": {"state": "off"}},
        ],
    }


# {
#   責務: [Actor入力スキーマの受理と拒否を確認するテストケース。]
#   フィールド: [なし。unittest.TestCase を継承する]
# }
class ActorInputSchemaTest(unittest.TestCase):
    """
    責務: Actor入力スキーマの受理と拒否を確認する。
    処理: 正しい入力の通過、画像系・型違い・範囲外の拒否を検査する。
    引数: なし（unittestが実行する）。
    戻り値: なし。
    フィールド: なし。
    """

    # {
    #   責務: [正しい入力は受理され、呼び出し元と独立した辞書になる。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_valid_input_is_accepted_and_returned_as_copy(self):
        """正しい入力は受理され、呼び出し元と独立した辞書になる。"""
        source = valid_input()
        result = schema.validate_actor_input(source)
        self.assertEqual(result, source)
        result["prompt"] = "変更"
        self.assertEqual(source["prompt"], "白い背景に赤いりんご")

    # {
    #   責務: [画像・画素・視覚トークン系のキーは、階層に関わらず拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_image_keys_are_rejected_at_top_level_and_nested(self):
        """画像・画素・視覚トークン系のキーは、階層に関わらず拒否される。"""
        forbidden = [
            ("image", "data"),
            ("reference_image", "evaluator-only/sample-0001.png"),
            ("generated_image", "x"),
            ("pixels", [[0, 0, 0]]),
            ("base64", "QUJD"),
            ("visual_token", [1, 2, 3]),
            ("embedding", [0.1]),
            ("latent", [0.1]),
            ("thumbnail", "x"),
            ("file", "x"),
            ("rgb", [0, 0, 0]),
        ]
        for key, value in forbidden:
            with self.subTest(top=key):
                source = valid_input()
                source[key] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)
            with self.subTest(nested=key):
                source = valid_input()
                source["runner_feedback"][key] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [文字列値に画像パス・URL・data URIが含まれる場合は拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_image_paths_urls_and_data_uri_in_strings_are_rejected(self):
        """文字列値に画像パス・URL・data URIが含まれる場合は拒否される。"""
        bad_values = [
            "/home/user/ref.png",
            "C:\\images\\ref.png",
            "~/dataset/sample-0001.jpg",
            "evaluator-only/sample-0001.png",
            "https://example.com/a.webp",
            "file:///tmp/a.png",
            "data:image/png;base64,iVBORw0KGgo=",
        ]
        for value in bad_values:
            with self.subTest(value=value):
                source = valid_input()
                source["prompt"] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [長い base64 らしき文字列は拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_base64_blob_in_string_is_rejected(self):
        """長い base64 らしき文字列は拒否される。"""
        source = valid_input()
        source["own_command_history"] = ["pixel " + "QUJD" * 30]
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [画像ファイル名を含まない通常の文章（png という語を含む）は受理される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_plain_japanese_prompt_with_png_word_is_accepted(self):
        """画像ファイル名を含まない通常の文章（png という語を含む）は受理される。"""
        source = valid_input()
        source["prompt"] = "png風の素朴な絵、赤いりんご"
        schema.validate_actor_input(source)

    # {
    #   責務: [スキーマ版の不一致と必須キーの欠落は拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_wrong_schema_version_and_missing_keys_are_rejected(self):
        """スキーマ版の不一致と必須キーの欠落は拒否される。"""
        source = valid_input()
        source["schema_version"] = 2
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)
        source = valid_input()
        del source["stage"]
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [宣言されていないキーは、画像系でなくても拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_unknown_keys_are_rejected(self):
        """宣言されていないキーは、画像系でなくても拒否される。"""
        source = valid_input()
        source["hint"] = "x"
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [bool を int として扱わず、float を int の代わりにしない。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_wrong_types_are_rejected(self):
        """bool を int として扱わず、float を int の代わりにしない。"""
        cases = [
            ("mode", "pixel128"),
            ("prompt", ""),
            ("prompt", 3),
        ]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                source = valid_input()
                source[key] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)
        for value in (True, 500.0, "500"):
            with self.subTest(max_actions=value):
                source = valid_input()
                source["stage_budget"]["max_actions"] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [予算・スコア・文字数の範囲外は拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_out_of_range_values_are_rejected(self):
        """予算・スコア・文字数の範囲外は拒否される。"""
        source = valid_input()
        source["prompt"] = "あ" * 2001
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)
        source = valid_input()
        source["stage_budget"]["max_actions"] = 501
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)
        source = valid_input()
        source["reward_feedback"]["overall"] = 1.5
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [初回ステップで未実行のフィードバックは null として受理される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_nullable_feedback_is_accepted_before_first_run(self):
        """初回ステップで未実行のフィードバックは null として受理される。"""
        source = valid_input()
        source["runner_feedback"] = None
        source["reward_feedback"] = None
        schema.validate_actor_input(source)


# {
#   責務: [行動プログラム（構造化コマンド列）の受理と拒否を確認するテストケース。]
#   フィールド: [なし。unittest.TestCase を継承する]
# }
class ActionProgramSchemaTest(unittest.TestCase):
    """
    責務: 行動プログラム（構造化コマンド列）の受理と拒否を確認する。
    処理: allowlist、引数形式、画像系の混入、範囲外座標を検査する。
    引数: なし（unittestが実行する）。
    戻り値: なし。
    フィールド: なし。
    """

    # {
    #   責務: [行動プログラムが実行前に拒否されることを確認する。]
    #   処理: [
    #     1: validate_action_program を呼び、ActorSchemaError の発生を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。program: 検査する辞書。message: 失敗時の補足。
    #   ]
    #   戻り値: [なし。]
    # }
    def assert_rejected(self, program, message=""):
        """
        責務: 行動プログラムが実行前に拒否されることを確認する。
        処理: validate_action_program を呼び、ActorSchemaError の発生を検査する。
        引数: program: 検査する辞書、message: 失敗時の補足。
        戻り値: なし。
        """
        with self.assertRaises(ActorSchemaError, msg=message):
            schema.validate_action_program(program)

    # {
    #   責務: [1件の操作だけを含むプログラムを作る。]
    #   処理: [
    #     1: schema_version 1 と操作1件の ops を組み立てる。
    #   ]
    #   引数: [
    #     self: テストケース。op: 操作辞書。
    #   ]
    #   戻り値: [プログラム辞書。]
    # }
    def program_with(self, op):
        """
        責務: 1件の操作だけを含むプログラムを作る。
        処理: 正しい見本の ops を差し替える。
        引数: op: 操作辞書。
        戻り値: プログラム辞書。
        """
        return {"schema_version": 1, "ops": [op]}

    # {
    #   責務: [許可コマンドと正しい引数だけのプログラムは受理される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_valid_program_is_accepted(self):
        """許可コマンドと正しい引数だけのプログラムは受理される。"""
        program = valid_program()
        result = schema.validate_action_program(program)
        self.assertEqual(result, program)

    # {
    #   責務: [操作0件は受理し、schema_version の欠落と不一致は拒否する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_empty_program_is_accepted_and_schema_version_is_required(self):
        """操作0件は受理し、schema_version の欠落と不一致は拒否する。"""
        schema.validate_action_program({"schema_version": 1, "ops": []})
        self.assert_rejected({"ops": []})
        self.assert_rejected({"schema_version": 2, "ops": []})

    # {
    #   責務: [allowlist 外のコマンド（読み取り・画像取り込み・shell・ファイル操作）は拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_unknown_and_non_allowlisted_commands_are_rejected(self):
        """allowlist 外のコマンド（読み取り・画像取り込み・shell・ファイル操作）は拒否される。"""
        names = [
            "shell.exec",
            "pixel.sample",
            "detail.info",
            "layer.list",
            "layer.remove",
            "canvas.info",
            "status",
            "project.new",
            "project.validate",
            "export.render",
            "import.image",
            "batch.apply",
            "pixel.paint; rm -rf /",
            "",
        ]
        for name in names:
            with self.subTest(cmd=name):
                self.assert_rejected(self.program_with({"cmd": name, "args": {}}))

    # {
    #   責務: [必須引数の欠落と、宣言されていない引数は拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_missing_or_extra_args_are_rejected(self):
        """必須引数の欠落と、宣言されていない引数は拒否される。"""
        self.assert_rejected(self.program_with({"cmd": "pixel.paint", "args": {"x": 1, "y": 1}}))
        self.assert_rejected(
            self.program_with(
                {"cmd": "pixel.paint", "args": {"x": 1, "y": 1, "color": "#000000", "alpha": 1}}
            )
        )

    # {
    #   責務: [引数に path・image・pixels などを入れると拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_path_and_image_args_are_rejected(self):
        """引数に path・image・pixels などを入れると拒否される。"""
        for key, value in [
            ("path", "a.png"),
            ("image", "a"),
            ("input", "a.png"),
            ("file", "a"),
            ("pixels", [[0]]),
        ]:
            with self.subTest(key=key):
                args = {"x": 1, "y": 1, "color": "#000000", key: value}
                self.assert_rejected(self.program_with({"cmd": "pixel.paint", "args": args}))

    # {
    #   責務: [レイヤー名にパス区切り・親ディレクトリ・先頭のハイフンがあれば拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_path_like_layer_name_is_rejected(self):
        """レイヤー名にパス区切り・親ディレクトリ・先頭のハイフンがあれば拒否される。"""
        for name in ["../x", "a/b", "a\\b", "-rf", "", "x" * 65, "改行\nあり"]:
            with self.subTest(name=name):
                self.assert_rejected(
                    self.program_with({"cmd": "layer.add", "args": {"name": name}})
                )

    # {
    #   責務: [文字列の数値・小数・bool の座標は拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_wrong_argument_types_are_rejected(self):
        """文字列の数値・小数・bool の座標は拒否される。"""
        for value in ["4", 4.0, True, None]:
            with self.subTest(x=value):
                args = {"x": value, "y": 1, "color": "#000000"}
                self.assert_rejected(self.program_with({"cmd": "pixel.paint", "args": args}))

    # {
    #   責務: [座標が現在のキャンバス外なら拒否され、境界内は受理される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_coordinates_outside_canvas_are_rejected(self):
        """座標が現在のキャンバス外なら拒否され、境界内は受理される。"""
        schema.validate_action_program(
            self.program_with({"cmd": "pixel.erase", "args": {"x": 63, "y": 63}})
        )
        self.assert_rejected(self.program_with({"cmd": "pixel.erase", "args": {"x": 64, "y": 0}}))
        self.assert_rejected(self.program_with({"cmd": "pixel.erase", "args": {"x": -1, "y": 0}}))
        self.assert_rejected(self.program_with({"cmd": "pixel.erase", "args": {"x": 0, "y": 64}}))

    # {
    #   責務: [canvas.resolution.set の後は、新しい解像度で座標範囲を判定する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_resolution_change_updates_bounds_for_later_operations(self):
        """canvas.resolution.set の後は、新しい解像度で座標範囲を判定する。"""
        program = {
            "schema_version": 1,
            "ops": [
                {"cmd": "canvas.resolution.set", "args": {"width": 16, "height": 16}},
                {"cmd": "pixel.paint", "args": {"x": 20, "y": 0, "color": "#000000"}},
            ],
        }
        self.assert_rejected(program)

    # {
    #   責務: [解像度は 1 以上、上限以下だけを受理する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_resolution_values_are_bounded(self):
        """解像度は 1 以上、上限以下だけを受理する。"""
        for width in (0, schema.MAX_CANVAS_SIZE + 1, True):
            with self.subTest(width=width):
                self.assert_rejected(
                    self.program_with(
                        {"cmd": "canvas.resolution.set", "args": {"width": width, "height": 8}}
                    )
                )
        schema.validate_action_program(
            self.program_with(
                {
                    "cmd": "canvas.resolution.set",
                    "args": {"width": schema.MAX_CANVAS_SIZE, "height": 1},
                }
            )
        )

    # {
    #   責務: [detail.split_region の矩形がキャンバス外に出る場合は拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_split_region_must_stay_inside_canvas(self):
        """detail.split_region の矩形がキャンバス外に出る場合は拒否される。"""
        self.assert_rejected(
            self.program_with(
                {"cmd": "detail.split_region", "args": {"x": 60, "y": 0, "width": 5, "height": 1}}
            )
        )
        self.assert_rejected(
            self.program_with(
                {"cmd": "detail.split_region", "args": {"x": 0, "y": 0, "width": 0, "height": 1}}
            )
        )

    # {
    #   責務: [色は #RRGGBB の形式だけを受理し、名前・短縮形・rgb 形式などを拒否する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_colors_must_be_six_digit_hex(self):
        """色は #RRGGBB の形式だけを受理し、名前・短縮形・rgb 形式などを拒否する。"""
        for color in [
            "red",
            "#FFF",
            "#E33F45AA",
            "#GGGGGG",
            "rgb(1,2,3)",
            [255, 0, 0],
            "E33F45",
            "",
        ]:
            with self.subTest(color=color):
                args = {"x": 0, "y": 0, "color": color}
                self.assert_rejected(self.program_with({"cmd": "pixel.fill", "args": args}))
        schema.validate_action_program(
            self.program_with({"cmd": "pixel.fill", "args": {"x": 0, "y": 0, "color": "#e33f45"}})
        )

    # {
    #   責務: [layer.move の direction と layer.visibility の state は定義値だけを受理する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_enum_arguments_are_strict(self):
        """layer.move の direction と layer.visibility の state は定義値だけを受理する。"""
        self.assert_rejected(
            self.program_with({"cmd": "layer.move", "args": {"direction": "left"}})
        )
        self.assert_rejected(
            self.program_with({"cmd": "layer.visibility", "args": {"state": "maybe"}})
        )
        self.assert_rejected(
            self.program_with({"cmd": "layer.visibility", "args": {"state": True}})
        )

    # {
    #   責務: [--discard-detail に相当する discard_detail は true だけを受理する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_discard_flag_only_accepts_true(self):
        """--discard-detail に相当する discard_detail は true だけを受理する。"""
        schema.validate_action_program(
            self.program_with(
                {"cmd": "pixel.erase", "args": {"x": 0, "y": 0, "discard_detail": True}}
            )
        )
        self.assert_rejected(
            self.program_with(
                {"cmd": "pixel.erase", "args": {"x": 0, "y": 0, "discard_detail": False}}
            )
        )

    # {
    #   責務: [child は 0 か 1 の二要素だけを受理する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_child_must_be_two_binary_digits(self):
        """child は 0 か 1 の二要素だけを受理する。"""
        for child in ([2, 0], [0], [0, 1, 0], "01", [True, 0]):
            with self.subTest(child=child):
                args = {"x": 0, "y": 0, "color": "#000000", "child": child}
                self.assert_rejected(self.program_with({"cmd": "pixel.paint", "args": args}))

    # {
    #   責務: [操作は cmd と args だけを持つ辞書でなければならない。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_op_shape_is_strict(self):
        """操作は cmd と args だけを持つ辞書でなければならない。"""
        self.assert_rejected(self.program_with("pixel.paint"))
        self.assert_rejected(self.program_with({"cmd": "layer.add"}))
        self.assert_rejected(
            self.program_with({"cmd": "layer.add", "args": {"name": "a"}, "runner": "x"})
        )

    # {
    #   責務: [操作数が上限を超えるプログラムは拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_op_count_is_bounded(self):
        """操作数が上限を超えるプログラムは拒否される。"""
        op = {"cmd": "layer.add", "args": {"name": "a"}}
        program = {"schema_version": 1, "ops": [op] * 3}
        schema.validate_action_program(program, max_ops=3)
        with self.assertRaises(ActorSchemaError):
            schema.validate_action_program(program, max_ops=2)

    # {
    #   責務: [行動プログラムの文字列に画像パス・base64 が含まれる場合は拒否される。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_image_payload_in_program_is_rejected(self):
        """行動プログラムの文字列に画像パス・base64 が含まれる場合は拒否される。"""
        self.assert_rejected(
            self.program_with({"cmd": "layer.add", "args": {"name": "data:image/png;base64,AA"}})
        )
        self.assert_rejected(self.program_with({"cmd": "layer.add", "args": {"name": "a.png"}}))


# {
#   責務: [許可コマンドの集合と本体CLIとの対応を確認するテストケース。]
#   フィールド: [なし。unittest.TestCase を継承する]
# }
class AllowlistTest(unittest.TestCase):
    """
    責務: 許可コマンドの集合と、本体CLIとの対応を確認する。
    処理: 設計書6節の12件と一致すること、Rust CLIのコマンド表に実在することを検査する。
    引数: なし（unittestが実行する）。
    戻り値: なし。
    フィールド: なし。
    """

    EXPECTED = {
        "canvas.resolution.set",
        "pixel.paint",
        "pixel.erase",
        "pixel.fill",
        "detail.split",
        "detail.split_region",
        "detail.discard",
        "layer.add",
        "layer.select",
        "layer.move",
        "layer.visibility",
        "layer.rename",
    }

    # {
    #   責務: [許可コマンドは設計書6節の表と一致する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_allowlist_matches_design_table(self):
        """許可コマンドは設計書6節の表と一致する。"""
        self.assertEqual(set(schema.allowed_command_names()), self.EXPECTED)

    # {
    #   責務: [許可コマンドの CLI 経路は、Rust 版のコマンド表に実在する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_every_allowed_command_exists_in_rust_command_table(self):
        """許可コマンドの CLI 経路は、Rust 版のコマンド表に実在する。"""
        text = RUST_COMMAND_TABLE.read_text(encoding="utf-8")
        cli_paths = set()
        for match in re.finditer(r"path:\s*&\[([^\]]*)\]", text):
            cli_paths.add(tuple(re.findall(r'"([^"]+)"', match.group(1))))
        for name in schema.allowed_command_names():
            cli = schema.cli_path_of(name)
            with self.subTest(cmd=name):
                self.assertIn(cli, cli_paths)

    # {
    #   責務: [読み取り・画像取り込み・準備/保存系の CLI 経路は許可されない。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_read_only_and_runner_commands_are_not_allowed(self):
        """読み取り・画像取り込み・準備/保存系の CLI 経路は許可されない。"""
        for cli in [
            ("pixel", "sample"),
            ("detail", "info"),
            ("layer", "list"),
            ("canvas", "info"),
            ("status",),
            ("import", "image"),
            ("export", "render"),
            ("project", "new"),
            ("batch", "apply"),
        ]:
            with self.subTest(cli=cli):
                self.assertNotIn(
                    cli, {schema.cli_path_of(n) for n in schema.allowed_command_names()}
                )

    # {
    #   責務: [Actor 側スキーマモジュールは、ファイル・ネットワーク・プロセスへの権限を import しない。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_module_has_no_io_or_network_imports(self):
        """Actor 側スキーマモジュールは、ファイル・ネットワーク・プロセスへの権限を import しない。"""
        source = (REPO_ROOT / "ai" / "actor_schema.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        allowed = {"__future__", "copy", "math", "re", "typing", "dataclasses"}
        self.assertLessEqual(imported, allowed)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotIn(node.func.id, {"open", "eval", "exec", "__import__"})


if __name__ == "__main__":
    unittest.main()
