//! 任意の色を選ぶダイアログ。4方式（代表的な色・色相彩度明度・RGB・カラーコード）を切り替え、1つの色を共有する。
//! 同期の規則は ColorDialogState（画面に依存しない）に置き、テストで確かめる。画面の描画は show が行う。
//! 透明度は今回の対象外（設計書の未決 5-3）。確定の色は RGB で、透明度は呼び出し側が元の値を保つ。

use eframe::egui::{self, Color32, Sense, Stroke, StrokeKind};

use crate::color_model::{
    CODE_FORMAT_HINT, HUE_MAX, PERCENT_MAX, format_hex, hsv_to_rgb, parse_hex, rgb_to_hsv,
};
use crate::default_palette::DEFAULT_PALETTE;

/// {
///   責務: [DIALOG_TITLE: ダイアログの窓の題名]
///   処理: [固定の文字列を保持する]
///   フィールド: [日本語の題名]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [Python版の DIALOG_TITLE と同じ]
/// }
pub const DIALOG_TITLE: &str = "任意の色を選ぶ";

/// {
///   責務: [Mode: ダイアログの4方式を表す]
///   フィールド: [
///     Palette: 代表的な色（見本の一覧）,
///     Hsv: 色相・彩度・明度（スライダー）,
///     Rgb: RGB（赤・緑・青のスライダー）,
///     Code: カラーコード（#RRGGBB の入力欄）
///   ]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [並びは設計書の (a)〜(d) の順。ALL の順で切替ボタンを並べる]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Mode {
    Palette,
    Hsv,
    Rgb,
    Code,
}

impl Mode {
    /// {
    ///   責務: [ALL: 4方式を設計書の並び（(a)〜(d)）で並べた一覧]
    ///   処理: [列挙値を順に持つ定数を返す]
    ///   フィールド: [方式の列挙値の配列]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub const ALL: [Mode; 4] = [Mode::Palette, Mode::Hsv, Mode::Rgb, Mode::Code];

    /// {
    ///   責務: [label: 方式の切替ボタンに出す日本語の名前を返す]
    ///   処理: [方式ごとに固定の文字列を選ぶ]
    ///   引数: []
    ///   戻り値: [切替ボタンの文字]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn label(self) -> &'static str {
        match self {
            Self::Palette => "代表的な色",
            Self::Hsv => "色相・彩度・明度",
            Self::Rgb => "RGB",
            Self::Code => "カラーコード",
        }
    }
}

/// {
///   責務: [DialogEvent: ダイアログが閉じる理由を伝える]
///   フィールド: [
///     Confirmed: OKで確定した色（赤・緑・青）,
///     Cancelled: キャンセル・閉じる・Escで変更なし
///   ]
///   副作用: [なし]
///   エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DialogEvent {
    Confirmed([u8; 3]),
    Cancelled,
}

/// {
///   責務: [ColorDialogState: 4方式が共有する1つの色と、カラーコード入力の状態を保持する]
///   フィールド: [
///     mode: 今の方式,
///     rgb: 共有の色（赤・緑・青）,
///     hsv: 色相・彩度・明度の保持値（色相を丸めないための値）,
///     code_text: カラーコードの入力欄の文字,
///     code_error: 入力中のカラーコードの説明（正しい時と空欄の時はNone）
///   ]
///   副作用: [なし（値の変更だけを行う。窓は show が描く）]
///   エラー: [なし（不正な入力は code_error に記録する）]
///   補足: [方式の切替・色の変更は、このかたまりのメソッドを通して同期する]
/// }
#[derive(Debug, Clone, PartialEq)]
pub struct ColorDialogState {
    pub mode: Mode,
    rgb: [u8; 3],
    hsv: [f32; 3],
    code_text: String,
    code_error: Option<String>,
}

