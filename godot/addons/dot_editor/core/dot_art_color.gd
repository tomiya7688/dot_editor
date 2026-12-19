extends RefCounted
# RGBA色と保存用の色表現（null・#RRGGBB・#RRGGBBAA）を相互に変換する部品。
# Python版 resolution_field.py の encoded_color / decoded_color と同じ規則にする。

const HEX_DIGITS := "0123456789abcdefABCDEF"


# {
#   責務: [RGBA色を保存用の色表現へ変換する]
#   処理: [
#     1: 4成分すべて0ならnullを返す,
#     2: RRGGBBを16進で作り、アルファが255以外なら末尾にAAを付ける
#   ]
#   引数: [rgba: 0〜255の整数4成分の配列]
#   戻り値: [null、#RRGGBB、または#RRGGBBAA形式の文字列]
# }
static func encode(rgba: Array) -> Variant:
	if rgba[0] == 0 and rgba[1] == 0 and rgba[2] == 0 and rgba[3] == 0:
		return null
	var text := "#%02X%02X%02X" % [rgba[0], rgba[1], rgba[2]]
	if rgba[3] != 255:
		text += "%02X" % rgba[3]
	return text


# {
#   責務: [保存用の色表現を検証してRGBA色へ戻す]
#   処理: [
#     1: nullは透明色として扱う,
#     2: 文字列の長さと先頭の#と16進の文字を検証する,
#     3: 6桁のときアルファを255として補い、4成分を返す
#   ]
#   引数: [value: nullまたは保存用の色文字列]
#   戻り値: [4成分の配列。不正な書式のときは空配列]
# }
static func decode(value: Variant) -> Array:
	if value == null:
		return [0, 0, 0, 0]
	if typeof(value) != TYPE_STRING:
		return []
	var text: String = value
	if text.length() != 7 and text.length() != 9:
		return []
	if not text.begins_with("#"):
		return []
	var digits := text.substr(1)
	for i in range(digits.length()):
		if HEX_DIGITS.find(digits[i]) < 0:
			return []
	var channels: Array = []
	for i in range(0, digits.length(), 2):
		channels.append(_hex_pair(digits.substr(i, 2)))
	if channels.size() == 3:
		channels.append(255)
	return channels


# {
#   責務: [16進2桁の文字列を0〜255の整数へ変換する]
#   処理: [各桁の位置をHEX_DIGITSから求め、上位・下位として合成する]
#   引数: [pair: 検証済みの16進2桁の文字列]
#   戻り値: [0〜255の整数]
# }
static func _hex_pair(pair: String) -> int:
	return _hex_value(pair[0]) * 16 + _hex_value(pair[1])


# {
#   責務: [16進1桁の文字を値へ変換する]
#   処理: [HEX_DIGITSでの位置を求め、大文字と小文字の順を揃えて値にする]
#   引数: [digit: 検証済みの16進1桁の文字]
#   戻り値: [0〜15の整数]
# }
static func _hex_value(digit: String) -> int:
	var index := HEX_DIGITS.find(digit)
	return index if index < 16 else index - 6
