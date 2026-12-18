extends RefCounted
# 作品の編集（描画・ストローク・取り消し・やり直し）と保存・読込をまとめる部品。
# 画面に依存しないので、ゲームや制作ツールの処理からそのまま呼べる。

const DocScript = preload("res://addons/dot_editor/core/dot_art_document.gd")
const HistoryScript = preload("res://addons/dot_editor/core/dot_art_history.gd")
const Codec = preload("res://addons/dot_editor/core/dot_art_codec.gd")

# 編集中の作品。未作成のときはnull。
var document = null
# 取り消し・やり直しの履歴。
var history = HistoryScript.new()
# ストロークの途中かどうか。
var _stroke_active := false
# 途中のストロークの変更。キーは画素の番号（y * 幅 + x）、値は変更の辞書。
var _stroke: Dictionary = {}


# {
#   責務: [指定した解像度の空の作品を新しく開く]
#   処理: [解像度を確認し、透明な作品を作って履歴とストロークを空にする]
#   引数: [w: 横幅, h: 縦幅]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func new_document(w: int, h: int) -> String:
	if not DocScript.is_valid_resolution(w, h):
		return "解像度が範囲外です（1〜8192、総画素数は33,177,600以下）"
	document = DocScript.new(w, h)
	_reset_history()
	return ""


# {
#   責務: [JSON v2の文字列を読み、作品を入れ替える]
#   処理: [変換を試し、成功したら作品を置き換えて履歴を空にする。失敗なら作品を変えない]
#   引数: [text: JSON v2の文字列]
#   戻り値: [成功なら空文字、失敗ならエラー文言]
# }
func load_text(text: String) -> String:
	var result: Dictionary = Codec.from_json_text(text)
	if result["document"] == null:
		return result["error"]
	document = result["document"]
	_reset_history()
	return ""


# {
#   責務: [編集中の作品をJSON v2の文字列にする]
#   処理: [作品がある場合だけ変換する]
#   引数: []
#   戻り値: [JSON文字列。作品が無いときは空文字]
# }
func save_text() -> String:
	if document == null:
		return ""
	return Codec.to_json_text(document)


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
	if document == null:
		return "保存する作品がありません"
	var temporary := path + ".tmp"
	var file := FileAccess.open(temporary, FileAccess.WRITE)
	if file == null:
		return "保存先を開けません（%s）" % error_string(FileAccess.get_open_error())
	file.store_string(Codec.to_json_text(document))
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
#   責務: [1回のストロークを開始する]
#   処理: [作品があれば、途中の変更を空にしてストローク中の状態にする]
#   引数: []
#   戻り値: [なし]
# }
func begin_stroke() -> void:
	if document == null:
		return
	_stroke_active = true
	_stroke.clear()


# {
#   責務: [画素へ色を描く（ストローク中ならまとめて記録される）]
#   処理: [
#     1: 範囲外なら拒否する,
#     2: ストロークの外なら1回分のストロークとして扱う,
#     3: 色が変わる場合だけ、元の色と新しい色を記録して書き込む,
#     4: 1回分のストロークだった場合はここで確定する
#   ]
#   引数: [x: 横の画素位置, y: 縦の画素位置, rgba: 描く色 [r, g, b, a]]
#   戻り値: [描けたらtrue。範囲外や作品無しはfalse]
# }
func paint(x: int, y: int, rgba: Array) -> bool:
	if document == null or not document.in_bounds(x, y):
		return false
	var is_single := not _stroke_active
	if is_single:
		begin_stroke()
	var before: Array = document.get_pixel(x, y)
	if before != rgba:
		var index: int = y * document.width + x
		if _stroke.has(index):
			_stroke[index]["to"] = rgba.duplicate()
		else:
			_stroke[index] = {"x": x, "y": y, "from": before, "to": rgba.duplicate()}
		document.set_pixel(x, y, rgba)
	if is_single:
		end_stroke()
	return true


# {
#   責務: [ストロークを確定し、取り消し履歴へ1件として積む]
#   処理: [
#     1: ストロークが無ければ何もしない,
#     2: 元の色と同じに戻った画素を除いて変更を集める,
#     3: 変更を履歴へ積んで途中の状態を空にする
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
#   責務: [直前の編集を取り消す]
#   処理: [途中のストロークを確定し、履歴から取り出して各画素を編集前の色へ戻す]
#   引数: []
#   戻り値: [取り消せたらtrue]
# }
func undo() -> bool:
	end_stroke()
	if document == null or not history.can_undo():
		return false
	for change in history.take_undo():
		document.set_pixel(change["x"], change["y"], change["from"])
	return true


# {
#   責務: [取り消した編集をやり直す]
#   処理: [やり直し履歴から取り出して各画素を編集後の色へ戻す]
#   引数: []
#   戻り値: [やり直せたらtrue]
# }
func redo() -> bool:
	end_stroke()
	if document == null or not history.can_redo():
		return false
	for change in history.take_redo():
		document.set_pixel(change["x"], change["y"], change["to"])
	return true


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
