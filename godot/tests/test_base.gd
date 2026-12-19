extends RefCounted
# テスト用の基底クラス。各テストスイートはこれを継承し、test_ で始まるメソッドを置く。

# {
#   責務: [テスト失敗の文言を溜める配列を持つ]
#   フィールド: [failures: 失敗した確認の文言の配列。テストごとに空にして使う]
#   補足: [テストランナーが各テストの前に空にする]
# }
var failures: Array = []


# {
#   責務: [条件が偽のとき失敗として記録する]
#   処理: [conditionがfalseならmessageを失敗の配列へ追加する]
#   引数: [condition: 真であるべき条件, message: 失敗時に出す日本語の説明]
#   戻り値: [なし]
# }
func check(condition: bool, message: String) -> void:
	if not condition:
		failures.append(message)


# {
#   責務: [実際の値と期待値が等しいことを確認する]
#   処理: [actualとexpectedを比べ、違えば両方の値を含む文言を記録する]
#   引数: [actual: 実際の値, expected: 期待する値, message: 日本語の説明]
#   戻り値: [なし]
# }
func check_equal(actual: Variant, expected: Variant, message: String) -> void:
	if actual != expected:
		failures.append("%s: 期待 %s / 実際 %s" % [message, str(expected), str(actual)])
