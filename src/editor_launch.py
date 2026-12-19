"""LaunchMixin を持つ、PixelEditor の一部（起動引数での起動、「書き出して終了」、終了値と結果ファイルを受け持つ）。"""

from pathlib import Path

import launch_args as launch
from launch_args import LaunchArgsError


# {
#   責務: [起動引数で起動したときの作品の読込・書き出して終了・閉じる操作の終了値と結果ファイルを受け持つ]
#   フィールド: [
#     launch_args: 解析済みの起動引数。引数なしの起動ではNone
#     launch_exit_code: mainloop終了後にmainが返す終了値
#     launch_export_error: 書き出しに失敗した理由（空なら失敗なし）
#   ]
#   補足: [引数なしの起動では、どのメソッドも従来の動作のまま]
# }
class LaunchMixin:
    launch_args = None
    launch_exit_code = 0
    launch_export_error = ""

    # {
    #   責務: [launch_export_name: 「書き出して終了」の項目に付ける書き出し先のファイル名を返す]
    #   処理: [起動引数に--exportがあればそのファイル名、無ければNone]
    #   引数: []
    #   戻り値: [ファイル名またはNone（Noneなら項目を出さない）]
    # }
    def launch_export_name(self):
        args = self.launch_args
        if args is None or not args.export_path:
            return None
        return Path(args.export_path).name

    # {
    #   責務: [apply_launch_args: --openの対象を作品として読み込み、表示へ反映する]
    #   処理: [
    #     1: 起動引数を保持する（閉じたときの既定は終了値3）
    #     2: 既存の読込・画像取込の経路で作品を作り、履歴を空にして表示を更新する
    #   ]
    #   引数: [args: 解析済みのLaunchArgs]
    #   戻り値: [なし。読めない場合はLaunchArgsErrorを送出し、画面は作らない側で終了値2にする]
    # }
    def apply_launch_args(self, args):
        backend = launch.load_launch_backend(args, self.pixel_budget())
        self.launch_args = args
        self.launch_exit_code = launch.EXIT_CANCELLED
        self.backend = backend
        if args.open_path.lower().endswith(launch.PROJECT_SUFFIX):
            self.current_path = str(args.open_path)
        self.num_pixels_x, self.num_pixels_y = backend.resolution
        self.selected_cell = None
        self.history.clear()
        self.future.clear()
        self.refresh_layer_list()
        self.update_canvas_size()
        self.mark_saved()

    # {
    #   責務: [write_launch_result: --resultがあれば結果ファイルを書く]
    #   処理: [指定が無ければ何もせず、あれば一時ファイル経由で書く]
    #   引数: [status: exported・error・cancelled, output: 書き出し先, width・height: 書き出した大きさ, message: errorの理由]
    #   戻り値: [なし。書けなければOSErrorを送出する]
    # }
    def write_launch_result(self, status, **fields):
        path = self.launch_args.result_path
        if path:
            launch.write_result_file(path, status, **fields)

    # {
    #   責務: [export_and_exit: PNGを書き出し、結果ファイルを書き、終了値0で終了する]
    #   処理: [
    #     1: 書き出し先を一時ファイル経由で書き出す（既存で--overwriteなしなら拒否）
    #     2: 結果ファイルexportedを書き、終了値0でウィンドウを閉じる
    #     3: 失敗したら終了せず画面にエラーを出し、理由を覚える（閉じると終了値2）
    #   ]
    #   引数: []
    #   戻り値: [なし]
    # }
    def export_and_exit(self):
        args = self.launch_args
        if args is None or not args.export_path:
            return
        try:
            width, height = launch.export_png_atomic(
                self.commands, args.export_path, args.export_size, args.overwrite
            )
            self.write_launch_result(
                "exported", output=args.export_path, width=width, height=height
            )
        except (OSError, ValueError, LaunchArgsError) as error:
            self.launch_export_error = str(error)
            self.report_error(error)
            return
        self.launch_exit_code = launch.EXIT_EXPORTED
        self.master.destroy()

    # {
    #   責務: [on_close: 閉じる操作を終了値と結果ファイルへ対応させる（引数なしの起動は従来どおり）]
    #   処理: [
    #     1: 引数なしの起動は既存の確認と終了だけを行う
    #     2: 未保存なら既存の確認を出し、続行しないなら閉じない
    #     3: 書き出しの失敗が残っていれば終了値2とerror、無ければ終了値3とcancelled
    #   ]
    #   引数: []
    #   戻り値: [なし]
    # }
    def on_close(self):
        if self.launch_args is None:
            return super().on_close()
        if not self.confirm_discard("終了"):
            return
        try:
            if self.launch_export_error:
                self.launch_exit_code = launch.EXIT_ERROR
                self.write_launch_result("error", message=self.launch_export_error)
            else:
                self.launch_exit_code = launch.EXIT_CANCELLED
                self.write_launch_result("cancelled")
        except OSError as error:
            self.launch_exit_code = launch.EXIT_ERROR
            self.launch_export_error = str(error)
        self.master.destroy()
