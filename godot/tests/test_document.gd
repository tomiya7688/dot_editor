extends "res://tests/test_base.gd"
# 作品データ（画素の保持）とJSON v2の読み書きを確認するテスト。

const DocScript = preload("res://addons/dot_editor/core/dot_art_document.gd")
const Codec = preload("res://addons/dot_editor/core/dot_art_codec.gd")

# 単一解像度の全域パッチを持つ作品（既存のtransparent_rectangular_v2と同じ形）。
const TRANSPARENT_TEXT := """{
  "version": 2,
  "canvas_size": 2,
  "resolution": [2, 1],
  "pixels": [[null, "#11223300"]],
  "retained_field": [{
    "clip": [[0, 1], [0, 1], [1, 1], [1, 1]],
    "extent": [[0, 1], [0, 1], [1, 1], [1, 1]],
    "resolution": [2, 1],
    "pixels": [[null, "#11223300"]],
    "offset": [0, 0, 0, 0]
  }],
  "retained_splits": []
}"""


# {
#   責務: [作品の解像度の上限と下限を判定できることを確認する]
#   処理: [範囲内・0・上限超え・総画素数超えを渡して真偽を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_resolution_limits() -> void:
	check(not DocScript.is_valid_resolution(0, 1), "0は不正")
	check(not DocScript.is_valid_resolution(8193, 1), "辺の上限超え")
	check(not DocScript.is_valid_resolution(8192, 4096), "総画素数超え")
	check(DocScript.is_valid_resolution(8192, 4050), "総画素数の上限ちょうどは可")


# {
#   責務: [新しい作品が透明で、範囲外の書き込みを拒否することを確認する]
#   処理: [初期画素を読み、範囲内の書き込みと範囲外の書き込みの結果を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_new_document_is_transparent_and_bounded() -> void:
	var doc = DocScript.new(3, 2)
	check_equal(doc.get_pixel(2, 1), [0, 0, 0, 0], "初期は透明")
	check(doc.set_pixel(1, 0, [1, 2, 3, 255]), "範囲内は書ける")
	check_equal(doc.get_pixel(1, 0), [1, 2, 3, 255], "書いた色を読める")
	check(not doc.set_pixel(3, 0, [1, 2, 3, 255]), "範囲外は拒否")
	check_equal(doc.get_pixel(3, 0), [], "範囲外の読込は空配列")


# {
#   責務: [保存辞書がversion 2の形になり、隠れたRGBを保つことを確認する]
#   処理: [1画素だけ描いた作品を変換し、版・寸法・画素・全域パッチ・分割の空配列を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_to_source_uses_version_2_shape() -> void:
	var doc = DocScript.new(2, 1)
	doc.set_pixel(1, 0, [17, 34, 51, 0])
	var source: Dictionary = Codec.to_source(doc)
	check_equal(source["version"], 2, "版は2")
	check_equal(source["canvas_size"], 2, "canvas_sizeは横幅")
	check_equal(source["resolution"], [2, 1], "解像度")
	check_equal(source["pixels"], [[null, "#11223300"]], "画素は保存用の色")
	check_equal(source["retained_splits"], [], "局所分割は空")
	check_equal(source["retained_field"].size(), 1, "全域パッチは1つ")
	check_equal(source["retained_field"][0]["clip"], [[0, 1], [0, 1], [1, 1], [1, 1]], "clipは全域")


# {
#   責務: [既存形式の作品を読み、画素と隠れたRGBを復元することを確認する]
#   処理: [TRANSPARENT_TEXTを読み、透明画素とアルファ0の画素の色を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_from_json_text_reads_existing_fixture_shape() -> void:
	var result: Dictionary = Codec.from_json_text(TRANSPARENT_TEXT)
	check(result["error"] == "", "エラーなしで読める: %s" % result["error"])
	if result["document"] == null:
		return
	var doc = result["document"]
	check_equal(doc.width, 2, "横幅")
	check_equal(doc.get_pixel(0, 0), [0, 0, 0, 0], "null は透明")
	check_equal(doc.get_pixel(1, 0), [17, 34, 51, 0], "隠れたRGBを保つ")


