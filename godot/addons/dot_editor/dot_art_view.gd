extends Control
# 作品を画面に描き、マウス操作で描画・消去・塗りつぶしをするコントロール。
# 左ボタンで描画色、右ボタンで透明（消去）に描く。塗りつぶしモードではクリックで連結領域を塗る。
# 編集の中身は dot_art_editor.gd が持ち、この部品は表示と入力の変換だけを受け持つ。

# 1画素を画面上で何ピクセルの正方形にするか（拡大率）。
var cell_size: int = 8
# 左ボタンで描く色 [r, g, b, a]。
var brush_rgba: Array = [0, 0, 0, 255]
# 塗りつぶしモードかどうか。
var fill_mode := false

# 描画中（ボタンを押している間）かどうか。
var _painting := false
# 押しているボタンに応じた描く色。
var _paint_rgba: Array = [0, 0, 0, 0]
# 編集を行う部品（dot_art_editor.gdの値）。
var _editor = null


# {
#   責務: [描画対象の編集器を設定し、画面の大きさを合わせる]
#   処理: [編集器を保持し、refreshで最小サイズと再描画を更新する]
#   引数: [value: 編集器（dot_art_editor.gdの値）]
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
	var doc = _document()
	if doc == null:
		custom_minimum_size = Vector2.ZERO
	else:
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
#   責務: [マウスのボタンと移動を受けて描画・消去・塗りつぶしを行う]
#   処理: [
#     1: 塗りつぶしモードなら押下でその場所を塗って終わる,
#     2: 左右のボタンの押下で描画を開始し、その画素を描く,
#     3: 押している間の移動で描画を続け、ボタンを離したらストロークを確定する
#   ]
#   引数: [event: 入力イベント]
#   戻り値: [なし]
# }
func _gui_input(event: InputEvent) -> void:
	if _document() == null:
		return
	if event is InputEventMouseButton:
		var button := event as InputEventMouseButton
		if button.button_index != MOUSE_BUTTON_LEFT and button.button_index != MOUSE_BUTTON_RIGHT:
			return
		if button.pressed:
			var rgba: Array = brush_rgba if button.button_index == MOUSE_BUTTON_LEFT else [0, 0, 0, 0]
			if fill_mode:
				var cell := cell_at(button.position)
				_editor.fill(cell.x, cell.y, rgba)
				queue_redraw()
			else:
				_painting = true
				_paint_rgba = rgba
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
#   責務: [表示中のレイヤーを重ねた作品の各画素を画面へ描く]
#   処理: [合成した色のうち透明でない画素を拡大率の正方形で塗る]
#   引数: []
#   戻り値: [なし]
# }
func _draw() -> void:
	var doc = _document()
	if doc == null:
		return
	var size := float(cell_size)
	for y in range(doc.height):
		for x in range(doc.width):
			var rgba: Array = _editor.composite_pixel(x, y)
			if rgba[3] == 0:
				continue
			var color := Color(rgba[0] / 255.0, rgba[1] / 255.0, rgba[2] / 255.0, rgba[3] / 255.0)
			draw_rect(Rect2(x * size, y * size, size, size), color)


# {
#   責務: [選択中の作品を返す（編集器が無ければnull）]
#   処理: [編集器があれば選択中のレイヤーの作品を返す]
#   引数: []
#   戻り値: [作品またはnull]
# }
func _document():
	if _editor == null:
		return null
	return _editor.active_document()
