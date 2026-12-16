"""HelpMixin を持つ、PixelEditor の一部（操作説明・キー一覧・コマンド一覧・バージョン情報の表示を受け持つ）。"""

import tkinter as tk


import help_content
from editor_definitions import KEY_BINDINGS, widget_exists


# {
#   責務: [操作説明・キー一覧・コマンド一覧・バージョン情報の表示を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class HelpMixin:
    # {
    #   責務: [help_basic: 基本操作のヘルプを開く]
    #   処理: [基本操作の文章を読み取り専用の窓に表示する]
    #   引数: []
    #   戻り値: [なし。ヘルプ窓を開く]
    # }
    def help_basic(self):
        self.show_help("基本操作", help_content.basic_text())

    # {
    #   責務: [help_keyboard: キーボード操作のヘルプを開く]
    #   処理: [キー割当表から作った文章を表示する]
    #   引数: []
    #   戻り値: [なし。ヘルプ窓を開く]
    # }
    def help_keyboard(self):
        self.show_help("キーボード", help_content.keyboard_text(KEY_BINDINGS))

    # {
    #   責務: [help_commands: CLIコマンド表の検索付きヘルプを開く]
    #   処理: [
    #     1: この版のCLI定義を読み、読めなければ理由の文章を表示して終える
    #     2: 読めた場合はカテゴリ選択・キーワード検索・詳細表示つきの窓を開く
    #   ]
    #   引数: []
    #   戻り値: [なし。ヘルプ窓を開く。作品・履歴・保存状態は変えない]
    # }
    def help_commands(self):
        catalog, error = help_content.load_catalog()
        if catalog is None:
            self.show_help("CLIコマンド表", error)
        else:
            self.show_command_help(catalog)

    # {
    #   責務: [show_command_help: カテゴリ・キーワード検索つきのコマンドヘルプ窓を開く]
    #   処理: [
    #     1: 開く前のフォーカス要素を保存し、前のヘルプ窓があれば閉じる
    #     2: 検索欄・カテゴリ選択・結果一覧・詳細欄を標準部品で組み立てる
    #     3: 検索語やカテゴリが変わるたびに一覧と詳細を更新する
    #     4: Escで閉じ、保存した要素へフォーカスを戻す
    #   ]
    #   引数: [catalog: schema v1のコマンドカタログ]
    #   戻り値: [なし。窓の部品をhelp_viewに登録する。作品・履歴・保存状態は変えない]
    # }
    def show_command_help(self, catalog):
        try:
            saved = self.master.focus_get()
        except (KeyError, tk.TclError):
            saved = None
        previous = getattr(self, "help_window", None)
        if previous is not None and widget_exists(previous):
            previous.destroy()
        window = tk.Toplevel(self.master)
        window.title("CLIコマンド表")
        window.transient(self.master)
        query = tk.StringVar(master=window)
        category = tk.StringVar(master=window, value=help_content.ALL_CATEGORY)
        top = tk.Frame(window)
        top.pack(fill="x", padx=8, pady=(8, 2))
        tk.Label(top, text="検索:").pack(side="left")
        entry = tk.Entry(top, textvariable=query, width=40)
        entry.pack(side="left", padx=4)
        category_row = tk.Frame(window)
        category_row.pack(fill="x", padx=8)
        for name in help_content.help_categories(catalog):
            tk.Radiobutton(category_row, text=name, variable=category, value=name).pack(
                side="left", padx=2
            )
        status = tk.Label(window, anchor="w")
        status.pack(fill="x", padx=8)
        panes = tk.Frame(window)
        panes.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        list_scroll = tk.Scrollbar(panes, orient="vertical")
        results = tk.Listbox(
            panes, width=34, height=18, exportselection=False, yscrollcommand=list_scroll.set
        )
        list_scroll.configure(command=results.yview)
        list_scroll.pack(side="left", fill="y")
        results.pack(side="left", fill="y")
        detail_scroll = tk.Scrollbar(panes, orient="vertical")
        detail = tk.Text(
            panes,
            wrap="word",
            width=64,
            height=18,
            padx=8,
            pady=6,
            yscrollcommand=detail_scroll.set,
        )
        detail_scroll.configure(command=detail.yview)
        detail_scroll.pack(side="right", fill="y")
        detail.pack(side="left", fill="both", expand=True)
        found = []

        # {
        #   責務: [refresh: 検索語とカテゴリに合う結果を一覧へ入れ直す]
        #   処理: [条件で絞り込み、件数または該当なしを表示し、先頭の詳細を出す]
        #   引数: [_args: 変数変更通知の引数。使わない]
        #   戻り値: [なし。一覧・状態欄・詳細欄だけを更新する]
        # }
        def refresh(*_args):
            found[:] = help_content.search_commands(catalog, query.get(), category.get())
            results.delete(0, "end")
            for command in found:
                results.insert("end", help_content.command_list_label(command))
            if found:
                status.configure(text=f"{len(found)}件が見つかりました")
                results.selection_set(0)
                show_detail()
            else:
                status.configure(text="該当するコマンドはありません")
                set_detail("検索語やカテゴリを変えてください。")

        # {
        #   責務: [set_detail: 詳細欄の文章を読み取り専用のまま差し替える]
        #   処理: [一時的に編集可能にして入れ替え、すぐ読み取り専用に戻す]
        #   引数: [text: 表示する文章]
        #   戻り値: [なし。詳細欄だけを更新する]
        # }
        def set_detail(text):
            detail.configure(state="normal")
            detail.delete("1.0", "end")
            detail.insert("1.0", text)
            detail.configure(state="disabled")

        # {
        #   責務: [show_detail: 選択中のコマンドの詳細を表示する]
        #   処理: [一覧の選択位置から対応するコマンドの詳細文を作って表示する]
        #   引数: [_event: 選択変更イベント。使わない]
        #   戻り値: [なし。選択がなければ何もしない]
        # }
        def show_detail(_event=None):
            selection = results.curselection()
            if selection:
                set_detail(help_content.command_detail_text(found[selection[0]]))

        query.trace_add("write", refresh)
        category.trace_add("write", refresh)
        results.bind("<<ListboxSelect>>", show_detail)
        entry.bind("<Down>", lambda event: (results.focus_set(), "break")[1])
        window.bind("<Escape>", lambda event: self.close_help(saved))
        window.protocol("WM_DELETE_WINDOW", lambda: self.close_help(saved))
        refresh()
        self.help_window = window
        self.help_view = {
            "entry": entry,
            "query": query,
            "category": category,
            "results": results,
            "detail": detail,
            "status": status,
            "found": found,
        }
        entry.focus_set()

    # {
    #   責務: [help_about: バージョン情報を開く]
    #   処理: [版を求めて文章を表示する]
    #   引数: []
    #   戻り値: [なし。ヘルプ窓を開く]
    # }
    def help_about(self):
        from command_catalog import cli_version

        self.show_help("バージョン情報", help_content.about_text(cli_version()))

    # {
    #   責務: [show_help: 読み取り専用のヘルプ窓を開く]
    #   処理: [
    #     1: 開く前のフォーカス要素を保存し、前のヘルプ窓があれば閉じる
    #     2: 文章とスクロールバーの付いた読み取り専用の窓を作る
    #     3: Escまたは閉じるで保存した要素へフォーカスを戻す
    #   ]
    #   引数: [title: 窓の題名, text: 表示する文章]
    #   戻り値: [なし。作品・履歴・保存状態は変えない]
    # }
    def show_help(self, title, text):
        try:
            saved = self.master.focus_get()
        except (KeyError, tk.TclError):
            saved = None
        previous = getattr(self, "help_window", None)
        if previous is not None and widget_exists(previous):
            previous.destroy()
        window = tk.Toplevel(self.master)
        window.title(title)
        window.transient(self.master)
        scrollbar = tk.Scrollbar(window, orient="vertical")
        body = tk.Text(
            window, wrap="word", width=88, height=30, padx=10, pady=8, yscrollcommand=scrollbar.set
        )
        scrollbar.configure(command=body.yview)
        scrollbar.pack(side="right", fill="y")
        body.pack(side="left", fill="both", expand=True)
        body.insert("1.0", text)
        body.configure(state="disabled")
        window.bind("<Escape>", lambda event: self.close_help(saved))
        window.protocol("WM_DELETE_WINDOW", lambda: self.close_help(saved))
        self.help_window = window
        body.focus_set()

    # {
    #   責務: [close_help: ヘルプ窓を閉じ、開く前のフォーカスへ戻す]
    #   処理: [窓を壊し、保存した要素が使えればフォーカスを戻す]
    #   引数: [saved: ヘルプを開く前にフォーカスのあった要素]
    #   戻り値: [なし]
    # }
    def close_help(self, saved):
        window = getattr(self, "help_window", None)
        self.help_window = None
        if window is not None and widget_exists(window):
            window.destroy()
        self.restore_focus(saved)
