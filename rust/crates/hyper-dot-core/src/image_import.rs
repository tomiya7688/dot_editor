//! Decodes BMP, JPEG, and the first frame of a GIF into an RGBA raster.
//!
//! The size limits are checked from the header before any pixel is decoded.
//! Inputs that are too large, corrupt, or in another format fail with an
//! `ImageCodecError` and never panic.

use std::io::Cursor;

use image::{DynamicImage, ImageDecoder, ImageError, ImageFormat, ImageReader, Limits};

use crate::image_codec_error::ImageCodecError;
use crate::raster::{Color, MAX_DIMENSION, MAX_PIXELS, Raster};
use crate::resolution::Resolution;

/// 復号時に画像ライブラリが確保してよい合計バイト数。RGBA化の作業を含めても余裕がある値。
const DECODE_ALLOCATION_LIMIT: u64 = 64 * 1024 * 1024;

/// {
///   責務: [decode_raster: BMP・JPEG・GIF（先頭1フレーム）のバイト列をRGBAラスタへ復号する]
///   処理: [
///     1: 先頭の数バイトから形式を判別し、対応しない形式を拒否する
///     2: ヘッダーの幅と高さを、復号の前に上限と照らし合わせる
///     3: 画像ライブラリで復号し、RGBA 8bitに変換する
///     4: 復号結果の画素数が解像度と一致することを確かめてラスタにする
///   ]
///   引数: [
///     bytes: 画像ファイルの全バイト列
///   ]
///   戻り値: [RGBAラスタ、非対応・壊れた画像・上限超えはImageCodecError]
/// }
pub fn decode_raster(bytes: &[u8]) -> Result<Raster, ImageCodecError> {
    let format = image::guess_format(bytes).map_err(|_| ImageCodecError::UnsupportedFormat)?;
    if !matches!(
        format,
        ImageFormat::Bmp | ImageFormat::Jpeg | ImageFormat::Gif
    ) {
        return Err(ImageCodecError::UnsupportedFormat);
    }

    let mut reader = ImageReader::with_format(Cursor::new(bytes), format);
    reader.limits(import_limits());
    let decoder = reader.into_decoder().map_err(map_image_error)?;
    let (width, height) = decoder.dimensions();
    check_dimensions(width, height)?;

    let image = DynamicImage::from_decoder(decoder).map_err(map_image_error)?;
    let rgba = image.to_rgba8();
    let resolution = Resolution::new(width, height).map_err(|_| ImageCodecError::Corrupt)?;
    let pixels: Vec<Color> = rgba
        .as_raw()
        .chunks_exact(4)
        .map(|chunk| [chunk[0], chunk[1], chunk[2], chunk[3]])
        .collect();
    Raster::from_pixels(resolution, pixels).ok_or(ImageCodecError::Corrupt)
}

/// {
///   責務: [import_limits: 画像ライブラリに渡す復号の上限を作る]
///   処理: [
///     1: 確保できる合計バイト数を上限にする（辺と画素数はdecode_rasterで復号前に検査する）
///   ]
///   引数: []
///   戻り値: [復号の上限設定]
/// }
fn import_limits() -> Limits {
    // 辺の上限を画像ライブラリに任せると、復号前の検査より先に失敗して理由が分からなくなる。
    // そのため辺はcheck_dimensionsで検査し、ここでは確保量だけを制限する。
    let mut limits = Limits::default();
    limits.max_alloc = Some(DECODE_ALLOCATION_LIMIT);
    limits
}

/// {
///   責務: [check_dimensions: ヘッダーの幅と高さが取込の上限内か確かめる]
///   処理: [
///     1: 幅または高さが0なら壊れた画像とする
///     2: 辺の長さが上限を超えたら失敗にする
///     3: 画素数（幅×高さ）が上限を超えたら失敗にする
///   ]
///   引数: [
///     width: ヘッダーに書かれた幅
///     height: ヘッダーに書かれた高さ
///   ]
///   戻り値: [上限内なら単位値、超えたら上限エラー、0なら壊れた画像のエラー]
/// }
fn check_dimensions(width: u32, height: u32) -> Result<(), ImageCodecError> {
    if width == 0 || height == 0 {
        return Err(ImageCodecError::Corrupt);
    }
    if width > MAX_DIMENSION || height > MAX_DIMENSION {
        return Err(ImageCodecError::DimensionLimitExceeded { width, height });
    }
    let pixels = u64::from(width) * u64::from(height);
    if pixels > MAX_PIXELS as u64 {
        return Err(ImageCodecError::PixelBudgetExceeded);
    }
    Ok(())
}

/// {
///   責務: [map_image_error: 画像ライブラリの失敗を取込・書き出しの種別へ対応づける]
///   処理: [
///     1: 非対応は UnsupportedFormat、上限超えは PixelBudgetExceeded にする
///     2: それ以外（復号の失敗・入出力の失敗を含む）は Corrupt にする
///   ]
///   引数: [
///     error: 画像ライブラリのエラー
///   ]
///   戻り値: [画像codecのエラー種別]
/// }
fn map_image_error(error: ImageError) -> ImageCodecError {
    match error {
        ImageError::Unsupported(_) => ImageCodecError::UnsupportedFormat,
        ImageError::Limits(_) => ImageCodecError::PixelBudgetExceeded,
        _ => ImageCodecError::Corrupt,
    }
}
