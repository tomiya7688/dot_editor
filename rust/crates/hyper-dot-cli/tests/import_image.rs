//! `import image` の契約テスト。実バイナリ（pixel-cli）を起動して確かめる。

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use hyper_dot_core::raster::Raster;
use hyper_dot_core::resolution::Resolution;
use serde_json::Value;

/// {
///   責務: [Run: 1回のプロセス実行の終了値と出力を保持する]
///   フィールド: [
///     code: 終了値
///     stdout: 標準出力
///     stderr: 標準エラー
///   ]
/// }
struct Run {
    code: i32,
    stdout: String,
    stderr: String,
}

/// {
///   責務: [cli: 標準入力を閉じた状態でpixel-cliを実行する]
///   処理: [
///     1: ビルド済みのバイナリを指定の引数で起動し、終了値と出力を集める
///   ]
///   引数: [
///     arguments: コマンド行の語
///   ]
///   戻り値: [実行結果]
/// }
fn cli(arguments: &[&str]) -> Run {
    let output = Command::new(env!("CARGO_BIN_EXE_pixel-cli"))
        .args(arguments)
        .stdin(Stdio::null())
        .output()
        .expect("pixel-cli starts");
    Run {
        code: output.status.code().expect("exit code"),
        stdout: String::from_utf8(output.stdout).unwrap(),
        stderr: String::from_utf8(output.stderr).unwrap(),
    }
}

/// {
///   責務: [workspace: テストごとに空の作業フォルダを作る]
///   処理: [
///     1: ターゲットの一時領域の下にテスト名のフォルダを作り直す
///   ]
///   引数: [
///     name: テスト名
///   ]
///   戻り値: [作業フォルダのパス]
/// }
fn workspace(name: &str) -> PathBuf {
    let path = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("import-{name}"));
    let _ = fs::remove_dir_all(&path);
    fs::create_dir_all(&path).unwrap();
    path
}

