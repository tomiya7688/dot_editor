extends RefCounted
# 作品をJSON v2（既存のPython版・Rust版と同じ保存形式）へ変換する部品。
# 読込は、保持細部を失う恐れのある形式を拒否する（黙って捨てない）。

const DocScript = preload("res://addons/dot_editor/core/dot_art_document.gd")
const Color8 = preload("res://addons/dot_editor/core/dot_art_color.gd")

const FORMAT_VERSION := 2
const FULL_BOX := [[0, 1], [0, 1], [1, 1], [1, 1]]
const NO_OFFSET := [0, 0, 0, 0]
const MAX_LAYERS := 256


# {
#   責務: [作品をJSON v2の辞書へ変換する]
#   処理: [
#     1: 画素を保存用の色表現の行配列にする,
#     2: 全域・同解像度・オフセット0の1つのパッチとして同じ画素を入れる,
#     3: 版・寸法・画素・パッチ・空の局所分割を並べる
#   ]
#   引数: [doc: 変換する作品（DocScriptの値）]
#   戻り値: [JSON v2の辞書]
# }
static func to_source(doc) -> Dictionary:
	var rows: Array = []
	for y in range(doc.height):
		var row: Array = []
		for x in range(doc.width):
			row.append(Color8.encode(doc.get_pixel(x, y)))
		rows.append(row)
	var tile := {
		"clip": FULL_BOX.duplicate(true),
		"extent": FULL_BOX.duplicate(true),
		"resolution": [doc.width, doc.height],
		"pixels": rows,
		"offset": NO_OFFSET.duplicate(),
	}
	return {
		"version": FORMAT_VERSION,
		"canvas_size": doc.width,
		"resolution": [doc.width, doc.height],
		"pixels": rows,
		"retained_field": [tile],
		"retained_splits": [],
	}


# {
#   責務: [作品をJSON v2の文字列（インデント付き・末尾改行）へ変換する]
#   処理: [to_sourceの辞書を、キーの順を保ったままJSON文字列にする]
#   引数: [doc: 変換する作品]
#   戻り値: [JSON文字列]
# }
static func to_json_text(doc) -> String:
	return JSON.stringify(to_source(doc), "  ", false) + "\n"


# {
#   責務: [JSON文字列を読み、作品を復元する]
#   処理: [JSONとして解析し、結果をfrom_sourceへ渡す。解析に失敗したら理由を返す]
#   引数: [text: JSON文字列]
#   戻り値: [{"document": 作品またはnull, "error": 失敗理由（成功時は空文字）}]
# }
static func from_json_text(text: String) -> Dictionary:
	var json := JSON.new()
	if json.parse(text) != OK:
		return _fail(
			"JSONの書式が不正です（%s、行 %d）" % [json.get_error_message(), json.get_error_line()]
		)
	return from_source(json.data)


# {
#   責務: [JSON v2の辞書を検証し、作品を復元する]
#   処理: [
#     1: 版・寸法・分割・細部の形を確認し、保持情報を失う形式は拒否する,
#     2: 表示用の画素（pixels）を読み、全域パッチと一致するか確認する,
#     3: 一致したら作品へ画素を入れる
#   ]
#   引数: [data: JSONから読んだ値]
#   戻り値: [{"document": 作品またはnull, "error": 失敗理由（成功時は空文字）}]
# }
static func from_source(data: Variant) -> Dictionary:
	if typeof(data) != TYPE_DICTIONARY:
		return _fail("作品がJSONのオブジェクトではありません")
	var header_error := _check_header(data)
	if header_error != "":
		return _fail(header_error)
	var w: int = _to_int(data["resolution"][0])
	var h: int = _to_int(data["resolution"][1])
	var preview = _read_pixel_bytes(data.get("pixels"), w, h)
	if preview == null:
		return _fail("pixels が resolution と一致しないか、色の書式が不正です")
	var field_error := _check_retained_field(data.get("retained_field"), w, h, preview)
	if field_error != "":
		return _fail(field_error)
	var doc = DocScript.new(w, h)
	doc.load_bytes(preview)
	return {"document": doc, "error": ""}


