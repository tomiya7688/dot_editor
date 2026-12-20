"""行動プログラム（構造化コマンド列）のスキーマの単体テスト。

allowlist・引数形式・画像系の混入・範囲外座標の拒否と、正しいプログラムの受理を含む。
"""

from __future__ import annotations

import unittest

from ai import actor_schema as schema
from ai.actor_schema import ActorSchemaError
from ai.tests.actor_samples import valid_program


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


if __name__ == "__main__":
    unittest.main()
