extends RefCounted
# 作品の編集（レイヤー・描画・塗りつぶし・解像度変更・取り消し・保存と読込）をまとめる部品。
# 画面に依存しないので、ゲームや制作ツールの処理からそのまま呼べる。
# 取り消しの対象は描画・塗りつぶし・レイヤーの追加・削除・並べ替え・解像度変更。
# 表示切替と選択は履歴に残さない。読込と新規作成では履歴を空にする。

const DocScript = preload("res://addons/dot_editor/core/dot_art_document.gd")
const HistoryScript = preload("res://addons/dot_editor/core/dot_art_history.gd")
const Codec = preload("res://addons/dot_editor/core/dot_art_codec.gd")
const PngScript = preload("res://addons/dot_editor/core/dot_art_png.gd")

# レイヤーの上限（Python版と同じ256枚）。
const MAX_LAYERS := 256

# レイヤーの一覧。先頭が一番下。各要素は {"name": 名前, "visible": 表示, "document": 作品}。
var _layers: Array = []
# 選択中のレイヤーの番号。
var _active: int = 0
# 取り消し・やり直しの履歴。変更には対象の作品への参照を持たせる。
var history = HistoryScript.new()
# ストロークの途中かどうか。
var _stroke_active := false
# 途中のストロークの変更。キーは「作品の参照と画素の番号」を文字列にしたもの。
var _stroke: Dictionary = {}


# {
#   責務: [指定した解像度の空の作品を、背景という1枚のレイヤーで新しく開く]
#   処理: [解像度を確認し、透明な背景レイヤーを作って履歴とストロークを空にする]
#   引数: [w: 横幅, h: 縦幅]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func new_document(w: int, h: int) -> String:
	if not DocScript.is_valid_resolution(w, h):
		return "解像度が範囲外です（1〜8192、総画素数は33,177,600以下）"
	_layers = [_make_layer("背景", DocScript.new(w, h))]
	_active = 0
	_reset_history()
	return ""


# {
#   責務: [選択中のレイヤーの作品を返す]
#   処理: [選択番号のレイヤーの作品を取り出す。レイヤーが無ければnull]
#   引数: []
#   戻り値: [作品（DocScriptの値）またはnull]
# }
func active_document():
	if _layers.is_empty():
		return null
	return _layers[_active]["document"]


# {
#   責務: [レイヤーの枚数を返す]
#   処理: [レイヤー一覧の要素数を返す]
#   引数: []
#   戻り値: [枚数]
# }
func layer_count() -> int:
	return _layers.size()


# {
#   責務: [選択中のレイヤーの番号を返す]
#   処理: [保持している選択番号を返す]
#   引数: []
#   戻り値: [番号（0始まり）]
# }
func active_layer() -> int:
	return _active


# {
#   責務: [指定した番号のレイヤー名を返す]
#   処理: [範囲内なら名前を返す。範囲外は空文字]
#   引数: [index: レイヤーの番号]
#   戻り値: [名前]
# }
func layer_name(index: int) -> String:
	if index < 0 or index >= _layers.size():
		return ""
	return _layers[index]["name"]


# {
#   責務: [指定した番号のレイヤーが表示中かを返す]
#   処理: [範囲内なら表示状態を返す。範囲外はfalse]
#   引数: [index: レイヤーの番号]
#   戻り値: [表示中ならtrue]
# }
func layer_visible(index: int) -> bool:
	if index < 0 or index >= _layers.size():
		return false
	return _layers[index]["visible"]


