extends "res://tests/test_base.gd"
# 新規作品の比率プリセット（設計 canvas-size-8k.md の3.8節）の値を確認するテスト。

const DocScript = preload("res://addons/dot_editor/core/dot_art_document.gd")
const RatioScript = preload("res://addons/dot_editor/core/dot_art_ratio.gd")


# {
#   責務: [比率プリセットの名前・幅・高さが設計表と一致することを確認する]
#   処理: [get_presetsの結果を名前ごとに取り出し、期待する幅と高さを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_presets_match_design_table() -> void:
	var expected := {
		"1:1": Vector2i(5760, 5760),
		"16:9": Vector2i(7680, 4320),
		"9:16": Vector2i(4320, 7680),
		"3:2": Vector2i(7053, 4702),
		"2:3": Vector2i(4702, 7053),
	}
	var presets: Array = RatioScript.get_presets()
	check_equal(presets.size(), expected.size(), "プリセットは5件")
	for preset in presets:
		var name: String = preset["name"]
		check(expected.has(name), "想定外の比率名: %s" % name)
		if expected.has(name):
			check_equal(Vector2i(preset["width"], preset["height"]), expected[name], "%s の大きさ" % name)


# {
#   責務: [各プリセットが上限内で、画素数が設計表と一致することを確認する]
#   処理: [各プリセットをis_valid_resolutionに通し、幅×高さの画素数を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_presets_are_within_limits_and_pixel_counts() -> void:
	var pixel_counts := {
		"1:1": 33177600,
		"16:9": 33177600,
		"9:16": 33177600,
		"3:2": 33163206,
		"2:3": 33163206,
	}
	for preset in RatioScript.get_presets():
		var name: String = preset["name"]
		var w: int = preset["width"]
		var h: int = preset["height"]
		check(DocScript.is_valid_resolution(w, h), "%s は上限内" % name)
		check_equal(w * h, pixel_counts[name], "%s の画素数" % name)


# {
#   責務: [比率名から大きさを引けること、未知の名前が零を返すことを確認する]
#   処理: [16:9と未知の名前をfind_sizeに渡して結果を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_find_size_by_name() -> void:
	check_equal(RatioScript.find_size("16:9"), Vector2i(7680, 4320), "16:9は7680×4320")
	check_equal(RatioScript.find_size("4:3"), Vector2i.ZERO, "未知の名前は零")


# {
#   責務: [get_presetsの戻り値を書き換えても定数が変わらないことを確認する]
#   処理: [戻り値の先頭要素の幅を書き換え、次の呼び出しで元の値に戻っているかを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_get_presets_returns_copy() -> void:
	var first: Array = RatioScript.get_presets()
	first[0]["width"] = 1
	check_equal(RatioScript.get_presets()[0]["width"], 5760, "戻り値の変更は定数に影響しない")
