extends "res://tests/test_base.gd"
# 取り消し・やり直しの履歴の積み方と上限を確認するテスト。

const HistoryScript = preload("res://addons/dot_editor/core/dot_art_history.gd")


# {
#   責務: [積んだ編集を取り消し、やり直せることを確認する]
#   処理: [1件積んで取り消し、やり直しの順に状態を見る]
#   引数: []
#   戻り値: [なし]
# }
func test_push_undo_redo() -> void:
	var history = HistoryScript.new()
	var change := {"x": 0, "y": 0, "from": [0, 0, 0, 0], "to": [1, 1, 1, 255]}
	history.push([change])
	check(history.can_undo(), "積んだ後は取り消せる")
	check(not history.can_redo(), "積んだ直後はやり直せない")
	check_equal(history.take_undo(), [change], "取り消しの内容")
	check(history.can_redo(), "取り消し後はやり直せる")
	check_equal(history.take_redo(), [change], "やり直しの内容")


# {
#   責務: [新しい編集を積むとやり直しの履歴が消えることを確認する]
#   処理: [1件取り消してから別の編集を積み、やり直しができないことを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_push_clears_redo() -> void:
	var history = HistoryScript.new()
	history.push([{"x": 0, "y": 0, "from": [0, 0, 0, 0], "to": [1, 1, 1, 255]}])
	history.take_undo()
	history.push([{"x": 1, "y": 0, "from": [0, 0, 0, 0], "to": [2, 2, 2, 255]}])
	check(not history.can_redo(), "新しい編集でやり直しが消える")


# {
#   責務: [履歴の件数が上限を超えないことを確認する]
#   処理: [上限3に対して4件積み、取り消せるのは3回までであることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_limit_drops_oldest() -> void:
	var history = HistoryScript.new()
	history.limit = 3
	for i in range(4):
		history.push([{"x": i, "y": 0, "from": [0, 0, 0, 0], "to": [1, 1, 1, 255]}])
	for i in range(3):
		check(history.take_undo().size() == 1, "上限内の取り消し %d" % i)
	check(not history.can_undo(), "最も古い1件は捨てられる")


# {
#   責務: [変更の無い空の編集は履歴に入らないことを確認する]
#   処理: [空の変更配列を積み、取り消せないことを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_empty_change_is_not_recorded() -> void:
	var history = HistoryScript.new()
	history.push([])
	check(not history.can_undo(), "空は積まない")
