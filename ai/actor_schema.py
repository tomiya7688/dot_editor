"""Actor の入力スキーマと行動スキーマ（構造化コマンド列）の純粋な検証。

画像・パス・base64・画素・視覚トークンを含まない入力だけを受理し、
許可コマンド（allowlist）と引数形式に合わない行動は実行前に拒否する。
このモジュールはファイル・ネットワーク・プロセスに触れない。
"""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass
from typing import Any

# スキーマ版。版が変わったとき既存ログを黙って再解釈しないよう、完全一致で検査する。
ACTOR_INPUT_SCHEMA_VERSION = 1
ACTION_PROGRAM_SCHEMA_VERSION = 1
# 許可リストの版。本体CLIのコマンド表が変わったら更新する。
ALLOWLIST_VERSION = "1"
# 暫定の解像度範囲。本体カタログ（#66）の確定値に合わせて差し替える。
DEFAULT_CANVAS_SIZE = 64
MAX_CANVAS_SIZE = 256
MAX_OPS = 500
MAX_PROMPT_CHARS = 2000
MAX_HISTORY_ITEMS = 200
MAX_HISTORY_CHARS = 300
MAX_NAME_CHARS = 64
MAX_STAGE_BUDGET_ACTIONS = 500
MAX_STAGE_BUDGET_EVALUATIONS = 16
MAX_EXIT_CODE = 255

ALLOWED_MODES = frozenset({"pixel64", "highres"})
REQUIRED_INPUT_KEYS = frozenset(
    {
        "schema_version",
        "prompt",
        "mode",
        "allowed_commands_version",
        "stage",
        "stage_budget",
        "own_command_history",
        "runner_feedback",
        "reward_feedback",
    }
)
REWARD_KEYS = frozenset({"overall", "shape", "text_match"})

# 画像・パス・画素・視覚情報を表すキー。階層に関わらず拒否する。
FORBIDDEN_KEYS = frozenset(
    {
        "image",
        "images",
        "image_path",
        "reference_image",
        "generated_image",
        "png",
        "jpg",
        "bytes",
        "base64",
        "url",
        "path",
        "paths",
        "file",
        "pixels",
        "pixel_list",
        "rgb",
        "rgba",
        "token",
        "tokens",
        "visual_token",
        "embedding",
        "latent",
        "thumbnail",
        "handle",
    }
)
COLOR_PATTERN = re.compile(r"#[0-9A-Fa-f]{6}")
BLOB_PATTERN = re.compile(r"[A-Za-z0-9+/]{100,}={0,2}")
PAYLOAD_PATTERN = re.compile(
    r"(?i)(data:|https?://|file://|\.(png|jpe?g|webp|bmp|gif|tiff?)\b|(^|\s)(~/|/\S|[A-Za-z]:[\\/]))"
)


# {
#   責務: [ActorSchemaError: スキーマ違反を実行前に通知する例外を表す]
#   フィールド: [なし。メッセージに違反箇所と理由を含める]
# }
class ActorSchemaError(ValueError):
    """スキーマ違反を表す例外。"""


# {
#   責務: [CommandSpec: 許可コマンド1件の CLI 経路と引数形式を保持する]
#   フィールド: [
#     cli: 本体 CLI のコマンド経路の組
#     required: 必須引数名と値の種類の対応
#     optional: 任意引数名と値の種類の対応
#   ]
# }
@dataclass(frozen=True)
class CommandSpec:
    """許可コマンド1件の定義。"""

    cli: tuple[str, ...]
    required: dict[str, str]
    optional: dict[str, str]


