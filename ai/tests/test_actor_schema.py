"""Actor入力スキーマの単体テスト。

画像・パス・base64・画素・視覚トークンの負のテストと、
正しい入力の受理と、型違い・範囲外の拒否を含む。
"""

from __future__ import annotations

import unittest

from ai import actor_schema as schema
from ai.actor_schema import ActorSchemaError
from ai.tests.actor_samples import valid_input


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
    #   責務: [mode に list や dict など文字列以外を渡しても、ActorSchemaError で拒否される。]
    #   処理: [
    #     1: unittest のアサートで、TypeError ではなく ActorSchemaError が送出されることを検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_unhashable_mode_is_rejected_as_schema_error(self):
        """mode に list や dict を渡すと、TypeError ではなく ActorSchemaError になる。"""
        for value in (["pixel64"], {"name": "pixel64"}):
            with self.subTest(mode=type(value).__name__):
                source = valid_input()
                source["mode"] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [cmd に list や dict など文字列以外を渡しても、ActorSchemaError で拒否される。]
    #   処理: [
    #     1: unittest のアサートで、TypeError ではなく ActorSchemaError が送出されることを検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_unhashable_cmd_is_rejected_as_schema_error(self):
        """cmd に list や dict を渡すと、TypeError ではなく ActorSchemaError になる。"""
        for value in (["pixel.paint"], {"name": "pixel.paint"}):
            with self.subTest(cmd=type(value).__name__):
                source = {
                    "schema_version": schema.ACTION_PROGRAM_SCHEMA_VERSION,
                    "ops": [{"cmd": value, "args": {}}],
                }
                with self.assertRaises(ActorSchemaError):
                    schema.validate_action_program(source)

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


if __name__ == "__main__":
    unittest.main()
