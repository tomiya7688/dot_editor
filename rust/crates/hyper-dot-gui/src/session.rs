//! 作品の編集セッション。描画・消去・取り消し・やり直し・保存・読込を担い、eframe（画面）には依存しない。

use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use hyper_dot_core::layered_canvas::LayeredCanvas;
use hyper_dot_core::raster::{Color, Raster};
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::resolution_field::DetailPolicy;

///  {
///    責務: [Session: 編集中の作品と現在のファイルパスを保持する]
///    フィールド: [
///   canvas: 編集中の作品（変更は必ずLayeredCanvasのメソッドを通す）,
///   path: 直近に保存または読込したファイルパス（まだ無いときはNone）
///   ]
/// }
pub struct Session {
    canvas: LayeredCanvas,
    path: Option<PathBuf>,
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
        Ok(Self { canvas, path: None })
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
        Ok(())
    }

    ///  {
    ///    責務: [load: JSON v2の作品をファイルから読み込み、新しいセッションを作る]
    ///    処理: [読込とJSON解釈が成功したときだけSessionを作る。失敗時は何も変えない]
    ///    引数: [path: 読込元のファイルパス]
    ///    戻り値: [読み込んだSession。失敗は説明の文字列]
    /// }
    pub fn load(path: &Path) -> Result<Self, String> {
        let text = std::fs::read_to_string(path).map_err(|error| error.to_string())?;
        let canvas = LayeredCanvas::from_json(&text).map_err(|error| error.to_string())?;
        Ok(Self {
            canvas,
            path: Some(path.to_path_buf()),
        })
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
fn write_atomically(path: &Path, bytes: &[u8]) -> Result<(), String> {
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
    ///    引数: [name: 用途を表す短い名前]
    ///    戻り値: [一時ファイルのパス]
    /// }
    fn unique_path(name: &str) -> TempFile {
        static SERIAL: AtomicU64 = AtomicU64::new(0);
        let serial = SERIAL.fetch_add(1, Ordering::Relaxed);
        let file_name = format!(
            "hyper-dot-session-{}-{serial}-{name}.json",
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
        let file = unique_path("roundtrip");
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
        let file = unique_path("replace");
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
        let file = unique_path("broken");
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
        let directory = unique_path("directory");
        std::fs::create_dir(&directory.path).expect("テスト用フォルダを作れる");
        let mut work = session(2, 2);

        assert!(work.save(&directory.path).is_err());
        assert!(directory.path.is_dir());
        assert_eq!(work.path(), None);
    }
}
