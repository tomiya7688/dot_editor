//! 作品の編集セッション。描画・消去・取り消し・やり直し・保存・読込を担い、eframe（画面）には依存しない。

use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use hyper_dot_core::canvas_limits::{
    DEFAULT_MAX_PIXELS, default_canvas_limits_path, read_canvas_limits,
};
use hyper_dot_core::image_fit::add_image_layer;
use hyper_dot_core::layered_canvas::LayeredCanvas;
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
    ///    責務: [note_change: 解像度を変える操作が実際に変えた時だけ版番号を進める]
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
mod tests {
    use super::*;

    ///  {
    ///    責務: [TempFile: テスト終了時に一時ファイルを消す]
    ///    フィールド: [path: 消すファイルのパス]
    /// }
    struct TempFile {
        path: PathBuf,
    }

    impl Drop for TempFile {
        ///  {
        ///    責務: [drop: 一時ファイルまたはフォルダを消す]
        ///    処理: [ファイルとして消し、無ければフォルダとして消す。失敗は無視する（既に無い場合など）]
        ///    引数: [self: 消す対象]
        ///    戻り値: [なし]
        /// }
        fn drop(&mut self) {
            if std::fs::remove_file(&self.path).is_err() {
                let _ = std::fs::remove_dir(&self.path);
            }
        }
    }

    ///  {
    ///    責務: [unique_path: テストごとに衝突しない一時ファイルのパスを作る]
    ///    処理: [temp_dir配下に、プロセス番号と連番を含む名前を作る]
    ///    引数: [name: 用途を表す短い名前, extension: 拡張子（点なし）]
    ///    戻り値: [一時ファイルのパス]
    /// }
    fn unique_path(name: &str, extension: &str) -> TempFile {
        static SERIAL: AtomicU64 = AtomicU64::new(0);
        let serial = SERIAL.fetch_add(1, Ordering::Relaxed);
        let file_name = format!(
            "hyper-dot-session-{}-{serial}-{name}.{extension}",
            std::process::id()
        );
        TempFile {
            path: std::env::temp_dir().join(file_name),
        }
    }

    ///  {
    ///    責務: [session: 指定の大きさの空のセッションを作る]
    ///    処理: [Resolution::newで解像度を作り、Session::newへ渡す]
    ///    引数: [width: 横の画素数, height: 縦の画素数]
    ///    戻り値: [空のSession]
    /// }
    fn session(width: u32, height: u32) -> Session {
        let resolution = Resolution::new(width, height).expect("テストの解像度は正");
        Session::new(resolution).expect("テストのセッションは作れる")
    }

    ///  {
    ///    責務: [pixel: 合成後の1画素を読む]
    ///    処理: [全レイヤーを合成し、座標の画素を取り出す]
    ///    引数: [session: 読む作品, x: 横座標, y: 縦座標]
    ///    戻り値: [RGBA8の色]
    /// }
    fn pixel(session: &Session, x: u32, y: u32) -> Color {
        session
            .composite()
            .expect("合成できる")
            .sample(x, y)
            .expect("範囲内の画素")
    }

    const RED: Color = [255, 0, 0, 255];
    const BLUE: Color = [0, 0, 255, 255];

    #[test]
    ///  {
    ///    責務: [save_then_load_keeps_pixels: 保存して読んでも画素が一致する]
    ///    処理: [描画して保存し、読み込んだ作品の各画素を元と比べる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn save_then_load_keeps_pixels() {
        let file = unique_path("roundtrip", "json");
        let mut original = session(4, 4);
        original.paint(1, 1, RED).expect("描画できる");
        original.paint(2, 3, BLUE).expect("描画できる");
        original.save(&file.path).expect("保存できる");