impl ColorDialogState {
    /// {
    ///   責務: [new: 初期色を共有の色にした状態を作る]
    ///   処理: [色相・彩度・明度を計算し、カラーコードの欄を初期色の表示にする。方式は代表的な色]
    ///   引数: [initial: 初期色（赤・緑・青）]
    ///   戻り値: [作った状態]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn new(initial: [u8; 3]) -> Self {
        Self {
            mode: Mode::Palette,
            rgb: initial,
            hsv: rgb_to_hsv(initial),
            code_text: format_hex(initial),
            code_error: None,
        }
    }

    /// {
    ///   責務: [rgb: 共有の色を返す]
    ///   処理: [保持している赤・緑・青を返す]
    ///   引数: []
    ///   戻り値: [赤・緑・青（0〜255）]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn rgb(&self) -> [u8; 3] {
        self.rgb
    }

    /// {
    ///   責務: [hsv: 色相・彩度・明度の保持値を返す]
    ///   処理: [保持している値を返す（色相は無彩色でも前の値を残す）]
    ///   引数: []
    ///   戻り値: [色相（0〜360）・彩度（0〜100）・明度（0〜100）]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn hsv(&self) -> [f32; 3] {
        self.hsv
    }

    /// {
    ///   責務: [code_text: カラーコードの入力欄の文字を返す]
    ///   処理: [保持している文字を借りて返す]
    ///   引数: []
    ///   戻り値: [入力欄の文字]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn code_text(&self) -> &str {
        &self.code_text
    }

    /// {
    ///   責務: [code_error: 入力中のカラーコードの説明を返す]
    ///   処理: [説明があれば借りて返す]
    ///   引数: []
    ///   戻り値: [不正な入力の説明。正しい時と空欄の時はNone]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn code_error(&self) -> Option<&str> {
        self.code_error.as_deref()
    }

    /// {
    ///   責務: [store: 共有の色を置き換え、カラーコードの表示を揃える]
    ///   処理: [色と色相・彩度・明度を入れ、入力欄を色の表示にして説明を消す]
    ///   引数: [rgb: 新しい色, hsv: 新しい色相・彩度・明度]
    ///   戻り値: [なし]
    ///   副作用: [共有の色・入力欄の文字・説明を変える]
    ///   エラー: [なし]
    /// }
    fn store(&mut self, rgb: [u8; 3], hsv: [f32; 3]) {
        self.rgb = rgb;
        self.hsv = hsv;
        self.code_text = format_hex(rgb);
        self.code_error = None;
    }

    /// {
    ///   責務: [set_rgb: RGBの値で共有の色を変え、全方式の表示を揃える]
    ///   処理: [色相・彩度・明度を計算し直して store する]
    ///   引数: [rgb: 新しい色（赤・緑・青）]
    ///   戻り値: [なし]
    ///   副作用: [共有の色と全方式の表示の元になる値を変える]
    ///   エラー: [なし]
    ///   補足: [無彩色の色相は0になる（Python版と同じ規則）]
    /// }
    pub fn set_rgb(&mut self, rgb: [u8; 3]) {
        self.store(rgb, rgb_to_hsv(rgb));
    }

    /// {
    ///   責務: [set_hsv: 色相・彩度・明度の値で共有の色を変え、全方式の表示を揃える]
    ///   処理: [値からRGBを計算し、色相の値はそのまま保持して store する]
    ///   引数: [hsv: 色相（0〜360）・彩度（0〜100）・明度（0〜100）]
    ///   戻り値: [なし]
    ///   副作用: [共有の色と全方式の表示の元になる値を変える]
    ///   エラー: [なし]
    ///   補足: [色相を保持するため、彩度0のスライダーを動かしても色相は失われない]
    /// }
    pub fn set_hsv(&mut self, hsv: [f32; 3]) {
        let rgb = hsv_to_rgb(hsv[0], hsv[1], hsv[2]);
        self.store(rgb, hsv);
    }

    /// {
    ///   責務: [pick_palette: 代表的な色の見本を押した時の色を共有の色にする]
    ///   処理: [見本の色を set_rgb へ渡す]
    ///   引数: [rgb: 見本の色（赤・緑・青）]
    ///   戻り値: [なし]
    ///   副作用: [共有の色を変える]
    ///   エラー: [なし]
    /// }
    pub fn pick_palette(&mut self, rgb: [u8; 3]) {
        self.set_rgb(rgb);
    }

    /// {
    ///   責務: [code_typed: カラーコードの入力中の文字を受け、説明だけを更新する]
    ///   処理: [空欄は説明なし、それ以外は解析して失敗の説明を入れる。共有の色は変えない]
    ///   引数: [text: 入力欄の新しい文字]
    ///   戻り値: [なし]
    ///   副作用: [入力欄の文字と説明を変える（確定はしない）]
    ///   エラー: [なし（不正な入力は説明として記録する）]
    ///   補足: [未決 5-1: 入力中は確定しない。Enter・欄を離れた時・OKで commit_code を呼ぶ]
    /// }
    pub fn code_typed(&mut self, text: String) {
        self.code_error = if text.trim().is_empty() {
            None
        } else {
            parse_hex(&text).err().map(|error| error.message())
        };
        self.code_text = text;
    }

    /// {
    ///   責務: [commit_code: カラーコードの入力を確定し、正しければ共有の色にする]
    ///   処理: [
    ///     1: 空欄なら色は変えず、説明を消して成功とする
    ///     2: 解析できれば共有の色と色相の値を入れ、入力欄の文字は残す
    ///     3: 解析できなければ説明を入れ、失敗とする
    ///   ]
    ///   引数: []
    ///   戻り値: [確定できた時は true、不正な入力の時は false]
    ///   副作用: [共有の色・説明を変えることがある]
    ///   エラー: [不正な入力は false と説明で返す（例外は使わない）]
    /// }
    pub fn commit_code(&mut self) -> bool {
        if self.code_text.trim().is_empty() {
            self.code_error = None;
            return true;
        }
        match parse_hex(&self.code_text) {
            Ok(rgb) => {
                self.rgb = rgb;
                self.hsv = rgb_to_hsv(rgb);
                self.code_error = None;
                true
            }
            Err(error) => {
                self.code_error = Some(error.message());
                false
            }
        }
    }

    /// {
    ///   責務: [set_mode: 方式を切り替え、切替先の表示を共有の色に揃える]
    ///   処理: [
    ///     1: 同じ方式なら何もしない
    ///     2: カラーコードの方式から離れる時は、入力を確定できた時だけ切り替える
    ///     3: 切り替えたら、カラーコードの欄を共有の色の表示にする
    ///   ]
    ///   引数: [mode: 切り替えたい方式]
    ///   戻り値: [切り替えた時は true、不正なカラーコードのため止めた時は false]
    ///   副作用: [方式とカラーコードの欄を変える]
    ///   エラー: [なし（不正な入力の時は方式を変えず false を返す）]
    /// }
    pub fn set_mode(&mut self, mode: Mode) -> bool {
        if mode == self.mode {
            return true;
        }
        if self.mode == Mode::Code && !self.commit_code() {
            return false;
        }
        self.mode = mode;
        self.code_text = format_hex(self.rgb);
        self.code_error = None;
        true
    }

    /// {
    ///   責務: [ok: OKが押された時に、確定する色を決める]
    ///   処理: [カラーコードの入力を確定し、成功した時だけ共有の色を返す]
    ///   引数: []
    ///   戻り値: [確定した色（赤・緑・青）。カラーコードが不正な時はNone（閉じない）]
    ///   副作用: [カラーコードの確定（commit_code）を行う]
    ///   エラー: [なし]
    /// }
    pub fn ok(&mut self) -> Option<[u8; 3]> {
        if self.commit_code() {
            Some(self.rgb)
        } else {
            None
        }
    }
}