# {
#   責務: [レイヤーを1枚追加し、それを選択する]
#   処理: [
#     1: 名前を前後の空白を除いて確認する（空・重複・上限を拒否）,
#     2: 現在と同じ解像度の透明な作品を作って末尾へ足す,
#     3: 追加の前後の状態を取り消し履歴へ積む
#   ]
#   引数: [name: レイヤー名]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func add_layer(name: String) -> String:
	var clean := name.strip_edges()
	if clean == "":
		return "レイヤー名が空です"
	if _find_layer(clean) >= 0:
		return "同じ名前のレイヤーがあります"
	if _layers.size() >= MAX_LAYERS:
		return "レイヤーの上限（256枚）に達しています"
	var base = active_document()
	if base == null:
		return "作品がありません"
	end_stroke()
	var before := _snapshot_state()
	_layers.append(_make_layer(clean, DocScript.new(base.width, base.height)))
	_active = _layers.size() - 1
	_record_state_edit(before)
	return ""


# {
#   責務: [指定したレイヤーを削除する]
#   処理: [
#     1: 最後の1枚は削除できないと判定する,
#     2: 削除し、選択番号を保つ（削除したものが選択中なら先頭へ移す）,
#     3: 削除の前後の状態を取り消し履歴へ積む
#   ]
#   引数: [index: 削除するレイヤーの番号]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func remove_layer(index: int) -> String:
	if index < 0 or index >= _layers.size():
		return "レイヤーの番号が範囲外です"
	if _layers.size() == 1:
		return "少なくとも1枚のレイヤーが必要です"
	end_stroke()
	var before := _snapshot_state()
	_layers.remove_at(index)
	if index == _active:
		_active = 0
	elif index < _active:
		_active -= 1
	_record_state_edit(before)
	return ""


# {
#   責務: [レイヤーを隣の位置へ1段入れ替える（上層へ・下層へ）]
#   処理: [
#     1: 移動先が範囲内か確認する。端なら何もせず履歴にも残さない,
#     2: 前後の状態を取って隣と入れ替え、選択が同じレイヤーを指すよう補正する,
#     3: 並べ替えの前後の状態を取り消し履歴へ積む
#   ]
#   引数: [index: 動かすレイヤーの番号, up: 上層へ動かすならtrue]
#   戻り値: [動かせたらtrue]
# }
func move_layer(index: int, up: bool) -> bool:
	if index < 0 or index >= _layers.size():
		return false
	var destination := index + 1 if up else index - 1
	if destination < 0 or destination >= _layers.size():
		return false
	end_stroke()
	var before := _snapshot_state()
	var moved = _layers[index]
	_layers[index] = _layers[destination]
	_layers[destination] = moved
	if _active == index:
		_active = destination
	elif _active == destination:
		_active = index
	_record_state_edit(before)
	return true


# {
#   責務: [レイヤーの表示・非表示を切り替える]
#   処理: [範囲を確認し、表示状態を書き換える（履歴には残さない）]
#   引数: [index: レイヤーの番号, visible: 表示するならtrue]
#   戻り値: [変更できたらtrue]
# }
func set_layer_visible(index: int, visible: bool) -> bool:
	if index < 0 or index >= _layers.size():
		return false
	_layers[index]["visible"] = visible
	return true


# {
#   責務: [描く対象のレイヤーを選び直す]
#   処理: [ストロークを確定してから、範囲内の番号を選択にする]
#   引数: [index: レイヤーの番号]
#   戻り値: [選べたらtrue]
# }
func select_layer(index: int) -> bool:
	if index < 0 or index >= _layers.size():
		return false
	end_stroke()
	_active = index
	return true


# {
#   責務: [1回のストロークを開始する]
#   処理: [作品があれば、途中の変更を空にしてストローク中の状態にする]
#   引数: []
#   戻り値: [なし]
# }
func begin_stroke() -> void:
	if active_document() == null:
		return
	_stroke_active = true
	_stroke.clear()


# {
#   責務: [選択中のレイヤーの画素へ色を描く（ストローク中ならまとめて記録される）]
#   処理: [
#     1: 範囲外なら拒否する,
#     2: ストロークの外なら1回分のストロークとして扱う,
#     3: 色が変わる場合だけ書き込んで記録する,
#     4: 1回分のストロークだった場合はここで確定する
#   ]
#   引数: [x: 横の画素位置, y: 縦の画素位置, rgba: 描く色 [r, g, b, a]]
#   戻り値: [描けたらtrue。範囲外や作品無しはfalse]
# }
func paint(x: int, y: int, rgba: Array) -> bool:
	var doc = active_document()
	if doc == null or not doc.in_bounds(x, y):
		return false
	var is_single := not _stroke_active
	if is_single:
		begin_stroke()
	_write(doc, x, y, rgba)
	if is_single:
		end_stroke()
	return true


