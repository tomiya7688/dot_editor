"""CanvasMixin を持つ、PixelEditor の一部（キャンバスの表示寸法・倍率・格子の描画と合成画像の更新を受け持つ）。"""

from PIL import Image, ImageTk

from pixel_commands import PixelCommandAPI
from resolution_field import resolution


# {
#   責務: [キャンバスの表示寸法・倍率・格子の描画と合成画像の更新を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class CanvasMixin:
    # {
    #   責務: [refresh_composite: レイヤー合成結果から表示用画像を作り直す]
    #   処理: [バックエンドの合成画像を表示キャンバス寸法へ最近傍拡大する]
    #   引数: []
    #   戻り値: [なし。self.imageを更新する]
    # }
    def refresh_composite(self):
        self.image = self.backend.composite().resize(
            (self.canvas_width, self.canvas_height), Image.Resampling.NEAREST
        )

    # {
    #   責務: [image_origin: 表示領域内における画像の左上位置を求める]
    #   処理: [画像が収まる軸は中央寄せし、はみ出す軸は原点を0にする]
    #   引数: [viewport_width: 表示領域幅, viewport_height: 表示領域高さ, image_width: 画像幅, image_height: 画像高さ]
    #   戻り値: [画像左上のx・y座標]
    # }
    @staticmethod
    def image_origin(viewport_width, viewport_height, image_width, image_height):
        return (
            max(0, (viewport_width - image_width) // 2),
            max(0, (viewport_height - image_height) // 2),
        )

    # {
    #   責務: [viewport_size: キャンバスの実表示領域寸法を取得する]
    #   処理: [
    #     1: 表示寸法の代替値を現在の表示キャンバスと倍率から求める
    #     2: Tkの実寸を安全に取得し、未確定・不正値は代替値にする
    #   ]
    #   引数: []
    #   戻り値: [幅と高さの組。各値は1以上]
    # }
    def viewport_size(self):
        requested = (
            max(1, min(self.canvas_width, round(self.canvas_width * self.zoom_factor))),
            max(1, min(self.canvas_height, round(self.canvas_height * self.zoom_factor))),
        )
        measure = getattr(self.canvas, "winfo_width", None)
        try:
            width = int(measure()) if callable(measure) else 0
        except (TypeError, ValueError):
            width = 0
        measure = getattr(self.canvas, "winfo_height", None)
        try:
            height = int(measure()) if callable(measure) else 0
        except (TypeError, ValueError):
            height = 0
        return (
            width if width and width > 1 else requested[0],
            height if height and height > 1 else requested[1],
        )

    # {
    #   責務: [on_canvas_configure: キャンバス寸法変更後の表示領域を再計算する]
    #   処理: [画像が存在する場合にスクロール範囲を更新し、グリッドと画像を描き直す]
    #   引数: [_event: TkのConfigureイベント。未指定でも呼び出せる]
    #   戻り値: [なし。画像未生成時は何もしない]
    # }
    def on_canvas_configure(self, _event=None):
        if not hasattr(self, "image"):
            return
        viewport_width, viewport_height = self.viewport_size()
        content_width = max(1, round(self.canvas_width * self.zoom_factor))
        content_height = max(1, round(self.canvas_height * self.zoom_factor))
        self.canvas.configure(
            scrollregion=(
                0,
                0,
                max(viewport_width, content_width),
                max(viewport_height, content_height),
            )
        )
        self.create_grid()
        self.update_canvas()

    # {
    #   責務: [zoom_with_wheel: Ctrl+マウスホイールで表示倍率を変更する]
    #   処理: [ホイール方向に応じて拡大または縮小する]
    #   引数: [event: ホイール移動量を持つTkイベント]
    #   戻り値: [Tkの既定処理を抑止する"break"]
    # }
    def zoom_with_wheel(self, event):
        if event.delta > 0:
            self.zoom_in()
        elif event.delta < 0:
            self.zoom_out()
        return "break"

    # {
    #   責務: [update_canvas_size: 作品を維持したまま表示寸法と画像を更新する]
    #   処理: [
    #     1: 論理解像度と倍率から表示画素寸法を計算する
    #     2: キャンバス寸法・スクロール領域・解像度ラベルを更新する
    #     3: 合成画像・グリッド・描画画像を再生成する
    #   ]
    #   引数: []
    #   戻り値: [なし。作品データとUndo/Redo履歴は変更しない]
    # }
    def update_canvas_size(self):
        self.pixel_size = self.canvas_width / self.num_pixels_x
        self.pixel_size_y = self.canvas_height / self.num_pixels_y
        self.display_pixel_size = self.pixel_size * self.zoom_factor
        width = max(1, round(self.canvas_width * self.zoom_factor))
        height = max(1, round(self.canvas_height * self.zoom_factor))
        self.canvas.config(
            width=min(self.canvas_width, width), height=min(self.canvas_height, height)
        )
        viewport_width, viewport_height = self.viewport_size()
        self.canvas.configure(
            scrollregion=(0, 0, max(viewport_width, width), max(viewport_height, height))
        )
        label = getattr(self, "resolution_label", None)
        if label is not None:
            label.configure(
                text=f"解像度: {self.num_pixels_x} × {self.num_pixels_y}"
                f"　表示: {round(self.zoom_factor * 100)}%"
            )
        self.refresh_group_summaries()
        self.refresh_detail_summary()
        self.refresh_composite()
        self.create_grid()
        self.update_canvas()

    # {
    #   責務: [set_display_size: 表示領域の幅と高さを検証して変更する]
    #   処理: [正の整数だけを受け入れ、寸法を設定後に表示を更新する]
    #   引数: [width: 表示領域幅, height: 表示領域高さ]
    #   戻り値: [なし。不正値はValueErrorになる]
    # }
    def set_display_size(self, width, height):
        if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
            raise ValueError("display size must be positive integers")
        self.canvas_width, self.canvas_height = width, height
        self.update_canvas_size()

    # {
    #   責務: [reset_canvas_model: 空のレイヤー付き作品へ初期化する]
    #   処理: [
    #     1: 省略時は現在解像度を使い、指定値は正規化する
    #     2: 新しい作品を作り、選択セルとUndo/Redo履歴を消去する
    #     3: レイヤー一覧と表示を更新する
    #   ]
    #   引数: [size: 横幅または解像度指定, height: 任意の縦幅]
    #   戻り値: [なし。作品モデルを新規作成する]
    # }
    def reset_canvas_model(self, size=None, height=None):
        shape = self.backend.resolution if size is None else resolution(size, height)
        self.backend = self.apply_pixel_budget(PixelCommandAPI.new(*shape, layered=True).canvas)
        self.num_pixels_x, self.num_pixels_y = shape
        self.cancel_stroke()
        self.selected_cell = None
        self.history.clear()
        self.future.clear()
        # 履歴にない作品の差し替えなので、保存時点と違う版番号にする。
        self._mark_changed()
        self.refresh_layer_list()
        self.update_canvas_size()

    # {
    #   責務: [resize_logical_canvas: 作品の論理解像度を変更する]
    #   処理: [解像度を正規化し、指定方針で共通編集処理へ渡して必要ならセル選択を解除する]
    #   引数: [size: 横幅または解像度指定, height: 任意の縦幅, detail_policy: 細部の保持・破棄方針]
    #   戻り値: [解像度が変更された場合はTrue、それ以外はFalse]
    # }
    def resize_logical_canvas(self, size, height=None, detail_policy="preserve"):
        target = resolution(size, height)
        changed = self.perform_edit(
            self.commands.set_resolution, *target, detail_policy=detail_policy
        )
        if changed:
            self.selected_cell = None
        return changed

    # {
    #   責務: [create_grid: 表示倍率と論理解像度に合わせた格子線を描く]
    #   処理: [
    #     1: 既存グリッドを消して表示寸法と原点を求める
    #     2: 表示間隔が2画素以上の縦線・横線だけをキャンバスへ描く
    #   ]
    #   引数: []
    #   戻り値: [なし。キャンバス上のgrid項目を更新する]
    # }
    def create_grid(self):
        self.canvas.delete("grid")
        width = max(1, round(self.canvas_width * self.zoom_factor))
        height = max(1, round(self.canvas_height * self.zoom_factor))
        # 画面上で2表示画素未満になる格子線は省き、ポインター座標は正確な比率で換算する。
        viewport_width, viewport_height = self.viewport_size()
        origin_x, origin_y = self.image_origin(viewport_width, viewport_height, width, height)
        if width / self.num_pixels_x >= 2:
            for x in range(self.num_pixels_x + 1):
                px = origin_x + x * width / self.num_pixels_x
                self.canvas.create_line(
                    px,
                    origin_y,
                    px,
                    origin_y + height,
                    fill="#303945",
                    tags="grid",
                )
        if height / self.num_pixels_y >= 2:
            for y in range(self.num_pixels_y + 1):
                py = origin_y + y * height / self.num_pixels_y
                self.canvas.create_line(
                    origin_x,
                    py,
                    origin_x + width,
                    py,
                    fill="#303945",
                    tags="grid",
                )

    # {
    #   責務: [set_zoom: 表示倍率を許可範囲へ収めて設定する]
    #   処理: [倍率を0.5〜4.0に制限し、表示寸法と画像を更新する]
    #   引数: [factor: 設定する表示倍率]
    #   戻り値: [なし。self.zoom_factorとキャンバス表示を更新する]
    # }
    def set_zoom(self, factor):
        self.zoom_factor = max(0.5, min(4.0, float(factor)))
        self.update_canvas_size()

    # {
    #   責務: [zoom_in: 表示倍率を1.25倍にする]
    #   処理: [現在倍率を拡大率として共通倍率設定へ渡す]
    #   引数: []
    #   戻り値: [なし。上限を超える場合はset_zoomが制限する]
    # }
    def zoom_in(self):
        self.set_zoom(self.zoom_factor * 1.25)

    # {
    #   責務: [zoom_out: 表示倍率を1.25分の1にする]
    #   処理: [現在倍率を縮小率として共通倍率設定へ渡す]
    #   引数: []
    #   戻り値: [なし。下限を下回る場合はset_zoomが制限する]
    # }
    def zoom_out(self):
        self.set_zoom(self.zoom_factor / 1.25)

    # {
    #   責務: [update_canvas: 合成画像を倍率付きでキャンバスへ描画する]
    #   処理: [
    #     1: 最近傍補間で表示倍率の画像を生成する
    #     2: 中央寄せ位置に画像項目を再作成し、グリッドより背面へ置く
    #   ]
    #   引数: []
    #   戻り値: [なし。Tk画像参照を保持して表示を更新する]
    # }
    def update_canvas(self):
        shape = (
            max(1, round(self.canvas_width * self.zoom_factor)),
            max(1, round(self.canvas_height * self.zoom_factor)),
        )
        self.photo = ImageTk.PhotoImage(self.image.resize(shape, Image.Resampling.NEAREST))
        viewport_width, viewport_height = self.viewport_size()
        origin = self.image_origin(viewport_width, viewport_height, *shape)
        self.canvas.delete("artwork")
        self.canvas.create_image(*origin, anchor="nw", image=self.photo, tags="artwork")
        self.canvas.tag_lower("artwork")
        self.canvas.image = self.photo
        self.draw_cursor()