/// {
///   責務: [text_color_for: 色の上に載せる文字の色を、明るさで黒か白に決める]
///   処理: [輝度を近似（0.299R+0.587G+0.114B）し、明るければ黒、暗ければ白を返す]
///   引数: [rgb: 背景の色（赤・緑・青）]
///   戻り値: [文字の色]
///   副作用: [なし]
///   エラー: [なし]
/// }
fn text_color_for(rgb: [u8; 3]) -> Color32 {
    let luminance =
        0.299 * f32::from(rgb[0]) + 0.587 * f32::from(rgb[1]) + 0.114 * f32::from(rgb[2]);
    if luminance > 128.0 {
        Color32::BLACK
    } else {
        Color32::WHITE
    }
}

/// {
///   責務: [show: 4方式のダイアログを描き、閉じる理由があれば返す]
///   処理: [
///     1: 窓を描き、方式の切替・各方式の欄・現在の色・OKとキャンセルを置く
///     2: 窓の×が押された時とEscの時はキャンセルとする
///   ]
///   引数: [ctx: 画面全体のコンテキスト, state: ダイアログの状態（変更される）]
///   戻り値: [閉じる時は Some（確定かキャンセル）、開いたままは None]
///   副作用: [窓を描く。状態を変えることがある]
///   エラー: [なし]
/// }
pub fn show(ctx: &egui::Context, state: &mut ColorDialogState) -> Option<DialogEvent> {
    let mut event = None;
    let mut open = true;
    let _response = egui::Window::new(DIALOG_TITLE)
        .collapsible(false)
        .resizable(false)
        .open(&mut open)
        .show(ctx, |ui| {
            event = dialog_body(ui, state);
        });
    if !open {
        return Some(DialogEvent::Cancelled);
    }
    if event.is_none() && ctx.input(|input| input.key_pressed(egui::Key::Escape)) {
        return Some(DialogEvent::Cancelled);
    }
    event
}