# {
#   責務: [同じ色の連結した領域を、指定の色で塗りつぶす（4方向に連結）]
#   処理: [
#     1: 起点と同じ色の画素を幅優先で集め、起点の色が塗る色と同じなら何もしない,
#     2: 集めた画素を1回のストロークとして書き換える
#   ]
#   引数: [x: 起点の横位置, y: 起点の縦位置, rgba: 塗る色（消すなら[0,0,0,0]）]
#   戻り値: [塗った画素の数。範囲外や作品無しは0]
# }
func fill(x: int, y: int, rgba: Array) -> int:
	var doc = active_document()
	if doc == null or not doc.in_bounds(x, y):
		return 0
	var original: Array = doc.get_pixel(x, y)
	if original == rgba:
		return 0
	var is_single := not _stroke_active
	if is_single:
		begin_stroke()
	var pending: Array = [Vector2i(x, y)]
	var visited: Dictionary = {y * doc.width + x: true}
	var head := 0
	var count := 0
	while head < pending.size():
		var cell: Vector2i = pending[head]
		head += 1
		if doc.get_pixel(cell.x, cell.y) != original:
			continue
		_write(doc, cell.x, cell.y, rgba)
		count += 1
		for neighbor in [
			Vector2i(cell.x - 1, cell.y),
			Vector2i(cell.x + 1, cell.y),
			Vector2i(cell.x, cell.y - 1),
			Vector2i(cell.x, cell.y + 1),
		]:
			var key: int = neighbor.y * doc.width + neighbor.x
			if doc.in_bounds(neighbor.x, neighbor.y) and not visited.has(key):
				visited[key] = true
				pending.append(neighbor)
	if is_single:
		end_stroke()
	return count


# {
#   責務: [作品全体の解像度を変える（代表色は最近傍のセル中心）]
#   処理: [
#     1: 解像度を確認する,
#     2: 変更前の状態を取り、全レイヤーを新しい解像度へ変換して置き換える,
#     3: 変更の前後の状態を取り消し履歴へ積む（変換前の作品は取り消し用に残す）
#   ]
#   引数: [w: 新しい横幅, h: 新しい縦幅]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func resize(w: int, h: int) -> String:
	if not DocScript.is_valid_resolution(w, h):
		return "解像度が範囲外です（1〜8192、総画素数は33,177,600以下）"
	if _layers.is_empty():
		return "作品がありません"
	end_stroke()
	var before := _snapshot_state()
	for entry in _layers:
		entry["document"] = entry["document"].resampled(w, h)
	_record_state_edit(before)
	return ""


# {
#   責務: [表示中のレイヤーを下から重ねた、指定位置の色を返す]
#   処理: [表示中のレイヤーを先頭から順にアルファ合成する]
#   引数: [x: 横の画素位置, y: 縦の画素位置]
#   戻り値: [[r, g, b, a]。範囲外は透明]
# }
func composite_pixel(x: int, y: int) -> Array:
	var out: Array = [0, 0, 0, 0]
	for entry in _layers:
		if not entry["visible"]:
			continue
		var src: Array = entry["document"].get_pixel(x, y)
		if src.is_empty():
			return [0, 0, 0, 0]
		out = _over(src, out)
	return out


# {
#   責務: [取り消し・やり直しのため、ストロークの途中の変更を確定して履歴へ積む]
#   処理: [
#     1: ストロークが無ければ何もしない,
#     2: 元の色と同じに戻った画素を除いて変更を集める,
#     3: 変更を履歴へ積み、途中の状態を空にする
#   ]
#   引数: []
#   戻り値: [なし]
# }
func end_stroke() -> void:
	if not _stroke_active:
		return
	_stroke_active = false
	var changes: Array = []
	for change in _stroke.values():
		if change["from"] != change["to"]:
			changes.append(change)
	_stroke.clear()
	history.push(changes)