# {
#   責務: [保存したJSONを読み直すと画素が同じになることを確認する]
#   処理: [描いた作品をJSON文字列にし、読み直して全画素を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_json_round_trip_keeps_pixels() -> void:
	var doc = DocScript.new(3, 2)
	doc.set_pixel(0, 0, [10, 120, 200, 255])
	doc.set_pixel(2, 1, [255, 0, 1, 128])
	var text: String = Codec.to_json_text(doc)
	var result: Dictionary = Codec.from_json_text(text)
	check(result["error"] == "", "読み直せる: %s" % result["error"])
	if result["document"] == null:
		return
	var back = result["document"]
	for y in range(2):
		for x in range(3):
			check_equal(back.get_pixel(x, y), doc.get_pixel(x, y), "画素 %d,%d" % [x, y])


# {
#   責務: [全域が同じ色の小さな保持パッチを受け付けることを確認する]
#   処理: [1x1の全域パッチと同色の2画素の作品を読み、画素が全部その色になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_uniform_coarse_patch_is_accepted() -> void:
	var text := """{
  "version": 2, "canvas_size": 2, "resolution": [2, 1],
  "pixels": [["#0A78C8", "#0A78C8"]],
  "retained_field": [{
    "clip": [[0, 1], [0, 1], [1, 1], [1, 1]],
    "extent": [[0, 1], [0, 1], [1, 1], [1, 1]],
    "resolution": [1, 1], "pixels": [["#0A78C8"]], "offset": [0, 0, 0, 0]
  }],
  "retained_splits": []
}"""
	var result: Dictionary = Codec.from_json_text(text)
	check(result["error"] == "", "一様な1x1パッチは読める: %s" % result["error"])
	if result["document"] == null:
		return
	check_equal(result["document"].get_pixel(1, 0), [10, 120, 200, 255], "同じ色")


# {
#   責務: [情報が失われる恐れのある読込を拒否することを確認する]
#   処理: [版違い・分割あり・細部あり・寸法不一致・パッチ不一致・画素の書式違い・レイヤー形式を順に読み、いずれもエラーになることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_rejects_inputs_that_would_lose_data() -> void:
	var base := TRANSPARENT_TEXT
	check(_error_of(base.replace("\"version\": 2", "\"version\": 1")) != "", "版1は拒否")
	check(_error_of(base.replace("\"retained_splits\": []", "\"retained_splits\": [{}]")) != "", "分割ありは拒否")
	check(_error_of(base.replace("\"canvas_size\": 2", "\"canvas_size\": 3")) != "", "寸法不一致は拒否")
	check(_error_of(base.replace("\"offset\": [0, 0, 0, 0]", "\"offset\": [1, 0, 0, 0]")) != "", "オフセットありは拒否")
	var mismatch := base.replace("#11223300\"]],\n    \"offset", "#44556600\"]],\n    \"offset")
	check(_error_of(mismatch) != "", "パッチと画素の不一致は拒否")
	check(_error_of(base.replace("\"#11223300\"]]", "\"#1122\"]]")) != "", "色の書式違いは拒否")
	var layered := "{\"version\": 2, \"canvas_size\": 3, \"resolution\": [3, 2], \"layers\": []}"
	check(_error_of(layered) != "", "レイヤー形式は未対応として拒否")
	check(_error_of("{ broken") != "", "JSONの構文違いは拒否")


# {
#   責務: [JSON文字列を読んだときのエラー文言を返す]
#   処理: [Codecで読み、errorの値を返す]
#   引数: [text: JSON文字列]
#   戻り値: [エラー文言。読めたときは空文字]
# }
func _error_of(text: String) -> String:
	return Codec.from_json_text(text)["error"]


# {
#   責務: [寸法を変えた1x1パッチなど、画素が一様でない粗い保持を拒否することを確認する]
#   処理: [画素が2色の作品に1x1の全域パッチを付けて読み、エラーになることを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_rejects_coarse_patch_when_pixels_differ() -> void:
	var text := """{
  "version": 2, "canvas_size": 2, "resolution": [2, 1],
  "pixels": [["#0A78C8", "#FF0000"]],
  "retained_field": [{
    "clip": [[0, 1], [0, 1], [1, 1], [1, 1]],
    "extent": [[0, 1], [0, 1], [1, 1], [1, 1]],
    "resolution": [1, 1], "pixels": [["#0A78C8"]], "offset": [0, 0, 0, 0]
  }],
  "retained_splits": []
}"""
	check(Codec.from_json_text(text)["error"] != "", "一様でない画素を粗いパッチで表すのは拒否")
