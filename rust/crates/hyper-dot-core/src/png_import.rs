//! 依存なしのPNG復号器（取込用）。バイト列からRGBA 8bitのラスタを作る。
//!
//! 対応: 非インターレース、色種別0/2/3/4/6、ビット深度1/2/4/8/16、tRNS、
//! フィルタ0〜4。16bitは上位バイトを使う（Pillowの変換に合わせる）。
//! 非対応: インターレース（Adam7）は`Unsupported`。色管理（gAMA・iCCP等）は読み飛ばし、
//! 結果へ反映しない。アニメーションPNG（acTL）は先頭のIDATだけを使い、fcTL・fdATは無視する。
//! ファイルは読まない。入力は信頼せず、上限はIHDRの段階で検査する。

mod inflate;

use std::error::Error;
use std::fmt::{Display, Formatter};

use crate::png_export::{SIGNATURE, crc32};
use crate::raster::{Color, MAX_DIMENSION, MAX_PIXELS, Raster};
use crate::resolution::Resolution;

use inflate::{InflateError, inflate};

/// 幅・高さの上限（作品の上限と同じ）。
pub const MAX_PNG_DIMENSION: u32 = MAX_DIMENSION;
/// 総画素数の上限（作品の上限と同じ）。
pub const MAX_PNG_PIXELS: usize = MAX_PIXELS;
/// 入力ファイルの上限（256 MiB）。
pub const MAX_PNG_FILE_BYTES: usize = 256 * 1024 * 1024;
/// 展開後（フィルタ付きの生データ）の上限（256 MiB）。
pub const MAX_PNG_DECODED_BYTES: usize = 256 * 1024 * 1024;

/// {
///   責務: [PngLimit: 超過した上限の種類を表す]
///   フィールド: [
///     Dimension: 幅または高さ
///     Pixels: 総画素数
///     DecodedBytes: 展開後のバイト数
///     FileBytes: 入力ファイルの大きさ
///   ]
/// }
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PngLimit {
    Dimension,
    Pixels,
    DecodedBytes,
    FileBytes,
}

/// {
///   責務: [PngImportError: PNG復号の失敗を種別で区別する]
///   フィールド: [
///     Signature: 署名の不一致
///     Crc: チャンクのCRC不一致
///     ChunkLength: チャンク長の不正・入力の途中切れ
///     InvalidHeader: IHDRの不正（0寸法・色種別と深度の組合せ・圧縮方式など）
///     ChunkOrder: 必須チャンクの欠落・順序・重複の不正
///     Inflate: zlib・DEFLATEの展開失敗（Adler-32不一致を含む）
///     InvalidFilter: フィルタ種別が0〜4でない
///     InvalidPalette: パレット・tRNSの不正、または範囲外の索引
///     DataTooShort: 展開後のデータが足りない
///     DataTooLong: 展開後のデータが多すぎる
///     LimitExceeded: 上限超え
///     Unsupported: 非対応（インターレース・未知の必須チャンク）
///   ]
/// }
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PngImportError {
    Signature,
    Crc,
    ChunkLength,
    InvalidHeader,
    ChunkOrder,
    Inflate,
    InvalidFilter,
    InvalidPalette,
    DataTooShort,
    DataTooLong,
    LimitExceeded(PngLimit),
    Unsupported,
}

