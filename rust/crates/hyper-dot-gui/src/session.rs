//! 作品の編集セッション。描画・消去・塗りつぶし・レイヤー操作・取り消し・やり直し・保存・読込を担い、eframe（画面）には依存しない。

use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use hyper_dot_core::canvas_limits::{
    DEFAULT_MAX_PIXELS, default_canvas_limits_path, read_canvas_limits,
};
use hyper_dot_core::image_fit::add_image_layer;
use hyper_dot_core::layered_canvas::{LayeredCanvas, MoveDirection};
use hyper_dot_core::raster::{Color, Raster};
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::resolution_field::DetailPolicy;

///  {
///    責務: [Session: 編集中の作品と現在のファイルパスを保持する]
///    フィールド: [
///   canvas: 編集中の作品（変更は必ずLayeredCanvasのメソッドを通す）,
///   path: 直近に保存または読込したファイルパス（まだ無いときはNone）,
///   revision: 作品を変えるたびに増える版番号,
///   saved_revision: 保存・読込・新規作成の時点の版番号（revision と違えば未保存の変更あり）
///   ]
///    補足: [取り消しで保存時点に戻っても未保存として扱う（安全側。Python版は版番号が戻れば保存済みに戻る）]
/// }
pub struct Session {
    canvas: LayeredCanvas,
    path: Option<PathBuf>,
    revision: u64,
    saved_revision: u64,
}

impl Session {
    ///  {
    ///    責務: [new: 指定の解像度の空の作品でセッションを作る]
    ///    処理: [LayeredCanvasを作り、ファイルパスなしで包む]
    ///    引数: [resolution: 作品の解像度]
    ///    戻り値: [Session。作れないときは説明の文字列]
    /// }
    pub fn new(resolution: Resolution) -> Result<Self, String> {
        let canvas = LayeredCanvas::new(resolution).map_err(|error| error.to_string())?;
        Ok(Self {
            canvas,
            path: None,
            revision: 0,
            saved_revision: 0,
        })
    }

