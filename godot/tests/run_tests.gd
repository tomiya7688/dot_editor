extends SceneTree
# ヘッドレスで全テストを実行するランナー。失敗が1件でもあれば終了コード1で終わる。
# 実行例: godot --headless --path godot -s res://tests/run_tests.gd

# 実行するテストスイートの一覧。新しいスイートはここへ追加する。
const SUITES := [
	preload("res://tests/test_color.gd"),
	preload("res://tests/test_document.gd"),
	preload("res://tests/test_history.gd"),
	preload("res://tests/test_editor.gd"),
	preload("res://tests/test_png.gd"),
	preload("res://tests/test_view.gd"),
	preload("res://tests/test_ratio.gd"),
]


# {
#   責務: [全スイートのtest_メソッドを順に実行し、結果を表示して終了する]
#   処理: [
#     1: 各スイートを生成し、test_で始まるメソッドを列挙する,
#     2: 失敗記録を空にしてから各テストを実行し、PASS・FAILを表示する,
#     3: 成功・失敗の件数を表示し、失敗があれば終了コード1で終わる
#   ]
#   引数: []
#   戻り値: [なし。quitで終了する]
# }
func _initialize() -> void:
	var passed: int = 0
	var failed: int = 0
	for suite_script in SUITES:
		var suite = suite_script.new()
		var suite_name: String = suite_script.resource_path.get_file()
		for info in suite.get_method_list():
			var method_name: String = info["name"]
			if not method_name.begins_with("test_"):
				continue
			suite.failures.clear()
			suite.call(method_name)
			if suite.failures.is_empty():
				passed += 1
				print("PASS %s::%s" % [suite_name, method_name])
			else:
				failed += 1
				print("FAIL %s::%s" % [suite_name, method_name])
				for message in suite.failures:
					print("  - %s" % message)
	print("結果: 成功 %d 件、失敗 %d 件" % [passed, failed])
	quit(1 if failed > 0 else 0)