impl Display for PngImportError {
    /// {
    ///   責務: [fmt: 失敗種別の説明文を出力する]
    ///   処理: [
    ///     1: 種別ごとの固定文を書く
    ///   ]
    ///   引数: [
    ///     self: 失敗種別
    ///     f: 出力先
    ///   ]
    ///   戻り値: [書き込み結果]
    /// }
    fn fmt(&self, f: &mut Formatter<'_>) -> std::fmt::Result {
        let text = match self {
            Self::Signature => "PNG signature mismatch",
            Self::Crc => "PNG chunk CRC mismatch",
            Self::ChunkLength => "PNG chunk length is invalid or input is truncated",
            Self::InvalidHeader => "PNG IHDR is invalid",
            Self::ChunkOrder => "PNG chunk order is invalid or a required chunk is missing",
            Self::Inflate => "PNG zlib/deflate stream is invalid",
            Self::InvalidFilter => "PNG filter type is invalid",
            Self::InvalidPalette => "PNG palette or tRNS is invalid",
            Self::DataTooShort => "PNG image data is shorter than the header requires",
            Self::DataTooLong => "PNG image data is longer than the header requires",
            Self::LimitExceeded(PngLimit::Dimension) => "PNG width or height exceeds the limit",
            Self::LimitExceeded(PngLimit::Pixels) => "PNG pixel count exceeds the limit",
            Self::LimitExceeded(PngLimit::DecodedBytes) => "PNG decoded size exceeds the limit",
            Self::LimitExceeded(PngLimit::FileBytes) => "PNG file size exceeds the limit",
            Self::Unsupported => "PNG feature is not supported",
        };
        f.write_str(text)
    }
}

impl Error for PngImportError {}

/// {
///   責務: [Header: 検証済みのIHDR情報]
///   フィールド: [
///     width: 幅
///     height: 高さ
///     depth: ビット深度
///     color_type: 色種別
///     bits_per_pixel: 1画素のビット数
///     stride: 1行のバイト数（フィルタバイトを除く）
///   ]
/// }
struct Header {
    width: u32,
    height: u32,
    depth: u8,
    color_type: u8,
    bits_per_pixel: usize,
    stride: usize,
}

/// {
///   責務: [be_u32: 4バイトのビッグエンディアン値を読む]
///   処理: [
///     1: 範囲外ならNoneにする
///   ]
///   引数: [
///     bytes: 入力
///     at: 開始位置
///   ]
///   戻り値: [値]
/// }
fn be_u32(bytes: &[u8], at: usize) -> Option<u32> {
    let end = at.checked_add(4)?;
    let slice: [u8; 4] = bytes.get(at..end)?.try_into().ok()?;
    Some(u32::from_be_bytes(slice))
}

