extends "res://tests/test_base.gd"
# 完成絵PNG（dtEd）の書き出しと、画像の読込の振る舞いを確認するテスト。

const EditorScript = preload("res://addons/dot_editor/core/dot_art_editor.gd")
const PngScript = preload("res://addons/dot_editor/core/dot_art_png.gd")

const RED := [255, 0, 0, 255]


# {
#   責務: [CRC-32が既知の値と一致することを確認する]
#   処理: ["123456789" のCRC-32は 0xCBF43926 になる]
#   引数: []
#   戻り値: [なし]
# }
func test_crc32_known_value() -> void:
	check_equal(PngScript.crc32("123456789".to_ascii_buffer()), 0xCBF43926, "CRC-32")


# {
#   責務: [書き出したPNGにdtEdがIHDRの直後に入り、JSONが規則どおりであることを確認する]
#   処理: [2x1の作品を書き出し、署名・チャンク名・JSON文字列を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_export_has_dted_after_ihdr() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 1)
	editor.paint(0, 0, RED)
	var png: PackedByteArray = editor.export_png_bytes()
	check_equal(Array(png.slice(0, 8)), PngScript.PNG_SIGNATURE, "PNG署名")
	check_equal(png.slice(12, 16).get_string_from_ascii(), "IHDR", "先頭はIHDR")
	check_equal(png.slice(37, 41).get_string_from_ascii(), "dtEd", "IHDRの直後にdtEd")
	var length: int = (png[33] << 24) | (png[34] << 16) | (png[35] << 8) | png[36]
	var json: String = png.slice(41, 41 + length).get_string_from_utf8()
	check_equal(
		json,
		'{"format_version":1,"height":1,"palette":[[0,0,0,0],[255,0,0,255]],"scale":1,"width":2}',
		"dtEdのJSON（キー昇順・空白なし）"
	)


# {
#   責務: [色数が上限を超えるときdtEdなしになることを確認する]
#   処理: [65,537色の画素列でdtEd作成が空を返すことを確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_palette_over_limit_has_no_dted() -> void:
	var n := PngScript.MAX_PALETTE_COLORS + 1
	var rgba := PackedByteArray()
	rgba.resize(n * 4)
	for i in range(n):
		rgba[i * 4] = i & 0xFF
		rgba[i * 4 + 1] = (i >> 8) & 0xFF
		rgba[i * 4 + 2] = (i >> 16) & 0xFF
		rgba[i * 4 + 3] = 255
	check(PngScript.dot_art_chunk_data(n, 1, rgba).is_empty(), "色数超過ではdtEdを作らない")


# {
#   責務: [書き出したPNGを読み戻すと同じ画素になることを確認する]
#   処理: [書き出して別の作品へ取り込み、解像度と画素を比べる]
#   引数: []
#   戻り値: [なし]
# }
func test_png_roundtrip() -> void:
	var editor = EditorScript.new()
	editor.new_document(3, 2)
	editor.paint(1, 1, RED)
	var png: PackedByteArray = editor.export_png_bytes()
	var other = EditorScript.new()
	check_equal(other.import_image_bytes(png), "", "PNGを読める")
	check_equal(other.active_document().width, 3, "幅")
	check_equal(other.active_document().height, 2, "高さ")
	check_equal(other.active_document().get_pixel(1, 1), RED, "画素")
	check_equal(other.layer_count(), 1, "背景1枚")


# {
#   責務: [非対応・壊れた入力が作品を変えずにエラーになることを確認する]
#   処理: [GIF先頭のバイト列を読ませ、エラー文言と作品の無変更を確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_import_rejects_unsupported() -> void:
	var editor = EditorScript.new()
	editor.new_document(2, 2)
	editor.paint(0, 0, RED)
	check(editor.import_image_bytes("GIF89a....".to_ascii_buffer()) != "", "GIFは未対応")
	check(editor.import_image_bytes(PackedByteArray()) != "", "空は失敗")
	check_equal(editor.active_document().get_pixel(0, 0), RED, "失敗時は作品が変わらない")


# {
#   責務: [範囲外の拡大率で書き出しが空になることを確認する]
#   処理: [拡大率0と1025で空を確認する]
#   引数: []
#   戻り値: [なし]
# }
func test_export_rejects_bad_scale() -> void:
	var editor = EditorScript.new()
	editor.new_document(1, 1)
	check(editor.export_png_bytes(0).is_empty(), "拡大率0は失敗")
	check(editor.export_png_bytes(1025).is_empty(), "拡大率1025は失敗")
