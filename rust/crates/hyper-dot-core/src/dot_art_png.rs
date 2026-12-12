//! 完成絵形式: 補助チャンク `dtEd` にドット絵の情報を持つPNGの書き出しと読込。
//!
//! `dtEd` は2文字目が小文字（非公開）、4文字目が小文字（コピーしてよい）の補助チャンクで、
//! 知らない読み手は無視できる。中身はUTF-8のJSON。読込は壊れた入力でもパニックしない。

use std::error::Error;
use std::fmt::{Display, Formatter};

use serde_json::{Map, Value, json};

use crate::png_export::{SIGNATURE, crc32};
use crate::raster::{Color, MAX_DIMENSION, MAX_PIXELS, Raster, RasterError};
use crate::resolution::Resolution;

/// 補助チャンクの種別名。
pub const DOT_ART_CHUNK: [u8; 4] = *b"dtEd";
/// 現在の形式の版。
pub const DOT_ART_FORMAT_VERSION: u64 = 1;
/// パレットの色数の上限。
pub const MAX_PALETTE_COLORS: usize = 65_536;
/// ドット1つの見た目の大きさ（拡大率の目安）の上限。
pub const MAX_SCALE: u32 = 1024;
/// 作者表記の上限（UTF-8のバイト数）。
pub const MAX_AUTHOR_BYTES: usize = 256;
/// `dtEd` のデータの上限（バイト数）。パレット最大でも収まる大きさ。
pub const MAX_CHUNK_BYTES: usize = 2 * 1024 * 1024;

/// {
///   責務: [DotArtMeta: 書き出し時にユーザーが決める完成絵の付帯情報]
///   フィールド: [
///     scale: ドット1つの見た目の大きさ。1以上MAX_SCALE以下
///     author: 作者表記。MAX_AUTHOR_BYTES以下、無ければNone
///   ]
/// }
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct DotArtMeta {
    pub scale: u32,
    pub author: Option<String>,
}

impl Default for DotArtMeta {
    /// {
    ///   責務: [default: 拡大率1・作者なしの付帯情報を返す]
    ///   処理: [
    ///     1: scaleを1、authorをNoneにする
    ///   ]
    ///   引数: []
    ///   戻り値: [既定の付帯情報]
    /// }
    fn default() -> Self {
        Self {
            scale: 1,
            author: None,
        }
    }
}

/// {
///   責務: [DotArtInfo: `dtEd` から読み取ったドット絵の情報]
///   フィールド: [
///     format_version: 形式の版
///     resolution: 解像度（PNGの幅・高さと一致を確認済み）
///     scale: ドット1つの見た目の大きさ
///     palette: 使った色（RGBA）
///     author: 作者表記
///   ]
/// }
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct DotArtInfo {
    pub format_version: u64,
    pub resolution: Resolution,
    pub scale: u32,
    pub palette: Vec<Color>,
    pub author: Option<String>,
}

/// {
///   責務: [DotArtPng: 読み込んだPNGの寸法と、ドット絵情報（あれば）]
///   フィールド: [
///     width: IHDRの幅
///     height: IHDRの高さ
///     info: `dtEd` があればその内容。無ければNone（通常のPNG）
///   ]
/// }
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct DotArtPng {
    pub width: u32,
    pub height: u32,
    pub info: Option<DotArtInfo>,
}