# 設計書6節の12件。読み取り・画像取り込み・準備/保存系は含めない。
ALLOWED_COMMANDS: dict[str, CommandSpec] = {
    "canvas.resolution.set": CommandSpec(
        ("canvas", "resolution", "set"),
        {"width": "resolution", "height": "resolution"},
        {"discard_detail": "flag"},
    ),
    "pixel.paint": CommandSpec(
        ("pixel", "paint"),
        {"x": "x", "y": "y", "color": "color"},
        {"child": "child", "discard_detail": "flag"},
    ),
    "pixel.erase": CommandSpec(
        ("pixel", "erase"),
        {"x": "x", "y": "y"},
        {"child": "child", "discard_detail": "flag"},
    ),
    "pixel.fill": CommandSpec(
        ("pixel", "fill"),
        {"x": "x", "y": "y", "color": "color"},
        {"discard_detail": "flag"},
    ),
    "detail.split": CommandSpec(("detail", "split"), {"x": "x", "y": "y"}, {}),
    "detail.split_region": CommandSpec(
        ("detail", "split-region"),
        {"x": "x", "y": "y", "width": "span", "height": "span"},
        {},
    ),
    "detail.discard": CommandSpec(("detail", "discard"), {"x": "x", "y": "y"}, {}),
    "layer.add": CommandSpec(("layer", "add"), {"name": "name"}, {}),
    "layer.select": CommandSpec(("layer", "select"), {"name": "name"}, {}),
    "layer.move": CommandSpec(("layer", "move"), {"direction": "direction"}, {"layer": "name"}),
    "layer.visibility": CommandSpec(("layer", "visibility"), {"state": "state"}, {"layer": "name"}),
    "layer.rename": CommandSpec(("layer", "rename"), {"new_name": "name"}, {"layer": "name"}),
}


# {
#   責務: [allowed_command_names: 許可コマンドの名前集合を返す]
#   処理: [
#     1: 許可リストのキーを集合にまとめる
#   ]
#   引数: [なし]
#   戻り値: [許可コマンド名の不変集合]
# }
def allowed_command_names() -> frozenset[str]:
    """許可コマンド名の集合を返す。"""
    return frozenset(ALLOWED_COMMANDS)


# {
#   責務: [cli_path_of: 許可コマンドに対応する本体 CLI の経路を返す]
#   処理: [
#     1: 許可リストから経路を取り出す
#   ]
#   引数: [
#     name: 許可コマンド名
#   ]
#   戻り値: [CLI のコマンド経路の組。未許可の名前は ActorSchemaError]
# }
def cli_path_of(name: str) -> tuple[str, ...]:
    """許可コマンドの CLI 経路を返す。"""
    if name not in ALLOWED_COMMANDS:
        raise ActorSchemaError(f"許可されていないコマンド: {name!r}")
    return ALLOWED_COMMANDS[name].cli


# {
#   責務: [_fail: 違反箇所を含むエラーを送出する]
#   処理: [
#     1: 箇所と理由を結合したメッセージで例外を作る
#     2: 例外を送出する
#   ]
#   引数: [
#     path: 違反した値の位置
#     message: 違反の理由
#   ]
#   戻り値: [なし。常に例外を送出する]
# }
def _fail(path: str, message: str) -> None:
    """違反を例外として送出する。"""
    raise ActorSchemaError(f"{path}: {message}")


# {
#   責務: [_looks_like_payload: 文字列が画像・パス・URL・base64 らしいかを判定する]
#   処理: [
#     1: 画像拡張子・URL・data URI・絶対パス・チルダ始まりを検出する
#     2: 長い base64 らしい連続文字を検出する
#   ]
#   引数: [
#     text: 検査する文字列
#   ]
#   戻り値: [該当すれば True、そうでなければ False]
# }
def _looks_like_payload(text: str) -> bool:
    """文字列に画像や外部資源の参照らしい内容があるかを返す。"""
    return PAYLOAD_PATTERN.search(text) is not None or BLOB_PATTERN.search(text) is not None