/// {
///   責務: [decode_png: PNGのバイト列をRGBA 8bitのラスタへ復号する]
///   処理: [
///     1: 署名とファイルの大きさを確認する
///     2: チャンクを順に読み、CRCを確認して、IHDR・PLTE・tRNS・IDATを集める
///     3: 上限をIHDRの段階で検査してから、zlibを展開し、長さの一致を確認する
///     4: フィルタを戻し、色種別ごとにRGBAへ変換する
///   ]
///   引数: [
///     bytes: PNGファイルの全バイト
///   ]
///   戻り値: [ラスタ（解像度と画素）または失敗種別]
/// }
pub fn decode_png(bytes: &[u8]) -> Result<Raster, PngImportError> {
    if bytes.len() > MAX_PNG_FILE_BYTES {
        return Err(PngImportError::LimitExceeded(PngLimit::FileBytes));
    }
    if bytes.get(..SIGNATURE.len()) != Some(&SIGNATURE[..]) {
        return Err(PngImportError::Signature);
    }
    let mut at = SIGNATURE.len();
    let mut header: Option<Header> = None;
    let mut palette: Option<Vec<u8>> = None;
    let mut transparency: Option<Vec<u8>> = None;
    let mut idat: Vec<u8> = Vec::new();
    let mut idat_state = 0u8; // 0:未開始 1:連続中 2:終了
    let mut seen_end = false;
    while !seen_end {
        let length = be_u32(bytes, at).ok_or(PngImportError::ChunkLength)?;
        let kind: [u8; 4] = bytes
            .get(at + 4..at + 8)
            .and_then(|slice| slice.try_into().ok())
            .ok_or(PngImportError::ChunkLength)?;
        if length > 0x7FFF_FFFF {
            return Err(PngImportError::ChunkLength);
        }
        let data_start = at + 8;
        let data_end = data_start
            .checked_add(length as usize)
            .ok_or(PngImportError::ChunkLength)?;
        let crc_end = data_end.checked_add(4).ok_or(PngImportError::ChunkLength)?;
        let data = bytes
            .get(data_start..data_end)
            .ok_or(PngImportError::ChunkLength)?;
        let stored_crc = be_u32(bytes, data_end).ok_or(PngImportError::ChunkLength)?;
        if crc32(&[&kind, data]) != stored_crc {
            return Err(PngImportError::Crc);
        }
        at = crc_end;
        if header.is_none() && &kind != b"IHDR" {
            return Err(PngImportError::ChunkOrder);
        }
        if &kind != b"IDAT" && idat_state == 1 {
            idat_state = 2;
        }
        match &kind {
            b"IHDR" => {
                if header.is_some() {
                    return Err(PngImportError::ChunkOrder);
                }
                header = Some(parse_header(data)?);
            }
            b"PLTE" => {
                if palette.is_some() || idat_state != 0 {
                    return Err(PngImportError::ChunkOrder);
                }
                if data.is_empty() || data.len() % 3 != 0 || data.len() > 768 {
                    return Err(PngImportError::InvalidPalette);
                }
                palette = Some(data.to_vec());
            }
            b"tRNS" => {
                if transparency.is_some() || idat_state != 0 {
                    return Err(PngImportError::ChunkOrder);
                }
                transparency = Some(data.to_vec());
            }
            b"IDAT" => {
                if idat_state == 2 {
                    return Err(PngImportError::ChunkOrder);
                }
                idat_state = 1;
                idat.extend_from_slice(data);
            }
            b"IEND" => {
                if !data.is_empty() {
                    return Err(PngImportError::ChunkLength);
                }
                seen_end = true;
            }
            // 未知の必須チャンク（先頭が大文字）は解釈できないので非対応にする。
            // 補助チャンク（gAMA・acTL・fcTL・fdATなど）は読み飛ばす。
            _ => {
                if kind[0] & 0x20 == 0 {
                    return Err(PngImportError::Unsupported);
                }
            }
        }
    }
    let header = header.ok_or(PngImportError::ChunkOrder)?;
    if idat.is_empty() {
        return Err(PngImportError::ChunkOrder);
    }
    let raw = decompress(&idat, &header)?;
    build_raster(&header, raw, palette.as_deref(), transparency.as_deref())
}

/// {
///   責務: [parse_header: IHDRを検証して寸法と1行の大きさを求める]
///   処理: [
///     1: 長さ13、0でない寸法、色種別と深度の組合せ、圧縮・フィルタ方式を確認する
///     2: 辺・総画素数・展開後の大きさの上限を検査する
///     3: インターレースは非対応にする
///   ]
///   引数: [
///     data: IHDRのデータ
///   ]
///   戻り値: [検証済みHeaderまたは失敗]
/// }
fn parse_header(data: &[u8]) -> Result<Header, PngImportError> {
    if data.len() != 13 {
        return Err(PngImportError::InvalidHeader);
    }
    let width = be_u32(data, 0).ok_or(PngImportError::InvalidHeader)?;
    let height = be_u32(data, 4).ok_or(PngImportError::InvalidHeader)?;
    let (depth, color_type, compression, filter, interlace) =
        (data[8], data[9], data[10], data[11], data[12]);
    if width == 0 || height == 0 || compression != 0 || filter != 0 || interlace > 1 {
        return Err(PngImportError::InvalidHeader);
    }
    let channels = match (color_type, depth) {
        (0, 1 | 2 | 4 | 8 | 16) => 1usize,
        (2, 8 | 16) => 3,
        (3, 1 | 2 | 4 | 8) => 1,
        (4, 8 | 16) => 2,
        (6, 8 | 16) => 4,
        _ => return Err(PngImportError::InvalidHeader),
    };
    if width > MAX_PNG_DIMENSION || height > MAX_PNG_DIMENSION {
        return Err(PngImportError::LimitExceeded(PngLimit::Dimension));
    }
    let pixels = (width as usize)
        .checked_mul(height as usize)
        .filter(|count| *count <= MAX_PNG_PIXELS)
        .ok_or(PngImportError::LimitExceeded(PngLimit::Pixels))?;
    let _ = pixels;
    let bits_per_pixel = channels * usize::from(depth);
    let decoded_limit = PngImportError::LimitExceeded(PngLimit::DecodedBytes);
    let stride = (width as usize)
        .checked_mul(bits_per_pixel)
        .and_then(|bits| bits.checked_add(7))
        .map(|bits| bits / 8)
        .ok_or(decoded_limit)?;
    let total = stride
        .checked_add(1)
        .and_then(|row| row.checked_mul(height as usize))
        .filter(|total| *total <= MAX_PNG_DECODED_BYTES)
        .ok_or(decoded_limit)?;
    let _ = total;
    if interlace == 1 {
        return Err(PngImportError::Unsupported);
    }
    Ok(Header {
        width,
        height,
        depth,
        color_type,
        bits_per_pixel,
        stride,
    })
}

