//! Encodes a raster as lossless or lossy WebP and decodes WebP into an RGBA raster.
//!
//! Lossless WebP keeps every RGBA value. Lossy WebP is approximate in color; its
//! alpha channel is stored losslessly by the encoder. Animated WebP uses only the
//! first frame. The size limits are checked from the header before decoding.

use std::io::Cursor;

use image_webp::{ColorType, DecodingError, EncoderParams, WebPDecoder, WebPEncoder};

use crate::image_codec_error::ImageCodecError;
use crate::raster::{MAX_DIMENSION, MAX_PIXELS, Raster, RasterError};
use crate::resolution::Resolution;

/// WebP非可逆書き出しの既定品質。
pub const DEFAULT_WEBP_QUALITY: u8 = 80;

/// 復号時にデコーダが確保してよい合計バイト数。
const DECODE_MEMORY_LIMIT: usize = 256 * 1024 * 1024;

/// {
///   責務: [is_webp: バイト列の先頭がWebP（RIFF....WEBP）の署名か判定する]
///   処理: [
///     1: 先頭4バイトがRIFF、8〜12バイトがWEBPかを調べる
///   ]
///   引数: [
///     bytes: 画像ファイルのバイト列
///   ]
///   戻り値: [WebPの署名なら真]
/// }
pub fn is_webp(bytes: &[u8]) -> bool {
    bytes.len() >= 12 && &bytes[0..4] == b"RIFF" && &bytes[8..12] == b"WEBP"
}

/// {
///   責務: [decode_webp: WebP（可逆・非可逆・アルファ付き。アニメは先頭フレーム）をRGBAラスタへ復号する]
///   処理: [
///     1: 署名とRIFFの宣言長を確かめ、ヘッダーを読んで幅・高さを復号の前に上限と照らし合わせる
///     2: メモリ上限を設定し、先頭フレームをRGBAまたはRGBで復号する
///     3: RGBは不透明のRGBAへ広げ、ラスタにする
///   ]
///   引数: [
///     bytes: WebPファイルの全バイト列
///   ]
///   戻り値: [RGBAラスタ、壊れた入力はCorrupt、上限超えは上限エラー、WebPでなければUnsupportedFormat]
/// }
pub fn decode_webp(bytes: &[u8]) -> Result<Raster, ImageCodecError> {
    if !is_webp(bytes) {
        return Err(ImageCodecError::UnsupportedFormat);
    }
    // RIFFが宣言する長さに入力が足りなければ切り詰められた壊れた画像とする。
    let declared = u64::from(u32::from_le_bytes([bytes[4], bytes[5], bytes[6], bytes[7]]));
    if declared + 8 > bytes.len() as u64 {
        return Err(ImageCodecError::Corrupt);
    }
    let mut decoder = WebPDecoder::new(Cursor::new(bytes)).map_err(map_decoding_error)?;
    let (width, height) = decoder.dimensions();
    check_dimensions(width, height)?;
    decoder.set_memory_limit(DECODE_MEMORY_LIMIT);
    let has_alpha = decoder.has_alpha();
    let size = decoder
        .output_buffer_size()
        .ok_or(ImageCodecError::PixelBudgetExceeded)?;
    let mut buffer = Vec::new();
    buffer
        .try_reserve_exact(size)
        .map_err(|_| ImageCodecError::Raster(RasterError::AllocationFailed))?;
    buffer.resize(size, 0);
    decoder
        .read_image(&mut buffer)
        .map_err(map_decoding_error)?;

    let resolution = Resolution::new(width, height).map_err(|_| ImageCodecError::Corrupt)?;
    let mut pixels = Vec::new();
    pixels
        .try_reserve_exact(size / if has_alpha { 4 } else { 3 })
        .map_err(|_| ImageCodecError::Raster(RasterError::AllocationFailed))?;
    if has_alpha {
        let (quads, _rest) = buffer.as_chunks::<4>();
        pixels.extend_from_slice(quads);
    } else {
        let (triples, _rest) = buffer.as_chunks::<3>();
        pixels.extend(triples.iter().map(|rgb| [rgb[0], rgb[1], rgb[2], 255]));
    }
    Raster::from_pixels(resolution, pixels).ok_or(ImageCodecError::Corrupt)
}

