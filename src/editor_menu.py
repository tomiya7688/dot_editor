"""MenuMixin を持つ、PixelEditor の一部（メニューバーと各メニュー項目の構築・有効無効の更新を受け持つ）。"""

import tkinter as tk


from editor_definitions import CELL_MENU_ACTIONS, menu_spec


# {
#   責務: [メニューバーと各メニュー項目の構築・有効無効の更新を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class MenuMixin:
    # {
    #   責務: [access_label: メニュー表示名へアクセスキーと下線位置を反映する]
    #   処理: [
    #     1: 表示名から大文字小文字を区別せずキー位置を探す
    #     2: 見つからなければ括弧付きキーを追加して位置を求める
    #   ]
    #   引数: [label: メニュー項目名, access_key: アクセスキー]
    #   戻り値: [表示名と下線位置の組]
    # }
    @staticmethod
    def access_label(label, access_key):
        position = label.casefold().find(access_key.casefold())
        if position < 0:
            label = f"{label} ({access_key.upper()})"
            position = label.casefold().rfind(access_key.casefold())
        return label, position

    # {
    #   責務: [add_access_key: アクセスキー付きのコマンド項目をメニューへ追加する]
    #   処理: [表示名と下線位置を求め、追加オプションとともにcommand項目へ渡す]
    #   引数: [cls: PixelEditor型, menu: 追加先メニュー, label: 項目名, access_key: アクセスキー, options: Tkメニューへ渡す追加設定]
    #   戻り値: [なし。指定メニューを更新する]
    # }
    @classmethod
    def add_access_key(cls, menu, label, access_key, **options):
        label, position = cls.access_label(label, access_key)
        menu.add_command(label=label, underline=position, **options)

    # {
    #   責務: [build_menu_bar: 定義済み構造からメニューバーを構築する]
    #   処理: [
    #     1: メニュー状態と遅延生成メニューの参照を初期化する
    #     2: menu_specの各階層をTkメニューに変換してウィンドウへ設定する
    #   ]
    #   引数: []
    #   戻り値: [なし。selfのメニュー部品を初期化する]
    # }
    def build_menu_bar(self):
        self.menu_bar = tk.Menu(self.master, tearoff=False)
        self.editor_menus = {}
        self.menu_command_entries = {}
        self.layer_select_menu = None
        self.palette_menu = None
        for label, access_key, entries in menu_spec():
            visible_label, underline = self.access_label(label, access_key)
            menu = tk.Menu(self.menu_bar, tearoff=False, postcommand=self.update_menu_state)
            self.populate_menu(menu, entries)
            self.editor_menus[label] = menu
            self.menu_bar.add_cascade(label=visible_label, menu=menu, underline=underline)
        self.master.configure(menu=self.menu_bar)

    # {
    #   責務: [populate_menu: メニュー定義の各項目をTkメニューへ展開する]
    #   処理: [
    #     1: separator、command、cascade、radio項目を種類別に生成する
    #     2: レイヤー・パレット項目は選択時に内容を更新するコールバックを結ぶ
    #     3: 未知の項目種類はValueErrorで拒否する
    #   ]
    #   引数: [menu: 項目を追加するTkメニュー, entries: 展開するメニュー定義]
    #   戻り値: [なし。指定メニューと遅延生成メニュー参照を更新する]
    # }
    def populate_menu(self, menu, entries):
        for entry in entries:
            kind = entry[0]
            if kind == "separator":
                menu.add_separator()
            elif kind == "command":
                _, label, access_key, action, *accelerator = entry
                self.add_access_key(
                    menu,
                    label,
                    access_key,
                    command=getattr(self, action),
                    accelerator=accelerator[0] if accelerator else "",
                )
                self.menu_command_entries[action] = (menu, menu.index(tk.END))
            elif kind == "cascade":
                _, label, access_key, children = entry
                submenu = tk.Menu(menu, tearoff=False, postcommand=self.update_menu_state)
                self.populate_menu(submenu, children)
                visible_label, underline = self.access_label(label, access_key)
                menu.add_cascade(label=visible_label, underline=underline, menu=submenu)
            elif kind == "radio":
                _, label, access_key, variable_name, value = entry
                variable = getattr(self, variable_name)
                visible_label, underline = self.access_label(label, access_key)
                menu.add_radiobutton(
                    label=visible_label,
                    underline=underline,
                    variable=variable,
                    value=value,
                )
            elif kind == "layer-list":
                _, label, access_key = entry
                submenu = tk.Menu(menu, tearoff=False)
                # ループで submenu が上書きされるため、既定引数で今のメニューを束縛する。
                submenu.configure(
                    postcommand=lambda target=submenu: self.populate_layer_menu(target)
                )
                visible_label, underline = self.access_label(label, access_key)
                menu.add_cascade(
                    label=visible_label,
                    underline=underline,
                    menu=submenu,
                )
                self.layer_select_menu = submenu
            elif kind == "palette":
                _, label, access_key = entry
                submenu = tk.Menu(menu, tearoff=False)
                # ループで submenu が上書きされるため、既定引数で今のメニューを束縛する。
                submenu.configure(
                    postcommand=lambda target=submenu: self.populate_palette_menu(target)
                )
                visible_label, underline = self.access_label(label, access_key)
                menu.add_cascade(
                    label=visible_label,
                    underline=underline,
                    menu=submenu,
                )
                self.palette_menu = submenu
            elif kind == "recent":
                _, label, access_key = entry
                submenu = tk.Menu(menu, tearoff=False)
                # ループで submenu が上書きされるため、既定引数で今のメニューを束縛する。
                submenu.configure(
                    postcommand=lambda target=submenu: self.populate_recent_menu(target)
                )
                visible_label, underline = self.access_label(label, access_key)
                menu.add_cascade(
                    label=visible_label,
                    underline=underline,
                    menu=submenu,
                )
            else:
                raise ValueError(f"unknown menu entry type: {kind}")

    # {
    #   責務: [update_menu_state: 操作対象がないメニュー項目を無効化する]
    #   処理: [履歴・レイヤー数・選択セルの有無を確認し、動作名で各項目の状態を設定する]
    #   引数: []
    #   戻り値: [なし。既存メニューの有効状態を更新する]
    # }
    def update_menu_state(self):
        self.set_menu_command_state("undo", bool(self.history))
        self.set_menu_command_state("redo", bool(self.future))
        self.set_menu_command_state("remove_layer", len(self.backend.layers) > 1)
        has_cell = self.selected_cell is not None
        for action in CELL_MENU_ACTIONS:
            self.set_menu_command_state(action, has_cell)

    # {
    #   責務: [set_menu_command_state: 動作名で指定したメニュー項目の有効状態を設定する]
    #   処理: [
    #     1: 動作名から登録済みのメニューと項目位置を引く
    #     2: 未登録なら何もせず、登録済みなら有効または無効にする
    #   ]
    #   引数: [action: メニュー定義の動作名, enabled: 実行可能なら真]
    #   戻り値: [なし。項目の状態を更新する]
    # }
    def set_menu_command_state(self, action, enabled):
        entry = self.menu_command_entries.get(action)
        if entry is not None:
            menu, index = entry
            menu.entryconfigure(index, state="normal" if enabled else "disabled")

    # {
    #   責務: [populate_layer_menu: 現在のレイヤー一覧を選択メニューへ反映する]
    #   処理: [
    #     1: 古い項目を消して各レイヤーのラジオ項目を追加する
    #     2: 選択時のレイヤー切り替え処理を登録する
    #     3: 選択値をバックエンドのアクティブレイヤーに同期する
    #   ]
    #   引数: [menu: レイヤー項目を表示するTkメニュー]
    #   戻り値: [なし。メニュー内容と選択値を更新する]
    # }
    def populate_layer_menu(self, menu):
        menu.delete(0, tk.END)
        for name in self.backend.layers:
            menu.add_radiobutton(
                label=name,
                variable=self.layer_menu_selection,
                value=name,
                command=lambda selected=name: self.select_layer_from_menu(selected),
            )
        self.layer_menu_selection.set(self.backend.active_layer)

    # {
    #   責務: [select_layer_from_menu: メニューで指定したレイヤーを選択する]
    #   処理: [
    #     1: 存在しないレイヤー名を無視する
    #     2: 共有Command APIで選択し、一覧・合成画像・グリッドを更新する
    #   ]
    #   引数: [name: 選択するレイヤー名]
    #   戻り値: [なし。選択と画面表示を更新する]
    # }
    def select_layer_from_menu(self, name):
        if name not in self.backend.layers:
            return
        # 選択の変更は履歴に積まないが、作品の状態（選択中の層）が変わるため版番号を新しくする。
        if self.backend.active_layer != name:
            self._mark_changed()
        self.commands.select_layer(name)
        self.refresh_layer_list()
        self.refresh_composite()
        self.create_grid()
        self.update_canvas()

    # {
    #   責務: [populate_palette_menu: 色パレットを数字キー付きメニューに展開する]
    #   処理: [各色の番号と16進色を表示し、選択時にその色へ切り替える]
    #   引数: [menu: パレット項目を表示するTkメニュー]
    #   戻り値: [なし。メニュー内容を更新する]
    # }
    def populate_palette_menu(self, menu):
        menu.delete(0, tk.END)
        for index, color in enumerate(self.palette_colors, start=1):
            label = f"Color {index} (#{self.rgb_to_hex(color)[1:]})"
            self.add_access_key(
                menu,
                label,
                str(index),
                command=lambda selected=color: self.set_palette_color(selected),
            )

    # {
    #   責務: [popup_under: 色欄のボタンの真下にメニューを開く]
    #   処理: [ボタンの画面上の位置を求めてメニューを表示し、終わったら握りを解く]
    #   引数: [menu: 表示するTkメニュー, widget: 基準にするボタン]
    #   戻り値: [なし]
    # }
    def popup_under(self, menu, widget):
        try:
            menu.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())
        finally:
            menu.grab_release()
