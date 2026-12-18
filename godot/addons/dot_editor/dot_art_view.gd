extends Control
# 作品を画面に描き、マウス操作で描画・消去するコントロール。
# 左ボタンで描画色、右ボタンで透明（消去）に描く。編集の中身は dot_art_editor.gd が持つ。

# 1画素を画面上で何ピクセルの正方形にするか（拡大率）。
var cell_size: int = 8
# 左ボタンで描く色 [r, g, b, a]。
var brush_rgba: Array = [0, 0, 0, 255]

# 描画中（ボタンを押している間）かどうか。
var _painting := false
# 押しているボタンに応じた描く色。
var _paint_rgba: Array = [0, 0, 0, 0]
# 編集を行う部品（EditorScriptの値）。
var _editor = null


# {
#   責務: [描画対象の編集器を設定し、画面の大きさを合わせる]
#   処理: [編集器を保持し、refreshで最小サイズと再描画を更新する]
#   引数: [value: 編集器（EditorScriptの値）]
#   戻り値: [なし]
# }
func set_editor(value) -> void:
	_editor = value
	refresh()


# {
#   責務: [作品の大きさに合わせて画面の最小サイズを更新し、再描画を予約する]
#   処理: [作品があれば幅×拡大率・高さ×拡大率を最小サイズにし、無ければ0にする]
#   引数: []
#   戻り値: [なし]
# }
func refresh() -> void:
	if _editor == null or _editor.document == null:
		custom_minimum_size = Vector2.ZERO
	else:
		var doc = _editor.document
		custom_minimum_size = Vector2(doc.width * cell_size, doc.height * cell_size)
	queue_redraw()


# {
#   責務: [画面上の位置を画素の位置へ変換する]
#   処理: [位置を拡大率で割り、各成分を切り捨てる（負の位置は負の値になる）]
#   引数: [local: コントロール内の座標]
#   戻り値: [画素の位置（横, 縦）。範囲の確認は呼び出し側が行う]
# }
func cell_at(local: Vector2) -> Vector2i:
	return Vector2i(floori(local.x / cell_size), floori(local.y / cell_size))


# {
#   責務: [マウスのボタンと移動を受けて描画・消去を行う]
#   処理: [
#     1: 左右のボタンの押下で描画を開始し、その画素を描く,
#     2: 押している間の移動で描画を続ける,
#     3: ボタンを離したらストロークを確定する
#   ]
#   引数: [event: 入力イベント]
#   戻り値: [なし]
# }
func _gui_input(event: InputEvent) -> void:
	if _editor == null or _editor.document == null:
		return
	if event is InputEventMouseButton:
		var button := event as InputEventMouseButton
		if button.button_index != MOUSE_BUTTON_LEFT and button.button_index != MOUSE_BUTTON_RIGHT:
			return
		if button.pressed:
			_painting = true
			_paint_rgba = brush_rgba if button.button_index == MOUSE_BUTTON_LEFT else [0, 0, 0, 0]
			_editor.begin_stroke()
			_paint_at(button.position)
		elif _painting:
			_painting = false
			_editor.end_stroke()
			queue_redraw()
		accept_event()
	elif event is InputEventMouseMotion and _painting:
		_paint_at((event as InputEventMouseMotion).position)
		accept_event()


# {
#   責務: [画面上の位置の画素へ、押しているボタンの色を描く]
#   処理: [位置を画素へ変換して編集器へ渡し、描けたら再描画する]
#   引数: [pos: コントロール内の座標]
#   戻り値: [なし]
# }
func _paint_at(pos: Vector2) -> void:
	var cell := cell_at(pos)
	if _editor.paint(cell.x, cell.y, _paint_rgba):
		queue_redraw()


# {
#   責務: [作品の各画素を画面へ描く]
#   処理: [透明でない画素を拡大率の正方形で塗る]
#   引数: []
#   戻り値: [なし]
# }
func _draw() -> void:
	if _editor == null or _editor.document == null:
		return
	var doc = _editor.document
	for y in range(doc.height):
		for x in range(doc.width):
			var rgba: Array = doc.get_pixel(x, y)
			if rgba[3] == 0:
				continue
			var color := Color(rgba[0] / 255.0, rgba[1] / 255.0, rgba[2] / 255.0, rgba[3] / 255.0)
			var size := float(cell_size)
			draw_rect(Rect2(x * size, y * size, size, size), color)
