"""FocusMixin を持つ、PixelEditor の一部（キーボードのショートカット、Altキー操作、フォーカスの移動と復元を受け持つ）。"""

import tkinter as tk


from alt_keys import ALT_KEY_TABLE, validate_alt_key_table
from editor_definitions import choose_restore_target, menu_spec, widget_exists


# {
#   責務: [キーボードのショートカット、Altキー操作、フォーカスの移動と復元を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class FocusMixin:
    # {
    #   責務: [is_sidebar_target_available: サイドバー部品が今キーボード移動の対象になれるか判定する]
    #   処理: [閉じた細部・解像度欄の中の部品を除外する]
    #   引数: [widget: 判定する部品]
    #   戻り値: [移動先にできる場合True]
    # }
    def is_sidebar_target_available(self, widget):
        # 閉じたグループの中身（どの階層の親でも）は移動先から外す。
        current = widget
        while current is not None:
            for group in self.sidebar_group_registry().values():
                if current is group["body"] and not group["open"]:
                    return False
            current = getattr(current, "master", None)
        if getattr(self, "detail_panel_open", True):
            return True
        return widget not in getattr(self, "detail_panel_widgets", ())

    # {
    #   責務: [register_sidebar_focus_target: サイドバー部品をキーボード操作対象に登録する]
    #   処理: [
    #     1: Tab移動と視認できるフォーカス枠を設定する
    #     2: フォーカス時のスクロール処理を追加して対象一覧へ保存する
    #   ]
    #   引数: [widget: 登録するサイドバー部品]
    #   戻り値: [登録した同じウィジェット]
    # }
    def register_sidebar_focus_target(self, widget):
        widget.configure(
            takefocus=1,
            highlightthickness=2,
            highlightbackground="#253443",
            highlightcolor="#80d4ff",
        )
        widget.bind(
            "<FocusIn>",
            lambda _event, target=widget: self.on_sidebar_focus(target),
            add="+",
        )
        self.sidebar_focus_targets.append(widget)
        return widget

    # {
    #   責務: [bind_focus_region_navigation: キャンバスとサイドバー間のフォーカス移動を結ぶ]
    #   処理: [F6とShift+F6を順方向・逆方向の領域移動コールバックへ割り当てる]
    #   引数: []
    #   戻り値: [なし。メインウィンドウへイベントを登録する]
    # }
    def bind_focus_region_navigation(self):
        self.master.bind(
            "<F6>",
            lambda event: self.focus_adjacent_region(event, reverse=False),
            add="+",
        )
        self.master.bind(
            "<Shift-F6>",
            lambda event: self.focus_adjacent_region(event, reverse=True),
            add="+",
        )

    # {
    #   責務: [bind_global_shortcuts: Undo/Redoのグローバルショートカットを登録する]
    #   処理: [Ctrl+ZとCtrl+Yをフォーカス状態を考慮するハンドラーへ結び付ける]
    #   引数: []
    #   戻り値: [なし。メインウィンドウへイベントを登録する]
    # }
    def bind_global_shortcuts(self):
        self.master.bind("<Control-z>", self.handle_undo_shortcut, add="+")
        self.master.bind("<Control-y>", self.handle_redo_shortcut, add="+")

    # {
    #   責務: [register_alt_targets: 表にあるアクセスキーを、対応するサイドバー部品へ登録する]
    #   処理: [
    #     1: メニューバーのアクセスキーと表の規則（予約・重複）を検査する
    #     2: 表の属性名に対応する部品ごとに、印となるラベルを作る（まだ配置しない）
    #   ]
    #   引数: []
    #   戻り値: [なし。alt_hint_targetsに（属性名、キー、部品、ラベル）を保存する]
    #   エラー: [表の規則に違反する場合はValueError]
    # }
    def register_alt_targets(self):
        menu_keys = [access for _label, access, _entries in menu_spec()]
        validate_alt_key_table(ALT_KEY_TABLE, menu_keys)
        self.alt_hint_targets = []
        for name, key in ALT_KEY_TABLE:
            widget = getattr(self, name)
            # 印は部品の親に作り、place の in_ で部品の上へ重ねる（部品の配置は動かさない）。
            label = tk.Label(
                widget.master,
                text=key.upper(),
                underline=0,
                bg="#ffd166",
                fg="#0b0f14",
                bd=0,
                padx=2,
                pady=0,
            )
            self.alt_hint_targets.append((name, key.casefold(), widget, label))

    # {
    #   責務: [bind_alt_access_keys: Altの押下・解放とAlt＋文字の処理をルートへ登録する]
    #   処理: [
    #     1: 押したままの繰り返しを無視するための押下状態を初期化する
    #     2: 左右のAltの押下と解放をbind_allで見る
    #     3: Alt＋文字は既存の割当を残すよう追加で登録する
    #     4: 窓のフォーカスを失った時は印を消す
    #   ]
    #   引数: []
    #   戻り値: [なし。ルートウィンドウへイベントを登録する]
    # }
    def bind_alt_access_keys(self):
        self.alt_held = False
        self.master.bind_all("<KeyPress-Alt_L>", self.on_alt_press, add="+")
        self.master.bind_all("<KeyPress-Alt_R>", self.on_alt_press, add="+")
        self.master.bind_all("<KeyRelease-Alt_L>", self.on_alt_release, add="+")
        self.master.bind_all("<KeyRelease-Alt_R>", self.on_alt_release, add="+")
        self.master.bind_all("<Alt-KeyPress>", self.on_alt_letter, add="+")
        self.master.bind("<FocusOut>", self.cancel_alt_hints, add="+")

    # {
    #   責務: [on_alt_press: Altの押下で操作できる部品に印を出す]
    #   処理: [
    #     1: 押したままの繰り返しは既に押下中なので無視する
    #     2: 押下状態にして印を出す
    #   ]
    #   引数: [_event: Tkの押下イベント（使わない）]
    #   戻り値: [なし。印の表示を更新する]
    # }
    def on_alt_press(self, _event=None):
        if self.alt_held:
            return
        self.alt_held = True
        self.show_alt_hints()

    # {
    #   責務: [on_alt_release: Altを離したら印を消す]
    #   処理: [押下状態を解除し、すべての印を隠す]
    #   引数: [_event: Tkの解放イベント（使わない）]
    #   戻り値: [なし。印の表示を更新する]
    # }
    def on_alt_release(self, _event=None):
        self.alt_held = False
        self.hide_alt_hints()

    # {
    #   責務: [cancel_alt_hints: フォーカス喪失時にAltの押下状態と印を取り消す]
    #   処理: [押下状態を解除し、印を隠す（解放の通知が届かない場合に備える）]
    #   引数: [_event: Tkのフォーカスイベント（使わない）]
    #   戻り値: [なし。印の表示を更新する]
    # }
    def cancel_alt_hints(self, _event=None):
        self.alt_held = False
        self.hide_alt_hints()

    # {
    #   責務: [show_alt_hints: 操作できる部品の上にアクセスキーの印を重ねて表示する]
    #   処理: [
    #     1: 別の窓やメニューが操作を受けている時は出さない
    #     2: 表示中で操作できる部品だけ、右上に印を配置する
    #   ]
    #   引数: []
    #   戻り値: [なし。印のラベルを配置する]
    # }
    def show_alt_hints(self):
        if self.master.grab_current() is not None:
            return
        for _name, _key, widget, label in self.alt_hint_targets:
            if self.is_alt_target_operable(widget):
                label.place(in_=widget, relx=1.0, x=-2, y=2, anchor="ne")
                label.lift()

    # {
    #   責務: [hide_alt_hints: すべてのアクセスキーの印を隠す]
    #   処理: [存在する印のラベルを配置から外す]
    #   引数: []
    #   戻り値: [なし。印を画面から消す]
    # }
    def hide_alt_hints(self):
        for _name, _key, _widget, label in self.alt_hint_targets:
            if widget_exists(label):
                label.place_forget()

    # {
    #   責務: [is_alt_target_operable: 部品が印を出して実行できる状態かを判定する]
    #   処理: [
    #     1: 部品が存在し、画面に表示されていることを確かめる（閉じた欄の中は除く）
    #     2: 使用不可（disabled）でないことを確かめる
    #   ]
    #   引数: [widget: 判定するサイドバー部品]
    #   戻り値: [印を出して実行できれば真]
    # }
    @staticmethod
    def is_alt_target_operable(widget):
        if not widget_exists(widget) or not widget.winfo_ismapped():
            return False
        try:
            return str(widget.cget("state")) != "disabled"
        except tk.TclError:
            return True

    # {
    #   責務: [on_alt_letter: Alt＋文字で対応する部品を実行する]
    #   処理: [
    #     1: Altを押している間で、メニュー・ダイアログが操作中でなければ対象を探す
    #     2: 一致し操作できる部品を押下し、既定の処理を止める
    #     3: 一致しなければ既存の処理へ任せる
    #   ]
    #   引数: [event: 押された文字キーのTkイベント]
    #   戻り値: [処理した場合は"break"、それ以外はNone]
    # }
    def on_alt_letter(self, event):
        if not self.alt_held or self.master.grab_current() is not None:
            return None
        pressed = str(event.keysym).casefold()
        for _name, key, widget, _label in self.alt_hint_targets:
            if key == pressed and self.is_alt_target_operable(widget):
                widget.invoke()
                return "break"
        return None

    # {
    #   責務: [is_main_window_widget: ウィジェットが編集ウィンドウ配下か判定する]
    #   処理: [トップレベル取得を試み、破棄済み・非Tk対象の例外はFalseにする]
    #   引数: [widget: 所属を調べるウィジェットまたはNone]
    #   戻り値: [編集ウィンドウ配下ならTrue、それ以外はFalse]
    # }
    def is_main_window_widget(self, widget):
        if widget is None:
            return False
        try:
            return widget.winfo_toplevel() is self.master
        except (AttributeError, tk.TclError):
            return False

    # {
    #   責務: [is_text_input_widget: ウィジェットが文字入力部品か判定する]
    #   処理: [
    #     1: Noneやウィジェット情報取得エラーをFalseにする
    #     2: 入力欄として扱うTkクラス名の一覧と照合する
    #   ]
    #   引数: [widget: 種類を調べるウィジェットまたはNone]
    #   戻り値: [文字入力部品ならTrue、それ以外はFalse]
    # }
    @staticmethod
    def is_text_input_widget(widget):
        if widget is None:
            return False
        try:
            widget_class = widget.winfo_class().casefold()
        except (AttributeError, tk.TclError):
            return False
        return widget_class in {
            "entry",
            "text",
            "spinbox",
            "tentry",
            "tspinbox",
            "tcombobox",
        }

    # {
    #   責務: [handle_undo_shortcut: Ctrl+Zを安全なフォーカス領域で実行する]
    #   処理: [
    #     1: 入力欄や別ウィンドウのフォーカス中は何もしない
    #     2: 編集画面内ならUndoを実行してTkの既定処理を止める
    #   ]
    #   引数: [_event: Tkイベント。未指定でも呼び出せる]
    #   戻り値: [イベント抑止時は"break"、対象外ならNone]
    # }
    def handle_undo_shortcut(self, _event=None):
        focused = self.master.focus_get()
        if not self.is_main_window_widget(focused) or self.is_text_input_widget(focused):
            return None
        self.undo()
        return "break"

    # {
    #   責務: [handle_redo_shortcut: Ctrl+Yを安全なフォーカス領域で実行する]
    #   処理: [
    #     1: 入力欄や別ウィンドウのフォーカス中は何もしない
    #     2: 編集画面内ならRedoを実行してTkの既定処理を止める
    #   ]
    #   引数: [_event: Tkイベント。未指定でも呼び出せる]
    #   戻り値: [イベント抑止時は"break"、対象外ならNone]
    # }
    def handle_redo_shortcut(self, _event=None):
        focused = self.master.focus_get()
        if not self.is_main_window_widget(focused) or self.is_text_input_widget(focused):
            return None
        self.redo()
        return "break"

    # {
    #   責務: [is_sidebar_widget: ウィジェットがサイドバー配下か判定する]
    #   処理: [親ウィジェットをたどり、サイドバーフレームとの同一性を確認する]
    #   引数: [widget: 所属を調べるウィジェットまたはNone]
    #   戻り値: [サイドバー配下ならTrue、それ以外はFalse]
    # }
    def is_sidebar_widget(self, widget):
        while widget is not None:
            if widget is self.sidebar_frame:
                return True
            widget = getattr(widget, "master", None)
        return False

    # {
    #   責務: [focus_adjacent_region: キャンバスとサイドバーの間でフォーカスを移す]
    #   処理: [
    #     1: 編集ウィンドウ以外にフォーカスがあればイベントを処理しない
    #     2: 現在領域に応じてキャンバスまたはサイドバーへ移動する
    #   ]
    #   引数: [_event: Tkイベント, reverse: サイドバーを逆順に検索するか]
    #   戻り値: [移動を処理した場合は"break"、対象外ならNone]
    # }
    def focus_adjacent_region(self, _event=None, reverse=False):
        focused = self.master.focus_get()
        if not self.is_main_window_widget(focused):
            return None
        if self.is_sidebar_widget(focused):
            self.canvas.focus_set()
        else:
            self.focus_sidebar(reverse=reverse)
        return "break"

    # {
    #   責務: [focus_sidebar: 使用可能なサイドバー部品へフォーカスする]
    #   処理: [
    #     1: 指定方向でフォーカス対象を順に確認する
    #     2: 存在し無効化されていない最初の対象へフォーカスを設定する
    #   ]
    #   引数: [reverse: 逆順で対象を探すか]
    #   戻り値: [対象へ移動できた場合はTrue、候補がなければFalse]
    # }
    def focus_sidebar(self, reverse=False):
        targets = reversed(self.sidebar_focus_targets) if reverse else self.sidebar_focus_targets
        for widget in targets:
            if (
                self.is_sidebar_target_available(widget)
                and widget.winfo_exists()
                and widget.cget("state") != tk.DISABLED
            ):
                widget.focus_set()
                return True
        return False

    # {
    #   責務: [on_sidebar_focus: フォーカス対象を表示範囲へ収める処理を予約する]
    #   処理: [Tkのアイドル処理後に対象ウィジェットのスクロール調整を呼び出す]
    #   引数: [widget: フォーカスを受けたサイドバー部品]
    #   戻り値: [なし。Tkのアイドルコールバックを登録する]
    # }
    def on_sidebar_focus(self, widget):
        self.master.after_idle(lambda target=widget: self.scroll_sidebar_focus_into_view(target))

    # {
    #   責務: [scroll_sidebar_focus_into_view: フォーカス対象が見えるようサイドバーをスクロールする]
    #   処理: [
    #     1: 対象と表示領域の座標・高さを取得する
    #     2: 対象が表示外なら必要な位置へ移動する
    #     3: 遅延処理中に部品が破棄された場合は安全に終了する
    #   ]
    #   引数: [widget: 表示範囲へ収める対象部品]
    #   戻り値: [なし。必要な場合のみ表示領域を更新する]
    # }
    def scroll_sidebar_focus_into_view(self, widget):
        viewport = self.sidebar_viewport
        try:
            region = viewport.bbox("all")
            if region is None:
                return
            region_top, region_bottom = region[1], region[3]
            content_height = max(1, region_bottom - region_top)
            viewport_height = viewport.winfo_height()
            view_top = viewport.canvasy(0)
            view_bottom = viewport.canvasy(viewport_height)
            widget_y = widget.winfo_rooty() - viewport.winfo_rooty()
            widget_top = viewport.canvasy(widget_y)
            widget_bottom = widget_top + widget.winfo_height()
            if widget_top < view_top:
                target_top = widget_top
            elif widget_bottom > view_bottom:
                target_top = max(region_top, widget_bottom - viewport_height)
            else:
                return
            fraction = (target_top - region_top) / content_height
            viewport.yview_moveto(max(0.0, min(1.0, fraction)))
        except tk.TclError:
            # 遅延FocusInコールバックの実行前に対象部品が破棄される場合がある。
            return

    # {
    #   責務: [restore_focus: 保存した要素、なければキャンバスへフォーカスを戻す]
    #   処理: [
    #     1: 保存した要素とキャンバスのうち使用可能な方を決める
    #     2: 決まった要素へフォーカスを設定し、失敗してもダイアログの結果を妨げない
    #   ]
    #   引数: [saved: ダイアログを開く前のフォーカス要素]
    #   戻り値: [なし。フォーカスを設定する]
    # }
    def restore_focus(self, saved):
        canvas = getattr(self, "canvas", None)
        target = choose_restore_target(saved, (), canvas, widget_exists)
        if target is not None:
            try:
                target.focus_set()
            except tk.TclError:
                pass