    ///  {
    ///    責務: [paint: 範囲内の画素を指定色で塗る]
    ///    処理: [範囲外なら何もしない。範囲内ならLayeredCanvasの描画へ委譲する（細部は保持）]
    ///    引数: [x: 横座標, y: 縦座標, color: RGBA8の色]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    pub fn paint(&mut self, x: u32, y: u32, color: Color) -> Result<(), String> {
        if !self.contains(x, y) {
            return Ok(());
        }
        self.canvas
            .paint(x, y, color, DetailPolicy::Preserve)
            .map(|_| ())
            .map_err(|error| error.to_string())
            .inspect(|()| self.revision += 1)
    }

    ///  {
    ///    責務: [erase: 範囲内の画素を透明にする]
    ///    処理: [範囲外なら何もしない。範囲内ならLayeredCanvasの消去へ委譲する（細部は保持）]
    ///    引数: [x: 横座標, y: 縦座標]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    pub fn erase(&mut self, x: u32, y: u32) -> Result<(), String> {
        if !self.contains(x, y) {
            return Ok(());
        }
        self.canvas
            .erase(x, y, DetailPolicy::Preserve)
            .map(|_| ())
            .map_err(|error| error.to_string())
            .inspect(|()| self.revision += 1)
    }

    ///  {
    ///    責務: [fill: 範囲内の起点から、同色でつながった4近傍の領域を指定色で塗りつぶす]
    ///    処理: [範囲外なら何もしない。範囲内ならLayeredCanvasの塗りつぶしへ委譲する（細部は保持）。実際に塗った時だけ版番号を進める]
    ///    引数: [x: 起点の横座標, y: 起点の縦座標, color: RGBA8の色]
    ///    戻り値: [塗った画素数（変化なしは0）。失敗は説明の文字列]
    ///    エラー: [Coreの塗りつぶしが失敗した場合は状態を変えず説明を返す]
    ///    補足: [取り消し・やり直しは通常の編集と同じ履歴で扱う（1回の塗りつぶしが1段階）]
    /// }
    pub fn fill(&mut self, x: u32, y: u32, color: Color) -> Result<usize, String> {
        if !self.contains(x, y) {
            return Ok(0);
        }
        let count = self
            .canvas
            .fill(x, y, color, DetailPolicy::Preserve)
            .map_err(|error| error.to_string())?;
        if count > 0 {
            self.revision += 1;
        }
        Ok(count)
    }

    ///  {
    ///    責務: [layers: 下層から上層の順に、レイヤー名と表示状態を返す]
    ///    処理: [LayeredCanvasの名前の一覧に、各レイヤーの表示状態を添える]
    ///    引数: [self: 対象のセッション]
    ///    戻り値: [(名前, 表示中なら真) の列]
    ///    副作用: [なし]
    ///    エラー: [なし]
    /// }
    pub fn layers(&self) -> Vec<(String, bool)> {
        self.canvas
            .layer_names()
            .into_iter()
            .map(|name| {
                let visible = self.canvas.is_layer_visible(Some(name)).unwrap_or(false);
                (name.to_owned(), visible)
            })
            .collect()
    }

    ///  {
    ///    責務: [active_layer: 選択中のレイヤー名を返す]
    ///    処理: [LayeredCanvasの選択中の名前を読む]
    ///    引数: [self: 対象のセッション]
    ///    戻り値: [レイヤー名]
    ///    副作用: [なし]
    ///    エラー: [なし]
    /// }
    pub fn active_layer(&self) -> &str {
        self.canvas.active_layer()
    }

    ///  {
    ///    責務: [add_layer: 空のレイヤーを最上層へ追加して選択する]
    ///    処理: [LayeredCanvasの追加へ委譲し、成功したら版番号を進める（取り消し1回分）]
    ///    引数: [name: 新しいレイヤー名]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    ///    副作用: [作品にレイヤーが増え、選択が移る]
    ///    エラー: [空名・重複・層数や画素数の上限超過は作品を変えず説明を返す]
    /// }
    pub fn add_layer(&mut self, name: &str) -> Result<(), String> {
        self.canvas
            .add_layer(name)
            .map_err(|error| error.to_string())
            .inspect(|()| self.revision += 1)
    }

    ///  {
    ///    責務: [select_layer: 編集対象のレイヤーを切り替える]
    ///    処理: [LayeredCanvasの選択へ委譲し、選択が変わった時だけ版番号を進める（選択は保存内容に含まれるため）]
    ///    引数: [name: 選択するレイヤー名]
    ///    戻り値: [選択が変わればOk(true)、同じならOk(false)。失敗は説明の文字列]
    ///    副作用: [選択と版番号を変える]
    ///    エラー: [存在しない名前は作品を変えず説明を返す]
    ///    補足: [Python版と同じく、選択は取り消しの履歴に積まない]
    /// }
    pub fn select_layer(&mut self, name: &str) -> Result<bool, String> {
        let changed = self.canvas.active_layer() != name;
        self.canvas
            .select_layer(name)
            .map_err(|error| error.to_string())?;
        if changed {
            self.revision += 1;
        }
        Ok(changed)
    }

    ///  {
    ///    責務: [remove_layer: 選択中のレイヤーを削除する]
    ///    処理: [LayeredCanvasの削除へ委譲し、成功したら版番号を進める（取り消し1回分）]
    ///    引数: [self: 対象のセッション]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    ///    副作用: [作品のレイヤーが減り、選択は最下層へ移る]
    ///    エラー: [最後の1層は削除できず、作品を変えず説明を返す]
    /// }
    pub fn remove_layer(&mut self) -> Result<(), String> {
        self.canvas
            .remove_layer(None)
            .map_err(|error| error.to_string())
            .inspect(|()| self.revision += 1)
    }

    ///  {
    ///    責務: [set_layer_visibility: 指定のレイヤーの表示・非表示を切り替える]
    ///    処理: [LayeredCanvasへ委譲し、変わった時だけ版番号を進める（取り消し1回分）]
    ///    引数: [name: 対象のレイヤー名, visible: 新しい表示状態]
    ///    戻り値: [変更したらOk(true)、同じ状態ならOk(false)。失敗は説明の文字列]
    ///    副作用: [表示状態と版番号を変える]
    ///    エラー: [存在しない名前は作品を変えず説明を返す]
    /// }
    pub fn set_layer_visibility(&mut self, name: &str, visible: bool) -> Result<bool, String> {
        let result = self
            .canvas
            .set_layer_visibility(visible, Some(name))
            .map_err(|error| error.to_string());
        self.note_change(&result);
        result
    }

    ///  {
    ///    責務: [rename_layer: 選択中のレイヤーの名前を変える]
    ///    処理: [LayeredCanvasの改名へ委譲し、変わった時だけ版番号を進める（取り消し1回分）]
    ///    引数: [new_name: 新しい名前]
    ///    戻り値: [変更したらOk(true)、同じ名前ならOk(false)。失敗は説明の文字列]
    ///    副作用: [レイヤー名と版番号を変える]
    ///    エラー: [空名・重複は作品を変えず説明を返す]
    /// }
    pub fn rename_layer(&mut self, new_name: &str) -> Result<bool, String> {
        let result = self
            .canvas
            .rename_layer(new_name, None)
            .map_err(|error| error.to_string());
        self.note_change(&result);
        result
    }

    ///  {
    ///    責務: [move_layer: 選択中のレイヤーを合成順で1段動かす]
    ///    処理: [LayeredCanvasの移動へ委譲し、動いた時だけ版番号を進める（取り消し1回分）]
    ///    引数: [direction: 上層側か下層側か]
    ///    戻り値: [動いたらOk(true)、端ならOk(false)。失敗は説明の文字列]
    ///    副作用: [レイヤーの順と版番号を変える]
    ///    エラー: [移動の失敗は作品を変えず説明を返す]
    /// }
    pub fn move_layer(&mut self, direction: MoveDirection) -> Result<bool, String> {
        let result = self
            .canvas
            .move_layer(direction, None)
            .map_err(|error| error.to_string());
        self.note_change(&result);
        result
    }

    ///  {
    ///    責務: [undo: 直前の編集を取り消す]
    ///    処理: [LayeredCanvasの取り消しへ委譲する]
    ///    引数: []
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    pub fn undo(&mut self) -> Result<(), String> {
        self.canvas
            .undo()
            .map(|_| ())
            .map_err(|error| error.to_string())
            .inspect(|()| self.revision += 1)
    }

    ///  {
    ///    責務: [redo: 取り消した編集をやり直す]
    ///    処理: [LayeredCanvasのやり直しへ委譲する]
    ///    引数: []
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    pub fn redo(&mut self) -> Result<(), String> {
        self.canvas
            .redo()
            .map(|_| ())
            .map_err(|error| error.to_string())
            .inspect(|()| self.revision += 1)
    }

    ///  {
    ///    責務: [save: 作品をJSON v2としてファイルへ保存する]
    ///    処理: [JSONへ変換し、同じ場所の一時ファイルへ書いてから置き換える。失敗時は既存ファイルを壊さず、パスも変えない]
    ///    引数: [path: 保存先のファイルパス]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    pub fn save(&mut self, path: &Path) -> Result<(), String> {
        let text = self.canvas.to_json().map_err(|error| error.to_string())?;
        write_atomically(path, text.as_bytes())?;
        self.path = Some(path.to_path_buf());
        self.saved_revision = self.revision;
        Ok(())
    }

    #[cfg(any(target_arch = "wasm32", test))]
    ///  {
    ///    責務: [save_to_text: 作品をJSON v2の文字列にし、保存済みとして記録する（ファイルに触れない）]
    ///    処理: [JSONへ変換し、成功したら保存先名と保存済みの版番号を更新する。失敗時は何も変えない]
    ///    引数: [path: 保存先の名前（ブラウザではダウンロード名）]
    ///    戻り値: [JSON v2の文字列。失敗は説明の文字列]
    /// }
    pub fn save_to_text(&mut self, path: &Path) -> Result<String, String> {
        let text = self.canvas.to_json().map_err(|error| error.to_string())?;
        self.path = Some(path.to_path_buf());
        self.saved_revision = self.revision;
        Ok(text)
    }

    ///  {
    ///    責務: [from_json_text: JSON v2の文字列から新しいセッションを作る（ファイルに触れない）]
    ///    処理: [設定の上限内でJSONを解釈し、成功したときだけSessionを作る]
    ///    引数: [text: JSON v2の文字列, path: 読込元の名前, max_pixels: 合計画素数の上限]
    ///    戻り値: [読み込んだSession。失敗は説明の文字列]
    /// }
    pub fn from_json_text(text: &str, path: &Path, max_pixels: u64) -> Result<Self, String> {
        let canvas =
            LayeredCanvas::from_json_within(text, max_pixels).map_err(|error| error.to_string())?;
        Ok(Self {
            canvas,
            path: Some(path.to_path_buf()),
            revision: 0,
            saved_revision: 0,
        })
    }

    ///  {
    ///    責務: [export_png: 表示中の画像をPNGとしてファイルへ書き出す]
    ///    処理: [全レイヤーを合成し、Coreのto_pngでPNGにしてから同じ場所の一時ファイルへ書いて置き換える。作品と保存先パスは変えない]
    ///    引数: [path: 書き出し先のファイルパス]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    pub fn export_png(&self, path: &Path) -> Result<(), String> {
        let bytes = self
            .composite()?
            .to_png()
            .map_err(|error| error.to_string())?;
        write_atomically(path, &bytes)
    }

    ///  {
    ///    責務: [export_png_sized: 表示中の画像を指定の解像度のPNGとして書き出す]
    ///    処理: [大きさの指定が無ければ export_png と同じ。あれば自然な解像度以上の大きさへ最近傍で拡大して、一時ファイル経由で置き換える]
    ///    引数: [path: 書き出し先, size: 書き出す解像度（Noneは作品の大きさ）]
    ///    戻り値: [書き出した画像の(幅, 高さ)。失敗は説明の文字列（既存のファイルは変えない）]
    /// }
    pub fn export_png_sized(
        &self,
        path: &Path,
        size: Option<Resolution>,
    ) -> Result<(u32, u32), String> {
        let raster = match size {
            Some(target) => self.canvas.composite_scaled(target),
            None => self.canvas.composite(),
        }
        .map_err(|error| error.to_string())?;
        let bytes = raster.to_png().map_err(|error| error.to_string())?;
        write_atomically(path, &bytes)?;
        Ok((raster.resolution().width(), raster.resolution().height()))
    }

    ///  {
    ///    責務: [load: JSON v2の作品をファイルから読み込み、新しいセッションを作る]
    ///    処理: [読込とJSON解釈が成功したときだけSessionを作る。失敗時は何も変えない]
    ///    引数: [path: 読込元のファイルパス]
    ///    戻り値: [読み込んだSession。失敗は説明の文字列]
    /// }
    pub fn load(path: &Path) -> Result<Self, String> {
        let text = std::fs::read_to_string(path).map_err(|error| error.to_string())?;
        Self::from_json_text(&text, path, pixel_budget()?)
    }

    ///  {
    ///    責務: [resolution: 作品の解像度を返す]
    ///    処理: [LayeredCanvasの解像度を読む]
    ///    引数: []
    ///    戻り値: [作品の解像度]
    /// }
    pub fn resolution(&self) -> Resolution {
        self.canvas.resolution()
    }

    ///  {
    ///    責務: [max_pixels: 作品の合計画素数の上限（画素数）を返す]
    ///    処理: [LayeredCanvasに格納している上限を読む]
    ///    引数: [self: 対象のセッション]
    ///    戻り値: [合計画素数の上限（画素数）]
    ///    副作用: [なし]
    ///    エラー: [なし]
    /// }
    pub fn max_pixels(&self) -> u64 {
        self.canvas.pixel_budget()
    }

    ///  {
    ///    責務: [set_max_pixels: 開いている作品の合計画素数の上限を変える]
    ///    処理: [LayeredCanvasの上限を入れ替える。判定はせず、既存の画素と履歴は変えない]
    ///    引数: [self: 対象のセッション, max_pixels: 新しい上限（画素数）]
    ///    戻り値: [なし]
    ///    副作用: [作品の上限の値を変える]
    ///    エラー: [なし]
    /// }
    pub fn set_max_pixels(&mut self, max_pixels: u64) {
        self.canvas.set_pixel_budget(max_pixels);
    }

    ///  {
    ///    責務: [upscale: 論理解像度の縦横を2倍にする]
    ///    処理: [LayeredCanvasの解像度アップへ委譲する。上限超過は変更せず説明を返す]
    ///    引数: []
    ///    戻り値: [変更したらOk(true)、不要ならOk(false)。失敗は説明の文字列]
    /// }
    pub fn upscale(&mut self) -> Result<bool, String> {
        let result = self.canvas.upscale().map_err(|error| error.to_string());
        self.note_change(&result);
        result
    }

    ///  {
    ///    責務: [halve: 論理解像度の縦横を2で割り切り捨てる（最小1）]
    ///    処理: [LayeredCanvasの半分の処理へ委譲する。奇数の辺は1画素ずれる]
    ///    引数: []
    ///    戻り値: [変更したらOk(true)、不要ならOk(false)。失敗は説明の文字列]
    /// }
    pub fn halve(&mut self) -> Result<bool, String> {
        let result = self.canvas.halve().map_err(|error| error.to_string());
        self.note_change(&result);
        result
    }

    ///  {
    ///    責務: [resize: 任意の幅と高さの論理解像度へ変える]
    ///    処理: [幅と高さを正の解像度に検証し、上限内ならLayeredCanvasで細部を保持して変える]
    ///    引数: [width: 新しい幅, height: 新しい高さ]
    ///    戻り値: [変更したらOk(true)、不要ならOk(false)。0や上限超過は作品を変えず説明を返す]
    /// }
    pub fn resize(&mut self, width: u32, height: u32) -> Result<bool, String> {
        let resolution = Resolution::new(width, height).map_err(|error| error.to_string())?;
        let result = self
            .canvas
            .resize_within_limits(resolution)
            .map_err(|error| error.to_string());
        self.note_change(&result);
        result
    }

    ///  {
    ///    責務: [can_undo: 取り消せる編集があるかを返す]
    ///    処理: [LayeredCanvasの状態を読む]
    ///    引数: []
    ///    戻り値: [取り消せるなら真]
    /// }
    pub fn can_undo(&self) -> bool {
        self.canvas.can_undo()
    }

    ///  {
    ///    責務: [can_redo: やり直せる編集があるかを返す]
    ///    処理: [LayeredCanvasの状態を読む]
    ///    引数: []
    ///    戻り値: [やり直せるなら真]
    /// }
    pub fn can_redo(&self) -> bool {
        self.canvas.can_redo()
    }

    ///  {
    ///    責務: [composite: 表示用に全レイヤーを合成した画像を返す]
    ///    処理: [LayeredCanvasの合成へ委譲する]
    ///    引数: []
    ///    戻り値: [合成した画像。失敗は説明の文字列]
    /// }
    pub fn composite(&self) -> Result<Raster, String> {
        self.canvas.composite().map_err(|error| error.to_string())
    }

    ///  {
    ///    責務: [path: 直近に保存または読込したファイルパスを返す]
    ///    処理: [保持している値をそのまま参照する]
    ///    引数: []
    ///    戻り値: [パス。まだ無いときはNone]
    /// }
    pub fn path(&self) -> Option<&Path> {
        self.path.as_deref()
    }

    ///  {
    ///    責務: [is_dirty: 保存・読込・新規作成のあとに作品が変わったかを返す]
    ///    処理: [版番号を保存時点の版番号と比べる]
    ///    引数: []
    ///    戻り値: [未保存の変更があれば真]
    /// }
    pub fn is_dirty(&self) -> bool {
        self.revision != self.saved_revision
    }

    ///  {
    ///    責務: [blank_like: 同じ解像度・同じ上限で、保存先のない空の新しい作品を作る]
    ///    処理: [今の解像度で新しいSessionを作り、合計画素数の上限を引き継ぐ。今の作品は変えない]
    ///    引数: []
    ///    戻り値: [保存済みの基準を持つ空のSession。作れなければ説明の文字列]
    /// }
    pub fn blank_like(&self) -> Result<Self, String> {
        let mut fresh = Self::new(self.resolution())?;
        fresh.set_max_pixels(self.max_pixels());
        Ok(fresh)
    }

    ///  {
    ///    責務: [import_image: 画像ファイルを通常のレイヤーとして最上位へ追加する]
    ///    処理: [image_file の読込（CLIと同じ復号器）で復号し、Coreの add_image_layer で縮小・中央配置して加える。失敗時は作品を変えない]
    ///    引数: [path: 画像ファイルのパス]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    pub fn import_image(&mut self, path: &Path) -> Result<(), String> {
        let image = crate::image_file::read_image(path)?;
        add_image_layer(&mut self.canvas, &image)
            .map_err(|error| error.to_string())
            .inspect(|()| self.revision += 1)
    }

    ///  {
    ///    責務: [note_change: 変更の有無を返す操作が実際に変えた時だけ版番号を進める]
    ///    処理: [結果が Ok(true) なら版番号を1つ進める]
    ///    引数: [result: 操作の結果]
    ///    戻り値: [なし]
    /// }
    fn note_change(&mut self, result: &Result<bool, String>) {
        if matches!(result, Ok(true)) {
            self.revision += 1;
        }
    }

    ///  {
    ///    責務: [contains: 座標が作品の範囲内かを判定する]
    ///    処理: [解像度と座標を比べる]
    ///    引数: [x: 横座標, y: 縦座標]
    ///    戻り値: [範囲内なら真]
    /// }
    fn contains(&self, x: u32, y: u32) -> bool {
        let resolution = self.canvas.resolution();
        x < resolution.width() && y < resolution.height()
    }
}