# {
#   責務: [版・解像度・分割・細部の形を確認する（画素と保持パッチは見ない）]
#   処理: [版、解像度の形と範囲、canvas_size、局所分割と細分の空を順に確認する]
#   引数: [data: 作品の辞書]
#   戻り値: [問題が無ければ空文字、あれば日本語の理由]
# }
static func _check_header(data: Dictionary) -> String:
	if _to_int(data.get("version")) != FORMAT_VERSION:
		return "未対応の形式の版です（version 2 だけ読み込めます）"
	var resolution = data.get("resolution")
	if typeof(resolution) != TYPE_ARRAY or resolution.size() != 2:
		return "resolution は [横, 縦] の配列にしてください"
	var w = _to_int(resolution[0])
	var h = _to_int(resolution[1])
	if w == null or h == null or not DocScript.is_valid_resolution(w, h):
		return "解像度が範囲外です（1〜8192、総画素数は33,177,600以下）"
	if _to_int(data.get("canvas_size")) != w:
		return "canvas_size が resolution の横幅と一致しません"
	if not _is_empty_array(data.get("retained_splits")):
		return "局所分割（retained_splits）を含む作品は、まだ読み込めません"
	if data.has("refined_cells") and not _is_empty_array(data.get("refined_cells")):
		return "refined_cells を含む作品は、まだ読み込めません"
	return ""


# {
#   責務: [保持パッチが全域・オフセット0で、表示用の画素と一致するかを確認する]
#   処理: [パッチの形を見て、画素を復元し、同じ解像度なら完全一致、別解像度なら一様な色だけを許す]
#   引数: [field: retained_fieldの値, w: 作品の横幅, h: 作品の縦幅, preview: 表示用の画素のバイト列]
#   戻り値: [問題が無ければ空文字、あれば日本語の理由]
# }
static func _check_retained_field(
	field: Variant, w: int, h: int, preview: PackedByteArray
) -> String:
	if typeof(field) != TYPE_ARRAY or field.size() != 1 or typeof(field[0]) != TYPE_DICTIONARY:
		return "保持細部（retained_field）は1つの全域パッチの作品だけ読み込めます"
	var tile: Dictionary = field[0]
	if tile.get("clip") != FULL_BOX or tile.get("extent") != FULL_BOX:
		return "保持パッチが全域ではありません"
	if tile.get("offset") != NO_OFFSET:
		return "保持パッチに色のオフセットがあるため、まだ読み込めません"
	var tile_size = tile.get("resolution")
	if typeof(tile_size) != TYPE_ARRAY or tile_size.size() != 2:
		return "保持パッチの resolution が不正です"
	var tw = _to_int(tile_size[0])
	var th = _to_int(tile_size[1])
	if tw == null or th == null or not DocScript.is_valid_resolution(tw, th):
		return "保持パッチの解像度が範囲外です"
	var tile_bytes = _read_pixel_bytes(tile.get("pixels"), tw, th)
	if tile_bytes == null:
		return "保持パッチの画素が不正です"
	if not _matches_patch(preview, tile_bytes, tw == w and th == h):
		return "保持データと画素が一致しません"
	return ""


# {
#   責務: [同解像度の保持パッチは画素と完全一致し、別解像度の場合は一様な色だけを許すかを判定する]
#   処理: [
#     1: 同解像度なら全バイトを比べる,
#     2: 別解像度なら両方が一様で同じ色のときだけ一致とみなす（細部を失わないため）
#   ]
#   引数: [preview: 作品の画素, tile_bytes: パッチの画素, same_size: 解像度が同じならtrue]
#   戻り値: [一致とみなせるならtrue]
# }
static func _matches_patch(
	preview: PackedByteArray, tile_bytes: PackedByteArray, same_size: bool
) -> bool:
	if same_size:
		return _same_bytes(preview, tile_bytes, 0, 0, preview.size())
	return (
		_is_uniform(preview)
		and _is_uniform(tile_bytes)
		and _same_bytes(preview, tile_bytes, 0, 0, 4)
	)


# {
#   責務: [2つのバイト列の一部が同じかを判定する]
#   処理: [aのfrom_aからlengthバイトとbのfrom_bからlengthバイトを1バイトずつ比べる]
#   引数: [a: 比べるバイト列, b: 比べるバイト列, from_a: aの開始位置, from_b: bの開始位置, length: 比べるバイト数]
#   戻り値: [全バイトが同じならtrue。範囲外の指定はfalse]
# }
static func _same_bytes(
	a: PackedByteArray, b: PackedByteArray, from_a: int, from_b: int, length: int
) -> bool:
	if from_a + length > a.size() or from_b + length > b.size():
		return false
	for k in range(length):
		if a[from_a + k] != b[from_b + k]:
			return false
	return true


