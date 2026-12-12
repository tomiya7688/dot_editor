use std::error::Error;
use std::fmt::{Display, Formatter};

use crate::raster::RasterError;

/// {
///   責務: [ImageCodecError: 画像の取込（復号）と書き出し（符号化）の失敗を種別ごとに分類する]
///   フィールド: [
///     UnsupportedFormat: 対応しない形式、または形式を判別できない入力
///     Corrupt: 壊れている、または読めない画像データ
///     DimensionLimitExceeded: 幅または高さが取込・書き出しの上限を超えた
///     PixelBudgetExceeded: 画素数（幅×高さ）が上限を超えた
///     InvalidQuality: JPEG品質が1から100の範囲外
///     PaletteLimitExceeded: GIFで表せない（256色を超える、または半透明の画素がある）
///     Encode: 符号化器の内部失敗
///     Raster: ラスタの確保または上限の失敗
///   ]
/// }
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum ImageCodecError {
    UnsupportedFormat,
    Corrupt,
    DimensionLimitExceeded { width: u32, height: u32 },
    PixelBudgetExceeded,
    InvalidQuality(u8),
    PaletteLimitExceeded,
    Encode,
    Raster(RasterError),
}

impl From<RasterError> for ImageCodecError {
    /// {
    ///   責務: [from: ラスタのエラーを画像エラーの種別へ包む]
    ///   処理: [
    ///     1: 元のエラーをRaster種別に入れる
    ///   ]
    ///   引数: [
    ///     error: ラスタのエラー
    ///   ]
    ///   戻り値: [画像codecのエラー]
    /// }
    fn from(error: RasterError) -> Self {
        Self::Raster(error)
    }
}

impl Display for ImageCodecError {
    /// {
    ///   責務: [fmt: 画像エラーの種別に対応する説明文を出力する]
    ///   処理: [
    ///     1: 種別ごとに説明文を書く
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     formatter: 説明文の出力先
    ///   ]
    ///   戻り値: [書き込み結果、出力に失敗するとfmt::Error]
    /// }
    fn fmt(&self, formatter: &mut Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::UnsupportedFormat => formatter
                .write_str("unsupported or unrecognized image format (BMP, JPEG, GIF only)"),
            Self::Corrupt => formatter.write_str("image data is corrupt or cannot be read"),
            Self::DimensionLimitExceeded { width, height } => write!(
                formatter,
                "image dimensions {width}x{height} exceed the dimension limit"
            ),
            Self::PixelBudgetExceeded => formatter.write_str("image exceeds the pixel budget"),
            Self::InvalidQuality(quality) => {
                write!(formatter, "JPEG quality {quality} is outside 1 to 100")
            }
            Self::PaletteLimitExceeded => formatter.write_str(
                "GIF can hold at most 256 colors and only fully transparent or opaque pixels",
            ),
            Self::Encode => formatter.write_str("image encoder failed"),
            Self::Raster(error) => write!(formatter, "{error}"),
        }
    }
}

impl Error for ImageCodecError {}
