extends "res://tests/test_base.gd"
# 編集（描画・ストローク・取り消し・保存と読込）の振る舞いを確認するテスト。

const EditorScript = preload("res://addons/dot_editor/core/dot_art_editor.gd")

const RED := [255, 0, 0, 255]
const TEST_PATH := "user://dot_art_editor_test.json"


# {
#   責務: [ストローク外の1回の描画が1件の取り消しになることを確認する]
#   処理: [描画、取り消し、やり直しの各段階で画素を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_single_paint_is_one_undo_step() -> void:
	var editor = EditorScript.new()
	check(editor.new_document(2, 2) == "", "作品を作れる")
	check(editor.paint(0, 0, RED), "描ける")
	check_equal(editor.document.get_pixel(0, 0), RED, "描いた色")
	check(editor.undo(), "取り消せる")
	check_equal(editor.document.get_pixel(0, 0), [0, 0, 0, 0], "取り消しで透明に戻る")
	check(editor.redo(), "やり直せる")
	check_equal(editor.document.get_pixel(0, 0), RED, "やり直しで色が戻る")


# {
#   責務: [ストロークの中の複数の描画が1回の取り消しにまとまることを確認する]
#   処理: [2画素を1ストロークで描き、1回の取り消しで両方が戻ることと、その後に取り消せないことを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_stroke_groups_paints_into_one_undo() -> void:
	var editor = EditorScript.new()
	editor.new_document(3, 1)
	editor.begin_stroke()
	editor.paint(0, 0, RED)
	editor.paint(1, 0, RED)
	editor.end_stroke()
	editor.undo()
	check_equal(editor.document.get_pixel(0, 0), [0, 0, 0, 0], "1つ目が戻る")
	check_equal(editor.document.get_pixel(1, 0), [0, 0, 0, 0], "2つ目も戻る")
	check(not editor.history.can_undo(), "取り消しは1回だけ")


# {
#   責務: [同じ色への描画や元に戻ったストロークが履歴に残らないことを確認する]
#   処理: [透明色で透明画素を描いた場合と、赤→元の色へ戻した場合の履歴の有無を見る]
#   引数: []
#   戻り値: [なし]
# }
func test_no_op_strokes_are_not_recorded() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.paint(0, 0, [0, 0, 0, 0])
	check(not editor.history.can_undo(), "同じ色は履歴に残らない")
	editor.begin_stroke()
	editor.paint(1, 1, RED)
	editor.paint(1, 1, [0, 0, 0, 0])
	editor.end_stroke()
	check(not editor.history.can_undo(), "元に戻ったストロークは残らない")


# {
#   責務: [取り消し後に描くとやり直しが消えることを確認する]
#   処理: [描いて取り消してから別の色を描き、やり直しができないことを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_new_paint_after_undo_clears_redo() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.paint(0, 0, RED)
	editor.undo()
	editor.paint(0, 0, [0, 255, 0, 255])
	check(not editor.redo(), "新しい描画でやり直しが消える")


# {
#   責務: [範囲外の描画が拒否され、作品を変えないことを確認する]
#   処理: [範囲外の座標へ描き、戻り値と画素と履歴を確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_out_of_bounds_paint_is_rejected() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	check(not editor.paint(2, 0, RED), "範囲外は拒否")
	check(not editor.history.can_undo(), "範囲外は履歴に残らない")


# {
#   責務: [作品を保存して読み直すと画素が同じになることを確認する]
#   処理: [描いて保存し、別の編集器で読み込んで画素を比べ、一時ファイルを消す]
#   引数: []
#   戻り値: [なし]
# }
func test_save_and_load_file_round_trip() -> void:
	var editor = EditorScript.new()
	editor.new_document(3, 2)
	editor.paint(2, 1, [10, 20, 30, 40])
	check(editor.save_file(TEST_PATH) == "", "保存できる")
	var reader = EditorScript.new()
	check(reader.load_file(TEST_PATH) == "", "読み込める")
	check_equal(reader.document.get_pixel(2, 1), [10, 20, 30, 40], "保存した画素")
	check(not reader.history.can_undo(), "読込後は履歴が空")
	DirAccess.remove_absolute(TEST_PATH)


# {
#   責務: [保存先が無い場合にエラーを返すことを確認する]
#   処理: [存在しないフォルダへの保存を試し、空でないエラー文言が返ることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_save_to_missing_folder_reports_error() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	check(editor.save_file("user://no_such_folder_for_test/x.json") != "", "保存失敗を報告する")


# {
#   責務: [不正な作品を読んでも今の作品を変えないことを確認する]
#   処理: [描画済みの作品に対して不正なJSONを読み、エラーと元の画素を確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_invalid_load_keeps_current_document() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.paint(0, 0, RED)
	check(editor.load_text("{ broken") != "", "不正なJSONはエラー")
	check_equal(editor.document.get_pixel(0, 0), RED, "作品は変わらない")
