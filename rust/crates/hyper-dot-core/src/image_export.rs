//! Writes a raster as BMP, JPEG, or a single-frame GIF.
//!
//! BMP keeps every RGBA value. JPEG has no alpha channel, so transparent parts
//! are composited onto white first. GIF uses an exact palette, so it keeps
//! colors only when there are at most 256 of them and no semi-transparent pixels.

use std::borrow::Cow;
use std::collections::BTreeMap;
use std::collections::btree_map::Entry;

use image::codecs::bmp::BmpEncoder;
use image::codecs::jpeg::JpegEncoder;
use image::{ExtendedColorType, ImageEncoder};

use crate::image_codec_error::ImageCodecError;
use crate::raster::{Color, Raster, RasterError};

/// JPEG書き出しの既定品質。見た目の劣化が目立ちにくく、ファイルが極端に大きくならない値。
pub const DEFAULT_JPEG_QUALITY: u8 = 90;

const GIF_MAX_COLORS: usize = 256;

/// {
///   責務: [composite_on_white: 半透明の画素を白の背景へ合成する]
///   処理: [
///     1: 各色成分を、透明度に応じて白との比で混ぜる
///     2: 四捨五入して8bitに戻す
///   ]
///   引数: [
///     color: 合成前のRGBA画素
///   ]
///   戻り値: [白で合成したRGB画素]
/// }
fn composite_on_white(color: Color) -> [u8; 3] {
    let alpha = u32::from(color[3]);
    let blend = |channel: u8| -> u8 {
        let value = u32::from(channel) * alpha + 255 * (255 - alpha);
        // 255で割る際に四捨五入する。
        ((value + 127) / 255) as u8
    };
    [blend(color[0]), blend(color[1]), blend(color[2])]
}

impl Raster {
    /// {
    ///   責務: [to_bmp: ラスタを透明度を保つ32bit BMPのバイト列へ書き出す]
    ///   処理: [
    ///     1: 画素をRGBA順の8bit配列にする
    ///     2: BMPエンコーダで書き出す
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [BMPのバイト列、符号化または確保に失敗すればエラー]
    /// }
    pub fn to_bmp(&self) -> Result<Vec<u8>, ImageCodecError> {
        let rgba = self.rgba_bytes()?;
        let resolution = self.resolution();
        let mut output = Vec::new();
        BmpEncoder::new(&mut output)
            .write_image(
                &rgba,
                resolution.width(),
                resolution.height(),
                ExtendedColorType::Rgba8,
            )
            .map_err(|_| ImageCodecError::Encode)?;
        Ok(output)
    }

    /// {
    ///   責務: [to_jpeg: ラスタを白で合成してからJPEGのバイト列へ書き出す]
    ///   処理: [
    ///     1: 品質が1から100の範囲か確認する
    ///     2: 透明な画素を白で合成してRGB配列を作る
    ///     3: 指定した品質でJPEGエンコーダに渡す
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     quality: JPEG品質。1から100まで、既定はDEFAULT_JPEG_QUALITY
    ///   ]
    ///   戻り値: [JPEGのバイト列、品質の範囲外や符号化の失敗はエラー]
    /// }
    pub fn to_jpeg(&self, quality: u8) -> Result<Vec<u8>, ImageCodecError> {
        if !(1..=100).contains(&quality) {
            return Err(ImageCodecError::InvalidQuality(quality));
        }
        let pixels = self.pixels();
        let mut rgb = Vec::new();
        rgb.try_reserve_exact(pixels.len() * 3)
            .map_err(|_| ImageCodecError::Raster(RasterError::AllocationFailed))?;
        for pixel in pixels {
            rgb.extend_from_slice(&composite_on_white(*pixel));
        }
        let resolution = self.resolution();
        let mut output = Vec::new();
        JpegEncoder::new_with_quality(&mut output, quality)
            .write_image(
                &rgb,
                resolution.width(),
                resolution.height(),
                ExtendedColorType::Rgb8,
            )
            .map_err(|_| ImageCodecError::Encode)?;
        Ok(output)
    }

