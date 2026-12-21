"""Actor入力スキーマの境界条件テスト（空の入力・型違い・必須項目の欠落・上限超え）。

既存の test_actor_schema.py が扱わない境界（上限ちょうどの受理、上限+1の拒否、
空入力、必須キーを1つずつ欠いた場合、フィードバックの各欄の型と範囲）を確かめる。
"""

from __future__ import annotations

import copy
import unittest

from ai import actor_schema as schema
from ai.actor_schema import ActorSchemaError
from ai.tests.actor_samples import valid_input


# {
#   責務: [Actor入力スキーマの境界条件を確認するテストケース。]
#   フィールド: [なし。unittest.TestCase を継承する]
# }
class ActorInputSchemaBoundaryTest(unittest.TestCase):
    """
    責務: Actor入力スキーマの境界条件（上限・下限・空・型違い・欠落）を確認する。
    処理: 上限ちょうどは受理し、上限+1と下限-1は拒否することを検査する。
    引数: なし（unittestが実行する）。
    戻り値: なし。
    フィールド: なし。
    """

    # {
    #   責務: [入力の形そのものが空、またはオブジェクトでない場合は拒否される。]
    #   処理: [
    #     1: 空の辞書・None・空配列・文字列を順に渡す。
    #     2: いずれも ActorSchemaError になることを確かめる。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_empty_or_non_object_input_is_rejected(self):
        """空の辞書・None・空配列・文字列は入力として拒否される。"""
        for source in ({}, None, [], "x"):
            with self.subTest(source=source):
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [必須キーを1つずつ欠いた入力は、どのキーでも拒否される。]
    #   処理: [
    #     1: 必須キーの集合を順に取り出し、その1つだけを削除する。
    #     2: 各場合に ActorSchemaError になることを確かめる。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_each_required_key_missing_is_rejected(self):
        """必須キーを1つずつ欠くと、どのキーの欠落でも拒否される。"""
        for key in sorted(schema.REQUIRED_INPUT_KEYS):
            with self.subTest(missing=key):
                source = valid_input()
                del source[key]
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [プロンプトの文字数は1と上限が受理され、上限+1は拒否される。]
    #   処理: [
    #     1: 1文字と上限ちょうどの文字数を受理する。
    #     2: 上限+1の文字数を拒否する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_prompt_length_boundaries(self):
        """プロンプトは1文字と上限ちょうどを受理し、上限+1を拒否する。"""
        for length in (1, schema.MAX_PROMPT_CHARS):
            with self.subTest(length=length):
                source = valid_input()
                source["prompt"] = "あ" * length
                schema.validate_actor_input(source)
        source = valid_input()
        source["prompt"] = "あ" * (schema.MAX_PROMPT_CHARS + 1)
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [プロンプトの型違い（None・配列・数値）は拒否される。]
    #   処理: [
    #     1: 文字列以外の値を順に渡す。
    #     2: いずれも ActorSchemaError になることを確かめる。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_prompt_wrong_types_are_rejected(self):
        """プロンプトに文字列以外（None・配列・数値）を渡すと拒否される。"""
        for value in (None, ["白い背景"], 0):
            with self.subTest(value=value):
                source = valid_input()
                source["prompt"] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [実行履歴は空配列と上限件数を受理し、上限+1件を拒否する。]
    #   処理: [
    #     1: 空配列と上限ちょうどの件数を受理する。
    #     2: 上限+1件を拒否する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_history_count_boundaries(self):
        """実行履歴は空配列と上限ちょうどを受理し、上限+1件を拒否する。"""
        source = valid_input()
        source["own_command_history"] = []
        schema.validate_actor_input(source)
        source = valid_input()
        source["own_command_history"] = ["pixel.paint x=0 y=0"] * schema.MAX_HISTORY_ITEMS
        schema.validate_actor_input(source)
        source = valid_input()
        source["own_command_history"] = ["pixel.paint x=0 y=0"] * (schema.MAX_HISTORY_ITEMS + 1)
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [実行履歴の型違い（配列以外・要素の非文字列・空文字）は拒否される。]
    #   処理: [
    #     1: 配列以外の値、非文字列の要素、空文字の要素を順に渡す。
    #     2: いずれも ActorSchemaError になることを確かめる。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_history_type_mismatches_are_rejected(self):
        """実行履歴は配列であり、要素は空でない文字列でなければならない。"""
        cases = [
            None,
            "pixel.paint x=0 y=0",
            ("pixel.paint x=0 y=0",),
            [3],
            [None],
            [""],
        ]
        for value in cases:
            with self.subTest(value=value):
                source = valid_input()
                source["own_command_history"] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [実行履歴1件の文字数は上限ちょうどを受理し、上限+1を拒否する。]
    #   処理: [
    #     1: 上限ちょうどの文字数の1件を受理する。
    #     2: 上限+1の文字数の1件を拒否する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_history_item_length_boundaries(self):
        """実行履歴1件は上限ちょうどを受理し、上限+1を拒否する。"""
        source = valid_input()
        source["own_command_history"] = ["あ" * schema.MAX_HISTORY_CHARS]
        schema.validate_actor_input(source)
        source = valid_input()
        source["own_command_history"] = ["あ" * (schema.MAX_HISTORY_CHARS + 1)]
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [stage と allowed_commands_version の文字数は上限ちょうどを受理し、上限+1と空を拒否する。]
    #   処理: [
    #     1: 空文字を拒否する。
    #     2: 1文字と上限ちょうどを受理する。
    #     3: 上限+1を拒否する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_stage_and_version_length_boundaries(self):
        """stage と allowed_commands_version は空と上限+1を拒否し、1文字と上限を受理する。"""
        for key, limit in (("stage", 64), ("allowed_commands_version", 64)):
            with self.subTest(key=key, length=0):
                source = valid_input()
                source[key] = ""
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)
            for length in (1, limit):
                with self.subTest(key=key, length=length):
                    source = valid_input()
                    source[key] = "s" * length
                    schema.validate_actor_input(source)
            with self.subTest(key=key, length=limit + 1):
                source = valid_input()
                source[key] = "s" * (limit + 1)
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [schema_version は1のみ受理し、0・真偽値・文字列・小数を拒否する。]
    #   処理: [
    #     1: 境界の 1 を受理する。
    #     2: 0、真偽値、文字列、小数を順に渡して拒否を確かめる。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_schema_version_boundaries_and_types(self):
        """schema_version は 1 のみを受理し、型違いと境界外を拒否する。"""
        source = valid_input()
        schema.validate_actor_input(source)
        for value in (0, True, "1", 1.0):
            with self.subTest(value=value):
                source = valid_input()
                source["schema_version"] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [mode は許可された値だけを受理し、大文字違いや未知の値を拒否する。]
    #   処理: [
    #     1: 許可された各モードを受理する。
    #     2: 大文字違い、空文字、None を拒否する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_mode_allowed_values_and_near_misses(self):
        """mode は許可された値だけを受理し、近い表記や空を拒否する。"""
        for mode in sorted(schema.ALLOWED_MODES):
            with self.subTest(mode=mode):
                source = valid_input()
                source["mode"] = mode
                schema.validate_actor_input(source)
        for value in ("PIXEL64", "", None):
            with self.subTest(value=value):
                source = valid_input()
                source["mode"] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)

    # {
    #   責務: [stage_budget の各上限は境界値を受理し、境界外と欠落・余分を拒否する。]
    #   処理: [
    #     1: max_actions は 1 と上限、max_evaluations は 0 と上限を受理する。
    #     2: 下限未満、上限超え、欠落、余分なキーを拒否する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_stage_budget_boundaries(self):
        """stage_budget は各上限の境界値を受理し、境界外・欠落・余分を拒否する。"""
        accepted = [
            ("max_actions", 1),
            ("max_actions", schema.MAX_STAGE_BUDGET_ACTIONS),
            ("max_evaluations", 0),
            ("max_evaluations", schema.MAX_STAGE_BUDGET_EVALUATIONS),
        ]
        for key, value in accepted:
            with self.subTest(accepted=key, value=value):
                source = valid_input()
                source["stage_budget"][key] = value
                schema.validate_actor_input(source)
        rejected = [
            ("max_actions", 0),
            ("max_actions", schema.MAX_STAGE_BUDGET_ACTIONS + 1),
            ("max_evaluations", -1),
            ("max_evaluations", schema.MAX_STAGE_BUDGET_EVALUATIONS + 1),
        ]
        for key, value in rejected:
            with self.subTest(rejected=key, value=value):
                source = valid_input()
                source["stage_budget"][key] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)
        for key in ("max_actions", "max_evaluations"):
            with self.subTest(missing=key):
                source = valid_input()
                del source["stage_budget"][key]
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)
        source = valid_input()
        source["stage_budget"]["extra"] = 1
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [runner_feedback の exit_code と ok の境界と型違いを検査する。]
    #   処理: [
    #     1: exit_code の 0 と 255、ok の真偽値を受理する。
    #     2: exit_code の範囲外・bool、ok の非真偽値、欠落を拒否する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_runner_feedback_boundaries_and_types(self):
        """runner_feedback は exit_code の境界と ok の真偽値を検査する。"""
        for code in (0, schema.MAX_EXIT_CODE):
            with self.subTest(accepted=code):
                source = valid_input()
                source["runner_feedback"]["exit_code"] = code
                schema.validate_actor_input(source)
        for code in (-1, schema.MAX_EXIT_CODE + 1, True, 0.0):
            with self.subTest(rejected_code=code):
                source = valid_input()
                source["runner_feedback"]["exit_code"] = code
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)
        for value in (1, "true", None):
            with self.subTest(rejected_ok=value):
                source = valid_input()
                source["runner_feedback"]["ok"] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)
        source = valid_input()
        del source["runner_feedback"]["ok"]
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [reward_feedback の各数値は 0 と 1 を受理し、範囲外・非有限・bool・欠落を拒否する。]
    #   処理: [
    #     1: 0 と 1 の境界を受理する。
    #     2: 負の値、1超、NaN、無限大、bool、None を拒否する。
    #     3: 欠落と余分なキーを拒否する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_reward_feedback_boundaries_and_types(self):
        """reward_feedback の各数値は 0〜1 の有限な数だけを受理する。"""
        for value in (0, 1, 0.0, 1.0):
            with self.subTest(accepted=value):
                source = valid_input()
                source["reward_feedback"]["shape"] = value
                schema.validate_actor_input(source)
        for value in (-0.0001, 1.0001, float("nan"), float("inf"), True, None, "0.5"):
            with self.subTest(rejected=value):
                source = valid_input()
                source["reward_feedback"]["shape"] = value
                with self.assertRaises(ActorSchemaError):
                    schema.validate_actor_input(source)
        source = valid_input()
        del source["reward_feedback"]["text_match"]
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)
        source = valid_input()
        source["reward_feedback"]["extra"] = 0.5
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [フィードバックは一方だけ null の場合も受理し、片方の欠落内容は拒否する。]
    #   処理: [
    #     1: runner_feedback だけ null、reward_feedback だけ null を受理する。
    #     2: null でない辞書の中の必須キーの欠落を拒否する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_feedback_null_is_per_field(self):
        """runner_feedback と reward_feedback は個別に null を受理する。"""
        source = valid_input()
        source["runner_feedback"] = None
        schema.validate_actor_input(source)
        source = valid_input()
        source["reward_feedback"] = None
        schema.validate_actor_input(source)
        source = valid_input()
        source["runner_feedback"] = {}
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [入力の大文字の禁止キーと、ネストした配列内の画像らしい値を拒否する。]
    #   処理: [
    #     1: 禁止キーを大文字にした場合も拒否されることを確かめる。
    #     2: 実行履歴の要素に絶対パスを入れた場合も拒否されることを確かめる。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_forbidden_key_case_and_list_element_paths_are_rejected(self):
        """禁止キーは大文字でも拒否され、配列要素の画像パスも拒否される。"""
        source = valid_input()
        source["IMAGE"] = "x"
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)
        source = valid_input()
        source["own_command_history"] = ["/home/user/ref.png"]
        with self.assertRaises(ActorSchemaError):
            schema.validate_actor_input(source)

    # {
    #   責務: [受理された入力の戻り値は、ネストした値まで呼び出し元と独立している。]
    #   処理: [
    #     1: 戻り値のネストした予算と履歴を書き換える。
    #     2: 元の入力が変わらないことを確かめる。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_returned_copy_is_independent_for_nested_values(self):
        """戻り値はネストした予算・履歴まで元の入力と独立している。"""
        source = valid_input()
        snapshot = copy.deepcopy(source)
        result = schema.validate_actor_input(source)
        result["stage_budget"]["max_actions"] = 1
        result["own_command_history"].append("layer.add name=a")
        self.assertEqual(source, snapshot)


if __name__ == "__main__":
    unittest.main()
