extends RefCounted
# 新規作品の比率プリセット（1:1・16:9・9:16・3:2・2:3）の名前と大きさを返す部品。
# 画面は持たず、設計 canvas-size-8k.md の3.8節の値だけを扱う。作品の作成は呼び出し側が行う。

# 比率プリセットの一覧。各要素は {name: 比率名, width: 横幅, height: 縦幅}。
# 3:2 と 2:3 は、総画素数の上限 33,177,600 以内で最大の大きさ（7053×4702）。
const PRESETS := [
	{"name": "1:1", "width": 5760, "height": 5760},
	{"name": "16:9", "width": 7680, "height": 4320},
	{"name": "9:16", "width": 4320, "height": 7680},
	{"name": "3:2", "width": 7053, "height": 4702},
	{"name": "2:3", "width": 4702, "height": 7053},
]


# {
#   責務: [比率プリセットの一覧を、呼び出し側が書き換えても定数に影響しない複製で返す]
#   処理: [PRESETSを深い複製にして返す]
#   引数: []
#   戻り値: [各要素が {name, width, height} の辞書の配列]
# }
static func get_presets() -> Array:
	return PRESETS.duplicate(true)


# {
#   責務: [比率名から大きさを引く]
#   処理: [PRESETSを順に調べ、nameが一致する要素の幅と高さをVector2iにする。無ければ零を返す]
#   引数: [ratio_name: 比率名（例: "16:9"）]
#   戻り値: [大きさのVector2i（幅・高さ）。未知の比率名なら Vector2i.ZERO]
# }
static func find_size(ratio_name: String) -> Vector2i:
	for preset in PRESETS:
		if preset["name"] == ratio_name:
			return Vector2i(preset["width"], preset["height"])
	return Vector2i.ZERO
