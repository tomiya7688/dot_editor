"""Check the reference-based undo history: exact restore, count and byte limits, and version-based dirty marks (no GUI)."""

import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from dot_editor import DEFAULT_HISTORY_LIMIT_BYTES, HISTORY_LIMIT, PixelEditor
from pixel_layers import LayeredPixelCanvas


# {
#   責務: [make_editor: 取り消し履歴の検査用に、実際の作品モデルを持ち画面処理を何もしない編集部を作る]
#   処理: [
#     1: 8x8の作品と空の履歴を用意し、画面に関わる処理を何もしない関数に差し替える
#     2: 保存済みの基準（版番号）を記録する
#   ]
#   引数: []
#   戻り値: [編集部]
# }
def make_editor():
    editor = PixelEditor.__new__(PixelEditor)
    editor.backend = LayeredPixelCanvas(8)
    editor.num_pixels_x = editor.num_pixels_y = 8
    editor.history, editor.future = [], []
    editor.selected_cell = None
    editor.report_error = lambda error: None
    for name in (
        "refresh_layer_list",
        "update_canvas_size",
        "update_canvas",
        "refresh_composite",
        "create_grid",
        "cancel_stroke",
    ):
        setattr(editor, name, lambda: None)
    editor.mark_saved()
    return editor


# {
#   責務: [paint_pixel: 指定の画素を色で塗る編集を、編集の共通経路で1件実行する]
#   処理: [描画コマンドを編集部の共通経路（perform_edit）で呼ぶ]
#   引数: [
#     editor: 編集部,
#     x: 横の画素位置,
#     y: 縦の画素位置,
#     index: 色の決め方に使う整数
#   ]
#   戻り値: [作品が変わった場合は真]
# }
def paint_pixel(editor, x, y, index):
    return editor.perform_edit(editor.commands.paint, x, y, (index % 256, 40, 90, 255))