/// {
///   責務: [DotArtError: 完成絵形式の書き出し・読込の失敗を種別ごとに分類する]
///   フィールド: [
///     NotPng: PNGの署名が無い
///     Corrupt: チャンクの長さ・CRC・並びが壊れている、または途中で切れている
///     InvalidHeader: IHDRが不正、または8bit RGBAでない（dtEdがあるとき）
///     InvalidJson: `dtEd` がUTF-8のJSONオブジェクトとして読めない
///     UnknownVersion: format_versionが未知（値を持つ）
///     ResolutionMismatch: `dtEd` の解像度とIHDRの幅・高さが一致しない
///     InvalidField: キーの欠落・型違い・範囲外（パレット・拡大率・作者を含む）
///     Raster: ラスタの確保失敗
///   ]
/// }
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum DotArtError {
    NotPng,
    Corrupt,
    InvalidHeader,
    InvalidJson,
    UnknownVersion(u64),
    ResolutionMismatch,
    InvalidField(&'static str),
    Raster(RasterError),
}

impl From<RasterError> for DotArtError {
    /// {
    ///   責務: [from: ラスタのエラーを完成絵のエラーへ包む]
    ///   処理: [
    ///     1: Raster種別に入れる
    ///   ]
    ///   引数: [
    ///     error: ラスタのエラー
    ///   ]
    ///   戻り値: [完成絵のエラー]
    /// }
    fn from(error: RasterError) -> Self {
        Self::Raster(error)
    }
}

impl Display for DotArtError {
    /// {
    ///   責務: [fmt: 完成絵のエラー種別に対応する説明文を出力する]
    ///   処理: [
    ///     1: 種別ごとに説明文を書く
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     formatter: 出力先
    ///   ]
    ///   戻り値: [書き込み結果]
    /// }
    fn fmt(&self, formatter: &mut Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::NotPng => formatter.write_str("not a PNG file"),
            Self::Corrupt => formatter.write_str("PNG chunks are corrupt or truncated"),
            Self::InvalidHeader => formatter.write_str("PNG header is invalid or not 8-bit RGBA"),
            Self::InvalidJson => formatter.write_str("dtEd chunk is not a valid JSON object"),
            Self::UnknownVersion(version) => {
                write!(formatter, "dtEd format_version {version} is unknown")
            }
            Self::ResolutionMismatch => {
                formatter.write_str("dtEd resolution does not match the PNG size")
            }
            Self::InvalidField(name) => write!(formatter, "dtEd field `{name}` is invalid"),
            Self::Raster(error) => write!(formatter, "{error}"),
        }
    }
}

impl Error for DotArtError {}

/// {
///   責務: [palette_of: ラスタに使われた色を重複なく昇順で集める]
///   処理: [
///     1: 全画素を集めて整列し、重複を除く
///   ]
///   引数: [
///     raster: 対象のラスタ
///   ]
///   戻り値: [RGBAの昇順の色、確保できなければエラー]
/// }
fn palette_of(raster: &Raster) -> Result<Vec<Color>, RasterError> {
    let resolution = raster.resolution();
    let mut colors = Vec::new();
    colors
        .try_reserve_exact(resolution.width() as usize * resolution.height() as usize)
        .map_err(|_| RasterError::AllocationFailed)?;
    for y in 0..resolution.height() {
        for x in 0..resolution.width() {
            colors.push(raster.sample(x, y)?);
        }
    }
    colors.sort_unstable();
    colors.dedup();
    Ok(colors)
}

impl Raster {
    /// {
    ///   責務: [to_png_with_dot_art: `dtEd` チャンク付きの完成絵PNGを書き出す]
    ///   処理: [
    ///     1: 拡大率と作者表記を検証する
    ///     2: 使った色を集め、上限を超えれば失敗にする
    ///     3: JSONを作り、IHDRの直後のdtEdチャンクとしてPNGに入れる
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     meta: 拡大率と作者表記
    ///   ]
    ///   戻り値: [PNGのバイト列、範囲外はInvalidField、色が多すぎればInvalidField("palette")]
    /// }
    pub fn to_png_with_dot_art(&self, meta: &DotArtMeta) -> Result<Vec<u8>, DotArtError> {
        if meta.scale == 0 || meta.scale > MAX_SCALE {
            return Err(DotArtError::InvalidField("scale"));
        }
        if meta
            .author
            .as_ref()
            .is_some_and(|author| author.len() > MAX_AUTHOR_BYTES)
        {
            return Err(DotArtError::InvalidField("author"));
        }
        let palette = palette_of(self)?;
        if palette.len() > MAX_PALETTE_COLORS {
            return Err(DotArtError::InvalidField("palette"));
        }
        let resolution = self.resolution();
        let mut object = Map::new();
        object.insert("format_version".into(), json!(DOT_ART_FORMAT_VERSION));
        object.insert("width".into(), json!(resolution.width()));
        object.insert("height".into(), json!(resolution.height()));
        object.insert("scale".into(), json!(meta.scale));
        object.insert("palette".into(), json!(palette));
        if let Some(author) = &meta.author {
            object.insert("author".into(), json!(author));
        }
        let data = serde_json::to_vec(&Value::Object(object))
            .map_err(|_| DotArtError::InvalidField("json"))?;
        Ok(self.encode_png(Some((&DOT_ART_CHUNK, &data)))?)
    }
}