# {
#   責務: [直前の編集（描画・塗りつぶし・レイヤー操作・解像度変更）を取り消す]
#   処理: [途中のストロークを確定し、履歴から取り出して編集前へ戻す]
#   引数: []
#   戻り値: [取り消せたらtrue]
# }
func undo() -> bool:
	end_stroke()
	if not history.can_undo():
		return false
	_apply_entry(history.take_undo(), true)
	return true


# {
#   責務: [取り消した編集をやり直す]
#   処理: [やり直し履歴から取り出して編集後へ進める]
#   引数: []
#   戻り値: [やり直せたらtrue]
# }
func redo() -> bool:
	end_stroke()
	if not history.can_redo():
		return false
	_apply_entry(history.take_redo(), false)
	return true


# {
#   責務: [現在の作品をJSON v2（レイヤー付き）の文字列にする]
#   処理: [レイヤーが無ければ空文字。あれば選択中の名前を添えて変換する]
#   引数: []
#   戻り値: [JSON文字列。作品が無いときは空文字]
# }
func save_text() -> String:
	if _layers.is_empty():
		return ""
	return Codec.to_layered_json_text(_layers, layer_name(_active))


# {
#   責務: [JSON v2の文字列を読み、レイヤーと選択を入れ替える]
#   処理: [変換を試し、成功したら置き換えて履歴を空にする。失敗なら何も変えない]
#   引数: [text: JSON文字列（レイヤー付き、または従来の単一の作品）]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func load_text(text: String) -> String:
	var result: Dictionary = Codec.from_project_text(text)
	if result["error"] != "":
		return result["error"]
	_layers = result["layers"]
	_active = result["active"]
	_reset_history()
	return ""


# {
#   責務: [作品をファイルへ安全に保存する]
#   処理: [
#     1: 同じ場所の一時ファイルへ書く,
#     2: 一時ファイルを正式な名前へ入れ替える,
#     3: 失敗したら一時ファイルを消して理由を返す
#   ]
#   引数: [path: 保存先のパス]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func save_file(path: String) -> String:
	if _layers.is_empty():
		return "保存する作品がありません"
	var temporary := path + ".tmp"
	var file := FileAccess.open(temporary, FileAccess.WRITE)
	if file == null:
		return "保存先を開けません（%s）" % error_string(FileAccess.get_open_error())
	file.store_string(save_text())
	file.close()
	var err := DirAccess.rename_absolute(temporary, path)
	if err != OK:
		DirAccess.remove_absolute(temporary)
		return "保存に失敗しました（%s）" % error_string(err)
	return ""


# {
#   責務: [ファイルから作品を読み込む]
#   処理: [ファイルを開いて文字列にし、load_textへ渡す]
#   引数: [path: 読み込むファイルのパス]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func load_file(path: String) -> String:
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null:
		return "ファイルを開けません（%s）" % error_string(FileAccess.get_open_error())
	var text := file.get_as_text()
	file.close()
	return load_text(text)


# {
#   責務: [表示中のレイヤーを合成した結果を、dtEd付きのPNGにする]
#   処理: [全画素を合成してRGBA8の列にし、PNGへ符号化する。色数が上限を超えるときはdtEdなし]
#   引数: [scale: 拡大率の目安（1〜1024）, author: 作者表記（任意）]
#   戻り値: [PNGのバイト列。作品が無い、または引数が範囲外なら空]
# }
func export_png_bytes(scale: int = 1, author: String = "") -> PackedByteArray:
	var doc = active_document()
	if doc == null:
		return PackedByteArray()
	if scale < 1 or scale > PngScript.MAX_SCALE or author.to_utf8_buffer().size() > PngScript.MAX_AUTHOR_BYTES:
		return PackedByteArray()
	var rgba := PackedByteArray()
	rgba.resize(doc.width * doc.height * 4)
	for y in range(doc.height):
		for x in range(doc.width):
			var c: Array = composite_pixel(x, y)
			var i := (y * doc.width + x) * 4
			rgba[i] = c[0]
			rgba[i + 1] = c[1]
			rgba[i + 2] = c[2]
			rgba[i + 3] = c[3]
	return PngScript.encode(doc.width, doc.height, rgba, scale, author)