///  {
///    責務: [write_atomically: 内容を一時ファイルへ書き、保存先へ置き換える]
///    処理: [同じフォルダに一意な一時ファイルを作って書き、同期してから名前を変える。途中で失敗したら一時ファイルを消す]
///    引数: [path: 保存先のファイルパス, bytes: 書く内容]
///    戻り値: [成功はOk(())。失敗は説明の文字列]
/// }
pub(crate) fn write_atomically(path: &Path, bytes: &[u8]) -> Result<(), String> {
    let temp = temp_path_for(path);
    if let Err(error) = write_temp(&temp, bytes) {
        let _ = std::fs::remove_file(&temp);
        return Err(format!("一時ファイルに書けません: {error}"));
    }
    std::fs::rename(&temp, path).map_err(|error| {
        let _ = std::fs::remove_file(&temp);
        format!("保存先に置けません: {error}")
    })
}

///  {
///    責務: [write_temp: 一時ファイルを作り、内容を書いて同期する]
///    処理: [新規作成で書き、sync_allでディスクへ反映してから閉じる]
///    引数: [temp: 一時ファイルのパス, bytes: 書く内容]
///    戻り値: [成功はOk(())。失敗はI/Oエラー]
/// }
fn write_temp(temp: &Path, bytes: &[u8]) -> std::io::Result<()> {
    let mut file = std::fs::File::create(temp)?;
    file.write_all(bytes)?;
    file.sync_all()
}