    /// {
    ///   責務: [to_gif: ラスタを1フレームの固定パレットGIFのバイト列へ書き出す]
    ///   処理: [
    ///     1: 不透明な色を重複なしのパレットに集め、完全透明の画素用の番号を決める
    ///     2: 半透明の画素、または256色を超えた場合は失敗にする
    ///     3: 2のべき乗の長さのパレットと画素の番号を並べ、1フレームとして書く
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [GIFのバイト列、表せない場合は PaletteLimitExceeded]
    /// }
    pub fn to_gif(&self) -> Result<Vec<u8>, ImageCodecError> {
        let resolution = self.resolution();
        let width = u16::try_from(resolution.width()).map_err(|_| ImageCodecError::Encode)?;
        let height = u16::try_from(resolution.height()).map_err(|_| ImageCodecError::Encode)?;
        let pixels = self.pixels();

        // 第1段: 不透明な色の番号を振り、半透明を拒否する。
        let mut colors: Vec<[u8; 3]> = Vec::new();
        let mut color_index: BTreeMap<[u8; 3], usize> = BTreeMap::new();
        let mut has_transparent = false;
        for &[red, green, blue, alpha] in pixels {
            match alpha {
                0 => has_transparent = true,
                255 => {
                    let key = [red, green, blue];
                    if let Entry::Vacant(slot) = color_index.entry(key) {
                        slot.insert(colors.len());
                        colors.push(key);
                    }
                }
                _ => return Err(ImageCodecError::PaletteLimitExceeded),
            }
        }
        let transparent_slot = if has_transparent {
            Some(colors.len())
        } else {
            None
        };
        let used = colors.len() + usize::from(has_transparent);
        if used > GIF_MAX_COLORS {
            return Err(ImageCodecError::PaletteLimitExceeded);
        }

        // 第2段: 画素を番号に直す。完全透明の画素は透明用の番号にする。
        let mut indices = Vec::new();
        indices
            .try_reserve_exact(pixels.len())
            .map_err(|_| ImageCodecError::Raster(RasterError::AllocationFailed))?;
        for &[red, green, blue, alpha] in pixels {
            let index = if alpha == 0 {
                transparent_slot.ok_or(ImageCodecError::Encode)?
            } else {
                *color_index
                    .get(&[red, green, blue])
                    .ok_or(ImageCodecError::Encode)?
            };
            indices.push(u8::try_from(index).map_err(|_| ImageCodecError::Encode)?);
        }

        // GIFのパレットは2のべき乗の長さにする。足りない分は黒で埋める。
        let mut palette_entries = colors.clone();
        if let Some(slot) = transparent_slot {
            palette_entries.resize(slot + 1, [0, 0, 0]);
        }
        let entries = palette_entries.len().next_power_of_two().max(2);
        palette_entries.resize(entries, [0, 0, 0]);
        let palette: Vec<u8> = palette_entries.iter().flatten().copied().collect();

        let frame = gif::Frame {
            width,
            height,
            buffer: Cow::Owned(indices),
            transparent: match transparent_slot {
                Some(slot) => Some(u8::try_from(slot).map_err(|_| ImageCodecError::Encode)?),
                None => None,
            },
            ..gif::Frame::default()
        };
        let mut output = Vec::new();
        {
            let mut encoder = gif::Encoder::new(&mut output, width, height, &palette)
                .map_err(|_| ImageCodecError::Encode)?;
            encoder
                .write_frame(&frame)
                .map_err(|_| ImageCodecError::Encode)?;
        }
        Ok(output)
    }

    /// {
    ///   責務: [rgba_bytes: 画素をRGBA順の8bit配列へ並べ直す]
    ///   処理: [
    ///     1: 必要な容量を先に確保する
    ///     2: 各画素の4成分を順に書く
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [RGBA順のバイト列、確保に失敗すればエラー]
    /// }
    fn rgba_bytes(&self) -> Result<Vec<u8>, ImageCodecError> {
        let pixels = self.pixels();
        let mut bytes = Vec::new();
        bytes
            .try_reserve_exact(pixels.len() * 4)
            .map_err(|_| ImageCodecError::Raster(RasterError::AllocationFailed))?;
        for pixel in pixels {
            bytes.extend_from_slice(pixel);
        }
        Ok(bytes)
    }
}