/// {
///   責務: [dialog_body: 窓の中身（方式の切替・各方式の欄・現在の色・OKとキャンセル）を描く]
///   処理: [切替ボタン、今の方式の欄、現在の色の表示、OKとキャンセルの順に置く]
///   引数: [ui: 窓の描画先, state: ダイアログの状態（変更される）]
///   戻り値: [閉じる時は Some、開いたままは None]
///   副作用: [部品を描き、押された操作を状態へ反映する]
///   エラー: [なし]
/// }
fn dialog_body(ui: &mut egui::Ui, state: &mut ColorDialogState) -> Option<DialogEvent> {
    ui.horizontal(|ui| {
        for mode in Mode::ALL {
            if ui
                .selectable_label(state.mode == mode, mode.label())
                .clicked()
            {
                state.set_mode(mode);
            }
        }
    });
    ui.separator();
    match state.mode {
        Mode::Palette => palette_body(ui, state),
        Mode::Hsv => hsv_body(ui, state),
        Mode::Rgb => rgb_body(ui, state),
        Mode::Code => code_body(ui, state),
    }
    ui.separator();
    preview(ui, state.rgb());
    let mut event = None;
    ui.horizontal(|ui| {
        if ui.button("OK").clicked()
            && let Some(rgb) = state.ok()
        {
            event = Some(DialogEvent::Confirmed(rgb));
        }
        if ui.button("キャンセル").clicked() {
            event = Some(DialogEvent::Cancelled);
        }
    });
    event
}

/// {
///   責務: [palette_body: 代表的な色の見本を並べ、押された色を共有の色にする]
///   処理: [既定パレットの14色をボタンにして並べ、押されたら pick_palette を呼ぶ]
///   引数: [ui: 描画先, state: ダイアログの状態（変更される）]
///   戻り値: [なし]
///   副作用: [見本を描き、押されたら共有の色を変える]
///   エラー: [なし]
/// }
fn palette_body(ui: &mut egui::Ui, state: &mut ColorDialogState) {
    ui.horizontal_wrapped(|ui| {
        for rgb in DEFAULT_PALETTE {
            let swatch = egui::Button::new("")
                .fill(Color32::from_rgb(rgb[0], rgb[1], rgb[2]))
                .min_size(egui::vec2(28.0, 28.0));
            if ui.add(swatch).on_hover_text(format_hex(rgb)).clicked() {
                state.pick_palette(rgb);
            }
        }
    });
}

/// {
///   責務: [hsv_body: 色相・彩度・明度のスライダーを描き、動かした値を共有の色にする]
///   処理: [3本のスライダーを描き、どれかが変わったら set_hsv を呼ぶ]
///   引数: [ui: 描画先, state: ダイアログの状態（変更される）]
///   戻り値: [なし]
///   副作用: [スライダーを描き、動かされたら共有の色を変える]
///   エラー: [なし]
/// }
fn hsv_body(ui: &mut egui::Ui, state: &mut ColorDialogState) {
    let mut hsv = state.hsv();
    let mut changed = false;
    changed |= ui
        .add(
            egui::Slider::new(&mut hsv[0], 0.0..=HUE_MAX)
                .text("色相（0〜360）")
                .fixed_decimals(0),
        )
        .changed();
    changed |= ui
        .add(
            egui::Slider::new(&mut hsv[1], 0.0..=PERCENT_MAX)
                .text("彩度（0〜100）")
                .fixed_decimals(0),
        )
        .changed();
    changed |= ui
        .add(
            egui::Slider::new(&mut hsv[2], 0.0..=PERCENT_MAX)
                .text("明度（0〜100）")
                .fixed_decimals(0),
        )
        .changed();
    if changed {
        state.set_hsv(hsv);
    }
}