///  {
///    責務: [temp_path_for: 保存先と同じフォルダに、衝突しない一時ファイル名を作る]
///    処理: [プロセス番号と連番で名前を作り、保存先の親フォルダへ連結する]
///    引数: [path: 保存先のファイルパス]
///    戻り値: [一時ファイルのパス]
/// }
fn temp_path_for(path: &Path) -> PathBuf {
    static SERIAL: AtomicU64 = AtomicU64::new(0);
    let serial = SERIAL.fetch_add(1, Ordering::Relaxed);
    let stem = path.file_name().map_or_else(
        || "art".to_owned(),
        |name| name.to_string_lossy().into_owned(),
    );
    let name = format!(".{stem}.{}.{serial}.tmp", std::process::id());
    match path.parent() {
        Some(dir) if !dir.as_os_str().is_empty() => dir.join(name),
        _ => PathBuf::from(name),
    }
}

///  {
///    責務: [pixel_budget: 読込と起動で使う合計画素数の上限を利用者の設定ファイルから決める]
///    処理: [canvas_limits.jsonを読む。無ければ既定値、壊れていれば既定に戻さず説明の文字列を返す]
///    引数: []
///    戻り値: [上限の画素数。設定ファイルが壊れていれば説明の文字列]
/// }
pub fn pixel_budget() -> Result<u64, String> {
    let Some(path) = default_canvas_limits_path() else {
        return Ok(DEFAULT_MAX_PIXELS);
    };
    read_canvas_limits(&path)
        .map(|limits| limits.max_pixels())
        .map_err(|error| format!("{}: {error}", path.display()))
}

#[cfg(test)]
mod cli_roundtrip_tests;
#[cfg(test)]
mod layer_tests;
#[cfg(test)]
mod tests;