/// {
///   責務: [new_project: 指定の大きさの新しいプロジェクトを作り、色を1つ塗る]
///   処理: [
///     1: project newとpixel paintを実行して成功を確認する
///   ]
///   引数: [
///     folder: 作業フォルダ
///     width: 幅
///     height: 高さ
///   ]
///   戻り値: [プロジェクトのパス]
/// }
fn new_project(folder: &Path, width: &str, height: &str) -> String {
    let project = folder.join("art.json").to_string_lossy().into_owned();
    let run = cli(&[
        "-p",
        &project,
        "project",
        "new",
        "--resolution",
        width,
        height,
    ]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    let run = cli(&["-p", &project, "pixel", "paint", "0", "0", "#112233"]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    project
}

/// {
///   責務: [png_of: 座標から決まる画素を持つPNGを書く]
///   処理: [
///     1: 画素を[x, y, 7, alpha]で埋める。alphaはxが偶数なら255、奇数なら0にする
///     2: コアのPNG書き出しで符号化してファイルへ書く
///   ]
///   引数: [
///     path: 書き出し先
///     width: 幅
///     height: 高さ
///   ]
///   戻り値: [PNGのバイト列]
/// }
fn png_of(path: &Path, width: u32, height: u32) -> Vec<u8> {
    let mut raster = Raster::new(Resolution::new(width, height).unwrap()).unwrap();
    for y in 0..height {
        for x in 0..width {
            let alpha = if x % 2 == 0 { 255 } else { 0 };
            raster.paint(x, y, [(x % 256) as u8, (y % 256) as u8, 7, alpha]);
        }
    }
    let bytes = raster.to_png().unwrap();
    fs::write(path, &bytes).unwrap();
    bytes
}

/// {
///   責務: [sample: プロジェクトの1セルのRGBAを読む]
///   処理: [
///     1: pixel sampleを実行し、結果のrgba配列を返す
///   ]
///   引数: [
///     project: プロジェクトのパス
///     x: 横座標
///     y: 縦座標
///   ]
///   戻り値: [RGBAの配列]
/// }
fn sample(project: &str, x: &str, y: &str) -> Vec<u64> {
    let run = cli(&["--json", "-p", project, "pixel", "sample", x, y]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    let document: Value = serde_json::from_str(&run.stdout).unwrap();
    document["result"]["rgba"]
        .as_array()
        .unwrap()
        .iter()
        .map(|value| value.as_u64().unwrap())
        .collect()
}

/// {
///   責務: [error_code: 失敗の終了値と種別名を確かめて、種別名を返す]
///   処理: [
///     1: --jsonの標準出力を解析し、statusがerrorであることを確認する
///   ]
///   引数: [
///     run: 実行結果
///   ]
///   戻り値: [errorの種別名]
/// }
fn error_code(run: &Run) -> String {
    assert_eq!(run.code, 1, "{}", run.stderr);
    let document: Value = serde_json::from_str(&run.stdout).unwrap();
    assert_eq!(document["status"], "error");
    document["error"].as_str().unwrap().to_owned()
}

/// {
///   責務: [crc32: PNGのCRC-32を求める]
///   処理: [
///     1: ビット単位の標準的な計算を行う
///   ]
///   引数: [
///     bytes: 入力
///   ]
///   戻り値: [CRC-32]
/// }
fn crc32(bytes: &[u8]) -> u32 {
    let mut crc = 0xFFFF_FFFF_u32;
    for byte in bytes {
        crc ^= u32::from(*byte);
        for _ in 0..8 {
            crc = if crc & 1 == 1 {
                (crc >> 1) ^ 0xEDB8_8320
            } else {
                crc >> 1
            };
        }
    }
    !crc
}

/// {
///   責務: [select: 指定のレイヤーを選択する]
///   処理: [
///     1: layer selectを実行して成功を確認する
///   ]
///   引数: [
///     project: プロジェクトのパス
///     name: レイヤー名
///   ]
///   戻り値: [なし]
/// }
fn select(project: &str, name: &str) {
    let run = cli(&["-p", project, "layer", "select", name]);
    assert_eq!(run.code, 0, "{}", run.stderr);
}

/// {
///   責務: [import_adds_top_layer_and_keeps_existing: 透明を含むPNGが最上位の通常レイヤーとして加わり、既存が残る]
///   処理: [
///     1: 2層・4x4の作品へ3x2のPNGを取り込む
///     2: 解像度が4x4のまま、レイヤーが3層、画像が最上位の「画像」で、選択が変わらないことを確認する
///     3: 画像の画素が中央（切り捨て）に並び透明が保たれ、既存のレイヤーの画素が残ることを確認する
///   ]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn import_adds_top_layer_and_keeps_existing() {
    let folder = workspace("replace");
    let project = new_project(&folder, "4", "4");
    assert_eq!(cli(&["-p", &project, "layer", "add", "上"]).code, 0);
    let image = folder.join("in.png");
    png_of(&image, 3, 2);
    let run = cli(&[
        "--json",
        "-p",
        &project,
        "import",
        "image",
        "-i",
        image.to_str().unwrap(),
    ]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    let document: Value = serde_json::from_str(&run.stdout).unwrap();
    assert_eq!(document["operation"], "import.image");
    assert_eq!(document["saved"], true);
    assert_eq!(document["result"]["source_size"]["width"], 3);
    let layers = document["result"]["layers"].as_array().unwrap();
    let names: Vec<&str> = layers.iter().map(|l| l["name"].as_str().unwrap()).collect();
    assert_eq!(names, ["背景", "上", "画像"]);
    // 選択は取込前のまま（「上」）で、画像は表示される。
    assert_eq!(layers[1]["active"], true);
    assert_eq!(layers[2]["active"], false);
    assert_eq!(layers[2]["visible"], true);
    // 3x2は4x4の(0,1)へ置かれる（(4-3)/2=0、(4-2)/2=1）。元の(0,0)は不透明、(1,0)は透明。
    select(&project, "画像");
    assert_eq!(sample(&project, "0", "1"), [0, 0, 7, 255]);
    assert_eq!(sample(&project, "1", "1")[3], 0);
    assert_eq!(sample(&project, "2", "2"), [2, 1, 7, 255]);
    assert_eq!(sample(&project, "0", "0")[3], 0);
    // 既存のレイヤーの画素は残る。
    select(&project, "背景");
    assert_eq!(sample(&project, "0", "0"), [17, 34, 51, 255]);
    let info = cli(&["--json", "-p", &project, "canvas", "info"]);
    let info: Value = serde_json::from_str(&info.stdout).unwrap();
    assert_eq!(info["result"]["resolution"]["width"], 4);
}

/// {
///   責務: [repeated_imports_get_distinct_layer_names: 続けて取り込むと画像レイヤーが増え、名前が重ならない]
///   処理: [
///     1: 同じPNGを2回取り込み、層数が1つずつ増え「画像」「画像2」になることを確認する
///   ]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn repeated_imports_get_distinct_layer_names() {
    let folder = workspace("repeat");
    let project = new_project(&folder, "4", "4");
    let image = folder.join("in.png");
    png_of(&image, 2, 2);
    let mut last = Value::Null;
    for _ in 0..2 {
        let run = cli(&[
            "--json",
            "-p",
            &project,
            "import",
            "image",
            "-i",
            image.to_str().unwrap(),
        ]);
        assert_eq!(run.code, 0, "{}", run.stderr);
        last = serde_json::from_str(&run.stdout).unwrap();
    }
    let names: Vec<&str> = last["result"]["layers"]
        .as_array()
        .unwrap()
        .iter()
        .map(|l| l["name"].as_str().unwrap())
        .collect();
    assert_eq!(names, ["背景", "画像", "画像2"]);
}

/// {
///   責務: [import_shrinks_large_png_near_limit: 上限付近の大きいPNGが縮小して取り込まれる]
///   処理: [
///     1: 2048x2048（総画素数の上限ちょうど）のPNGを8x8の作品へ取り込む
///     2: 成功し、出力(2,3)に入力(640,896)の画素が入ることを確認する
///   ]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn import_shrinks_large_png_near_limit() {
    let folder = workspace("large");
    let project = new_project(&folder, "8", "8");
    let image = folder.join("big.png");
    png_of(&image, 2048, 2048);
    let run = cli(&[
        "-p",
        &project,
        "import",
        "image",
        "-i",
        image.to_str().unwrap(),
    ]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    select(&project, "画像");
    // 出力(2,3)の元座標は floor(2.5*256)=640・floor(3.5*256)=896（どちらも256の倍数）。
    assert_eq!(sample(&project, "2", "3"), [128, 128, 7, 255]);
}

/// {
///   責務: [import_never_enlarges_small_png: 小さいPNGは拡大されない]
///   処理: [
///     1: 1x1のPNGを16x16の作品へ取り込む
///     2: 中央(7,7)だけが不透明で、他は透明であることを確認する
///   ]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn import_never_enlarges_small_png() {
    let folder = workspace("small");
    let project = new_project(&folder, "16", "16");
    let image = folder.join("one.png");
    png_of(&image, 1, 1);
    let run = cli(&[
        "-p",
        &project,
        "import",
        "image",
        "-i",
        image.to_str().unwrap(),
    ]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    select(&project, "画像");
    assert_eq!(sample(&project, "7", "7"), [0, 0, 7, 255]);
    for (x, y) in [("6", "7"), ("8", "7"), ("7", "6"), ("7", "8"), ("0", "0")] {
        assert_eq!(sample(&project, x, y)[3], 0, "({x},{y})");
    }
}

/// {
///   責務: [failed_imports_keep_project_bytes: 失敗した取込で作品のバイト列が変わらず、種別が契約どおり]
///   処理: [
///     1: 壊れたCRC・PNGでない内容・インターレース・上限超えの寸法・存在しないファイルを取り込む
///     2: 種別名と終了値、作品のバイト列の不変、作業フォルダにファイルが増えていないことを確認する
///   ]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn failed_imports_keep_project_bytes() {
    let folder = workspace("failures");
    let project = new_project(&folder, "4", "4");
    let before = fs::read(&project).unwrap();
    let files_before = fs::read_dir(&folder).unwrap().count();
    let good = png_of(&folder.join("good.png"), 3, 3);

    let mut bad_crc = good.clone();
    let last = bad_crc.len() - 1;
    bad_crc[last] ^= 0xFF;
    let mut interlaced = good.clone();
    interlaced[28] = 1;
    let ihdr_crc = crc32(&interlaced[12..29]).to_be_bytes();
    interlaced[29..33].copy_from_slice(&ihdr_crc);
    let mut too_wide = good.clone();
    too_wide[16..20].copy_from_slice(&8193_u32.to_be_bytes());
    let ihdr_crc = crc32(&too_wide[12..29]).to_be_bytes();
    too_wide[29..33].copy_from_slice(&ihdr_crc);
    let cases: [(&str, Vec<u8>, &str); 5] = [
        ("bad_crc", bad_crc, "invalid_image"),
        (
            "truncated",
            good[..good.len() / 2].to_vec(),
            "invalid_image",
        ),
        (
            "text",
            b"this is not a png at all".to_vec(),
            "unsupported_image",
        ),
        ("interlaced", interlaced, "unsupported_image"),
        ("too_wide", too_wide, "resource_limit"),
    ];
    let files_before = files_before + 1;
    for (name, bytes, code) in cases {
        let path = folder.join(format!("{name}.png"));
        fs::write(&path, bytes).unwrap();
        let run = cli(&[
            "--json",
            "-p",
            &project,
            "import",
            "image",
            "-i",
            path.to_str().unwrap(),
        ]);
        assert_eq!(error_code(&run), code, "{name}");
        assert_eq!(fs::read(&project).unwrap(), before, "{name}");
    }
    let missing = folder.join("missing.png");
    let run = cli(&[
        "--json",
        "-p",
        &project,
        "import",
        "image",
        "-i",
        missing.to_str().unwrap(),
    ]);
    assert_eq!(error_code(&run), "file_not_found");
    assert_eq!(fs::read(&project).unwrap(), before);
    // 入力に作ったファイルと作品（と読込用のロックが消えた後の状態）以外は増えない。
    let files_after = fs::read_dir(&folder).unwrap().count();
    assert_eq!(files_after, files_before + 5, "no temporary file is left");
}

/// {
///   責務: [dry_run_and_usage: --dry-runは保存せず、--inputの欠落は使い方の誤りになる]
///   処理: [
///     1: --dry-runの取込がsaved=falseで作品を変えないことを確認する
///     2: --inputなしが終了値2のusageになることを確認する
///   ]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn dry_run_does_not_save_and_input_is_required() {
    let folder = workspace("dry");
    let project = new_project(&folder, "4", "4");
    let before = fs::read(&project).unwrap();
    let image = folder.join("in.png");
    png_of(&image, 2, 2);
    let run = cli(&[
        "--json",
        "--dry-run",
        "-p",
        &project,
        "import",
        "image",
        "-i",
        image.to_str().unwrap(),
    ]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    let document: Value = serde_json::from_str(&run.stdout).unwrap();
    assert_eq!(document["saved"], false);
    assert_eq!(fs::read(&project).unwrap(), before);
    let run = cli(&["--json", "-p", &project, "import", "image"]);
    assert_eq!(run.code, 2);
    assert_eq!(fs::read(&project).unwrap(), before);
}

/// {
///   責務: [import_webp_adds_a_layer: WebP（可逆・非可逆）を取り込むと通常レイヤーが1つ増えることを検証する]
///   処理: [
///     1: 4x4の作品へ、CLIで書き出した可逆WebPを取り込み、層が1つ増え画素が一致することを確認する
///     2: 非可逆WebPも取り込め、アルファが保たれることを確認する
///     3: 壊れたWebP（切り詰め）はinvalid_image、WebPでもPNGでもない入力はunsupported_imageで、作品が変わらないことを確認する
///   ]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn import_webp_adds_a_layer() {
    let folder = workspace("webp");
    let project = new_project(&folder, "4", "4");
    let mut raster = Raster::new(Resolution::new(4, 4).unwrap()).unwrap();
    for y in 0..4 {
        for x in 0..4 {
            let alpha = if x % 2 == 0 { 255 } else { 0 };
            raster.paint(x, y, [(x * 40) as u8, (y * 40) as u8, 7, alpha]);
        }
    }
    let lossless = folder.join("a.webp");
    fs::write(&lossless, raster.to_webp_lossless().unwrap()).unwrap();
    let lossy = folder.join("b.webp");
    fs::write(&lossy, raster.to_webp_lossy(95).unwrap()).unwrap();

    let run = cli(&[
        "--json",
        "-p",
        &project,
        "import",
        "image",
        "-i",
        lossless.to_str().unwrap(),
    ]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    let document: Value = serde_json::from_str(&run.stdout).unwrap();
    let names: Vec<&str> = document["result"]["layers"]
        .as_array()
        .unwrap()
        .iter()
        .map(|l| l["name"].as_str().unwrap())
        .collect();
    assert_eq!(names, ["背景", "画像"]);
    select(&project, "画像");
    assert_eq!(sample(&project, "2", "1"), [80, 40, 7, 255]);
    assert_eq!(sample(&project, "1", "1")[3], 0);

    let run = cli(&[
        "-p",
        &project,
        "import",
        "image",
        "-i",
        lossy.to_str().unwrap(),
    ]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    select(&project, "画像2");
    assert_eq!(sample(&project, "1", "1")[3], 0);
    assert_eq!(sample(&project, "2", "1")[3], 255);

    let before = fs::read(&project).unwrap();
    let good = raster.to_webp_lossless().unwrap();
    let truncated = folder.join("t.webp");
    fs::write(&truncated, &good[..good.len() / 2]).unwrap();
    let run = cli(&[
        "--json",
        "-p",
        &project,
        "import",
        "image",
        "-i",
        truncated.to_str().unwrap(),
    ]);
    assert_eq!(error_code(&run), "invalid_image");
    let other = folder.join("x.webp");
    fs::write(&other, b"this is not an importable image").unwrap();
    let run = cli(&[
        "--json",
        "-p",
        &project,
        "import",
        "image",
        "-i",
        other.to_str().unwrap(),
    ]);
    assert_eq!(error_code(&run), "unsupported_image");
    assert_eq!(fs::read(&project).unwrap(), before);
}

/// {
///   責務: [render_fixture: CLIのexport renderで指定拡張子の画像を作る]
///   処理: [
///     1: 左上に赤、右下に青を塗った4x4の作品を作り、拡張子に応じた画像へ書き出す
///   ]
///   引数: [
///     folder: 作業フォルダ
///     file_name: 書き出し先のファイル名（拡張子で形式が決まる）
///   ]
///   戻り値: [書き出した画像のパス]
/// }
fn render_fixture(folder: &Path, file_name: &str) -> PathBuf {
    let _ = fs::remove_file(folder.join("src.json"));
    let source = folder.join("src.json").to_string_lossy().into_owned();
    assert_eq!(
        cli(&["-p", &source, "project", "new", "--resolution", "4", "4"]).code,
        0
    );
    for (x, y, color) in [("0", "0", "#ff0000"), ("3", "3", "#0000ff")] {
        let run = cli(&["-p", &source, "pixel", "paint", x, y, color]);
        assert_eq!(run.code, 0, "{}", run.stderr);
    }
    let out = folder.join(file_name);
    let run = cli(&[
        "-p",
        &source,
        "export",
        "render",
        "-o",
        out.to_str().unwrap(),
    ]);
    assert_eq!(run.code, 0, "{}", run.stderr);
    out
}

/// {
///   責務: [import_bmp_jpeg_gif_add_a_layer: BMP・JPEG・GIFを取り込むと通常レイヤーが1つ増え、画素が合う]
///   処理: [
///     1: export renderで作ったBMP・GIF・JPEGを、8x8の作品へ順に取り込む
///     2: 層が1つずつ増え、画像の画素（BMP・GIFは完全一致、JPEGは近似）が中央に置かれることを確認する
///   ]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn import_bmp_jpeg_gif_add_a_layer() {
    let folder = workspace("raster-formats");
    let project = new_project(&folder, "8", "8");
    for (index, name) in ["a.bmp", "b.gif", "c.jpg"].into_iter().enumerate() {
        let image = render_fixture(&folder, name);
        let run = cli(&[
            "--json",
            "-p",
            &project,
            "import",
            "image",
            "-i",
            image.to_str().unwrap(),
        ]);
        assert_eq!(run.code, 0, "{name}: {}", run.stderr);
        let document: Value = serde_json::from_str(&run.stdout).unwrap();
        assert_eq!(document["result"]["source_size"]["width"], 4, "{name}");
        let layers = document["result"]["layers"].as_array().unwrap();
        assert_eq!(layers.len(), index + 2, "{name}");
        let layer_name = if index == 0 {
            "画像".to_owned()
        } else {
            format!("画像{}", index + 1)
        };
        select(&project, &layer_name);
        // 4x4は8x8の(2,2)へ置かれる。
        let first = sample(&project, "2", "2");
        let last = sample(&project, "5", "5");
        assert_eq!(first[3], 255, "{name}");
        if name == "c.jpg" {
            assert!(
                first[0] > 150 && first[1] < 100 && first[2] < 100,
                "{first:?}"
            );
            assert!(last[2] > 150 && last[0] < 100 && last[1] < 100, "{last:?}");
        } else {
            assert_eq!(first, [255, 0, 0, 255], "{name}");
            assert_eq!(last, [0, 0, 255, 255], "{name}");
        }
        assert_eq!(sample(&project, "0", "0")[3], 0, "{name}");
    }
}

/// {
///   責務: [corrupt_bmp_jpeg_gif_fail_as_invalid_image: 署名だけ合う壊れたBMP・JPEG・GIFはinvalid_imageで作品を変えない]
///   処理: [
///     1: 正常な画像を半分に切り詰めたBMP・JPEG・GIFと、署名だけのファイルを取り込む
///     2: invalid_imageになり、作品のバイト列が変わらないことを確認する
///   ]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn corrupt_bmp_jpeg_gif_fail_as_invalid_image() {
    let folder = workspace("raster-corrupt");
    let project = new_project(&folder, "4", "4");
    let before = fs::read(&project).unwrap();
    let mut cases: Vec<(String, Vec<u8>)> = Vec::new();
    for name in ["a.bmp", "b.gif", "c.jpg"] {
        let good = fs::read(render_fixture(&folder, name)).unwrap();
        cases.push((format!("cut-{name}"), good[..good.len() / 2].to_vec()));
    }
    cases.push(("sig-bmp.bmp".into(), b"BM".to_vec()));
    cases.push(("sig-jpg.jpg".into(), vec![0xFF, 0xD8, 0xFF, 0xE0]));
    cases.push(("sig-gif.gif".into(), b"GIF89a".to_vec()));
    for (name, bytes) in cases {
        let path = folder.join(&name);
        fs::write(&path, bytes).unwrap();
        let run = cli(&[
            "--json",
            "-p",
            &project,
            "import",
            "image",
            "-i",
            path.to_str().unwrap(),
        ]);
        assert_eq!(error_code(&run), "invalid_image", "{name}");
        assert_eq!(fs::read(&project).unwrap(), before, "{name}");
    }
}