/// {
///   責務: [rgb_body: 赤・緑・青のスライダーを描き、動かした値を共有の色にする]
///   処理: [3本のスライダー（数値入力つき）を描き、どれかが変わったら set_rgb を呼ぶ]
///   引数: [ui: 描画先, state: ダイアログの状態（変更される）]
///   戻り値: [なし]
///   副作用: [スライダーを描き、動かされたら共有の色を変える]
///   エラー: [なし]
/// }
fn rgb_body(ui: &mut egui::Ui, state: &mut ColorDialogState) {
    let mut rgb = state.rgb();
    let mut changed = false;
    for (index, label) in ["赤（0〜255）", "緑（0〜255）", "青（0〜255）"]
        .into_iter()
        .enumerate()
    {
        changed |= ui
            .add(egui::Slider::new(&mut rgb[index], 0..=255).text(label))
            .changed();
    }
    if changed {
        state.set_rgb(rgb);
    }
}

/// {
///   責務: [code_body: カラーコードの入力欄を描き、不正な入力は枠を赤くして説明を出す]
///   処理: [
///     1: 入力が変わったら code_typed を呼ぶ（確定はしない）
///     2: Enterや欄を離れた時は commit_code を呼ぶ
///     3: 説明があれば枠を赤くし、正しい形式の説明を表示する
///   ]
///   引数: [ui: 描画先, state: ダイアログの状態（変更される）]
///   戻り値: [なし]
///   副作用: [入力欄を描き、入力と確定を状態へ反映する]
///   エラー: [なし]
/// }
fn code_body(ui: &mut egui::Ui, state: &mut ColorDialogState) {
    let mut text = state.code_text().to_owned();
    let response = ui.add(egui::TextEdit::singleline(&mut text).desired_width(160.0));
    if response.changed() {
        state.code_typed(text);
    }
    if response.lost_focus() {
        let _committed = state.commit_code();
    }
    if state.code_error().is_some() {
        ui.painter().rect_stroke(
            response.rect,
            0.0,
            Stroke::new(2.0, Color32::RED),
            StrokeKind::Outside,
        );
    }
    match state.code_error() {
        Some(message) => {
            ui.colored_label(Color32::RED, message);
        }
        None => {
            ui.label(CODE_FORMAT_HINT);
        }
    }
}

/// {
///   責務: [preview: 共有の色の見本と、その16進数の表示を描く]
///   処理: [色で塗った帯を描き、中央に「現在の色 #RRGGBB」を文字色を変えて載せる]
///   引数: [ui: 描画先, rgb: 共有の色（赤・緑・青）]
///   戻り値: [なし]
///   副作用: [帯と文字を描く]
///   エラー: [なし]
/// }
fn preview(ui: &mut egui::Ui, rgb: [u8; 3]) {
    let (rect, _response) = ui.allocate_exact_size(egui::vec2(260.0, 28.0), Sense::hover());
    let painter = ui.painter();
    painter.rect_filled(rect, 0.0, Color32::from_rgb(rgb[0], rgb[1], rgb[2]));
    painter.text(
        rect.center(),
        egui::Align2::CENTER_CENTER,
        format!("現在の色 {}", format_hex(rgb)),
        egui::FontId::proportional(14.0),
        text_color_for(rgb),
    );
}

#[cfg(test)]
mod tests {
    use super::{ColorDialogState, DialogEvent, Mode};

