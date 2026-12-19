extends "res://tests/test_base.gd"
# 編集（描画・ストローク・取り消し・保存と読込）の振る舞いを確認するテスト。

const EditorScript = preload("res://addons/dot_editor/core/dot_art_editor.gd")

const RED := [255, 0, 0, 255]
const TEST_PATH := "user://dot_art_editor_test.json"
# 単一レイヤーの従来形式（2x1、右の画素が#11223300）。
const SINGLE_TEXT := '{"version": 2, "canvas_size": 2, "resolution": [2, 1], "pixels": [[null, "#11223300"]], "retained_field": [{"clip": [[0, 1], [0, 1], [1, 1], [1, 1]], "extent": [[0, 1], [0, 1], [1, 1], [1, 1]], "resolution": [2, 1], "pixels": [[null, "#11223300"]], "offset": [0, 0, 0, 0]}], "retained_splits": []}'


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
	check_equal(editor.active_document().get_pixel(0, 0), RED, "描いた色")
	check(editor.undo(), "取り消せる")
	check_equal(editor.active_document().get_pixel(0, 0), [0, 0, 0, 0], "取り消しで透明に戻る")
	check(editor.redo(), "やり直せる")
	check_equal(editor.active_document().get_pixel(0, 0), RED, "やり直しで色が戻る")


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
	check_equal(editor.active_document().get_pixel(0, 0), [0, 0, 0, 0], "1つ目が戻る")
	check_equal(editor.active_document().get_pixel(1, 0), [0, 0, 0, 0], "2つ目も戻る")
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
	check_equal(reader.active_document().get_pixel(2, 1), [10, 20, 30, 40], "保存した画素")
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
	check_equal(editor.active_document().get_pixel(0, 0), RED, "作品は変わらない")


# {
#   責務: [レイヤーを追加し、選択と表示切替が描画の合成に反映されることを確認する]
#   処理: [2枚目を追加して描き、合成結果を見てから非表示にし、再び見えないことを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_layers_add_select_and_visibility() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	check(editor.add_layer("線") == "", "レイヤーを追加できる")
	check_equal(editor.layer_count(), 2, "件数は2")
	check_equal(editor.active_layer(), 1, "追加したレイヤーが選択される")
	editor.paint(0, 0, RED)
	check_equal(editor.composite_pixel(0, 0), RED, "表示中は合成に出る")
	check(editor.set_layer_visible(1, false), "表示を切り替えられる")
	check_equal(editor.composite_pixel(0, 0), [0, 0, 0, 0], "非表示は合成に出ない")
	check(editor.select_layer(0), "下のレイヤーを選べる")
	check_equal(editor.active_layer(), 0, "選択が変わる")
	check_equal(editor.active_document().get_pixel(0, 0), [0, 0, 0, 0], "選択先は別の画素")


# {
#   責務: [同じ名前のレイヤーや最後の1枚の削除が拒否されることを確認する]
#   処理: [重複名の追加と最後の1枚の削除を試し、エラー文言が返ることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_layer_rules_reject_duplicates_and_last_removal() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	check(editor.add_layer("背景") != "", "同じ名前は拒否")
	check(editor.add_layer("  ") != "", "空の名前は拒否")
	check(editor.remove_layer(0) != "", "最後の1枚は削除できない")


# {
#   責務: [削除したレイヤーの選択が正しく移り、履歴が空になることを確認する]
#   処理: [2枚のうち選択中を削除し、選択が先頭に移ることと、取り消し履歴が空になることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_remove_active_layer_moves_selection() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.add_layer("線")
	editor.paint(0, 0, RED)
	check(editor.remove_layer(1) == "", "選択中を削除できる")
	check_equal(editor.active_layer(), 0, "選択は先頭へ")
	check(editor.history.can_undo(), "レイヤー操作も取り消し履歴に残る")


# {
#   責務: [取り消しが描いたレイヤーへ戻ることを確認する]
#   処理: [背景へ描いてから別のレイヤーを選び、取り消しで背景の画素が戻ることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_undo_restores_the_painted_layer() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.add_layer("線")
	editor.select_layer(0)
	editor.paint(1, 1, RED)
	editor.select_layer(1)
	check(editor.undo(), "取り消せる")
	editor.select_layer(0)
	check_equal(editor.active_document().get_pixel(1, 1), [0, 0, 0, 0], "描いた側の画素が戻る")


# {
#   責務: [連結した同色の領域だけが塗られ、1回の取り消しで戻ることを確認する]
#   処理: [中央だけ青い3x3で左上から赤で塗り、8画素が変わり中央は残ることを確認し、取り消しで全部戻す]
#   引数: []
#   戻り値: [なし]
# }
func test_fill_changes_connected_region_only() -> void:
	var editor = EditorScript.new()
	editor.new_document(3, 3)
	var blue := [0, 0, 255, 255]
	editor.paint(1, 1, blue)
	check_equal(editor.fill(0, 0, RED), 8, "中央以外の8画素を塗る")
	check_equal(editor.active_document().get_pixel(1, 1), blue, "中央は残る")
	check_equal(editor.active_document().get_pixel(2, 2), RED, "角も塗られる")
	editor.undo()
	check_equal(editor.active_document().get_pixel(2, 2), [0, 0, 0, 0], "1回の取り消しで戻る")


