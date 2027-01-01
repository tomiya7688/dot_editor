//! テスト（ファイルサイズ規約のため本体から分離）。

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

///  {
///    責務: [fill_paints_region_and_undo_redo_restore: 塗りつぶしが領域を塗り、取り消し・やり直しで戻ることを確かめる]
///    処理: [空の作品を塗る→全画素が塗られ未保存、取り消しで透明に戻り、やり直しで再び塗られ、範囲外は何もしないことを調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn fill_paints_region_and_undo_redo_restore() {
    let mut session = Session::new(Resolution::new(4, 3).unwrap()).unwrap();
    let red = [200, 10, 10, 255];
    assert_eq!(session.fill(9, 9, red), Ok(0));
    assert!(!session.is_dirty());
    assert_eq!(session.fill(1, 1, red), Ok(12));
    assert!(session.is_dirty());
    let filled = session.composite().unwrap();
    assert_eq!(filled.sample(3, 2).unwrap(), red);
    session.undo().unwrap();
    assert_eq!(session.composite().unwrap().sample(1, 1).unwrap()[3], 0);
    session.redo().unwrap();
    assert_eq!(session.composite().unwrap().sample(0, 0).unwrap(), red);
}

///  {
///    責務: [fill_stops_at_other_color: 塗りつぶしが別の色の画素で止まり、同色の再塗りは履歴を増やさないことを確かめる]
///    処理: [中央の列を別色にして片側を塗り、反対側が変わらないこと、同じ色で塗り直すと0画素で取り消しも増えないことを調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn fill_stops_at_other_color() {
    let mut session = Session::new(Resolution::new(3, 1).unwrap()).unwrap();
    let wall = [0, 0, 255, 255];
    let red = [200, 10, 10, 255];
    session.paint(1, 0, wall).unwrap();
    assert_eq!(session.fill(0, 0, red), Ok(1));
    let image = session.composite().unwrap();
    assert_eq!(image.sample(0, 0).unwrap(), red);
    assert_eq!(image.sample(1, 0).unwrap(), wall);
    assert_eq!(image.sample(2, 0).unwrap()[3], 0);
    assert_eq!(session.fill(0, 0, red), Ok(0));
    session.undo().unwrap();
    assert_eq!(session.composite().unwrap().sample(0, 0).unwrap()[3], 0);
    assert_eq!(session.composite().unwrap().sample(1, 0).unwrap(), wall);
}

///  {
///    責務: [add_layer_appends_topmost_and_undo_removes_it: 追加した層が最上位に来て、取り消しとやり直しで出入りする]
///    処理: [
///     1: 層を追加し、一覧の並びと選択が新しい層へ移ることを確かめる
///     2: 取り消すと一覧が元へ戻り、やり直すと再び増えることを確かめる
///   ]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn add_layer_appends_topmost_and_undo_removes_it() {
    let mut work = session(4, 4);
    work.add_layer("上の層").expect("層を追加できる");
    let names: Vec<String> = work.layers().into_iter().map(|(name, _)| name).collect();
    assert_eq!(names, vec!["背景".to_owned(), "上の層".to_owned()]);
    assert_eq!(work.active_layer(), "上の層");
    work.undo().expect("追加を取り消せる");
    assert_eq!(work.layers().len(), 1);
    assert_eq!(work.active_layer(), "背景");
    work.redo().expect("追加をやり直せる");
    assert_eq!(work.layers().len(), 2);
}

///  {
///    責務: [remove_layer_keeps_last_layer_and_undo_restores: 削除で層が減り、最後の1層は残り、取り消しで戻る]
///    処理: [
///     1: 層を追加してから削除し、残りの層数を確かめる
///     2: 最後の1層の削除は失敗することを確かめる
///     3: 取り消すと削除した層が戻ることを確かめる
///   ]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn remove_layer_keeps_last_layer_and_undo_restores() {
    let mut work = session(4, 4);
    work.add_layer("上の層").expect("層を追加できる");
    work.remove_layer().expect("層を削除できる");
    assert_eq!(work.layers().len(), 1);
    assert!(work.remove_layer().is_err(), "最後の1層は削除できない");
    work.undo().expect("削除を取り消せる");
    assert_eq!(work.layers().len(), 2);
}

