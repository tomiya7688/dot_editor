extends RefCounted
# 完成絵PNG（dtEd付き）の書き出しと、一般の画像（PNG・BMP・JPEG・GIF・WebP）の読込を受け持つ部品。
# 形式は docs/design/image-formats.md に従う。Python版 dot_art_png.py と同じJSON（キー昇順・空白なし）を書く。
# GIFはGodotの画像APIに読込関数が無いため対象外（読込は「未対応の形式」エラーにする）。

const DocScript = preload("res://addons/dot_editor/core/dot_art_document.gd")

const MAX_PALETTE_COLORS := 65536
const MAX_SCALE := 1024
const MAX_AUTHOR_BYTES := 256
const MAX_CHUNK_BYTES := 2 * 1024 * 1024
const PNG_SIGNATURE := [137, 80, 78, 71, 13, 10, 26, 10]

# CRC-32の表。初回の利用時に作る。
static var _crc_table := PackedInt64Array()


# {
#   責務: [CRC-32（PNG用）の表を用意する]
#   処理: [未作成なら256要素を計算して保持する]
#   引数: []
#   戻り値: [なし]
# }
static func _ensure_crc_table() -> void:
	if not _crc_table.is_empty():
		return
	_crc_table.resize(256)
	for n in range(256):
		var c: int = n
		for _k in range(8):
			if c & 1:
				c = 0xEDB88320 ^ (c >> 1)
			else:
				c = c >> 1
		_crc_table[n] = c


# {
#   責務: [バイト列のCRC-32を計算する]
#   処理: [表を使って全バイトを畳み込み、最後に反転する]
#   引数: [data: 対象のバイト列]
#   戻り値: [32ビットのCRC（0以上の整数）]
# }
static func crc32(data: PackedByteArray) -> int:
	_ensure_crc_table()
	var c: int = 0xFFFFFFFF
	for b in data:
		c = _crc_table[(c ^ b) & 0xFF] ^ (c >> 8)
	return c ^ 0xFFFFFFFF


# {
#   責務: [PNGのチャンク（長さ・種別・中身・CRC）を組み立てる]
#   処理: [種別と中身を連結してCRCを求め、前後に長さとCRCを付ける]
#   引数: [kind: 4文字の種別, data: 中身]
#   戻り値: [チャンクのバイト列]
# }
static func _chunk(kind: String, data: PackedByteArray) -> PackedByteArray:
	var body := PackedByteArray(kind.to_ascii_buffer())
	body.append_array(data)
	return _be(data.size()) + body + _be(crc32(body))