# {
#   責務: [合成結果をPNGファイルへ安全に書き出す]
#   処理: [PNGを作り、一時ファイルへ書いてから正式な名前へ入れ替える]
#   引数: [path: 保存先, scale: 拡大率, author: 作者表記]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func export_png_file(path: String, scale: int = 1, author: String = "") -> String:
	var png := export_png_bytes(scale, author)
	if png.is_empty():
		return "書き出せる作品がないか、拡大率・作者表記が範囲外です"
	var temporary := path + ".tmp"
	var file := FileAccess.open(temporary, FileAccess.WRITE)
	if file == null:
		return "保存先を開けません（%s）" % error_string(FileAccess.get_open_error())
	file.store_buffer(png)
	file.close()
	var err := DirAccess.rename_absolute(temporary, path)
	if err != OK:
		DirAccess.remove_absolute(temporary)
		return "保存に失敗しました（%s）" % error_string(err)
	return ""


# {
#   責務: [画像のバイト列（PNG・JPEG・BMP・WebP）から、背景1枚の新しい作品を開く]
#   処理: [読込に成功したら、画素を写した背景レイヤーで置き換えて履歴を空にする。失敗なら何も変えない]
#   引数: [bytes: 画像ファイルの全バイト列]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func import_image_bytes(bytes: PackedByteArray) -> String:
	var result: Dictionary = PngScript.decode(bytes)
	if result["error"] != "":
		return result["error"]
	var doc = DocScript.new(result["width"], result["height"])
	doc.pixel_bytes = result["rgba"]
	_layers = [_make_layer("背景", doc)]
	_active = 0
	_reset_history()
	return ""


# {
#   責務: [画像ファイルを読み、背景1枚の新しい作品として開く]
#   処理: [ファイルのバイト列を読み、import_image_bytesへ渡す]
#   引数: [path: 画像ファイルのパス]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func import_image_file(path: String) -> String:
	var bytes := FileAccess.get_file_as_bytes(path)
	if bytes.is_empty():
		return "ファイルを開けません（%s）" % error_string(FileAccess.get_open_error())
	return import_image_bytes(bytes)


# {
#   責務: [1画素へ色を書き、ストロークが有れば変更を記録する]
#   処理: [元の色と違う場合だけ、記録（初回の元の色は保つ）を更新して書き込む]
#   引数: [doc: 対象の作品, x: 横位置, y: 縦位置, rgba: 新しい色]
#   戻り値: [なし]
# }
func _write(doc, x: int, y: int, rgba: Array) -> void:
	var before: Array = doc.get_pixel(x, y)
	if before == rgba:
		return
	var key := "%d:%d" % [doc.get_instance_id(), y * doc.width + x]
	if _stroke.has(key):
		_stroke[key]["to"] = rgba.duplicate()
	else:
		_stroke[key] = {"document": doc, "x": x, "y": y, "from": before, "to": rgba.duplicate()}
	doc.set_pixel(x, y, rgba)


# {
#   責務: [取り消し・やり直しの1件を、画素の変更か状態の辞書かに応じて適用する]
#   処理: [
#     1: 状態の辞書なら前の状態（取り消し）か後の状態（やり直し）へ戻す,
#     2: 画素の変更の配列なら、各画素を編集前の色（取り消し）か編集後の色（やり直し）へ書く
#   ]
#   引数: [entry: 履歴の1件, backward: 取り消しならtrue、やり直しならfalse]
#   戻り値: [なし]
# }
func _apply_entry(entry: Variant, backward: bool) -> void:
	if typeof(entry) == TYPE_DICTIONARY:
		_restore_state(entry["before"] if backward else entry["after"])
		return
	for change in entry:
		var value: Array = change["from"] if backward else change["to"]
		change["document"].set_pixel(change["x"], change["y"], value)