/// {
///   責務: [be_u32: 4バイトのビッグエンディアン整数を読む]
///   処理: [
///     1: 範囲外ならNoneにして4バイトを数値へ変える
///   ]
///   引数: [
///     bytes: 対象のバイト列
///     at: 読み始める位置
///   ]
///   戻り値: [数値、足りなければNone]
/// }
fn be_u32(bytes: &[u8], at: usize) -> Option<u32> {
    let slice = bytes.get(at..at.checked_add(4)?)?;
    Some(u32::from_be_bytes(slice.try_into().ok()?))
}

/// {
///   責務: [read_dot_art_png: PNGのチャンクを検査し、`dtEd` があれば取り出して検証する]
///   処理: [
///     1: 署名を確認し、全チャンクの長さ・CRCを検査する
///     2: 先頭がIHDR、末尾がIEND、IDATが1つ以上あることを確認する
///     3: dtEdがあれば8bit RGBAを確認し、JSONを検証して情報にする
///     4: dtEdが無ければ情報なしとして寸法だけ返す
///   ]
///   引数: [
///     bytes: PNGファイルの全バイト列
///   ]
///   戻り値: [寸法と情報、壊れた入力は種別付きのエラー]
/// }
pub fn read_dot_art_png(bytes: &[u8]) -> Result<DotArtPng, DotArtError> {
    if bytes.len() < SIGNATURE.len() || bytes[..SIGNATURE.len()] != SIGNATURE {
        return Err(DotArtError::NotPng);
    }
    let mut position = SIGNATURE.len();
    let mut header: Option<[u8; 13]> = None;
    let mut dot_art: Option<&[u8]> = None;
    let mut has_idat = false;
    let mut ended = false;
    while position < bytes.len() {
        if ended {
            return Err(DotArtError::Corrupt);
        }
        let length = be_u32(bytes, position).ok_or(DotArtError::Corrupt)?;
        if length > i32::MAX as u32 {
            return Err(DotArtError::Corrupt);
        }
        let length = length as usize;
        let kind_end = position + 8;
        let data_end = kind_end.checked_add(length).ok_or(DotArtError::Corrupt)?;
        let stored = be_u32(bytes, data_end).ok_or(DotArtError::Corrupt)?;
        let kind = &bytes[position + 4..kind_end];
        let data = &bytes[kind_end..data_end];
        if stored != crc32(&[kind, data]) {
            return Err(DotArtError::Corrupt);
        }
        if header.is_none() && kind != b"IHDR" {
            return Err(DotArtError::Corrupt);
        }
        match kind {
            b"IHDR" => {
                if header.is_some() {
                    return Err(DotArtError::Corrupt);
                }
                header = Some(data.try_into().map_err(|_| DotArtError::InvalidHeader)?);
            }
            b"IDAT" => has_idat = true,
            b"IEND" => ended = true,
            k if k == DOT_ART_CHUNK => {
                if dot_art.is_some() {
                    return Err(DotArtError::Corrupt);
                }
                dot_art = Some(data);
            }
            _ => {}
        }
        position = data_end + 4;
    }
    let header = header.ok_or(DotArtError::Corrupt)?;
    if !ended || !has_idat {
        return Err(DotArtError::Corrupt);
    }
    let width = be_u32(&header, 0).ok_or(DotArtError::InvalidHeader)?;
    let height = be_u32(&header, 4).ok_or(DotArtError::InvalidHeader)?;
    let info = match dot_art {
        None => None,
        Some(data) => {
            if header[8..] != [8, 6, 0, 0, 0] {
                return Err(DotArtError::InvalidHeader);
            }
            Some(parse_info(data, width, height)?)
        }
    };
    Ok(DotArtPng {
        width,
        height,
        info,
    })
}

