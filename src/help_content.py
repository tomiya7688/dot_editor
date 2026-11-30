"""Offline help text for the GUI (Tk-free, read-only, built from this package's own definitions)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


# {
#   責務: [basic_text: 基本操作の案内文を作る]
#   処理: [新規・描画・レイヤー・保存・PNG出力の流れを短く書く]
#   引数: []
#   戻り値: [表示用の文章]
# }
def basic_text() -> str:
    return (
        "基本操作\n\n"
        "1. 色を選びます（右のパレット、または「色 (C)」メニュー）。\n"
        "2. ブラシで、キャンバスをクリックまたはドラッグして塗ります。"
        "消しゴム・スポイト・塗りつぶしは「描画 (T)」メニューか右のボタンで選びます。\n"
        "3. 「レイヤー (L)」で層を足したり、表示・非表示や順序を変えたりできます。\n"
        "4. 「ファイル (F)」の「プロジェクトを保存」で作品を保存し、「PNGを保存」で画像に書き出します。\n"
        "5. 間違えたら Ctrl+Z で元に戻し、Ctrl+Y でやり直します。\n\n"
        "解像度を変えても、描いた細部は既定で保持されます。"
        "細部を捨てたいときだけ「表示 (V)」の「細部を破棄」を選びます。\n"
        "「作品をリセット」は確認のあと、全レイヤーと履歴を消します。元に戻せません。\n"
    )


# {
#   責務: [keyboard_text: キーボード操作の案内文を、キー割当表から作る]
#   処理: [割当表の各行を「キー: 動作」に並べ、メニューの開き方を添える]
#   引数: [bindings: (キー, 動作)の並び]
#   戻り値: [表示用の文章]
# }
def keyboard_text(bindings: tuple[tuple[str, str], ...]) -> str:
    lines = ["キーボード操作", ""]
    lines += [f"{key}: {action}" for key, action in bindings]
    lines += [
        "",
        "メニューは Alt を押してから、表示中の括弧付き英字（例: Alt→T で描画）で開きます。",
        "メニューの中は上下左右、Enterで実行、Escで戻ります。",
    ]
    return "\n".join(lines) + "\n"


# {
#   責務: [commands_text: コマンド行ツールの一覧を、カタログから読みやすい文章にする]
#   処理: [
#     1: 実装の種類と版を先頭に書く
#     2: 各コマンドの説明・書式・オプションの説明・副作用を並べる
#   ]
#   引数: [catalog: schema v1のカタログ]
#   戻り値: [表示用の文章]
# }
def commands_text(catalog: dict[str, Any]) -> str:
    lines = [
        "CLIコマンド表",
        f"実装: {catalog['cli_implementation']}　版: {catalog['cli_version']}　"
        f"入口: {catalog['entrypoint']}",
        "",
    ]
    for command in catalog["commands"]:
        lines += [
            f"■ {' '.join(command['path'])} — {command['summary_ja']}",
            f"  書式: {command['usage']}",
        ]
        for option in command["options"]:
            need = "（必須）" if option["required"] else ""
            lines.append(f"    {option['name']}{need}: {option['description_ja']}")
        if command["side_effects"]:
            lines.append("  副作用: " + "、".join(command["side_effects"]))
        for example in command["examples"]:
            lines.append("  例: " + " ".join(example["argv"]))
        lines.append("")
    return "\n".join(lines)


# コマンドの効果の種類を、利用者向けの日本語カテゴリへ対応づける。
EFFECT_CATEGORY_JA = {
    "create": "作る",
    "interactive": "編集",
    "edit": "編集",
    "read": "読む",
    "export": "書き出す",
}
ALL_CATEGORY = "すべて"
# カタログの副作用IDを日本語で説明する。未知のIDは書き換えずそのまま表示する。
SIDE_EFFECT_JA = {
    "creates_project": "新しいプロジェクトファイルを作る",
    "writes_project": "プロジェクトファイルを書き換える",
    "discards_detail": "細部（分割したセルの内容）を捨てることがある",
    "writes_output": "出力ファイル（PNG）を書き出す",
    "interactive_session": "終了するまで入力を待ち続ける",
}


# {
#   責務: [command_category: コマンド1件の日本語カテゴリを返す]
#   処理: [効果の種類を対応表で引き、未知なら「その他」にする]
#   引数: [command: カタログのコマンド1件]
#   戻り値: [日本語カテゴリ名]
# }
def command_category(command: dict[str, Any]) -> str:
    return EFFECT_CATEGORY_JA.get(command.get("effect", ""), "その他")


# {
#   責務: [help_categories: 選択できるカテゴリを「すべて」から順に返す]
#   処理: [「すべて」の後に、カタログに実在するカテゴリを定義順・重複なしで並べる]
#   引数: [catalog: schema v1のカタログ]
#   戻り値: [カテゴリ名のリスト]
# }
def help_categories(catalog: dict[str, Any]) -> list[str]:
    categories = [ALL_CATEGORY]
    for command in catalog["commands"]:
        name = command_category(command)
        if name not in categories:
            categories.append(name)
    return categories


# {
#   責務: [command_search_text: 検索対象にするコマンドの文字列を1つにまとめる]
#   処理: [名前・説明・書式・引数名と説明・副作用（日本語とID）・使用例を小文字で連結する]
#   引数: [command: カタログのコマンド1件]
#   戻り値: [検索用の小文字文字列]
# }
def command_search_text(command: dict[str, Any]) -> str:
    parts = [
        " ".join(command["path"]),
        command["summary_ja"],
        command.get("summary", ""),
        command["usage"],
    ]
    for option in command["options"]:
        parts += [option["name"], option["description_ja"]]
    for effect in command["side_effects"]:
        parts += [effect, SIDE_EFFECT_JA.get(effect, "")]
    for example in command["examples"]:
        parts += [" ".join(example["argv"]), example.get("description_ja", "")]
    return " ".join(parts).lower()


# {
#   責務: [search_commands: カテゴリとキーワードでコマンドを絞り込む]
#   処理: [
#     1: カテゴリが「すべて」以外なら同じカテゴリのコマンドだけ残す
#     2: 空白で分けたキーワードをすべて含むコマンドだけ残す（大文字小文字は区別しない）
#   ]
#   引数: [catalog: schema v1のカタログ, query: 検索語（空なら絞らない）, category: カテゴリ名]
#   戻り値: [条件に合うコマンドのリスト（定義順）]
# }
def search_commands(
    catalog: dict[str, Any], query: str = "", category: str = ALL_CATEGORY
) -> list[dict[str, Any]]:
    terms = query.lower().split()
    found = []
    for command in catalog["commands"]:
        if category != ALL_CATEGORY and command_category(command) != category:
            continue
        text = command_search_text(command)
        if all(term in text for term in terms):
            found.append(command)
    return found


# {
#   責務: [command_list_label: 結果一覧に出す1行を作る]
#   処理: [コマンド名と日本語の要約をつなぐ]
#   引数: [command: カタログのコマンド1件]
#   戻り値: [一覧用の1行]
# }
def command_list_label(command: dict[str, Any]) -> str:
    return f"{' '.join(command['path'])} — {command['summary_ja']}"


# {
#   責務: [command_detail_text: コマンド1件の詳細文を作る]
#   処理: [書式・引数・副作用・使用例を、副作用は日本語の説明つきで並べる]
#   引数: [command: カタログのコマンド1件]
#   戻り値: [表示用の詳細文]
# }
def command_detail_text(command: dict[str, Any]) -> str:
    lines = [
        f"{' '.join(command['path'])} — {command['summary_ja']}",
        f"カテゴリ: {command_category(command)}",
        "",
        "書式:",
        f"  {command['usage']}",
        "",
        "引数:",
    ]
    if command["options"]:
        for option in command["options"]:
            need = "（必須）" if option["required"] else ""
            lines.append(f"  {option['name']}{need}: {option['description_ja']}")
    else:
        lines.append("  なし")
    lines += ["", "副作用:"]
    if command["side_effects"]:
        for effect in command["side_effects"]:
            lines.append(f"  {SIDE_EFFECT_JA.get(effect, effect)}")
    else:
        lines.append("  なし（プロジェクトを変更しません）")
    lines += ["", "使用例:"]
    for example in command["examples"]:
        lines.append("  " + " ".join(example["argv"]))
        if example.get("description_ja"):
            lines.append(f"    {example['description_ja']}")
    return "\n".join(lines) + "\n"


# {
#   責務: [about_text: バージョン情報の文章を作る]
#   処理: [版・実装・Pythonの版を書く。署名や作者名は含めない]
#   引数: [version: 版の文字列]
#   戻り値: [表示用の文章]
# }
def about_text(version: str) -> str:
    return (
        "Hyper Dot Editor\n"
        f"版: {version}\n"
        f"実行環境: Python {sys.version_info.major}.{sys.version_info.minor}\n"
        "このヘルプは、この版に含まれる定義から作っています。ネットワークには接続しません。\n"
    )


# {
#   責務: [catalog_mismatch: 同梱のカタログが、実際に動くCLIの定義と食い違う理由を返す]
#   処理: [
#     1: 形（辞書・コマンド一覧）と schema_version・cli_implementation・cli_version を照合する
#     2: コマンド名の集合と並び、各コマンドのオプション名の集合を照合する
#     3: 食い違いがなければ空文字を返す
#   ]
#   引数: [bundled: 同梱ファイルから読んだ値, live: このCLI自身の定義から作ったカタログ]
#   戻り値: [日本語の理由。一致なら空文字]
# }
def catalog_mismatch(bundled: Any, live: dict[str, Any]) -> str:
    if not isinstance(bundled, dict) or not isinstance(bundled.get("commands"), list):
        return "コマンド表の形式が正しくありません"
    if bundled.get("schema_version") != live["schema_version"]:
        return f"コマンド表の形式の版（{bundled.get('schema_version')}）に対応していません"
    if bundled.get("cli_implementation") != live["cli_implementation"]:
        return f"別の実装（{bundled.get('cli_implementation')}）のコマンド表です"
    if bundled.get("cli_version") != live["cli_version"]:
        return (
            f"CLIの版が一致しません（表: {bundled.get('cli_version')}、"
            f"このCLI: {live['cli_version']}）"
        )
    try:
        bundled_names = [command["id"] for command in bundled["commands"]]
        live_names = [command["id"] for command in live["commands"]]
        if bundled_names != live_names:
            return f"コマンドの一覧がこのCLIと一致しません（差: {sorted(set(bundled_names) ^ set(live_names))}）"
        for mine, theirs in zip(bundled["commands"], live["commands"]):
            have = {option["name"] for option in mine["options"]}
            want = {option["name"] for option in theirs["options"]}
            if have != want:
                return (
                    f"コマンド {mine['id']} のオプションが一致しません（差: {sorted(have ^ want)}）"
                )
    except (KeyError, TypeError):
        return "コマンド表の項目が壊れています"
    return ""


# {
#   責務: [load_catalog: 同梱のCLIコマンド表を読み、このCLIと照合して返す]
#   処理: [
#     1: パッケージ同梱の commands.json だけを読む（作業フォルダやネットワークは見ない）
#     2: ソースから直接実行していて同梱ファイルが無い時だけ、このCLI自身の定義から作る
#     3: 欠落・破損・別版・別実装・未知の形式・コマンド不一致は理由を付けて拒否する
#   ]
#   引数: []
#   戻り値: [カタログと理由の組。成功時の理由は空、失敗時のカタログはNone]
# }
def load_catalog() -> tuple[dict[str, Any] | None, str]:
    # {
    #   責務: [refuse: 表示できない理由を、拒否結果の形にする]
    #   処理: [理由と代わりの確認方法を日本語の文章にする]
    #   引数: [reason: 拒否の理由]
    #   戻り値: [(None, 表示用の文章)]
    # }
    def refuse(reason: str) -> tuple[None, str]:
        return None, (
            "この版のヘルプを表示できません。"
            + chr(10)
            + f"理由: {reason}"
            + chr(10)
            + "コマンドラインから `DotEditorCLI.exe --help` で一覧を確認してください。"
            + chr(10)
        )

    try:
        from command_catalog import build_catalog
        from hyper_dot_editor_help import read_text

        live = build_catalog()
    except (ImportError, SystemExit) as error:
        return refuse(str(error))
    try:
        text = read_text("commands.json")
    except FileNotFoundError:
        if installed_package():
            return refuse("同梱のコマンド表（commands.json）が見つかりません")
        return live, ""
    except (OSError, UnicodeDecodeError) as error:
        return refuse(f"同梱のコマンド表を読めません（{error}）")
    try:
        bundled = json.loads(text)
    except ValueError:
        return refuse("同梱のコマンド表が壊れています（JSONとして読めません）")
    reason = catalog_mismatch(bundled, live)
    return (None, refuse(reason)[1]) if reason else (bundled, "")


# {
#   責務: [installed_package: このCLIがインストール済みパッケージとして動いているか返す]
#   処理: [ソースの隣にpyproject.tomlがあればソースからの実行、無ければインストール済みとみなす]
#   引数: []
#   戻り値: [インストール済みならTrue、ソースからの直接実行ならFalse]
# }
def installed_package() -> bool:
    return not (Path(__file__).resolve().parents[1] / "pyproject.toml").is_file()


# {
#   責務: [load_commands_text: この版のCLIの定義からコマンド表の文章を作る]
#   処理: [カタログを読み、作れなければ理由を文章にする]
#   引数: []
#   戻り値: [表示用の文章]
# }
def load_commands_text() -> str:
    catalog, error = load_catalog()
    return error if catalog is None else commands_text(catalog)