        let loaded = Session::load(&file.path).expect("読み込める");
        for y in 0..4 {
            for x in 0..4 {
                assert_eq!(pixel(&loaded, x, y), pixel(&original, x, y), "({x}, {y})");
            }
        }
        assert_eq!(loaded.path(), Some(file.path.as_path()));
    }

    #[test]
    ///  {
    ///    責務: [save_replaces_existing_file: 既存ファイルを新しい内容で置き換える]
    ///    処理: [同じパスへ二度保存し、読み直すと後の内容になる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn save_replaces_existing_file() {
        let file = unique_path("replace", "json");
        let mut work = session(2, 2);
        work.save(&file.path).expect("1回目は保存できる");
        work.paint(0, 0, RED).expect("描画できる");
        work.save(&file.path).expect("2回目は置き換えて保存できる");

        let loaded = Session::load(&file.path).expect("読み込める");
        assert_eq!(pixel(&loaded, 0, 0), RED);
    }

    #[test]
    ///  {
    ///    責務: [out_of_range_paint_keeps_work: 範囲外の描画は作品を変えない]
    ///    処理: [範囲外の座標へ描画し、画素と取り消し状態が変わらないことを確かめる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn out_of_range_paint_keeps_work() {
        let mut work = session(3, 3);
        work.paint(1, 1, RED).expect("描画できる");
        let before = work.composite().expect("合成できる");
        let can_undo = work.can_undo();

        assert_eq!(work.paint(3, 0, BLUE), Ok(()));
        assert_eq!(work.paint(0, 3, BLUE), Ok(()));
        assert_eq!(work.paint(u32::MAX, u32::MAX, BLUE), Ok(()));

        assert_eq!(work.composite().expect("合成できる"), before);
        assert_eq!(work.can_undo(), can_undo);
    }

    #[test]
    ///  {
    ///    責務: [erase_clears_pixel: 消去で画素が透明になる]
    ///    処理: [描画した画素を消去し、アルファが0になったことを確かめる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn erase_clears_pixel() {
        let mut work = session(2, 2);
        work.paint(1, 0, RED).expect("描画できる");
        work.erase(1, 0).expect("消去できる");
        let [_, _, _, alpha] = pixel(&work, 1, 0);
        assert_eq!(alpha, 0);
    }

    #[test]
    ///  {
    ///    責務: [undo_and_redo_walk_history: 取り消しとやり直しが編集の順に戻る]
    ///    処理: [二回描画し、取り消しとやり直しの各段階で画素と可否を確かめる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn undo_and_redo_walk_history() {
        let mut work = session(2, 2);
        assert!(!work.can_undo());
        work.paint(0, 0, RED).expect("描画できる");
        let after_red = work.composite().expect("合成できる");
        work.paint(1, 1, BLUE).expect("描画できる");

        work.undo().expect("取り消せる");
        assert_eq!(work.composite().expect("合成できる"), after_red);
        assert!(work.can_redo());

        work.undo().expect("取り消せる");
        assert_eq!(pixel(&work, 0, 0), [0, 0, 0, 0]);
        assert!(!work.can_undo());

        work.redo().expect("やり直せる");
        assert_eq!(work.composite().expect("合成できる"), after_red);
        work.redo().expect("やり直せる");
        assert_eq!(pixel(&work, 1, 1), BLUE);
        assert!(!work.can_redo());
    }

    #[test]
    ///  {
    ///    責務: [broken_json_fails_and_keeps_work: 壊れたJSONの読込は失敗し、作品を変えない]
    ///    処理: [壊れた内容のファイルを読み、失敗と既存の作品・ファイルの不変を確かめる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn broken_json_fails_and_keeps_work() {
        let file = unique_path("broken", "json");
        std::fs::write(&file.path, "{ これはJSONではない").expect("テストファイルを書ける");
        let mut work = session(2, 2);
        work.paint(0, 1, RED).expect("描画できる");
        let before = work.composite().expect("合成できる");

        assert!(Session::load(&file.path).is_err());

        assert_eq!(work.composite().expect("合成できる"), before);
        let text = std::fs::read_to_string(&file.path).expect("テストファイルを読める");
        assert_eq!(text, "{ これはJSONではない");
    }

    #[test]
    ///  {
    ///    責務: [save_to_unwritable_location_fails: 書けない保存先では失敗を返す]
    ///    処理: [存在しないフォルダ配下のパスへ保存し、失敗とフォルダ未作成を確かめる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn save_to_unwritable_location_fails() {
        let missing_dir = std::env::temp_dir().join(format!(
            "hyper-dot-session-missing-{}-dir",
            std::process::id()
        ));
        let target = missing_dir.join("art.json");
        let mut work = session(2, 2);

        assert!(work.save(&target).is_err());
        assert!(!missing_dir.exists());
        assert_eq!(work.path(), None);
    }

    #[test]
    ///  {
    ///    責務: [save_onto_directory_fails: 保存先がフォルダなら失敗し、フォルダを残す]
    ///    処理: [フォルダを保存先に指定し、失敗してもフォルダが残ることを確かめる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn save_onto_directory_fails() {
        let directory = unique_path("directory", "json");
        std::fs::create_dir(&directory.path).expect("テスト用フォルダを作れる");
        let mut work = session(2, 2);

        assert!(work.save(&directory.path).is_err());
        assert!(directory.path.is_dir());
        assert_eq!(work.path(), None);
    }

    const PNG_SIGNATURE: [u8; 8] = [0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A];

    ///  {
    ///    責務: [decode_png: テスト用にPNGを読み、幅・高さ・画素を返す]
    ///    処理: [署名とチャンクを読み、IDATを連結して無圧縮のdeflateを展開し、各行の先頭のフィルタ種別を外す]
    ///    引数: [png: 読むPNGのバイト列（無圧縮のdeflateだけを扱う）]
    ///    戻り値: [幅、高さ、行優先のRGBA8の画素]
    /// }
    fn decode_png(png: &[u8]) -> (u32, u32, Vec<Color>) {
        assert_eq!(&png[..8], &PNG_SIGNATURE);
        let mut position = 8;
        let (mut width, mut height) = (0usize, 0usize);
        let mut idat = Vec::new();
        while position < png.len() {
            let length =
                u32::from_be_bytes(png[position..position + 4].try_into().expect("長さ")) as usize;
            let kind = &png[position + 4..position + 8];
            let data = &png[position + 8..position + 8 + length];
            match kind {
                b"IHDR" => {
                    width = u32::from_be_bytes(data[0..4].try_into().expect("幅")) as usize;
                    height = u32::from_be_bytes(data[4..8].try_into().expect("高さ")) as usize;
                    assert_eq!(&data[8..], &[8, 6, 0, 0, 0], "8bit RGBA");
                }
                b"IDAT" => idat.extend_from_slice(data),
                _ => {}
            }
            position += 12 + length;
        }
        // zlibヘッダ（2バイト）の後に、無圧縮ブロックが続く
        let mut raw = Vec::new();
        let mut at = 2;
        loop {
            let is_last = idat[at] == 1;
            let length = u16::from_le_bytes([idat[at + 1], idat[at + 2]]) as usize;
            raw.extend_from_slice(&idat[at + 5..at + 5 + length]);
            at += 5 + length;
            if is_last {
                break;
            }
        }
        // 各行は先頭にフィルタ種別（0）があり、その後に画素のRGBAが並ぶ
        let mut pixels = Vec::with_capacity(width * height);
        for line in raw.chunks(width * 4 + 1) {
            assert_eq!(line[0], 0, "フィルタなし");
            pixels.extend(line[1..].chunks(4).map(|p| [p[0], p[1], p[2], p[3]]));
        }
        (width as u32, height as u32, pixels)
    }

    #[test]
    ///  {
    ///    責務: [export_png_writes_png_signature: 書き出したファイルの先頭8バイトがPNGの署名になる]
    ///    処理: [描画して書き出し、ファイルの先頭8バイトを署名と比べる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn export_png_writes_png_signature() {
        let file = unique_path("signature", "png");
        let mut work = session(3, 3);
        work.paint(1, 1, RED).expect("描画できる");
        work.export_png(&file.path).expect("書き出せる");

        let bytes = std::fs::read(&file.path).expect("書き出したファイルを読める");
        assert_eq!(&bytes[..8], &PNG_SIGNATURE);
    }

    #[test]
    ///  {
    ///    責務: [export_png_round_trips_pixels: 書き出したPNGを読み直すと画素とCoreの出力が一致する]
    ///    処理: [不透明・半透明・空の画素を含む作品を書き出し、デコード結果を合成画像と比べ、Coreのto_pngのバイト列とも比べる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn export_png_round_trips_pixels() {
        let file = unique_path("png-roundtrip", "png");
        let mut work = session(4, 3);
        work.paint(0, 0, RED).expect("描画できる");
        work.paint(3, 2, BLUE).expect("描画できる");
        work.paint(2, 1, [0, 255, 0, 128]).expect("描画できる");
        work.export_png(&file.path).expect("書き出せる");

        let bytes = std::fs::read(&file.path).expect("書き出したファイルを読める");
        let expected = work.composite().expect("合成できる");
        assert_eq!(bytes, expected.to_png().expect("PNGにできる"));

        let (width, height, pixels) = decode_png(&bytes);
        assert_eq!((width, height), (4, 3));
        for y in 0..height {
            for x in 0..width {
                let index = (y * width + x) as usize;
                assert_eq!(
                    pixels[index],
                    expected.sample(x, y).expect("範囲内の画素"),
                    "({x}, {y})"
                );
            }
        }
    }

    #[test]
    ///  {
    ///    責務: [export_png_to_unwritable_location_fails: 書けない保存先では失敗し、既存のものを壊さない]
    ///    処理: [存在しないフォルダ配下と、フォルダそのものを保存先にし、失敗と既存の内容・パスの不変を確かめる]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn export_png_to_unwritable_location_fails() {
        let missing_dir = std::env::temp_dir().join(format!(
            "hyper-dot-session-png-missing-{}-dir",
            std::process::id()
        ));
        let work = session(2, 2);
        assert!(work.export_png(&missing_dir.join("art.png")).is_err());
        assert!(!missing_dir.exists());

        let directory = unique_path("png-directory", "png");
        std::fs::create_dir(&directory.path).expect("テスト用フォルダを作れる");
        let existing = unique_path("png-existing", "png");
        std::fs::write(&existing.path, b"keep").expect("テストファイルを書ける");

        assert!(work.export_png(&directory.path).is_err());
        assert!(directory.path.is_dir());
        assert_eq!(
            std::fs::read(&existing.path).expect("テストファイルを読める"),
            b"keep"
        );
        assert_eq!(work.path(), None);
    }
}