/// {
///   責務: [parse_info: dtEdのJSONを検証してドット絵の情報にする]
///   処理: [
///     1: サイズ上限とJSONオブジェクトであることを確認する
///     2: 版を確認する（未知はUnknownVersion）
///     3: 解像度をIHDRと照合し、拡大率・パレット・作者を範囲検査する
///   ]
///   引数: [
///     data: dtEdチャンクのデータ
///     width: IHDRの幅
///     height: IHDRの高さ
///   ]
///   戻り値: [情報、不正なら種別付きのエラー]
/// }
fn parse_info(data: &[u8], width: u32, height: u32) -> Result<DotArtInfo, DotArtError> {
    if data.len() > MAX_CHUNK_BYTES {
        return Err(DotArtError::InvalidField("size"));
    }
    let value: Value = serde_json::from_slice(data).map_err(|_| DotArtError::InvalidJson)?;
    let object = value.as_object().ok_or(DotArtError::InvalidJson)?;
    let integer = |name: &'static str| -> Result<u64, DotArtError> {
        object
            .get(name)
            .and_then(Value::as_u64)
            .ok_or(DotArtError::InvalidField(name))
    };
    let format_version = integer("format_version")?;
    if format_version != DOT_ART_FORMAT_VERSION {
        return Err(DotArtError::UnknownVersion(format_version));
    }
    let json_width = integer("width")?;
    let json_height = integer("height")?;
    if json_width != u64::from(width) || json_height != u64::from(height) {
        return Err(DotArtError::ResolutionMismatch);
    }
    if width > MAX_DIMENSION
        || height > MAX_DIMENSION
        || width as usize * height as usize > MAX_PIXELS
    {
        return Err(DotArtError::InvalidField("width"));
    }
    let resolution =
        Resolution::new(width, height).map_err(|_| DotArtError::InvalidField("width"))?;
    let scale = integer("scale")?;
    if scale == 0 || scale > u64::from(MAX_SCALE) {
        return Err(DotArtError::InvalidField("scale"));
    }
    let entries = object
        .get("palette")
        .and_then(Value::as_array)
        .ok_or(DotArtError::InvalidField("palette"))?;
    if entries.len() > MAX_PALETTE_COLORS || entries.len() > width as usize * height as usize {
        return Err(DotArtError::InvalidField("palette"));
    }
    let mut palette = Vec::with_capacity(entries.len());
    for entry in entries {
        let parts = entry
            .as_array()
            .filter(|parts| parts.len() == 4)
            .ok_or(DotArtError::InvalidField("palette"))?;
        let mut color = [0u8; 4];
        for (slot, part) in color.iter_mut().zip(parts) {
            *slot = part
                .as_u64()
                .and_then(|number| u8::try_from(number).ok())
                .ok_or(DotArtError::InvalidField("palette"))?;
        }
        palette.push(color);
    }
    let author = match object.get("author") {
        None | Some(Value::Null) => None,
        Some(Value::String(text)) if text.len() <= MAX_AUTHOR_BYTES => Some(text.clone()),
        Some(_) => return Err(DotArtError::InvalidField("author")),
    };
    Ok(DotArtInfo {
        format_version,
        resolution,
        scale: scale as u32,
        palette,
        author,
    })
}