/// {
///   責務: [check_dimensions: ヘッダーの幅と高さが取込の上限内か確かめる]
///   処理: [
///     1: 0なら壊れた画像、辺・総画素数が上限超えなら上限エラーにする
///   ]
///   引数: [
///     width: ヘッダーの幅
///     height: ヘッダーの高さ
///   ]
///   戻り値: [上限内なら単位値、そうでなければエラー]
/// }
fn check_dimensions(width: u32, height: u32) -> Result<(), ImageCodecError> {
    if width == 0 || height == 0 {
        return Err(ImageCodecError::Corrupt);
    }
    if width > MAX_DIMENSION || height > MAX_DIMENSION {
        return Err(ImageCodecError::DimensionLimitExceeded { width, height });
    }
    if u64::from(width) * u64::from(height) > MAX_PIXELS as u64 {
        return Err(ImageCodecError::PixelBudgetExceeded);
    }
    Ok(())
}

/// {
///   責務: [map_decoding_error: WebPデコーダの失敗を取込の種別へ対応づける]
///   処理: [
///     1: メモリ・寸法の超過は PixelBudgetExceeded、署名の不一致は UnsupportedFormat にする
///     2: それ以外は Corrupt にする
///   ]
///   引数: [
///     error: デコーダのエラー
///   ]
///   戻り値: [画像codecのエラー種別]
/// }
fn map_decoding_error(error: DecodingError) -> ImageCodecError {
    match error {
        DecodingError::MemoryLimitExceeded | DecodingError::ImageTooLarge => {
            ImageCodecError::PixelBudgetExceeded
        }
        DecodingError::RiffSignatureInvalid(_) | DecodingError::WebpSignatureInvalid(_) => {
            ImageCodecError::UnsupportedFormat
        }
        _ => ImageCodecError::Corrupt,
    }
}

impl Raster {
    /// {
    ///   責務: [to_webp_lossless: ラスタを可逆WebPのバイト列へ書き出す]
    ///   処理: [
    ///     1: 画素をRGBA順の8bit配列にする
    ///     2: 可逆モードで符号化する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [WebPのバイト列、符号化や確保の失敗はエラー]
    /// }
    pub fn to_webp_lossless(&self) -> Result<Vec<u8>, ImageCodecError> {
        self.encode_webp(EncoderParams::default())
    }

    /// {
    ///   責務: [to_webp_lossy: ラスタを非可逆WebPのバイト列へ書き出す]
    ///   処理: [
    ///     1: 品質が1から100か確認する
    ///     2: 非可逆モードと品質を指定して符号化する（アルファは可逆で保存される）
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     quality: 品質。1から100、既定はDEFAULT_WEBP_QUALITY
    ///   ]
    ///   戻り値: [WebPのバイト列、品質の範囲外や符号化の失敗はエラー]
    /// }
    pub fn to_webp_lossy(&self, quality: u8) -> Result<Vec<u8>, ImageCodecError> {
        if !(1..=100).contains(&quality) {
            return Err(ImageCodecError::InvalidQuality(quality));
        }
        let mut params = EncoderParams::default();
        params.use_lossy = true;
        params.lossy_quality = quality;
        self.encode_webp(params)
    }

    /// {
    ///   責務: [encode_webp: 指定の符号化設定でRGBAの画素をWebPへ符号化する]
    ///   処理: [
    ///     1: 画素をRGBA順のバイト列に並べる
    ///     2: エンコーダに設定を渡して書き出す
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     params: 符号化設定（可逆・非可逆と品質）
    ///   ]
    ///   戻り値: [WebPのバイト列、失敗はエラー]
    /// }
    fn encode_webp(&self, params: EncoderParams) -> Result<Vec<u8>, ImageCodecError> {
        let pixels = self.pixels();
        let mut rgba = Vec::new();
        rgba.try_reserve_exact(pixels.len() * 4)
            .map_err(|_| ImageCodecError::Raster(RasterError::AllocationFailed))?;
        for pixel in pixels {
            rgba.extend_from_slice(pixel);
        }
        let resolution = self.resolution();
        let mut output = Vec::new();
        let mut encoder = WebPEncoder::new(&mut output);
        encoder.set_params(params);
        encoder
            .encode(
                &rgba,
                resolution.width(),
                resolution.height(),
                ColorType::Rgba8,
            )
            .map_err(|_| ImageCodecError::Encode)?;
        Ok(output)
    }
}
