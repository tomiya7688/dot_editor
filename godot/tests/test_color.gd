extends "res://tests/test_base.gd"
# 色の保存表現（null・#RRGGBB・#RRGGBBAA）の変換を確認するテスト。

const Color8 = preload("res://addons/dot_editor/core/dot_art_color.gd")


# {
#   責務: [不透明色がアルファ無しの#RRGGBBで書かれることを確認する]
#   処理: [encodeの結果が#0A78C8になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_encode_opaque_color_omits_alpha() -> void:
	check_equal(Color8.encode([10, 120, 200, 255]), "#0A78C8", "不透明色は#RRGGBB")


# {
#   責務: [全成分0の色がnullになることを確認する]
#   処理: [encode([0,0,0,0])の結果がnullであることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_encode_fully_zero_is_null() -> void:
	check_equal(Color8.encode([0, 0, 0, 0]), null, "全成分0はnull")


# {
#   責務: [透明でもRGBが残る色は#RRGGBBAAで書かれることを確認する]
#   処理: [encode([17,34,51,0])が#11223300になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_encode_transparent_with_rgb_keeps_alpha() -> void:
	check_equal(Color8.encode([17, 34, 51, 0]), "#11223300", "隠れたRGBを保つ")


# {
#   責務: [nullが透明色へ戻ることを確認する]
#   処理: [decode(null)が[0,0,0,0]になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_decode_null_is_transparent() -> void:
	check_equal(Color8.decode(null), [0, 0, 0, 0], "nullは透明")


# {
#   責務: [9文字の色表記から4成分を復元することを確認する]
#   処理: [decode("#11223300")が[17,34,51,0]になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_decode_with_alpha() -> void:
	check_equal(Color8.decode("#11223300"), [17, 34, 51, 0], "#RRGGBBAAを復元")


# {
#   責務: [小文字の16進とアルファ省略の表記を受け付けることを確認する]
#   処理: [decode("#0a78c8")が[10,120,200,255]になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_decode_accepts_lowercase_and_omitted_alpha() -> void:
	check_equal(Color8.decode("#0a78c8"), [10, 120, 200, 255], "小文字とアルファ省略")


# {
#   責務: [不正な書式が空配列で拒否されることを確認する]
#   処理: [長さ違い・非16進の文字・数値型を順に渡し、いずれも空配列になることを比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_decode_rejects_invalid_text() -> void:
	check_equal(Color8.decode("#12"), [], "長さ違い")
	check_equal(Color8.decode("#GG0000"), [], "16進でない文字")
	check_equal(Color8.decode(12), [], "文字列でない")
