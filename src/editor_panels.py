"""PanelsMixin を持つ、PixelEditor の一部（右側のサイドバー・細部欄・画面下のツールバーの構築と表示を受け持つ）。"""

import tkinter as tk
from tkinter import messagebox


import ui_prefs
from ui_prefs import UiPrefsError
from editor_definitions import TOOLBAR_ACTIONS


# {
#   責務: [右側のサイドバー・細部欄・画面下のツールバーの構築と表示を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class PanelsMixin:
    # {
    #   責務: [build_sidebar: 描画・色・レイヤー・表示・ファイル操作欄を作る]
    #   処理: [
    #     1: スクロール可能なサイドバーとフォーカス対象一覧を用意する
    #     2: ツール・パレット・レイヤー・解像度・ファイル操作UIを配置する
    #     3: UI状態を作品モデルに同期する
    #   ]
    #   引数: []
    #   戻り値: [なし。サイドバー部品をselfへ登録する]
    # }
    def build_sidebar(self):
        # 解像度や細部の操作欄がファイル操作を隠さないようスクロール可能にする。
        self.sidebar_focus_targets = []
        frame = tk.Frame(self.master, bg="#0b0f14")
        frame.grid(row=0, column=1, padx=10, pady=10, sticky="ns")
        viewport = tk.Canvas(frame, bg="#0b0f14", width=240, height=640, highlightthickness=0)
        self.sidebar_viewport = viewport
        scrollbar = tk.Scrollbar(frame, orient="vertical", command=viewport.yview)
        viewport.configure(yscrollcommand=scrollbar.set)
        viewport.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        sidebar = tk.Frame(viewport, bg="#0b0f14")
        self.sidebar_frame = sidebar
        window = viewport.create_window((0, 0), window=sidebar, anchor="nw", width=240)
        sidebar.bind(
            "<Configure>", lambda event: viewport.configure(scrollregion=viewport.bbox("all"))
        )
        viewport.bind(
            "<Configure>", lambda event: viewport.itemconfigure(window, width=event.width)
        )
        tool_group = self.create_toolbar_group(sidebar, "描画ツール", "tools")
        tool_grid = tk.Frame(tool_group, bg="#101820")
        tool_grid.pack(fill="x", padx=6, pady=(0, 6))
        self.tool_buttons = {}
        tools = [
            ("brush", "ブラシ", "brush_button"),
            ("fill", "塗りつぶし", "fill_button"),
            ("eraser", "消しゴム", "eraser_button"),
            ("picker", "スポイト", "eyedropper_button"),
        ]
        for index, (name, title, attr) in enumerate(tools):
            button = self.make_toolbar_button(
                tool_grid, title, lambda name=name: self.set_tool(name), False
            )
            button.grid(row=index // 2, column=index % 2, padx=2, pady=2, sticky="ew")
            tool_grid.grid_columnconfigure(index % 2, weight=1)
            self.tool_buttons[name] = button
            setattr(self, attr, button)
        self.tool_status_label = tk.Label(tool_group, bg="#101820", fg="#a9c7df", anchor="w")
        self.tool_status_label.pack(fill="x", padx=8, pady=(2, 6))
        color_group = self.create_toolbar_group(sidebar, "色", "color")
        self.color_button = self.make_toolbar_button(color_group, "色を選ぶ", self.choose_color)
        self.palette_frame = tk.Frame(color_group, bg="#101820")
        self.palette_frame.pack(padx=6, pady=(0, 6))
        self.palette_buttons = []
        self.build_palette_buttons()
        self.palette_name_label = tk.Label(color_group, bg="#101820", fg="#a9c7df", anchor="w")
        self.palette_name_label.pack(fill="x", padx=8, pady=(0, 2))
        palette_actions = tk.Frame(color_group, bg="#101820")
        palette_actions.pack(fill="x", padx=6, pady=(0, 6))
        self.palette_save_button = self.make_toolbar_button(
            palette_actions, "保存", self.save_palette_action, False
        )
        self.palette_load_button = self.make_toolbar_button(
            palette_actions, "読込", self.load_palette_menu, False
        )
        self.palette_delete_button = self.make_toolbar_button(
            palette_actions, "削除", self.delete_palette_menu, False
        )
        for column, button in enumerate(
            (self.palette_save_button, self.palette_load_button, self.palette_delete_button)
        ):
            button.grid(row=0, column=column, padx=2, pady=2, sticky="ew")
            palette_actions.grid_columnconfigure(column, weight=1)
        self.refresh_palette_label()
        layer_group = self.create_toolbar_group(sidebar, "レイヤー", "layer")
        self.layer_list = tk.Listbox(
            layer_group,
            height=4,
            width=20,
            bg="#111820",
            fg="#f0f3f6",
            selectbackground="#3f6685",
            highlightthickness=0,
            exportselection=False,
        )
        self.register_sidebar_focus_target(self.layer_list)
        self.layer_list.pack(fill="x", padx=6, pady=(0, 4))
        self.layer_list.bind("<<ListboxSelect>>", self.select_layer)
        self.add_layer_button = self.make_toolbar_button(layer_group, "追加", self.add_layer)
        self.remove_layer_button = self.make_toolbar_button(layer_group, "削除", self.remove_layer)
        self.move_layer_up_button = self.make_toolbar_button(
            layer_group, "上へ", lambda: self.move_layer("up")
        )
        self.move_layer_down_button = self.make_toolbar_button(
            layer_group, "下へ", lambda: self.move_layer("down")
        )
        self.layer_visibility_button = self.make_toolbar_button(
            layer_group, "表示切替", self.toggle_layer_visibility
        )
        self.rename_layer_button = self.make_toolbar_button(
            layer_group, "名称変更", self.rename_layer
        )
        view_group = self.create_toolbar_group(sidebar, "表示", "view")
        self.resolution_label = tk.Label(view_group, bg="#101820", fg="#a9c7df", anchor="w")
        self.resolution_label.pack(fill="x", padx=8)
        # 画素数の増減は細部欄を開かずに使えるよう、常に見える表示欄へ置く。
        self.size_button = self.make_toolbar_button(
            view_group, "論理解像度を変更", self.change_size
        )
        self.upscale_button = self.make_toolbar_button(
            view_group, "解像度アップ", self.upscale_resolution
        )
        self.halve_button = self.make_toolbar_button(
            view_group, "解像度を半分に", self.halve_resolution
        )
        self.halve_note_label = tk.Label(
            view_group,
            text="縦横を2で割り切り捨て（最小1）。奇数の辺は1画素ずれます",
            bg="#101820",
            fg="#a9c7df",
            anchor="w",
            justify="left",
            wraplength=220,
        )
        self.halve_note_label.pack(fill="x", padx=8, pady=(0, 2))
        self.zoom_out_button = self.make_toolbar_button(view_group, "ズーム−", self.zoom_out)
        self.zoom_in_button = self.make_toolbar_button(view_group, "ズーム＋", self.zoom_in)
        self.build_detail_panel(sidebar)
        file_group = self.create_toolbar_group(sidebar, "ファイル・編集", "file")
        buttons = [
            ("undo_button", "元に戻す", self.undo),
            ("redo_button", "やり直す", self.redo),
            ("import_button", "画像を読み込む", self.import_image),
            ("save_button", "PNG保存", self.save_image),
            ("new_project_button", "新規作品", self.new_project),
            ("save_project_button", "プロジェクト保存", self.save_project),
            ("save_project_as_button", "名前を付けて保存", self.save_project_as),
            ("load_project_button", "プロジェクト読込", self.load_project),
            ("reset_button", "作品をリセット", self.reset_canvas),
            ("canvas_limit_button", "作品の上限", self.open_canvas_limit_dialog),
        ]
        for attr, title, command in buttons:
            setattr(self, attr, self.make_toolbar_button(file_group, title, command))
        self.refresh_tool_state()
        self.refresh_group_summaries()

    # {
    #   責務: [build_detail_panel: 細部・解像度の展開式まとまりを作る]
    #   処理: [
    #     1: 常に見える見出し行(開閉ボタンと現在の保持/破棄・解像度の要約)を作る
    #     2: セル分割・折りたたみ・細部破棄・保持/破棄方針・表示サイズ変更を本体欄へ置く（画素数の増減は表示欄へ置く）
    #     3: 既定は閉じた状態にして要約を更新する
    #   ]
    #   引数: [sidebar: 区画を置くサイドバー]
    #   戻り値: [なし。detail_toggle_button・detail_summary_label・detail_bodyなどをselfへ登録する]
    # }
    def build_detail_panel(self, sidebar):
        body = self.create_toolbar_group(sidebar, "細部・解像度", "detail")
        group = self.sidebar_groups["detail"]
        # 既存の参照名（見出しの開閉ボタン・要約・本体欄）を共通部品の各部へ向ける。
        self.detail_toggle_button = group["header"]
        self.detail_summary_label = group["summary"]
        self.detail_body = body
        start = len(self.sidebar_focus_targets)
        self.split_button = self.make_toolbar_button(
            body, "選択セルを4分割", self.split_selected_cell
        )
        self.collapse_button = self.make_toolbar_button(
            body, "選択セルを折りたたむ", self.collapse_selected_cell
        )
        self.discard_button = self.make_toolbar_button(
            body, "選択セルの細部を破棄", self.discard_selected_detail
        )
        for value, title in (("preserve", "細部を保持（既定）"), ("discard", "細部を破棄して編集")):
            button = tk.Radiobutton(
                body,
                text=title,
                variable=self.detail_policy,
                value=value,
                bg="#101820",
                fg="#f0f3f6",
                selectcolor="#17212b",
                anchor="w",
            )
            self.register_sidebar_focus_target(button)
            button.pack(fill="x")
        self.canvas_size_button = self.make_toolbar_button(
            body, "表示サイズを変更", self.change_canvas_size
        )
        # 閉じている間はTab/F6の移動先から外すため、本体欄の部品を記録する。
        self.detail_panel_widgets = list(self.sidebar_focus_targets[start:])
        self.detail_policy.trace_add("write", lambda *_args: self.refresh_detail_summary())
        self.refresh_detail_summary()

    # {
    #   責務: [toggle_detail_panel: 細部・解像度欄を開閉する]
    #   処理: [共通の開閉切替（toggle_group）へ委ねる。保存も共通の処理に任せる]
    #   引数: []
    #   戻り値: [なし。表示状態と保存済みの開閉だけを変え、作品・履歴は変えない]
    # }
    def toggle_detail_panel(self):
        self.toggle_group("detail")

    # {
    #   責務: [set_detail_panel_open: 細部・解像度欄の開閉を設定する]
    #   処理: [共通の開閉設定（set_group_open）へ委ねる。保存はしない]
    #   引数: [opened: 開く場合True]
    #   戻り値: [なし。表示状態だけを変える]
    # }
    def set_detail_panel_open(self, opened):
        self.set_group_open("detail", opened)

    # {
    #   責務: [sidebar_group_registry: 右側のグループの部品と開閉状態の登録簿を返す]
    #   処理: [未作成ならサイドバーのグループ登録簿を空で作って返す]
    #   引数: []
    #   戻り値: [グループIDから部品の辞書（title・group・header・summary・body・open）への辞書]
    # }
    def sidebar_group_registry(self):
        if not hasattr(self, "sidebar_groups"):
            self.sidebar_groups = {}
        return self.sidebar_groups

    # {
    #   責務: [group_header_text: 見出しの開閉記号と名前を作る]
    #   処理: [開いていれば▼、閉じていれば▶を名前の前に付ける]
    #   引数: [title: グループの表示名, opened: 開いているならTrue]
    #   戻り値: [見出しの文字列]
    # }
    @staticmethod
    def group_header_text(title, opened):
        return f"{'▼' if opened else '▶'} {title}"

    # {
    #   責務: [set_group_open: 右側のグループの中身を開閉し、見出しの記号を合わせる]
    #   処理: [
    #     1: 中身の枠をpack（開く）またはpack_forget（閉じる）で入れ替える。窓の大きさは変えない
    #     2: 見出しの▶・▼と、そのグループの要約を更新する
    #     3: 細部・解像度なら既存の開閉の状態も合わせる
    #   ]
    #   引数: [group_id: グループの固定ID, opened: 開く場合True]
    #   戻り値: [なし。表示状態だけを変える（保存はtoggle_groupが行う）]
    # }
    def set_group_open(self, group_id, opened):
        group = self.sidebar_group_registry().get(group_id)
        if group is None:
            return
        group["open"] = bool(opened)
        if group["open"]:
            group["body"].pack(fill="x", padx=4, pady=(0, 2))
        else:
            group["body"].pack_forget()
        group["header"].configure(text=self.group_header_text(group["title"], group["open"]))
        if group_id == "detail":
            self.detail_panel_open = group["open"]
        self.refresh_group_summary(group_id)

    # {
    #   責務: [toggle_group: 右側のグループを開閉し、利用者の設定ファイルへ保存する]
    #   処理: [
    #     1: 現在の開閉を反転して表示へ反映する
    #     2: 全グループの開閉を画面設定ファイルへ保存する
    #     3: 保存に失敗したら、表示の変更はそのままで、既存と同じ失敗のダイアログを出す
    #   ]
    #   引数: [group_id: グループの固定ID]
    #   戻り値: [なし。作品・履歴・保存内容は変えない（画面設定ファイルだけを書く）]
    #   エラー: [保存できない時はダイアログで知らせ、例外は外へ出さない]
    # }
    def toggle_group(self, group_id):
        group = self.sidebar_group_registry().get(group_id)
        if group is None:
            return
        self.set_group_open(group_id, not group["open"])
        self.save_group_states()

    # {
    #   責務: [save_group_states: 全グループの開閉を画面設定ファイルへ保存する]
    #   処理: [登録済みグループの開閉を集め、ui_prefsで検証と原子的な書き込みをする]
    #   引数: []
    #   戻り値: [なし。失敗時はダイアログを出し、既存の設定ファイルは変えない]
    # }
    def save_group_states(self):
        states = {
            group_id: group["open"] for group_id, group in self.sidebar_group_registry().items()
        }
        try:
            ui_prefs.save_ui_prefs(states)
        except UiPrefsError as error:
            self.run_dialog(messagebox.showerror, "表示の設定を保存できません", error.message)

    # {
    #   責務: [group_summary_text: 閉じていても分かる要約を既存の表示欄の文言から作る]
    #   処理: [グループごとに、既に画面へ出している文言（描画ツール・レイヤー・表示・細部）を読む。色は現在色を#rrggbbで表す。パレット名は出さない]
    #   引数: [group_id: グループの固定ID]
    #   戻り値: [要約の1行。部品がまだ無ければ空文字]
    # }
    def group_summary_text(self, group_id):
        if group_id == "tools":
            return self.label_text("tool_status_label")
        if group_id == "color":
            return f"現在: {self.rgb_to_hex(self.current_color)}"
        if group_id == "layer":
            backend = getattr(self, "backend", None)
            return f"選択: {backend.active_layer}" if backend is not None else ""
        if group_id == "view":
            return self.label_text("resolution_label")
        if group_id == "detail":
            return self.label_text("detail_summary_label")
        return ""

    # {
    #   責務: [label_text: 名前で登録された表示欄の現在の文字を読む]
    #   処理: [属性が無ければ空文字、あれば文字の設定値を返す]
    #   引数: [attribute: 表示欄の属性名]
    #   戻り値: [表示欄の文字列]
    # }
    def label_text(self, attribute):
        label = getattr(self, attribute, None)
        if label is None:
            return ""
        return str(label.cget("text"))

    # {
    #   責務: [refresh_group_summary: 1つのグループの見出しの要約を更新する]
    #   処理: [要約の文言を作り、要約欄に設定する。要約欄が無ければ何もしない]
    #   引数: [group_id: グループの固定ID]
    #   戻り値: [なし。要約欄の文字だけを変える]
    # }
    def refresh_group_summary(self, group_id):
        group = self.sidebar_group_registry().get(group_id)
        if group is None:
            return
        group["summary"].configure(text=self.group_summary_text(group_id))

    # {
    #   責務: [refresh_group_summaries: 全グループの見出しの要約を更新する]
    #   処理: [登録済みの各グループについて refresh_group_summary を呼ぶ]
    #   引数: []
    #   戻り値: [なし。要約欄の文字だけを変える]
    # }
    def refresh_group_summaries(self):
        for group_id in list(self.sidebar_group_registry()):
            self.refresh_group_summary(group_id)

    # {
    #   責務: [refresh_detail_summary: 閉じていても分かる細部方針と解像度の要約を更新する]
    #   処理: [
    #     1: 保持/破棄の現在方針と論理解像度を1行にまとめる
    #     2: 破棄方針のときは注意を示す文言と色にする
    #   ]
    #   引数: []
    #   戻り値: [なし。要約ラベルがなければ何もしない]
    # }
    def refresh_detail_summary(self):
        label = getattr(self, "detail_summary_label", None)
        if label is None:
            return
        discarding = self.current_detail_policy() == "discard"
        policy = "細部を破棄（注意）" if discarding else "細部を保持"
        label.configure(
            text=f"{policy} / {self.num_pixels_x}×{self.num_pixels_y}",
            fg="#ffb86b" if discarding else "#a9c7df",
        )

    # {
    #   責務: [create_toolbar_group: 見出し付きの折りたたみ可能なツールバー区画を作成する]
    #   処理: [
    #     1: 枠と、▶・▼付きの見出しボタン、要約の1行、中身の枠を作る
    #     2: 保存済みの開閉（既定を含む）を反映し、登録簿に記録する
    #     3: 中身の枠へ部品を置けるよう返す
    #   ]
    #   引数: [parent: 区画の親ウィジェット, title: 区画見出し, group_id: グループの固定ID]
    #   戻り値: [中身を置く枠のウィジェット（閉じていてもこの枠の子は同じ）]
    # }
    def create_toolbar_group(self, parent, title, group_id):
        group = tk.Frame(parent, bg="#101820", bd=1, relief="solid", padx=2, pady=4)
        group.pack(fill="x", pady=(0, 8))
        header = self.make_toolbar_button(
            group, "", lambda gid=group_id: self.toggle_group(gid), use_pack=False
        )
        header.pack(fill="x", padx=4, pady=(2, 2))
        summary = tk.Label(group, bg="#101820", fg="#a9c7df", anchor="w")
        summary.pack(fill="x", padx=8, pady=(0, 2))
        body = tk.Frame(group, bg="#101820")
        self.sidebar_group_registry()[group_id] = {
            "title": title,
            "group": group,
            "header": header,
            "summary": summary,
            "body": body,
            "open": False,
        }
        groups_open = getattr(self, "group_open_states", ui_prefs.DEFAULT_GROUPS_OPEN)
        self.set_group_open(group_id, groups_open.get(group_id, False))
        return body

    # {
    #   責務: [make_toolbar_button: サイドバー用ボタンを作成して配置する]
    #   処理: [
    #     1: 配色と操作コマンドを指定したボタンを作成する
    #     2: キーボードフォーカス対象へ登録し、必要ならpack配置する
    #   ]
    #   引数: [parent: ボタンの親ウィジェット, text: 表示文字列, command: 実行コールバック, use_pack: pack配置するか]
    #   戻り値: [作成したボタンウィジェット]
    # }
    def make_toolbar_button(self, parent, text, command, use_pack=True):
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg="#17212b",
            fg="#f0f3f6",
            activebackground="#263747",
            activeforeground="#ffffff",
            relief="flat",
        )
        self.register_sidebar_focus_target(button)
        if use_pack:
            button.pack(fill="x", padx=6, pady=2)
        return button

    # {
    #   責務: [build_toolbar: キャンバスの下に、常に見えるファイル操作のボタン列を作る]
    #   処理: [
    #     1: キャンバスの下の1行に枠を置く（スクロールするサイドバーとは別で、画面外へ隠れない）
    #     2: 割当表の各項目をボタンにし、既存のメニューと同じ操作を呼ぶ
    #   ]
    #   引数: []
    #   戻り値: [なし。ボタン列をselfへ登録する]
    # }
    def build_toolbar(self):
        self.toolbar = tk.Frame(self.master, bg="#0b0f14")
        self.toolbar.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))
        for index, (label, action) in enumerate(TOOLBAR_ACTIONS):
            button = tk.Button(
                self.toolbar,
                text=label,
                command=getattr(self, action),
                bg="#17212b",
                fg="#f0f3f6",
                activebackground="#263747",
                activeforeground="#ffffff",
                relief="flat",
                padx=10,
            )
            button.grid(row=0, column=index, padx=(0, 6), pady=2)
