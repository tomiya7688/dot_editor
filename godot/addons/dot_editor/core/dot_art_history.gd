extends RefCounted
# 取り消し・やり直しの履歴を持つ部品。1件は「1回の編集」で、次のどちらか。
#   - 画素の変更の配列（描画・塗りつぶし）。変更は {"document": 作品, "x": 横, "y": 縦, "from": 編集前のRGBA, "to": 編集後のRGBA} の辞書
#   - 状態の辞書 {"before": 編集前の状態, "after": 編集後の状態}（レイヤー操作・解像度変更）
# 履歴自体は中身を見ず、積んだ順に保持するだけ。

# 保持する取り消しの件数の上限（Python版の HISTORY_LIMIT と同じ 50）。
var limit: int = 50
# 取り消せる編集の列（古い順）。
var _undo: Array = []
# やり直せる編集の列（取り消した順の逆）。
var _redo: Array = []


# {
#   責務: [編集を1件として取り消し履歴へ積み、やり直し履歴を消す]
#   処理: [
#     1: 空の画素変更の配列やnullなら何もしない,
#     2: 取り消し列へ追加し、やり直し列を空にする,
#     3: 件数が上限を超えたら最も古い件から捨てる
#   ]
#   引数: [entry: 1回の編集（画素変更の配列、または前後の状態の辞書）]
#   戻り値: [なし]
# }
func push(entry: Variant) -> void:
	if entry == null or (entry is Array and entry.is_empty()):
		return
	_undo.append(entry)
	_redo.clear()
	while _undo.size() > limit:
		_undo.pop_front()


# {
#   責務: [取り消せる編集があるかを返す]
#   処理: [取り消し列が空でないかを確認する]
#   引数: []
#   戻り値: [取り消せるならtrue]
# }
func can_undo() -> bool:
	return not _undo.is_empty()


# {
#   責務: [やり直せる編集があるかを返す]
#   処理: [やり直し列が空でないかを確認する]
#   引数: []
#   戻り値: [やり直せるならtrue]
# }
func can_redo() -> bool:
	return not _redo.is_empty()


# {
#   責務: [最新の編集を取り出し、やり直し側へ移す]
#   処理: [取り消し列の末尾を外してやり直し列へ積み、その変更を返す]
#   引数: []
#   戻り値: [取り消す編集（画素変更の配列または状態の辞書）。無いときは空配列]
# }
func take_undo() -> Variant:
	if _undo.is_empty():
		return []
	var entry: Variant = _undo.pop_back()
	_redo.append(entry)
	return entry


# {
#   責務: [取り消した編集を取り出し、取り消し側へ戻す]
#   処理: [やり直し列の末尾を外して取り消し列へ積み、その変更を返す]
#   引数: []
#   戻り値: [やり直す編集（画素変更の配列または状態の辞書）。無いときは空配列]
# }
func take_redo() -> Variant:
	if _redo.is_empty():
		return []
	var entry: Variant = _redo.pop_back()
	_undo.append(entry)
	return entry


# {
#   責務: [履歴をすべて消す（作品を開き直したときに使う）]
#   処理: [取り消し列とやり直し列を空にする]
#   引数: []
#   戻り値: [なし]
# }
func clear() -> void:
	_undo.clear()
	_redo.clear()