/// {
///   責務: [decompress: IDATを連結したzlib列を展開して長さを検証する]
///   処理: [
///     1: zlibヘッダ（deflate・窓32K以下・辞書なし・検査和）を確認する
///     2: 期待サイズを上限にDEFLATEを展開する
///     3: Adler-32と末尾の余りを確認する
///     4: 期待サイズとの過不足を区別する
///   ]
///   引数: [
///     idat: 連結したIDATデータ
///     header: 検証済みIHDR
///   ]
///   戻り値: [フィルタ付きの生データまたは失敗]
/// }
fn decompress(idat: &[u8], header: &Header) -> Result<Vec<u8>, PngImportError> {
    let expected = (header.stride + 1) * header.height as usize;
    if idat.len() < 6 {
        return Err(PngImportError::Inflate);
    }
    let (cmf, flg) = (idat[0], idat[1]);
    if cmf & 0x0F != 8
        || cmf >> 4 > 7
        || (u16::from(cmf) * 256 + u16::from(flg)) % 31 != 0
        || flg & 0x20 != 0
    {
        return Err(PngImportError::Inflate);
    }
    let (raw, used) = inflate(&idat[2..], expected).map_err(|error| match error {
        InflateError::TooLong => PngImportError::DataTooLong,
        InflateError::Invalid | InflateError::Truncated => PngImportError::Inflate,
    })?;
    let tail = idat
        .get(2 + used..)
        .filter(|tail| tail.len() >= 4)
        .ok_or(PngImportError::Inflate)?;
    if be_u32(tail, 0) != Some(adler32(&raw)) {
        return Err(PngImportError::Inflate);
    }
    if tail.len() > 4 {
        return Err(PngImportError::DataTooLong);
    }
    if raw.len() < expected {
        return Err(PngImportError::DataTooShort);
    }
    Ok(raw)
}

/// {
///   責務: [adler32: Adler-32検査和を求める]
///   処理: [
///     1: 5552バイトごとに剰余を取りながら加算する
///   ]
///   引数: [
///     data: 対象
///   ]
///   戻り値: [検査和]
/// }
fn adler32(data: &[u8]) -> u32 {
    let (mut a, mut b) = (1u32, 0u32);
    for chunk in data.chunks(5552) {
        for byte in chunk {
            a += u32::from(*byte);
            b += a;
        }
        a %= 65_521;
        b %= 65_521;
    }
    (b << 16) | a
}