    /// {
    ///   責務: [set_rgb_updates_every_view: RGBで変えた色が、カラーコードと色相・彩度・明度へ反映されることを確かめる]
    ///   処理: [赤を設定し、HSVの値とカラーコードの文字を調べる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn set_rgb_updates_every_view() {
        let mut state = ColorDialogState::new([20, 20, 20]);
        state.set_rgb([255, 0, 0]);
        assert_eq!(state.rgb(), [255, 0, 0]);
        assert_eq!(state.hsv(), [0.0, 100.0, 100.0]);
        assert_eq!(state.code_text(), "#FF0000");
        assert_eq!(state.code_error(), None);
    }

    /// {
    ///   責務: [set_hsv_updates_rgb_and_code: 色相の値で変えた色が、RGBとカラーコードへ反映されることを確かめる]
    ///   処理: [色相120を設定し、RGBとカラーコードの文字を調べる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn set_hsv_updates_rgb_and_code() {
        let mut state = ColorDialogState::new([0, 0, 0]);
        state.set_hsv([120.0, 100.0, 100.0]);
        assert_eq!(state.rgb(), [0, 255, 0]);
        assert_eq!(state.code_text(), "#00FF00");
    }

    /// {
    ///   責務: [hue_survives_greyscale_hsv_edit: 彩度0にしても色相の値が失われないことを確かめる]
    ///   処理: [色相200・彩度0で設定し、保持している色相の値が200のままかを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn hue_survives_greyscale_hsv_edit() {
        let mut state = ColorDialogState::new([10, 20, 30]);
        state.set_hsv([200.0, 0.0, 50.0]);
        assert_eq!(state.hsv()[0], 200.0);
        assert_eq!(state.rgb(), [128, 128, 128]);
    }

    /// {
    ///   責務: [typed_invalid_code_does_not_change_color: 入力中の不正なカラーコードは確定せず、色を変えないことを確かめる]
    ///   処理: [不正な文字を入力し、共有の色は変わらず説明だけが出ることを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn typed_invalid_code_does_not_change_color() {
        let mut state = ColorDialogState::new([1, 2, 3]);
        state.code_typed("#12".to_owned());
        assert_eq!(state.rgb(), [1, 2, 3]);
        assert!(state.code_error().unwrap().contains("正しい形式: #RRGGBB"));
    }

    /// {
    ///   責務: [empty_code_is_not_an_error: 空欄は説明を出さず、確定しても色を変えないことを確かめる]
    ///   処理: [空欄を入力し、説明がないことと確定の結果を見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn empty_code_is_not_an_error() {
        let mut state = ColorDialogState::new([1, 2, 3]);
        state.code_typed("  ".to_owned());
        assert_eq!(state.code_error(), None);
        assert!(state.commit_code());
        assert_eq!(state.rgb(), [1, 2, 3]);
    }

    /// {
    ///   責務: [commit_valid_code_updates_color: 正しいカラーコードを確定すると共有の色と色相が変わることを確かめる]
    ///   処理: [短い形式の入力を確定し、RGBと色相の値を調べる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn commit_valid_code_updates_color() {
        let mut state = ColorDialogState::new([0, 0, 0]);
        state.code_typed("#f00".to_owned());
        assert!(state.commit_code());
        assert_eq!(state.rgb(), [255, 0, 0]);
        assert_eq!(state.hsv(), [0.0, 100.0, 100.0]);
        assert_eq!(state.code_error(), None);
    }

    /// {
    ///   責務: [mode_switch_blocked_by_invalid_code: 不正なカラーコードの欄からは他の方式へ移れないことを確かめる]
    ///   処理: [カラーコードの方式で不正な入力をし、別の方式へ切り替えを試み、方式が変わらないことを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn mode_switch_blocked_by_invalid_code() {
        let mut state = ColorDialogState::new([9, 9, 9]);
        assert!(state.set_mode(Mode::Code));
        state.code_typed("zz".to_owned());
        assert!(!state.set_mode(Mode::Rgb));
        assert_eq!(state.mode, Mode::Code);
        assert!(state.code_error().is_some());
    }

    /// {
    ///   責務: [mode_switch_after_valid_code_refreshes_text: 正しい入力のあと方式を変えると、欄が色の表示に揃うことを確かめる]
    ///   処理: [有効な入力を残して別の方式へ切り替え、カラーコードの欄が現在の色の表示になるかを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn mode_switch_after_valid_code_refreshes_text() {
        let mut state = ColorDialogState::new([0, 0, 0]);
        assert!(state.set_mode(Mode::Code));
        state.code_typed("abc".to_owned());
        assert!(state.set_mode(Mode::Hsv));
        assert_eq!(state.mode, Mode::Hsv);
        assert_eq!(state.rgb(), [0xAA, 0xBB, 0xCC]);
        assert_eq!(state.code_text(), "#AABBCC");
    }

    /// {
    ///   責務: [ok_refuses_invalid_code: OKは不正なカラーコードでは確定せず、正しい時だけ色を返すことを確かめる]
    ///   処理: [不正な入力でOKを押し、None。正しい入力に直してOKを押し、その色が返るかを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn ok_refuses_invalid_code() {
        let mut state = ColorDialogState::new([5, 5, 5]);
        state.set_mode(Mode::Code);
        state.code_typed("#GG0000".to_owned());
        assert_eq!(state.ok(), None);
        state.code_typed("#10ff20".to_owned());
        assert_eq!(state.ok(), Some([16, 255, 32]));
    }

    /// {
    ///   責務: [dialog_event_carries_color: 確定の結果が色を運ぶことを確かめる]
    ///   処理: [確定とキャンセルの値を作り、区別できることを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn dialog_event_carries_color() {
        assert_ne!(DialogEvent::Confirmed([1, 2, 3]), DialogEvent::Cancelled);
        assert_eq!(
            DialogEvent::Confirmed([1, 2, 3]),
            DialogEvent::Confirmed([1, 2, 3])
        );
    }
}