# {
#   責務: [同じ色への塗りつぶしと消去の塗りつぶしが正しく動くことを確認する]
#   処理: [透明の上に透明で塗ると0件、赤で塗った領域を透明で消すと全件が透明になることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_fill_same_color_and_erase() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	check_equal(editor.fill(0, 0, [0, 0, 0, 0]), 0, "同じ色は何もしない")
	check(not editor.history.can_undo(), "何もしなければ履歴は残らない")
	editor.fill(0, 0, RED)
	check_equal(editor.fill(1, 1, [0, 0, 0, 0]), 4, "消去の塗りつぶし")
	check_equal(editor.active_document().get_pixel(1, 0), [0, 0, 0, 0], "消えている")


# {
#   責務: [解像度を変えると最近傍の代表色になることを確認する]
#   処理: [2x2の左上を赤にして4x4へ拡大し、左上の2x2が赤、右下が透明になることを確認し、1x1へ縮める]
#   引数: []
#   戻り値: [なし]
# }
func test_resize_uses_nearest_cell_centers() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.paint(0, 0, RED)
	check(editor.resize(4, 4) == "", "拡大できる")
	check_equal(editor.active_document().get_pixel(1, 1), RED, "左上の代表色")
	check_equal(editor.active_document().get_pixel(3, 3), [0, 0, 0, 0], "右下は透明")
	check(editor.resize(1, 1) == "", "縮小できる")
	check_equal(editor.active_document().get_pixel(0, 0), [0, 0, 0, 0], "中心の代表色")


# {
#   責務: [レイヤー付きの作品を保存して読み直すと、名前・表示・選択・画素が同じになることを確認する]
#   処理: [2レイヤーを作って保存し、別の編集器で読み込んで各値を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_layered_text_round_trip() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.paint(0, 0, RED)
	editor.add_layer("線")
	editor.set_layer_visible(1, false)
	var text: String = editor.save_text()
	var reader = EditorScript.new()
	check(reader.load_text(text) == "", "レイヤー付きを読める")
	check_equal(reader.layer_count(), 2, "レイヤー数")
	check_equal(reader.layer_name(1), "線", "名前")
	check(not reader.layer_visible(1), "表示状態")
	check_equal(reader.active_layer(), 1, "選択中のレイヤー")
	check_equal(reader.composite_pixel(0, 0), RED, "背景の画素が残る")


# {
#   責務: [レイヤー無しの従来の作品を、背景の1枚として読めることを確認する]
#   処理: [単一の作品のJSON v2を読み、レイヤーが1枚で名前が背景になることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_single_document_loads_as_background_layer() -> void:
	var editor = EditorScript.new()
	check(editor.load_text(SINGLE_TEXT) == "", "単一の作品を読める")
	check_equal(editor.layer_count(), 1, "1枚")
	check_equal(editor.layer_name(0), "背景", "名前は背景")
	check_equal(editor.active_document().get_pixel(1, 0), [17, 34, 51, 0], "画素を保つ")


# {
#   責務: [レイヤーの追加を取り消すと消え、やり直すと戻ることを確認する]
#   処理: [2枚目を追加して取り消し、枚数と選択を見てからやり直して戻ることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_add_layer_undo_redo() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.add_layer("線")
	check(editor.undo(), "レイヤーの追加を取り消せる")
	check_equal(editor.layer_count(), 1, "追加前の枚数に戻る")
	check_equal(editor.active_layer(), 0, "選択も戻る")
	check(editor.redo(), "レイヤーの追加をやり直せる")
	check_equal(editor.layer_count(), 2, "やり直しで2枚になる")
	check_equal(editor.layer_name(1), "線", "やり直しで名前が戻る")
	check_equal(editor.active_layer(), 1, "やり直しで選択も戻る")


# {
#   責務: [レイヤーの削除を取り消すと、名前・選択・画素が戻ることを確認する]
#   処理: [選択中の線レイヤーへ描いて削除し、取り消しで各値を見てから、やり直しで再び消えることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_remove_layer_undo_restores_layer_and_selection() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.add_layer("線")
	editor.paint(0, 0, RED)
	check(editor.remove_layer(1) == "", "選択中を削除できる")
	check(editor.undo(), "レイヤーの削除を取り消せる")
	check_equal(editor.layer_count(), 2, "削除したレイヤーが戻る")
	check_equal(editor.layer_name(1), "線", "名前が戻る")
	check_equal(editor.active_layer(), 1, "選択が戻る")
	check_equal(editor.active_document().get_pixel(0, 0), RED, "描いた画素が戻る")
	check(editor.redo(), "削除をやり直せる")
	check_equal(editor.layer_count(), 1, "やり直しで再び削除される")
	check_equal(editor.active_layer(), 0, "やり直しでも選択は先頭へ")