# {
#   責務: [32ビット整数をビッグエンディアンの4バイトにする]
#   処理: [上位から1バイトずつ並べる]
#   引数: [value: 0以上2^32未満の整数]
#   戻り値: [4バイトの配列]
# }
static func _be(value: int) -> PackedByteArray:
	return PackedByteArray([(value >> 24) & 0xFF, (value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF])


# {
#   責務: [dtEdの中身（UTF-8のJSON）を作る]
#   処理: [
#     1: 使った色を重複なく昇順で集める,
#     2: 色数が上限を超える、または作者・拡大率が範囲外なら空を返す,
#     3: キー昇順・空白なしの文字列にして、2MiBを超えるなら空を返す
#   ]
#   引数: [w: 横幅, h: 縦幅, rgba: RGBA8の画素列, scale: 拡大率, author: 作者表記（空なら省く）]
#   戻り値: [JSONのバイト列。作れないときは空]
# }
static func dot_art_chunk_data(w: int, h: int, rgba: PackedByteArray, scale: int = 1, author: String = "") -> PackedByteArray:
	if scale < 1 or scale > MAX_SCALE or author.to_utf8_buffer().size() > MAX_AUTHOR_BYTES:
		return PackedByteArray()
	var seen := {}
	for i in range(0, rgba.size(), 4):
		var key: int = (rgba[i] << 24) | (rgba[i + 1] << 16) | (rgba[i + 2] << 8) | rgba[i + 3]
		seen[key] = true
		if seen.size() > MAX_PALETTE_COLORS:
			return PackedByteArray()
	var keys: Array = seen.keys()
	keys.sort()
	var parts: PackedStringArray = []
	for key in keys:
		parts.append("[%d,%d,%d,%d]" % [(key >> 24) & 0xFF, (key >> 16) & 0xFF, (key >> 8) & 0xFF, key & 0xFF])
	var text := "{"
	if author != "":
		text += '"author":%s,' % JSON.stringify(author)
	text += '"format_version":1,"height":%d,"palette":[%s],"scale":%d,"width":%d}' % [h, ",".join(parts), scale, w]
	var data := text.to_utf8_buffer()
	if data.size() > MAX_CHUNK_BYTES:
		return PackedByteArray()
	return data


# {
#   責務: [RGBA8の画素列から、dtEd付きのPNGを作る]
#   処理: [
#     1: Godotの画像APIで通常のPNGにする,
#     2: dtEdの中身を作り、作れれば（色数が上限内なら）IHDRの直後へ挿入する,
#     3: 色数超過などで作れないときは、dtEdなしのPNGをそのまま返す
#   ]
#   引数: [w: 横幅, h: 縦幅, rgba: RGBA8の画素列, scale: 拡大率, author: 作者表記]
#   戻り値: [PNGのバイト列。画素列の長さが合わないときは空]
# }
static func encode(w: int, h: int, rgba: PackedByteArray, scale: int = 1, author: String = "") -> PackedByteArray:
	if w < 1 or h < 1 or rgba.size() != w * h * 4:
		return PackedByteArray()
	var image := Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, rgba)
	var png: PackedByteArray = image.save_png_to_buffer()
	var data := dot_art_chunk_data(w, h, rgba, scale, author)
	var end := 8 + 12 + 13
	if data.is_empty() or png.size() < end:
		return png
	var out := png.slice(0, end)
	out.append_array(_chunk("dtEd", data))
	out.append_array(png.slice(end))
	return out


# {
#   責務: [画像ファイルのバイト列を、作品へ取り込める形に読む]
#   処理: [
#     1: 先頭のバイトからPNG・JPEG・BMP・WebPを判別する（GIFなど他は未対応）,
#     2: 該当するGodotの読込関数で画像にし、RGBA8へ変換する,
#     3: 解像度が作品の範囲内か確認する
#   ]
#   引数: [bytes: ファイルの全バイト列]
#   戻り値: [{"error": 文言（成功なら空）, "width": 幅, "height": 高さ, "rgba": RGBA8の画素列}]
# }
static func decode(bytes: PackedByteArray) -> Dictionary:
	var fail := {"error": "", "width": 0, "height": 0, "rgba": PackedByteArray()}
	var image := Image.new()
	var err: int = ERR_FILE_UNRECOGNIZED
	if bytes.size() >= 8 and Array(bytes.slice(0, 8)) == PNG_SIGNATURE:
		err = image.load_png_from_buffer(bytes)
	elif bytes.size() >= 3 and bytes[0] == 0xFF and bytes[1] == 0xD8:
		err = image.load_jpg_from_buffer(bytes)
	elif bytes.size() >= 2 and bytes[0] == 0x42 and bytes[1] == 0x4D:
		err = image.load_bmp_from_buffer(bytes)
	elif bytes.size() >= 12 and bytes.slice(0, 4).get_string_from_ascii() == "RIFF" and bytes.slice(8, 12).get_string_from_ascii() == "WEBP":
		err = image.load_webp_from_buffer(bytes)
	else:
		fail["error"] = "未対応の画像形式です（PNG・JPEG・BMP・WebPに対応。GIFは未対応）"
		return fail
	if err != OK:
		fail["error"] = "画像を読めません（%s）" % error_string(err)
		return fail
	if not DocScript.is_valid_resolution(image.get_width(), image.get_height()):
		fail["error"] = "解像度が範囲外です（1〜8192、総画素数は33,177,600以下）"
		return fail
	image.convert(Image.FORMAT_RGBA8)
	return {"error": "", "width": image.get_width(), "height": image.get_height(), "rgba": image.get_data()}