# {
#   責務: [画素の全てが先頭と同じ色かを判定する]
#   処理: [4バイトずつ先頭の色と比べる]
#   引数: [bytes: RGBAのバイト列（1画素以上）]
#   戻り値: [全画素が同じ色ならtrue]
# }
static func _is_uniform(bytes: PackedByteArray) -> bool:
	for i in range(4, bytes.size(), 4):
		if not _same_bytes(bytes, bytes, 0, i, 4):
			return false
	return true


# {
#   責務: [保存用の行配列の画素を検証し、RGBAのバイト列へ復元する]
#   処理: [行数・列数を確認し、各色を復号して並べる。不正なら null を返す]
#   引数: [rows: 行ごとの色表現の配列, w: 横幅, h: 縦幅]
#   戻り値: [RGBAのバイト列。不正なときはnull]
# }
static func _read_pixel_bytes(rows: Variant, w: int, h: int) -> Variant:
	if typeof(rows) != TYPE_ARRAY or rows.size() != h:
		return null
	var out := PackedByteArray()
	out.resize(w * h * 4)
	for y in range(h):
		var row = rows[y]
		if typeof(row) != TYPE_ARRAY or row.size() != w:
			return null
		for x in range(w):
			var rgba: Array = Color8.decode(row[x])
			if rgba.size() != 4:
				return null
			var i := (y * w + x) * 4
			for k in range(4):
				out[i + k] = rgba[k]
	return out


# {
#   責務: [JSONの数値を整数へ揃える]
#   処理: [整数はそのまま、小数点以下が0の実数は整数にし、それ以外はnullを返す]
#   引数: [value: JSONから読んだ値]
#   戻り値: [整数、または整数にできない場合はnull]
# }
static func _to_int(value: Variant) -> Variant:
	if typeof(value) == TYPE_INT:
		return value
	if typeof(value) == TYPE_FLOAT and value == floor(value):
		return int(value)
	return null


# {
#   責務: [値が空の配列かを判定する]
#   処理: [配列型かを確認し、要素数が0かを見る]
#   引数: [value: 確認する値]
#   戻り値: [空の配列ならtrue]
# }
static func _is_empty_array(value: Variant) -> bool:
	return typeof(value) == TYPE_ARRAY and value.size() == 0


# {
#   責務: [読込の失敗結果を作る]
#   処理: [作品なしと失敗理由の辞書を返す]
#   引数: [message: 日本語の失敗理由]
#   戻り値: [{"document": null, "error": message}]
# }
static func _fail(message: String) -> Dictionary:
	return {"document": null, "error": message}


# {
#   責務: [レイヤー付きの作品をJSON v2の辞書へ変換する]
#   処理: [各レイヤーの名前・表示状態・作品を並べ、解像度は先頭のレイヤーから取る]
#   引数: [layers: {"name", "visible", "document"} の配列（先頭が一番下）, active_name: 選択中のレイヤー名]
#   戻り値: [JSON v2の辞書]
# }
static func to_layered_source(layers: Array, active_name: String) -> Dictionary:
	var entries: Array = []
	for entry in layers:
		entries.append(
			{"name": entry["name"], "visible": entry["visible"], "source": to_source(entry["document"])}
		)
	var first = layers[0]["document"]
	return {
		"version": FORMAT_VERSION,
		"canvas_size": first.width,
		"resolution": [first.width, first.height],
		"active_layer": active_name,
		"layers": entries,
	}


# {
#   責務: [レイヤー付きの作品をJSON v2の文字列へ変換する]
#   処理: [to_layered_sourceの辞書をキーの順を保ったままJSON文字列にする]
#   引数: [layers: レイヤーの配列, active_name: 選択中のレイヤー名]
#   戻り値: [JSON文字列（末尾改行）]
# }
static func to_layered_json_text(layers: Array, active_name: String) -> String:
	return JSON.stringify(to_layered_source(layers, active_name), "  ", false) + "\n"


# {
#   責務: [保存されたプロジェクトの文字列を読み、レイヤーの一覧を復元する]
#   処理: [
#     1: JSONとして解析する,
#     2: layersを持つならレイヤー形式として読む,
#     3: 無ければ従来の単一の作品として読み、背景の1枚にする
#   ]
#   引数: [text: JSON文字列]
#   戻り値: [{"layers": レイヤー配列, "active": 選択中の番号, "error": 失敗理由（成功時は空文字）}]
# }
static func from_project_text(text: String) -> Dictionary:
	var json := JSON.new()
	if json.parse(text) != OK:
		return _project_fail(
			"JSONの書式が不正です（%s、行 %d）" % [json.get_error_message(), json.get_error_line()]
		)
	var data = json.data
	if typeof(data) == TYPE_DICTIONARY and data.has("layers"):
		return from_layered_source(data)
	var single := from_source(data)
	if single["document"] == null:
		return _project_fail(single["error"])
	var layer := {"name": "背景", "visible": true, "document": single["document"]}
	return {"layers": [layer], "active": 0, "error": ""}