# {
#   責務: [_reject_payload: 値の中の禁止キーと画像らしい文字列を再帰的に拒否する]
#   処理: [
#     1: 辞書のキーが禁止キーでないかを検査する
#     2: 文字列が画像・パス・base64 らしくないかを検査する
#     3: 辞書と配列の中身へ再帰する
#   ]
#   引数: [
#     value: 検査する値
#     path: 値の位置
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _reject_payload(value: Any, path: str) -> None:
    """禁止キーと画像らしい文字列を含まないことを確かめる。"""
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in FORBIDDEN_KEYS:
                _fail(path, f"禁止されたキー（画像・パス・画素など）: {key!r}")
            _reject_payload(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_payload(child, f"{path}[{index}]")
    elif isinstance(value, str):
        if _looks_like_payload(value):
            _fail(path, "画像・パス・URL・base64 らしい文字列は禁止")


# {
#   責務: [_require_keys: 辞書のキーが宣言と完全に一致するかを検査する]
#   処理: [
#     1: 値が辞書であることを確かめる
#     2: 不足と余分なキーを検出する
#   ]
#   引数: [
#     value: 検査する値
#     path: 値の位置
#     required: 必須キーの集合
#     optional: 任意キーの集合
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _require_keys(
    value: Any, path: str, required: frozenset | set, optional: frozenset | set = frozenset()
) -> None:
    """辞書のキーが必須と任意の範囲に収まるかを検査する。"""
    if not isinstance(value, dict):
        _fail(path, "オブジェクトではない")
    missing = set(required) - set(value)
    if missing:
        _fail(path, f"必須キーの欠落: {sorted(missing)}")
    extra = set(value) - set(required) - set(optional)
    if extra:
        _fail(path, f"宣言されていないキー: {sorted(extra)}")


# {
#   責務: [_check_int: 整数値が型と範囲を満たすかを検査する]
#   処理: [
#     1: bool を除いた整数型であることを確かめる
#     2: 下限と上限の範囲に収まるかを確かめる
#   ]
#   引数: [
#     value: 検査する値
#     path: 値の位置
#     low: 下限（含む）
#     high: 上限（含む）
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _check_int(value: Any, path: str, low: int, high: int) -> None:
    """整数の型と範囲を検査する。"""
    if type(value) is not int:
        _fail(path, "整数ではない（bool・小数・文字列は不可）")
    if not low <= value <= high:
        _fail(path, f"範囲外（{low}〜{high}）: {value}")


# {
#   責務: [_check_str: 文字列の型と長さを検査する]
#   処理: [
#     1: 文字列型であることを確かめる
#     2: 文字数が下限と上限の範囲に収まるかを確かめる
#   ]
#   引数: [
#     value: 検査する値
#     path: 値の位置
#     low: 最小文字数
#     high: 最大文字数
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _check_str(value: Any, path: str, low: int, high: int) -> None:
    """文字列の型と長さを検査する。"""
    if not isinstance(value, str):
        _fail(path, "文字列ではない")
    if not low <= len(value) <= high:
        _fail(path, f"文字数が範囲外（{low}〜{high}）")


# {
#   責務: [_check_unit_float: 0以上1以下の有限な数値を検査する]
#   処理: [
#     1: bool を除いた数値であることを確かめる
#     2: 有限かつ 0 から 1 の範囲かを確かめる
#   ]
#   引数: [
#     value: 検査する値
#     path: 値の位置
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _check_unit_float(value: Any, path: str) -> None:
    """0 以上 1 以下の数値を検査する。"""
    if type(value) not in (int, float):
        _fail(path, "数値ではない")
    if not math.isfinite(value) or not 0 <= value <= 1:
        _fail(path, f"範囲外（0〜1）: {value}")


# {
#   責務: [_check_stage_budget: 段階予算の辞書を検査する]
#   処理: [
#     1: キーが宣言と一致するかを確かめる
#     2: 行動数と評価数が上限内かを確かめる
#   ]
#   引数: [
#     budget: 段階予算の値
#     path: 値の位置
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _check_stage_budget(budget: Any, path: str) -> None:
    """段階予算の形と上限を検査する。"""
    _require_keys(budget, path, frozenset({"max_actions", "max_evaluations"}))
    _check_int(budget["max_actions"], f"{path}.max_actions", 1, MAX_STAGE_BUDGET_ACTIONS)
    _check_int(
        budget["max_evaluations"], f"{path}.max_evaluations", 0, MAX_STAGE_BUDGET_EVALUATIONS
    )


# {
#   責務: [_check_feedback: 実行結果と報酬の任意フィードバックを検査する]
#   処理: [
#     1: null の場合は未実行として受理する
#     2: 実行結果は成否と終了コードの形を検査する
#     3: 報酬は数値キーの形と 0 から 1 の範囲を検査する
#   ]
#   引数: [
#     runner: 実行結果の値（null 可）
#     reward: 報酬の値（null 可）
#     path: 値の位置
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _check_feedback(runner: Any, reward: Any, path: str) -> None:
    """実行結果と報酬の任意フィードバックを検査する。"""
    if runner is not None:
        _require_keys(runner, f"{path}.runner_feedback", frozenset({"ok", "exit_code"}))
        if type(runner["ok"]) is not bool:
            _fail(f"{path}.runner_feedback.ok", "真偽値ではない")
        _check_int(runner["exit_code"], f"{path}.runner_feedback.exit_code", 0, MAX_EXIT_CODE)
    if reward is not None:
        _require_keys(reward, f"{path}.reward_feedback", REWARD_KEYS)
        for key in sorted(REWARD_KEYS):
            _check_unit_float(reward[key], f"{path}.reward_feedback.{key}")


# {
#   責務: [validate_actor_input: Actor 入力が画像を含まず宣言どおりかを検査する]
#   処理: [
#     1: 禁止キーと画像らしい文字列を拒否する
#     2: キーと各値の型・範囲を検査する
#     3: 検証を通った入力の複製を返す
#   ]
#   引数: [
#     source: Actor 入力の辞書
#   ]
#   戻り値: [検証済み入力の独立した辞書。違反は ActorSchemaError]
# }
def validate_actor_input(source: Any) -> dict:
    """Actor 入力を検証し、独立した複製を返す。"""
    _reject_payload(source, "input")
    _require_keys(source, "input", REQUIRED_INPUT_KEYS)
    _check_int(
        source["schema_version"],
        "input.schema_version",
        ACTOR_INPUT_SCHEMA_VERSION,
        ACTOR_INPUT_SCHEMA_VERSION,
    )
    _check_str(source["prompt"], "input.prompt", 1, MAX_PROMPT_CHARS)
    # 集合の所属判定は hashable な値だけで行う。list や dict は TypeError になるため先に型を検査する。
    if not isinstance(source["mode"], str):
        _fail("input.mode", "文字列ではない")
    if source["mode"] not in ALLOWED_MODES:
        _fail("input.mode", f"未対応のモード: {source['mode']!r}")
    _check_str(source["allowed_commands_version"], "input.allowed_commands_version", 1, 64)
    _check_str(source["stage"], "input.stage", 1, 64)
    _check_stage_budget(source["stage_budget"], "input.stage_budget")
    history = source["own_command_history"]
    if not isinstance(history, list) or len(history) > MAX_HISTORY_ITEMS:
        _fail("input.own_command_history", f"配列ではない、または{MAX_HISTORY_ITEMS}件を超える")
    for index, item in enumerate(history):
        _check_str(item, f"input.own_command_history[{index}]", 1, MAX_HISTORY_CHARS)
    _check_feedback(source["runner_feedback"], source["reward_feedback"], "input")
    return copy.deepcopy(source)


# {
#   責務: [_check_name: レイヤー名がパスやフラグに見えない文字列かを検査する]
#   処理: [
#     1: 文字列の長さを確かめる
#     2: 制御文字・先頭のハイフン・パス区切り・親ディレクトリ表記を拒否する
#   ]
#   引数: [
#     value: 検査する値
#     path: 値の位置
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _check_name(value: Any, path: str) -> None:
    """レイヤー名の形式を検査する。"""
    _check_str(value, path, 1, MAX_NAME_CHARS)
    if any(ord(ch) < 32 for ch in value):
        _fail(path, "制御文字を含む")
    if value.startswith("-") or "/" in value or "\\" in value or ".." in value:
        _fail(path, "フラグ・パス区切り・親ディレクトリ表記は禁止")


# {
#   責務: [_check_child: 子セル指定が二要素の0か1かを検査する]
#   処理: [
#     1: 配列で長さが2であることを確かめる
#     2: 各要素が bool ではない 0 か 1 かを確かめる
#   ]
#   引数: [
#     value: 検査する値
#     path: 値の位置
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _check_child(value: Any, path: str) -> None:
    """子セル指定を検査する。"""
    if not isinstance(value, list) or len(value) != 2:
        _fail(path, "長さ2の配列ではない")
    for index, item in enumerate(value):
        _check_int(item, f"{path}[{index}]", 0, 1)


# {
#   責務: [_check_arg: 1つの引数値を種類に応じて検査する]
#   処理: [
#     1: 種類ごとの型と範囲を選ぶ
#     2: 座標は現在のキャンバス範囲で判定する
#   ]
#   引数: [
#     kind: 引数の種類名
#     value: 検査する値
#     path: 値の位置
#     canvas: 現在のキャンバス寸法の辞書（w と h）
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _check_arg(kind: str, value: Any, path: str, canvas: dict) -> None:
    """引数の種類に応じた検査を行う。"""
    if kind == "x":
        _check_int(value, path, 0, canvas["w"] - 1)
    elif kind == "y":
        _check_int(value, path, 0, canvas["h"] - 1)
    elif kind in ("resolution", "span"):
        _check_int(value, path, 1, MAX_CANVAS_SIZE)
    elif kind == "color":
        if not isinstance(value, str) or COLOR_PATTERN.fullmatch(value) is None:
            _fail(path, "色は #RRGGBB の形式だけ受理")
    elif kind == "name":
        _check_name(value, path)
    elif kind == "direction":
        if value not in ("up", "down"):
            _fail(path, f"未対応の方向: {value!r}")
    elif kind == "state":
        if value not in ("on", "off"):
            _fail(path, f"未対応の状態: {value!r}")
    elif kind == "child":
        _check_child(value, path)
    elif kind == "flag":
        if value is not True:
            _fail(path, "フラグは true だけ受理")
    else:
        _fail(path, f"内部エラー: 未知の引数種類 {kind!r}")


# {
#   責務: [_validate_op: 1件の操作をallowlistと引数形式に照らして検査する]
#   処理: [
#     1: 操作の形と cmd が文字列で許可リストにあるかを確かめる
#     2: 引数の必須・任意・余分を検査し、各値を種類ごとに検査する
#     3: キャンバス解像度の変更を後続の範囲判定に反映する
#     4: 矩形の分割領域がキャンバス内に収まるかを確かめる
#   ]
#   引数: [
#     op: 操作の辞書
#     path: 操作の位置
#     canvas: 現在のキャンバス寸法の辞書（w と h）。更新される
#   ]
#   戻り値: [なし。違反があれば ActorSchemaError]
# }
def _validate_op(op: Any, path: str, canvas: dict) -> None:
    """1件の操作を検査する。"""
    _require_keys(op, path, frozenset({"cmd", "args"}))
    cmd = op["cmd"]
    # list や dict は所属判定で TypeError になるため、先に型を検査する。
    if not isinstance(cmd, str):
        _fail(f"{path}.cmd", "文字列ではない")
    if cmd not in ALLOWED_COMMANDS:
        _fail(f"{path}.cmd", f"許可されていないコマンド: {cmd!r}")
    spec = ALLOWED_COMMANDS[cmd]
    args_path = f"{path}.args"
    _require_keys(op["args"], args_path, frozenset(spec.required), frozenset(spec.optional))
    args = op["args"]
    for key, kind in {**spec.required, **spec.optional}.items():
        if key in args:
            _check_arg(kind, args[key], f"{args_path}.{key}", canvas)
    if cmd == "canvas.resolution.set":
        canvas["w"] = args["width"]
        canvas["h"] = args["height"]
    if cmd == "detail.split_region":
        if args["x"] + args["width"] > canvas["w"] or args["y"] + args["height"] > canvas["h"]:
            _fail(args_path, "分割領域がキャンバス外に出る")


# {
#   責務: [validate_action_program: 行動プログラム（構造化コマンド列）を実行前に検査する]
#   処理: [
#     1: 禁止キーと画像らしい文字列を拒否する
#     2: スキーマ版と操作数の上限を検査する
#     3: 操作を順に検査し、解像度変更を後続へ反映する
#     4: 検証を通ったプログラムの複製を返す
#   ]
#   引数: [
#     source: 行動プログラムの辞書
#     max_ops: 操作数の上限
#   ]
#   戻り値: [検証済みプログラムの独立した辞書。違反は ActorSchemaError]
# }
def validate_action_program(source: Any, max_ops: int = MAX_OPS) -> dict:
    """行動プログラムを検証し、独立した複製を返す。"""
    _reject_payload(source, "program")
    _require_keys(source, "program", frozenset({"schema_version", "ops"}))
    _check_int(
        source["schema_version"],
        "program.schema_version",
        ACTION_PROGRAM_SCHEMA_VERSION,
        ACTION_PROGRAM_SCHEMA_VERSION,
    )
    ops = source["ops"]
    if not isinstance(ops, list) or len(ops) > max_ops:
        _fail("program.ops", f"配列ではない、または{max_ops}件を超える")
    canvas = {"w": DEFAULT_CANVAS_SIZE, "h": DEFAULT_CANVAS_SIZE}
    for index, op in enumerate(ops):
        _validate_op(op, f"program.ops[{index}]", canvas)
    return copy.deepcopy(source)
