//! 画像ファイル（PNG・WebP・BMP・JPEG・GIF）を読み、RGBAのラスタへ復号する。CLIの import image と同じ復号器・同じ上限を使う。

use std::fs::File;
use std::io::Read;
use std::path::Path;

use hyper_dot_core::image_import::decode_raster;
use hyper_dot_core::png_import::{MAX_PNG_FILE_BYTES, decode_png};
use hyper_dot_core::raster::Raster;
use hyper_dot_core::webp_codec::{decode_webp, is_webp};

///  {
///    責務: [read_file: 画像ファイルを大きさの上限つきで読む]
///    処理: [通常のファイルで上限以下であることを確かめ、上限+1バイトまでだけ読む（CLIの read_image_file と同じ上限）]
///    引数: [path: 画像ファイルのパス]
///    戻り値: [生バイト列。読めない・通常のファイルでない・上限超えは説明の文字列]
/// }
fn read_file(path: &Path) -> Result<Vec<u8>, String> {
    let limit = MAX_PNG_FILE_BYTES as u64;
    let mut file = File::open(path).map_err(|error| error.to_string())?;
    let metadata = file.metadata().map_err(|error| error.to_string())?;
    if !metadata.is_file() {
        return Err("通常のファイルではありません".to_owned());
    }
    let too_large = || format!("画像ファイルが上限（{MAX_PNG_FILE_BYTES}バイト）を超えています");
    if metadata.len() > limit {
        return Err(too_large());
    }
    let mut bytes = Vec::new();
    file.by_ref()
        .take(limit + 1)
        .read_to_end(&mut bytes)
        .map_err(|error| error.to_string())?;
    if bytes.len() > MAX_PNG_FILE_BYTES {
        return Err(too_large());
    }
    Ok(bytes)
}

///  {
///    責務: [is_raster_signature: BMP・JPEG・GIFのいずれかの先頭署名か判定する]
///    処理: ["BM"、FF D8 FF、"GIF87a"、"GIF89a" のどれかで始まるかを見る（CLIと同じ判定）]
///    引数: [bytes: 画像ファイルの全バイト列]
///    戻り値: [該当すれば真]
/// }
fn is_raster_signature(bytes: &[u8]) -> bool {
    bytes.starts_with(b"BM")
        || bytes.starts_with(&[0xFF, 0xD8, 0xFF])
        || bytes.starts_with(b"GIF87a")
        || bytes.starts_with(b"GIF89a")
}

///  {
///    責務: [read_image: 画像ファイルを読み、先頭の署名で復号器を選んでラスタにする]
///    処理: [
///      1: 上限つきでファイルを読む
///      2: WebPならdecode_webp、BMP・JPEG・GIFならdecode_raster、それ以外はdecode_pngで復号する（CLIの import image と同じ順）
///    ]
///    引数: [path: 画像ファイルのパス]
///    戻り値: [RGBAのラスタ。失敗は説明の文字列]
/// }
pub fn read_image(path: &Path) -> Result<Raster, String> {
    let bytes = read_file(path)?;
    if is_webp(&bytes) {
        return decode_webp(&bytes).map_err(|error| error.to_string());
    }
    if is_raster_signature(&bytes) {
        return decode_raster(&bytes).map_err(|error| error.to_string());
    }
    decode_png(&bytes).map_err(|error| error.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use hyper_dot_core::resolution::Resolution;
    use std::path::PathBuf;

    ///  {
    ///    責務: [temp_file: テスト用の一時ファイルのパスを作り、内容を書く]
    ///    処理: [一時フォルダに、プロセス番号と名前で衝突しないファイルを作って書く]
    ///    引数: [name: ファイル名の一部, bytes: 書く内容]
    ///    戻り値: [書いたファイルのパス]
    /// }
    fn temp_file(name: &str, bytes: &[u8]) -> PathBuf {
        let path = std::env::temp_dir().join(format!("hdgui-img-{}-{name}", std::process::id()));
        std::fs::write(&path, bytes).expect("一時ファイルを書ける");
        path
    }

    ///  {
    ///    責務: [reads_png: PNGを読めて、画素が保たれることを確かめる]
    ///    処理: [2×1のPNGを書いて読み、1画素目の色を比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn reads_png() {
        let mut raster = Raster::new(Resolution::new(2, 1).unwrap()).unwrap();
        raster.paint(0, 0, [10, 20, 30, 255]);
        let path = temp_file("a.png", &raster.to_png().unwrap());
        let loaded = read_image(&path).expect("PNGは読める");
        let _ = std::fs::remove_file(&path);
        assert_eq!(loaded.resolution().width(), 2);
        assert_eq!(loaded.sample(0, 0).unwrap(), [10, 20, 30, 255]);
    }

    ///  {
    ///    責務: [reads_bmp: 手で作った1×1のBMPを読めることを確かめる]
    ///    処理: [24bitのBMPのバイト列を書いて読み、赤い画素になることを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn reads_bmp() {
        let mut bmp: Vec<u8> = Vec::new();
        bmp.extend_from_slice(b"BM");
        bmp.extend_from_slice(&58u32.to_le_bytes());
        bmp.extend_from_slice(&[0; 4]);
        bmp.extend_from_slice(&54u32.to_le_bytes());
        bmp.extend_from_slice(&40u32.to_le_bytes());
        bmp.extend_from_slice(&1i32.to_le_bytes());
        bmp.extend_from_slice(&1i32.to_le_bytes());
        bmp.extend_from_slice(&1u16.to_le_bytes());
        bmp.extend_from_slice(&24u16.to_le_bytes());
        bmp.extend_from_slice(&[0; 24]);
        bmp.extend_from_slice(&[0, 0, 255, 0]);
        let path = temp_file("b.bmp", &bmp);
        let loaded = read_image(&path).expect("BMPは読める");
        let _ = std::fs::remove_file(&path);
        assert_eq!(loaded.sample(0, 0).unwrap(), [255, 0, 0, 255]);
    }

    ///  {
    ///    責務: [rejects_garbage_and_missing: 画像でないファイルと無いファイルが失敗することを確かめる]
    ///    処理: [文字列のファイルと存在しないパスを読み、どちらも説明つきの失敗になることを調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn rejects_garbage_and_missing() {
        let path = temp_file("c.png", b"not an image at all");
        let garbage = read_image(&path);
        let _ = std::fs::remove_file(&path);
        assert!(garbage.is_err_and(|error| !error.is_empty()));
        let missing = std::env::temp_dir().join("hdgui-img-missing-none.png");
        assert!(read_image(&missing).is_err());
    }
}