/// {
///   責務: [unfilter: 全行のPNGフィルタ（0〜4）を元へ戻す]
///   処理: [
///     1: 行ごとにフィルタバイトを読み、0〜4以外は失敗にする
///     2: 直前の行（戻し済み）を参照して、その場で戻す
///   ]
///   引数: [
///     raw: フィルタ付きの生データ（行ごとに1バイトの種別が先頭にある）
///     header: 検証済みIHDR
///   ]
///   戻り値: [成功または失敗]
/// }
fn unfilter(raw: &mut [u8], header: &Header) -> Result<(), PngImportError> {
    let row_len = header.stride + 1;
    let bpp = (header.bits_per_pixel / 8).max(1);
    let mut previous: Vec<u8> = vec![0; header.stride];
    for row in raw.chunks_exact_mut(row_len).take(header.height as usize) {
        let (kind, line) = row.split_first_mut().ok_or(PngImportError::DataTooShort)?;
        let kind = *kind;
        if kind > 4 {
            return Err(PngImportError::InvalidFilter);
        }
        for index in 0..line.len() {
            let left = if index >= bpp { line[index - bpp] } else { 0 };
            let up = previous[index];
            let up_left = if index >= bpp {
                previous[index - bpp]
            } else {
                0
            };
            let predictor = match kind {
                0 => 0,
                1 => left,
                2 => up,
                3 => ((u16::from(left) + u16::from(up)) / 2) as u8,
                _ => paeth(left, up, up_left),
            };
            line[index] = line[index].wrapping_add(predictor);
        }
        previous.copy_from_slice(line);
    }
    Ok(())
}

/// {
///   責務: [paeth: Paethフィルタの予測値を求める]
///   処理: [
///     1: p = a + b - c から最も近い隣接値を選ぶ（同点は左・上・左上の順）
///   ]
///   引数: [
///     a: 左
///     b: 上
///     c: 左上
///   ]
///   戻り値: [予測値]
/// }
fn paeth(a: u8, b: u8, c: u8) -> u8 {
    let (ia, ib, ic) = (i32::from(a), i32::from(b), i32::from(c));
    let p = ia + ib - ic;
    let (pa, pb, pc) = ((p - ia).abs(), (p - ib).abs(), (p - ic).abs());
    if pa <= pb && pa <= pc {
        a
    } else if pb <= pc {
        b
    } else {
        c
    }
}

/// {
///   責務: [sample: 1行から指定番号の標本値を読む]
///   処理: [
///     1: 8bit未満はビッグエンディアンの並びから取り出す
///     2: 16bitは2バイトを連結する
///     3: 範囲外は0にする（呼び出し側が長さを保証する）
///   ]
///   引数: [
///     line: フィルタを戻した1行
///     index: 標本の番号
///     depth: ビット深度
///   ]
///   戻り値: [標本値]
/// }
fn sample(line: &[u8], index: usize, depth: u8) -> u16 {
    match depth {
        16 => {
            let hi = line.get(index * 2).copied().unwrap_or(0);
            let lo = line.get(index * 2 + 1).copied().unwrap_or(0);
            u16::from_be_bytes([hi, lo])
        }
        8 => u16::from(line.get(index).copied().unwrap_or(0)),
        _ => {
            let per_byte = 8 / usize::from(depth);
            let byte = line.get(index / per_byte).copied().unwrap_or(0);
            let shift = 8 - usize::from(depth) * (index % per_byte + 1);
            u16::from((byte >> shift) & ((1u8 << depth) - 1))
        }
    }
}

/// {
///   責務: [to8: 標本値を8bitへ換算する]
///   処理: [
///     1: 16bitは上位バイトにする
///     2: 8bit未満は最大値が255になるよう拡大する
///   ]
///   引数: [
///     value: 標本値
///     depth: ビット深度
///   ]
///   戻り値: [8bit値]
/// }
fn to8(value: u16, depth: u8) -> u8 {
    match depth {
        16 => (value >> 8) as u8,
        8 => value as u8,
        _ => {
            let max = (1u16 << depth) - 1;
            (value * 255 / max) as u8
        }
    }
}

