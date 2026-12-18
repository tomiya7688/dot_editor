extends "res://tests/test_base.gd"
# 描画画面のセル座標への変換を確認するテスト（画面の描画そのものは実機で確認する）。

const ViewScript = preload("res://addons/dot_editor/dot_art_view.gd")


# {
#   責務: [画面上の位置が正しい画素の位置へ変わることを確認する]
#   処理: [拡大率8の画面で座標(9,17)を変換し、画素(1,2)になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_cell_at_maps_pixels() -> void:
	var view = ViewScript.new()
	view.cell_size = 8
	check_equal(view.cell_at(Vector2(9.0, 17.0)), Vector2i(1, 2), "拡大率で割った位置")


# {
#   責務: [画面の外側の位置が負の画素位置になることを確認する]
#   処理: [左端より外の座標を変換し、x=-1になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_cell_at_negative_is_outside() -> void:
	var view = ViewScript.new()
	view.cell_size = 8
	check_equal(view.cell_at(Vector2(-0.5, 0.0)), Vector2i(-1, 0), "左外は負の位置")


# {
#   責務: [作品が無い状態で画面の更新を呼んでも落ちないことを確認する]
#   処理: [編集器を設定せずにrefreshを呼び、最小サイズが0になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_refresh_without_editor_is_safe() -> void:
	var view = ViewScript.new()
	view.refresh()
	check_equal(view.custom_minimum_size, Vector2.ZERO, "作品が無いときは0")
