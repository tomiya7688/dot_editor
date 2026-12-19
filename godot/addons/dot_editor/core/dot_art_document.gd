extends RefCounted
# 作品1枚分の画素（RGBA・8ビット）を持つ部品。解像度の範囲と画素の読み書きだけを受け持つ。
# 保存形式（JSON v2）への変換は dot_art_codec.gd が行う。

const MAX_DIMENSION := 8192
const MAX_PIXELS := 33177600

# 横幅（画素数）。
var width: int = 0
# 縦幅（画素数）。
var height: int = 0
# 画素のRGBA（各1バイト）を行ごとに並べた配列。位置は (y * width + x) * 4。
var pixel_bytes := PackedByteArray()


# {
#   責務: [指定した解像度の透明な作品を作る]
#   処理: [横幅と縦幅を保持し、全画素を0（透明）で確保する]
#   引数: [w: 横幅, h: 縦幅（is_valid_resolutionで確認済みの値を渡す）]
#   戻り値: [なし]
# }
func _init(w: int = 1, h: int = 1) -> void:
	width = w
	height = h
	pixel_bytes.resize(w * h * 4)


# {
#   責務: [作品の解像度が許容範囲にあるかを判定する]
#   処理: [各辺を1〜8192、総画素数を33,177,600以下として確認する]
#   引数: [w: 横幅, h: 縦幅]
#   戻り値: [範囲内ならtrue]
# }
static func is_valid_resolution(w: int, h: int) -> bool:
	return w >= 1 and h >= 1 and w <= MAX_DIMENSION and h <= MAX_DIMENSION and w * h <= MAX_PIXELS


# {
#   責務: [座標が作品の内側にあるかを判定する]
#   処理: [0以上かつ幅・高さ未満かを確認する]
#   引数: [x: 横の画素位置, y: 縦の画素位置]
#   戻り値: [内側ならtrue]
# }
func in_bounds(x: int, y: int) -> bool:
	return x >= 0 and y >= 0 and x < width and y < height


# {
#   責務: [指定した画素のRGBA色を返す]
#   処理: [範囲内なら4バイトを整数の配列にして返す]
#   引数: [x: 横の画素位置, y: 縦の画素位置]
#   戻り値: [[r, g, b, a]。範囲外のときは空配列]
# }
func get_pixel(x: int, y: int) -> Array:
	if not in_bounds(x, y):
		return []
	var i := (y * width + x) * 4
	return [pixel_bytes[i], pixel_bytes[i + 1], pixel_bytes[i + 2], pixel_bytes[i + 3]]


# {
#   責務: [指定した画素へRGBA色を書き込む]
#   処理: [範囲と色の成分数・値（0〜255の整数）を確認してから4バイトを書く]
#   引数: [x: 横の画素位置, y: 縦の画素位置, rgba: [r, g, b, a]]
#   戻り値: [書き込めたらtrue。範囲外や不正な色のときはfalse（作品は変えない）]
# }
func set_pixel(x: int, y: int, rgba: Array) -> bool:
	if not in_bounds(x, y) or rgba.size() != 4:
		return false
	for value in rgba:
		if typeof(value) != TYPE_INT or value < 0 or value > 255:
			return false
	var i := (y * width + x) * 4
	for k in range(4):
		pixel_bytes[i + k] = rgba[k]
	return true


# {
#   責務: [作品全体の画素をまとめて置き換える（読込用）]
#   処理: [長さが幅×高さ×4と一致するか確認してから置き換える]
#   引数: [bytes: 行ごとのRGBA（各1バイト）を並べた配列]
#   戻り値: [置き換えたらtrue。長さが違うときはfalse]
# }
func load_bytes(bytes: PackedByteArray) -> bool:
	if bytes.size() != width * height * 4:
		return false
	pixel_bytes = bytes.duplicate()
	return true


# {
#   責務: [作品を別の解像度へ変換した新しい作品を作る（代表色は最近傍のセル中心）]
#   処理: [
#     1: 新しい各セルの中心に対応する元の画素の位置を整数の演算で求める,
#     2: その位置の色を新しい作品へ書く。元の作品は変えない
#   ]
#   引数: [new_w: 新しい横幅, new_h: 新しい縦幅（is_valid_resolutionで確認済みの値を渡す）]
#   戻り値: [変換後の新しい作品]
# }
@warning_ignore("integer_division")
func resampled(new_w: int, new_h: int):
	var result = get_script().new(new_w, new_h)
	for y in range(new_h):
		var sy: int = ((2 * y + 1) * height) / (2 * new_h)
		for x in range(new_w):
			var sx: int = ((2 * x + 1) * width) / (2 * new_w)
			result.set_pixel(x, y, get_pixel(sx, sy))
	return result