/// {
///   責務: [build_raster: フィルタを戻してRGBAラスタを作る]
///   処理: [
///     1: パレット・tRNSを検証する
///     2: フィルタを戻す
///     3: 色種別ごとに全画素をRGBA 8bitへ変換する
///   ]
///   引数: [
///     header: 検証済みIHDR
///     raw: 展開した生データ
///     palette: PLTEのデータ
///     transparency: tRNSのデータ
///   ]
///   戻り値: [ラスタまたは失敗]
/// }
fn build_raster(
    header: &Header,
    mut raw: Vec<u8>,
    palette: Option<&[u8]>,
    transparency: Option<&[u8]>,
) -> Result<Raster, PngImportError> {
    let depth = header.depth;
    let palette = match header.color_type {
        3 => Some(palette.ok_or(PngImportError::ChunkOrder)?),
        _ => None,
    };
    // tRNSは色種別0・2・3のときだけ意味を持つ。4・6では無視する。
    let key = match (header.color_type, transparency) {
        (0, Some(data)) if data.len() == 2 => Some([u16::from_be_bytes([data[0], data[1]]), 0, 0]),
        (2, Some(data)) if data.len() == 6 => Some([
            u16::from_be_bytes([data[0], data[1]]),
            u16::from_be_bytes([data[2], data[3]]),
            u16::from_be_bytes([data[4], data[5]]),
        ]),
        (0 | 2, Some(_)) => return Err(PngImportError::InvalidPalette),
        _ => None,
    };
    let alphas: &[u8] = match (header.color_type, transparency, palette) {
        (3, Some(data), Some(colors)) => {
            if data.len() > colors.len() / 3 {
                return Err(PngImportError::InvalidPalette);
            }
            data
        }
        _ => &[],
    };
    unfilter(&mut raw, header)?;

    let width = header.width as usize;
    let count = width * header.height as usize;
    let mut pixels: Vec<Color> = Vec::new();
    pixels
        .try_reserve_exact(count)
        .map_err(|_| PngImportError::LimitExceeded(PngLimit::Pixels))?;
    for row in raw.chunks_exact(header.stride + 1) {
        let line = &row[1..];
        for x in 0..width {
            let color = match header.color_type {
                0 => {
                    let value = sample(line, x, depth);
                    let gray = to8(value, depth);
                    let alpha = if key.is_some_and(|k| k[0] == value) {
                        0
                    } else {
                        255
                    };
                    [gray, gray, gray, alpha]
                }
                2 => {
                    let rgb = [
                        sample(line, x * 3, depth),
                        sample(line, x * 3 + 1, depth),
                        sample(line, x * 3 + 2, depth),
                    ];
                    let alpha = if key == Some(rgb) { 0 } else { 255 };
                    [
                        to8(rgb[0], depth),
                        to8(rgb[1], depth),
                        to8(rgb[2], depth),
                        alpha,
                    ]
                }
                3 => {
                    let index = usize::from(sample(line, x, depth));
                    let colors = palette.ok_or(PngImportError::ChunkOrder)?;
                    let entry = colors
                        .get(index * 3..index * 3 + 3)
                        .ok_or(PngImportError::InvalidPalette)?;
                    let alpha = alphas.get(index).copied().unwrap_or(255);
                    [entry[0], entry[1], entry[2], alpha]
                }
                4 => {
                    let gray = to8(sample(line, x * 2, depth), depth);
                    [gray, gray, gray, to8(sample(line, x * 2 + 1, depth), depth)]
                }
                _ => [
                    to8(sample(line, x * 4, depth), depth),
                    to8(sample(line, x * 4 + 1, depth), depth),
                    to8(sample(line, x * 4 + 2, depth), depth),
                    to8(sample(line, x * 4 + 3, depth), depth),
                ],
            };
            pixels.push(color);
        }
    }
    let resolution =
        Resolution::new(header.width, header.height).map_err(|_| PngImportError::InvalidHeader)?;
    Raster::from_pixels(resolution, pixels).ok_or(PngImportError::DataTooShort)
}
