"""HistoryMixin を持つ、PixelEditor の一部（取り消し・やり直しの履歴と、編集の確定・版番号・履歴の上限を受け持つ）。"""

from tkinter import messagebox


from pixel_layers import created_patch_bytes
from editor_definitions import HISTORY_LIMIT, HistorySnapshot


# {
#   責務: [取り消し・やり直しの履歴と、編集の確定・版番号・履歴の上限を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class HistoryMixin:
    # {
    #   責務: [_finish_edit: 成功した編集をUndo履歴へ確定し、画面を同期する]
    #   処理: [
    #     1: 編集前の参照を取り消し履歴へ確定する（件数と合計の上限を守る）
    #     2: 論理解像度、レイヤー一覧、表示キャンバスを再同期する
    #   ]
    #   引数: [before: 編集前の作品スナップショット（make_snapshotの結果）]
    #   戻り値: [なし。履歴と画面状態を更新する]
    # }
    def _finish_edit(self, before):
        self._commit_history(before)
        self.num_pixels_x, self.num_pixels_y = self.backend.resolution
        self.refresh_layer_list()
        self.update_canvas_size()
        self.refresh_title()

    # {
    #   責務: [perform_edit: 編集コマンドを実行し成功時だけ履歴へ記録する]
    #   処理: [
    #     1: 実行前スナップショットを取得する
    #     2: 編集エラーを通知して失敗として返す
    #     3: 状態が変わった場合に編集を確定する
    #     4: まとめ中に想定外の例外が出た場合は、まとめを終えて（成功済みの分は履歴へ確定）再送出する
    #   ]
    #   引数: [command: 呼び出す編集操作, args: 操作の位置引数, kwargs: 操作の名前付き引数]
    #   戻り値: [作品が変化した場合はTrue、それ以外はFalse]
    #   エラー: [ValueError・IndexError・KeyError・OSErrorは通知してFalse。それ以外はそのまま再送出する]
    # }
    def perform_edit(self, command, *args, **kwargs):
        if getattr(self, "transaction_before", None) is not None:
            try:
                changed = command(*args, **kwargs)
            except (ValueError, IndexError, KeyError, OSError) as error:
                self.report_error(error)
                return False
            except BaseException:
                self.end_edit_transaction()
                raise
            if changed:
                self.transaction_changed = True
                self.refresh_composite()
                self.update_canvas()
            return bool(changed)
        before = self.make_snapshot()
        try:
            changed = command(*args, **kwargs)
        except (ValueError, IndexError, KeyError, OSError) as error:
            self.report_error(error)
            return False
        if changed:
            self._finish_edit(before)
        return bool(changed)

    # {
    #   責務: [begin_edit_transaction: 複数の編集を1回の取り消しにまとめ始める]
    #   処理: [すでに開始していなければ、開始前の状態を保存して変更なしにする]
    #   引数: []
    #   戻り値: [なし]
    # }
    def begin_edit_transaction(self):
        if getattr(self, "transaction_before", None) is None:
            self.transaction_before = self.make_snapshot()
            self.transaction_changed = False

    # {
    #   責務: [end_edit_transaction: まとめた編集を、変更があれば1件の履歴にして終える]
    #   処理: [
    #     1: 開始していなければ何もしない
    #     2: 変更があれば開始前の状態を1件だけ履歴へ積み、やり直し履歴を消す
    #     3: 一覧と表示を現在の作品に合わせる
    #   ]
    #   引数: []
    #   戻り値: [なし。履歴と表示を更新する]
    # }
    def end_edit_transaction(self):
        before = getattr(self, "transaction_before", None)
        if before is None:
            return
        changed = self.transaction_changed
        self.transaction_before = None
        self.transaction_changed = False
        if changed:
            self._commit_history(before)
            self.num_pixels_x, self.num_pixels_y = self.backend.resolution
            self.refresh_layer_list()
            self.update_canvas_size()
            self.refresh_title()

    # {
    #   責務: [make_snapshot: 現在の作品の参照状態を、版番号つきの履歴の1件として取得する]
    #   処理: [
    #     1: バックエンドの参照状態（直列化しない）と論理解像度・版番号を組にする
    #     2: 大きさは編集後に決まるため、ここでは引数の値を入れる
    #   ]
    #   引数: [size: この履歴が使う大きさ（バイト）。編集前の取得では0、取り消し・やり直しの退避では履歴の大きさを渡す]
    #   戻り値: [HistorySnapshot（参照状態・横解像度・縦解像度・版番号・大きさ）]
    #   補足: [作品全体のJSON化をしないため、画素数に比例する直列化の時間はかからない]
    # }
    def make_snapshot(self, size=0):
        return HistorySnapshot(
            self.backend._state(),
            self.num_pixels_x,
            self.num_pixels_y,
            self.doc_version,
            size,
        )

    # {
    #   責務: [restore_snapshot: 履歴の1件から作品の参照状態を戻す]
    #   処理: [
    #     1: バックエンドの参照状態を戻す（上限設定は同じ作品に残す）
    #     2: 論理解像度と版番号を戻し、選択セルを解除して一覧と表示を更新する
    #   ]
    #   引数: [snapshot: 作品の参照状態・解像度・版番号を含む履歴の1件]
    #   戻り値: [なし。作品モデルとGUI表示を復元する]
    # }
    def restore_snapshot(self, snapshot):
        self.backend._restore(snapshot.state)
        self.num_pixels_x, self.num_pixels_y = snapshot.width, snapshot.height
        self.doc_version = snapshot.version
        self.selected_cell = None
        self.refresh_layer_list()
        self.update_canvas_size()

    # {
    #   責務: [_next_version: 新しい版番号を振る]
    #   処理: [版番号の採番を1つ進め、その値を返す（同じ番号を二度使わない）]
    #   引数: []
    #   戻り値: [新しい版番号]
    # }
    def _next_version(self):
        self.version_seq += 1
        return self.version_seq

    # {
    #   責務: [_mark_changed: 履歴に積まない作品の変化があったとき、現在の版番号を新しくする]
    #   処理: [新しい版番号を現在の版番号にする。保存時点と違う番号になるため未保存として扱われる]
    #   引数: []
    #   戻り値: [なし。版番号だけを更新する]
    # }
    def _mark_changed(self):
        self.doc_version = self._next_version()

    # {
    #   責務: [_history_total: 取り消し・やり直しの履歴が使う大きさの合計を返す]
    #   処理: [両方の列の各件の大きさを足す]
    #   引数: []
    #   戻り値: [合計のバイト数]
    # }
    def _history_total(self):
        return sum(entry.size for entry in self.history) + sum(entry.size for entry in self.future)

    # {
    #   責務: [_trim_history: 件数と合計の上限を超えた履歴を、古い順に捨てる]
    #   処理: [
    #     1: 件数が上限を超える間、取り消し履歴の最も古い件を捨てる
    #     2: 合計が上限を超える間、取り消し履歴の古い件から、なければやり直しの最も遠い件を捨てる
    #   ]
    #   引数: []
    #   戻り値: [なし。上限以内になるまで履歴を削る]
    # }
    def _trim_history(self):
        while len(self.history) > HISTORY_LIMIT:
            del self.history[0]
        while self._history_total() > self.history_limit_bytes:
            if self.history:
                del self.history[0]
            elif self.future:
                del self.future[0]
            else:
                break

    # {
    #   責務: [set_history_limit_bytes: 取り消し履歴の合計バイトの上限を変え、超えた分を直ちに捨てる]
    #   処理: [
    #     1: 正の整数かを検証する（不正なら何も変えない）
    #     2: 上限を入れ替え、上限を超えた履歴を古い順に捨てる（上げた時は捨てない）
    #   ]
    #   引数: [limit: 合計バイトの上限（正の整数）]
    #   戻り値: [なし。履歴の上限と履歴の内容を更新する]
    #   エラー: [ValueError（正の整数でない場合）]
    # }
    def set_history_limit_bytes(self, limit):
        if type(limit) is not int or limit <= 0:
            raise ValueError("history limit must be a positive integer")
        self.history_limit_bytes = limit
        self._trim_history()

    # {
    #   責務: [_commit_history: 作品を変えた編集を、編集前の参照を1件として取り消し履歴へ確定する]
    #   処理: [
    #     1: 編集後の参照状態から、編集で新しく作られたパッチの画像バイト数を求め、版番号を新しくする
    #     2: やり直し履歴を消す
    #     3: 1件だけで合計の上限を超えるなら、取り消し履歴を全部捨てて記録せず、利用者へ知らせる
    #     4: 1件を追加して、件数と合計の上限を守るように古い件を捨てる
    #   ]
    #   引数: [before: 編集前の作品スナップショット（make_snapshotの結果）]
    #   戻り値: [なし。取り消し履歴と版番号を更新する]
    #   副作用: [全部捨てた時は、取り消せないことを表示する（窓がある時だけ）]
    #   補足: [それまでの履歴を残すと、記録しなかった操作があとで取り消しの結果を狂わせるため全部捨てる（設計 H3）]
    # }
    def _commit_history(self, before):
        size = created_patch_bytes(before.state, self.backend._state())
        self.future.clear()
        self._mark_changed()
        if size > self.history_limit_bytes:
            self.history.clear()
            if hasattr(self, "master"):
                self.run_dialog(
                    messagebox.showinfo,
                    "取り消し履歴",
                    "この操作は大きいため、それまでの取り消し履歴を消しました。この操作は取り消せません。",
                    parent=self.master,
                )
            return
        self.history.append(before._replace(size=size))
        self._trim_history()

    # {
    #   責務: [undo: 直前の編集を取り消す]
    #   処理: [
    #     1: Undo履歴があれば、現在の参照状態をRedo側へ退避する（大きさは同じ編集の値を引き継ぐ）
    #     2: 直前の参照状態と版番号を戻す
    #   ]
    #   引数: []
    #   戻り値: [なし。履歴がない場合は何もしない]
    # }
    def undo(self):
        self.cancel_stroke()
        if self.history:
            entry = self.history.pop()
            self.future.append(self.make_snapshot(size=entry.size))
            self.restore_snapshot(entry)
        self.refresh_title(exact=True)

    # {
    #   責務: [redo: 取り消した編集を再適用する]
    #   処理: [
    #     1: Redo履歴があれば、現在の参照状態をUndo側へ退避する（大きさは同じ編集の値を引き継ぐ）
    #     2: 次の参照状態と版番号を戻す
    #   ]
    #   引数: []
    #   戻り値: [なし。履歴がない場合は何もしない]
    # }
    def redo(self):
        self.cancel_stroke()
        if self.future:
            entry = self.future.pop()
            self.history.append(self.make_snapshot(size=entry.size))
            self.restore_snapshot(entry)
        self.refresh_title(exact=True)