///  {
///    責務: [rename_and_visibility_are_undone: 改名と表示の切り替えが、それぞれ取り消しで元へ戻る]
///    処理: [
///     1: 層を追加して改名し、表示を非表示へ切り替える
///     2: 取り消しで表示が戻り、もう一度の取り消しで名前が戻ることを確かめる
///   ]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn rename_and_visibility_are_undone() {
    let mut work = session(4, 4);
    work.add_layer("上の層").expect("層を追加できる");
    assert!(work.rename_layer("前景").expect("改名できる"));
    assert!(
        work.set_layer_visibility("前景", false)
            .expect("表示を切り替えられる")
    );
    assert_eq!(work.layers()[1], ("前景".to_owned(), false));
    work.undo().expect("表示の切り替えを取り消せる");
    assert_eq!(work.layers()[1], ("前景".to_owned(), true));
    work.undo().expect("改名を取り消せる");
    assert_eq!(work.layers()[1].0, "上の層");
}

///  {
///    責務: [move_layer_stops_at_edges_and_is_undone: 層の移動が端で止まり、取り消しで元の順へ戻る]
///    処理: [
///     1: 最上位の層を上へ動かすと動かないことを確かめる
///     2: 下へ動かすと並びが入れ替わることを確かめる
///     3: 取り消すと元の並びへ戻ることを確かめる
///   ]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn move_layer_stops_at_edges_and_is_undone() {
    let mut work = session(4, 4);
    work.add_layer("上の層").expect("層を追加できる");
    assert!(
        !work
            .move_layer(MoveDirection::Up)
            .expect("上端でも判定できる"),
        "最上位の層は上へ動かない"
    );
    assert!(work.move_layer(MoveDirection::Down).expect("下へ動かせる"));
    let names: Vec<String> = work.layers().into_iter().map(|(name, _)| name).collect();
    assert_eq!(names, vec!["上の層".to_owned(), "背景".to_owned()]);
    work.undo().expect("移動を取り消せる");
    assert_eq!(work.layers()[0].0, "背景");
}

///  {
///    責務: [select_layer_reports_change_and_rejects_unknown: 選択の切り替えが変わった時だけ真を返し、無い層は断る]
///    処理: [
///     1: 既存の層へ切り替えると真が返ることを確かめる
///     2: 同じ層を選び直すと偽が返ることを確かめる
///     3: 存在しない層は失敗し、選択が変わらないことを確かめる
///   ]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn select_layer_reports_change_and_rejects_unknown() {
    let mut work = session(4, 4);
    work.add_layer("上の層").expect("層を追加できる");
    assert!(work.select_layer("背景").expect("選択できる"));
    assert!(!work.select_layer("背景").expect("同じ選択を判定できる"));
    assert!(work.select_layer("無い層").is_err(), "無い層は選べない");
    assert_eq!(work.active_layer(), "背景");
}

///  {
///    責務: [save_then_load_keeps_layers: レイヤーの並び・名前・表示・選択がJSON v2の保存と読込で保たれる]
///    処理: [
///     1: 層を追加して名前と表示を変え、層ごとに描いてから保存する
///     2: 読み込んだ作品の層の並び・名前・表示・選択が元と同じことを確かめる
///     3: 表示を戻した時の画素が元の層の内容と一致することを確かめる
///   ]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn save_then_load_keeps_layers() {
    let file = unique_path("layer-roundtrip", "json");
    let mut original = session(4, 4);
    original.paint(2, 2, RED).expect("背景に描画できる");
    original.add_layer("上の層").expect("層を追加できる");
    original.paint(1, 1, BLUE).expect("上の層に描画できる");
    assert!(original.rename_layer("前景").expect("改名できる"));
    assert!(
        original
            .set_layer_visibility("背景", false)
            .expect("表示を切り替えられる")
    );
    assert!(original.select_layer("背景").expect("選択できる"));
    original.save(&file.path).expect("保存できる");

    let loaded = Session::load(&file.path).expect("読み込める");
    assert_eq!(
        loaded.layers(),
        vec![("背景".to_owned(), false), ("前景".to_owned(), true)]
    );
    assert_eq!(loaded.active_layer(), "背景");
    assert_eq!(pixel(&loaded, 1, 1), BLUE);
    assert_eq!(pixel(&loaded, 2, 2)[3], 0, "隠した背景の画素は合成に出ない");

    let mut shown = Session::load(&file.path).expect("読み込める");
    assert!(
        shown
            .set_layer_visibility("背景", true)
            .expect("表示を切り替えられる")
    );
    assert_eq!(pixel(&shown, 2, 2), RED, "隠れていた背景の画素が残っている");
}