# {
#   責務: [レイヤー付きのJSON v2の辞書を検証し、レイヤーの一覧を復元する]
#   処理: [
#     1: 版・レイヤー数・各名前（空・重複の拒否）と表示状態を確認する,
#     2: 各レイヤーをfrom_sourceで読み、解像度が全て同じか確認する,
#     3: canvas_sizeと resolution、選択中の名前が存在するか確認する
#   ]
#   引数: [data: JSONから読んだ辞書]
#   戻り値: [{"layers": レイヤー配列, "active": 選択中の番号, "error": 失敗理由（成功時は空文字）}]
# }
static func from_layered_source(data: Dictionary) -> Dictionary:
	if _to_int(data.get("version")) != FORMAT_VERSION:
		return _project_fail("未対応の形式の版です（version 2 だけ読み込めます）")
	var entries = data.get("layers")
	if typeof(entries) != TYPE_ARRAY or entries.size() < 1 or entries.size() > MAX_LAYERS:
		return _project_fail("レイヤーは1〜256枚にしてください")
	var layers: Array = []
	var names: Dictionary = {}
	var dims: Array = []
	for entry in entries:
		var layer_result := _read_layer(entry, names)
		if layer_result["error"] != "":
			return _project_fail(layer_result["error"])
		var doc = layer_result["layer"]["document"]
		if dims.is_empty():
			dims = [doc.width, doc.height]
		elif dims[0] != doc.width or dims[1] != doc.height:
			return _project_fail("すべてのレイヤーの解像度を同じにしてください")
		names[layer_result["layer"]["name"]] = true
		layers.append(layer_result["layer"])
	if data.has("canvas_size") and _to_int(data.get("canvas_size")) != dims[0]:
		return _project_fail("canvas_size がレイヤーの横幅と一致しません")
	var shape = data.get("resolution")
	if typeof(shape) != TYPE_ARRAY or shape.size() != 2:
		return _project_fail("resolution は [横, 縦] の配列にしてください")
	if _to_int(shape[0]) != dims[0] or _to_int(shape[1]) != dims[1]:
		return _project_fail("resolution がレイヤーの解像度と一致しません")
	var active_name = data.get("active_layer", layers[0]["name"])
	for i in range(layers.size()):
		if typeof(active_name) == TYPE_STRING and layers[i]["name"] == active_name:
			return {"layers": layers, "active": i, "error": ""}
	return _project_fail("active_layer が存在するレイヤーを指していません")


# {
#   責務: [1枚分のレイヤーの辞書を検証して読む]
#   処理: [名前（空・重複の拒否）と表示状態を確かめ、作品をfrom_sourceで読む]
#   引数: [entry: レイヤーの辞書, names: 既に読んだ名前の集合]
#   戻り値: [{"layer": レイヤー（失敗時は空辞書）, "error": 失敗理由（成功時は空文字）}]
# }
static func _read_layer(entry: Variant, names: Dictionary) -> Dictionary:
	if typeof(entry) != TYPE_DICTIONARY:
		return {"layer": {}, "error": "レイヤーの形式が不正です"}
	var name = entry.get("name")
	if typeof(name) != TYPE_STRING or name.strip_edges() == "":
		return {"layer": {}, "error": "レイヤー名が空です"}
	if names.has(name):
		return {"layer": {}, "error": "レイヤー名が重複しています（%s）" % name}
	var visible = entry.get("visible", true)
	if typeof(visible) != TYPE_BOOL:
		return {"layer": {}, "error": "レイヤーの表示状態は true か false にしてください"}
	var read := from_source(entry.get("source"))
	if read["document"] == null:
		return {"layer": {}, "error": "レイヤー「%s」: %s" % [name, read["error"]]}
	return {
		"layer": {"name": name, "visible": visible, "document": read["document"]},
		"error": "",
	}


# {
#   責務: [プロジェクトの読込の失敗結果を作る]
#   処理: [レイヤーなしと失敗理由を返す]
#   引数: [message: 日本語の失敗理由]
#   戻り値: [{"layers": [], "active": 0, "error": message}]
# }
static func _project_fail(message: String) -> Dictionary:
	return {"layers": [], "active": 0, "error": message}