# {
#   責務: [HistoryReferenceTests: 参照方式の取り消し履歴と未保存の判定の回帰テストを保持する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class HistoryReferenceTests(unittest.TestCase):
    # {
    #   責務: [test_undo_redo_restore_matches_each_step: 操作ごとの取り消し・やり直しの結果が、操作の前後の作品データと一致することを検証する]
    #   処理: [
    #     1: 色・レイヤー・可視・名前・並べ替え・解像度・分割の操作を順に行う
    #     2: 各操作の後で取り消すと直前の作品データに戻り、やり直すと操作後に戻ることを比べる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし。不一致があれば失敗する]
    # }
    def test_undo_redo_restore_matches_each_step(self):
        editor = make_editor()
        steps = [
            lambda: paint_pixel(editor, 0, 0, 1),
            lambda: editor.perform_edit(editor.commands.fill, 1, 1, (0, 255, 0, 255)),
            lambda: editor.perform_edit(editor.commands.add_layer, "上"),
            lambda: paint_pixel(editor, 2, 2, 9),
            lambda: editor.perform_edit(editor.commands.set_layer_visibility, False),
            lambda: editor.perform_edit(editor.commands.rename_layer, "改名"),
            lambda: editor.perform_edit(editor.commands.move_layer, "down"),
            lambda: editor.perform_edit(editor.commands.set_resolution, 4, 4),
            lambda: editor.perform_edit(editor.commands.split, 0, 0),
        ]
        for step in steps:
            before = editor.backend.to_source()
            self.assertTrue(step())
            after = editor.backend.to_source()
            editor.undo()
            self.assertEqual(editor.backend.to_source(), before)
            editor.redo()
            self.assertEqual(editor.backend.to_source(), after)
        # 全部を取り消すと、最初の作品データに戻る。
        while editor.history:
            editor.undo()
        self.assertEqual(editor.backend.to_source(), make_editor().backend.to_source())

    # {
    #   責務: [test_count_limit_drops_oldest_at_fifty_one: 51件目で最も古い件が捨てられ、取り消しは残りの件数分だけ戻ることを検証する]
    #   処理: [51回の描画の後で、履歴の件数と、50回取り消した結果が1件目の後の作品データに一致することを比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし。不一致があれば失敗する]
    # }
    def test_count_limit_drops_oldest_at_fifty_one(self):
        editor = make_editor()
        self.assertEqual(HISTORY_LIMIT, 50)
        paint_pixel(editor, 0, 0, 0)
        after_first = editor.backend.to_source()
        for index in range(1, 51):
            paint_pixel(editor, index % 8, index // 8, index)
        self.assertEqual(len(editor.history), 50)
        for _ in range(50):
            editor.undo()
        self.assertEqual(editor.backend.to_source(), after_first)
        self.assertEqual(editor.history, [])
        editor.undo()
        self.assertEqual(editor.backend.to_source(), after_first)

    # {
    #   責務: [test_byte_limit_drops_oldest_in_several_steps: 合計バイトの上限を超えると古い件から複数件まとめて捨て、合計を上限以下に保つことを検証する]
    #   処理: [上限を小さくして10回描画し、各操作の後で合計が上限以下で、履歴が減っていることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし。不一致があれば失敗する]
    # }
    def test_byte_limit_drops_oldest_in_several_steps(self):
        editor = make_editor()
        paint_pixel(editor, 0, 0, 0)
        one_size = editor.history[-1].size
        self.assertGreater(one_size, 0)
        limit = one_size * 3
        editor.set_history_limit_bytes(limit)
        for index in range(1, 10):
            paint_pixel(editor, index % 8, index // 8, index)
            self.assertLessEqual(editor._history_total(), limit)
        # 大きさは操作ごとに違うため、件数の正確な値ではなく、古い件が捨てられたことを確かめる。
        self.assertLess(len(editor.history), 10)

    # {
    #   責務: [test_single_oversized_edit_clears_all_history: 1件だけで上限を超える操作は、それまでの履歴を全部捨てて記録せず、表示で知らせることを検証する]
    #   処理: [上限を1バイトにして描画し、履歴が空で作品は変わり、通知が1回出ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし。不一致があれば失敗する]
    # }
    def test_single_oversized_edit_clears_all_history(self):
        editor = make_editor()
        paint_pixel(editor, 0, 0, 0)
        self.assertEqual(len(editor.history), 1)
        editor.master = SimpleNamespace(title=lambda text: None)
        editor.run_dialog = Mock()
        editor.set_history_limit_bytes(1)
        self.assertEqual(editor.history, [])
        before = editor.backend.to_source()
        self.assertTrue(paint_pixel(editor, 3, 3, 5))
        self.assertEqual(editor.history, [])
        self.assertEqual(editor.future, [])
        self.assertNotEqual(editor.backend.to_source(), before)
        self.assertEqual(editor.run_dialog.call_count, 1)

    # {
    #   責務: [test_lowering_limit_trims_now_and_raising_keeps: 上限を下げると直ちに古い件を捨て、上げても捨てないことを検証する]
    #   処理: [3件を積み、上限を下げて空にし、上げても件数が増えないことを確かめる。不正な値は拒否する]
    #   引数: [self: テストケース]
    #   戻り値: [なし。不一致があれば失敗する]
    # }
    def test_lowering_limit_trims_now_and_raising_keeps(self):
        editor = make_editor()
        editor.set_history_limit_bytes(DEFAULT_HISTORY_LIMIT_BYTES)
        for index in range(3):
            paint_pixel(editor, index, 0, index)
        self.assertEqual(len(editor.history), 3)
        editor.set_history_limit_bytes(1)
        self.assertEqual(editor.history, [])
        editor.set_history_limit_bytes(DEFAULT_HISTORY_LIMIT_BYTES)
        self.assertEqual(editor.history, [])
        for bad in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                editor.set_history_limit_bytes(bad)

    # {
    #   責務: [test_dirty_mark_follows_saved_version: 保存後の編集・取り消し・やり直しで、未保存の判定が版番号どおりに変わることを検証する]
    #   処理: [題名の「*」を、保存・編集・取り消し・やり直し・保存時点へ戻った後の編集の順に確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし。不一致があれば失敗する]
    # }
    def test_dirty_mark_follows_saved_version(self):
        editor = make_editor()
        titles = []
        editor.master = SimpleNamespace(title=lambda text: titles.append(text))

        # {
        #   責務: [mark: 題名の先頭に「*」があるか（未保存として表示されているか）を返す]
        #   処理: [最後に設定された題名を見る]
        #   引数: []
        #   戻り値: [「*」があれば真]
        # }
        def mark():
            return titles[-1].startswith("*")

        paint_pixel(editor, 0, 0, 1)
        self.assertTrue(mark())
        editor.mark_saved()
        self.assertFalse(mark())
        paint_pixel(editor, 1, 0, 2)
        self.assertTrue(mark())
        editor.undo()
        self.assertFalse(mark())
        editor.redo()
        self.assertTrue(mark())
        editor.mark_saved()
        self.assertFalse(mark())
        paint_pixel(editor, 2, 0, 3)
        editor.undo()
        self.assertFalse(mark())
        paint_pixel(editor, 3, 0, 4)
        self.assertTrue(mark())

    # {
    #   責務: [test_selection_change_counts_as_dirty: レイヤーの選択が変わったときだけ、未保存として扱われることを検証する]
    #   処理: [保存後に別のレイヤーを選ぶと未保存になり、同じレイヤーを選んでも変わらないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし。不一致があれば失敗する]
    # }
    def test_selection_change_counts_as_dirty(self):
        editor = make_editor()
        editor.perform_edit(editor.commands.add_layer, "上")
        editor.mark_saved()
        self.assertFalse(editor.is_dirty())
        editor.select_layer_from_menu("上")
        self.assertFalse(editor.is_dirty())
        editor.select_layer_from_menu("背景")
        self.assertTrue(editor.is_dirty())

    # {
    #   責務: [test_saved_json_has_no_history: 保存する作品データに取り消し・やり直しの情報が入らないことを検証する]
    #   処理: [編集と取り消しの後の作品データのキーを調べ、履歴に関係する項目がないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし。不一致があれば失敗する]
    # }
    def test_saved_json_has_no_history(self):
        editor = make_editor()
        paint_pixel(editor, 0, 0, 1)
        paint_pixel(editor, 1, 1, 2)
        editor.undo()
        data = editor.backend.to_source()
        self.assertEqual(
            set(data), {"version", "canvas_size", "resolution", "active_layer", "layers"}
        )
        self.assertNotIn("history", json.dumps(data))
        self.assertNotIn("future", json.dumps(data))

    # {
    #   責務: [test_new_edit_clears_redo: 取り消した後に新しい操作をすると、やり直しの列が空になることを検証する]
    #   処理: [描画を2回して1回取り消し、別の描画をした後にやり直しの列が空であることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし。不一致があれば失敗する]
    # }
    def test_new_edit_clears_redo(self):
        editor = make_editor()
        paint_pixel(editor, 0, 0, 1)
        paint_pixel(editor, 1, 0, 2)
        editor.undo()
        self.assertEqual(len(editor.future), 1)
        paint_pixel(editor, 2, 0, 3)
        self.assertEqual(editor.future, [])


if __name__ == "__main__":
    unittest.main()