# {
#   責務: [現在のレイヤー一覧と選択を、履歴に残す状態として取る]
#   処理: [レイヤーの辞書を複製して配列にし、選択番号と合わせて返す（作品の参照は共有する）]
#   引数: []
#   戻り値: [{"layers": レイヤーの辞書の配列, "active": 選択番号}]
# }
func _snapshot_state() -> Dictionary:
	return {"layers": _copy_layers(_layers), "active": _active}


# {
#   責務: [履歴の状態をレイヤー一覧と選択へ戻す]
#   処理: [レイヤーの辞書を複製して置き換え、選択番号を戻す（履歴の中身を後から書き換えないため複製する）]
#   引数: [state: _snapshot_stateで取った状態]
#   戻り値: [なし]
# }
func _restore_state(state: Dictionary) -> void:
	_layers = _copy_layers(state["layers"])
	_active = state["active"]


# {
#   責務: [編集の前後の状態を1件として取り消し履歴へ積む]
#   処理: [前の状態と、今の状態（編集後）を辞書にして履歴へ積む]
#   引数: [before: 編集の前に_snapshot_stateで取った状態]
#   戻り値: [なし]
# }
func _record_state_edit(before: Dictionary) -> void:
	history.push({"before": before, "after": _snapshot_state()})


# {
#   責務: [レイヤーの辞書の配列を、辞書ごとに複製して返す]
#   処理: [各辞書をduplicateし、作品の参照はそのまま保つ（画素の内容は複製しない）]
#   引数: [source: 複製元のレイヤーの配列]
#   戻り値: [複製したレイヤーの配列]
# }
func _copy_layers(source: Array) -> Array:
	var out: Array = []
	for entry in source:
		out.append(entry.duplicate())
	return out


# {
#   責務: [レイヤーの辞書を作る]
#   処理: [名前・表示（既定は表示）・作品を入れた辞書を返す]
#   引数: [name: レイヤー名, doc: 作品]
#   戻り値: [レイヤーの辞書]
# }
func _make_layer(name: String, doc) -> Dictionary:
	return {"name": name, "visible": true, "document": doc}


# {
#   責務: [名前のレイヤーの番号を探す]
#   処理: [一覧を先頭から見て一致する番号を返す]
#   引数: [name: レイヤー名]
#   戻り値: [番号。無ければ-1]
# }
func _find_layer(name: String) -> int:
	for i in range(_layers.size()):
		if _layers[i]["name"] == name:
			return i
	return -1


# {
#   責務: [上の色を下の色へアルファ合成する（source over）]
#   処理: [アルファを0〜1に直して合成し、結果を0〜255の整数へ戻す]
#   引数: [top: 上の色 [r, g, b, a], below: 下の色 [r, g, b, a]]
#   戻り値: [合成した色 [r, g, b, a]]
# }
func _over(top: Array, below: Array) -> Array:
	var ta: float = top[3] / 255.0
	var ba: float = below[3] / 255.0
	var oa: float = ta + ba * (1.0 - ta)
	if oa <= 0.0:
		return [0, 0, 0, 0]
	var out: Array = []
	for c in range(3):
		var value: float = (top[c] * ta + below[c] * ba * (1.0 - ta)) / oa
		out.append(clampi(roundi(value), 0, 255))
	out.append(clampi(roundi(oa * 255.0), 0, 255))
	return out


# {
#   責務: [履歴とストロークの途中の状態を空にする]
#   処理: [履歴を消し、ストロークの状態を初期化する]
#   引数: []
#   戻り値: [なし]
# }
func _reset_history() -> void:
	history.clear()
	_stroke.clear()
	_stroke_active = false