# {
#   責務: [レイヤーの並べ替えを取り消すと元の順と選択に戻ることを確認する]
#   処理: [背景と線の順を入れ替えて取り消し、順と選択を見てから、上端・下端の移動が拒否されることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_move_layer_undo_restores_order_and_selection() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.add_layer("線")
	check(editor.move_layer(0, true), "背景を上へ動かせる")
	check_equal(editor.layer_name(0), "線", "並べ替えた後の先頭")
	check_equal(editor.active_layer(), 0, "選択は同じレイヤー（線）を指す")
	check(editor.undo(), "並べ替えを取り消せる")
	check_equal(editor.layer_name(0), "背景", "元の順に戻る")
	check_equal(editor.active_layer(), 1, "選択も戻る")
	check(not editor.move_layer(1, true), "最上段は上へ動かせない")
	check(not editor.move_layer(0, false), "最下段は下へ動かせない")


# {
#   責務: [レイヤー操作と描画が混ざっても、取り消しが新しい順に戻ることを確認する]
#   処理: [追加して描き、描画・追加の順に取り消してから、やり直しで両方戻ることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_layer_add_and_paint_undo_in_order() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.add_layer("線")
	editor.paint(0, 0, RED)
	check(editor.undo(), "描画を取り消せる")
	check(editor.undo(), "レイヤーの追加を取り消せる")
	check_equal(editor.layer_count(), 1, "追加前に戻る")
	check(not editor.undo(), "これ以上は取り消せない")
	check(editor.redo(), "追加をやり直せる")
	check(editor.redo(), "描画をやり直せる")
	check_equal(editor.layer_count(), 2, "やり直しで2枚になる")
	check_equal(editor.active_document().get_pixel(0, 0), RED, "やり直しで描画が戻る")


# {
#   責務: [解像度変更を取り消すと横幅・縦幅・画素が戻り、やり直すと再び変わることを確認する]
#   処理: [2x2へ描いて4x4へ変え、取り消しとやり直しの各段階で寸法と画素を見る]
#   引数: []
#   戻り値: [なし]
# }
func test_resize_undo_restores_resolution_and_pixels() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.paint(0, 0, RED)
	check(editor.resize(4, 4) == "", "拡大できる")
	check(editor.undo(), "解像度変更を取り消せる")
	check_equal(editor.active_document().width, 2, "横幅が戻る")
	check_equal(editor.active_document().height, 2, "縦幅が戻る")
	check_equal(editor.active_document().get_pixel(0, 0), RED, "画素が戻る")
	check(editor.redo(), "解像度変更をやり直せる")
	check_equal(editor.active_document().width, 4, "やり直しで横幅が4")
	check_equal(editor.active_document().get_pixel(1, 1), RED, "やり直しで代表色が戻る")


# {
#   責務: [解像度変更の後の描画と、変更の前後の取り消し・やり直しが順に働くことを確認する]
#   処理: [変更後に描画し、描画・解像度変更の順に取り消してから、やり直しで両方を戻す]
#   引数: []
#   戻り値: [なし]
# }
func test_paint_after_resize_undo_chain() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.paint(0, 0, RED)
	editor.resize(4, 4)
	var blue := [0, 0, 255, 255]
	editor.paint(3, 3, blue)
	check(editor.undo(), "描画を取り消せる")
	check_equal(editor.active_document().get_pixel(3, 3), [0, 0, 0, 0], "描画が消える")
	check(editor.undo(), "解像度変更を取り消せる")
	check_equal(editor.active_document().width, 2, "2x2へ戻る")
	check(editor.redo(), "解像度変更をやり直せる")
	check(editor.redo(), "描画をやり直せる")
	check_equal(editor.active_document().get_pixel(3, 3), blue, "描画が戻る")


# {
#   責務: [取り消した後に新しいレイヤー操作をすると、やり直しが消えることを確認する]
#   処理: [追加して取り消してから別のレイヤーを追加し、やり直しができないことを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_new_layer_op_after_undo_clears_redo() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.add_layer("線")
	editor.undo()
	editor.add_layer("別")
	check(not editor.redo(), "新しいレイヤー操作でやり直しが消える")


# {
#   責務: [端での並べ替えが拒否され、取り消し履歴を増やさないことを確認する]
#   処理: [範囲外の番号と端の移動を試し、戻り値と取り消しの有無を見る]
#   引数: []
#   戻り値: [なし]
# }
func test_move_layer_rejects_edges_without_history() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	check(not editor.move_layer(0, true), "1枚だけでは動かせない")
	check(not editor.move_layer(5, true), "範囲外は拒否")
	check(not editor.history.can_undo(), "拒否したら履歴に残らない")
