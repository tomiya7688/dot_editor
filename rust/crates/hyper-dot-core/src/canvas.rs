//! GUI-independent logical canvas with retained samples and bounded history.

use std::error::Error;
use std::fmt::{Display, Formatter};
use std::sync::Arc;

use crate::raster::{MAX_DIMENSION, MAX_PIXELS, Raster, RasterError};
use crate::resolution::Resolution;
use crate::resolution_field::{ResolutionField, ResolutionFieldError};
use crate::split_cell::SplitCell;

/// {
///   責務: [edit: 分割・描画・履歴に関わらないCanvasの編集操作を子モジュールとして分離する]
///   補足: [子モジュールは親の非公開フィールドを使うため、フィールドは公開しない]
/// }
mod edit;
/// {
///   責務: [history: Undo/Redoと履歴の保存・復元を子モジュールとして分離する]
///   補足: [子モジュールは親の非公開フィールドを使うため、フィールドは公開しない]
/// }
mod history;
/// {
///   責務: [render: サンプリング・描画・解像度の問い合わせを子モジュールとして分離する]
///   補足: [子モジュールは親の非公開フィールドを使うため、フィールドは公開しない]
/// }
mod render;

const HISTORY_LIMIT: usize = 50;
const MAX_SPLIT_CELLS: usize = 4096;

pub type ChildCoordinate = (u8, u8);

/// {
///   責務: [CanvasState: 編集をUndo/Redoで復元するための保存状態]
///   フィールド: [
///     resolution: 保存時の論理解像度
///     field: 共有する保持フィールド
///     splits: 共有する分割記録
///   ]
/// }
#[derive(Clone, Debug, Eq, PartialEq)]
struct CanvasState {
    resolution: Resolution,
    field: ResolutionField,
    splits: Arc<Vec<SplitCell>>,
}

/// {
///   責務: [Canvas: 論理表示・保持細部・分割と編集履歴を管理する]
///   フィールド: [
///     resolution: 論理解像度
///     field: 保持色と細部
///     splits: 解像度別の親色・展開記録
///     history: 最大50件のUndo状態
///     future: Redo状態
///   ]
/// }
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Canvas {
    resolution: Resolution,
    pub(crate) field: ResolutionField,
    pub(crate) splits: Arc<Vec<SplitCell>>,
    history: Vec<CanvasState>,
    future: Vec<CanvasState>,
}

/// {
///   責務: [CanvasError: Canvas編集で検出した失敗を分類する]
///   フィールド: [
///     Raster: 描画・座標エラー
///     Field: 保持フィールドのエラー
///     AllocationFailed: 分割記録の確保失敗
///     HistoryAllocationFailed: 履歴の確保失敗
///     SplitLimitExceeded: 分割数上限
///     SplitResolutionOverflow: 子解像度の桁あふれ
///     InvalidRegionSize: 幅または高さがゼロ
///     RegionOutOfBounds: 範囲外のx・y・width・height
///     ChildCoordinateOutOfBounds: 範囲外の子x・y
///     CellNotSplit: 分割記録のないx・y
///     CellNotExpanded: 折りたたみ中のx・y
///   ]
/// }
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CanvasError {
    Raster(RasterError),
    Field(ResolutionFieldError),
    AllocationFailed,
    HistoryAllocationFailed,
    SplitLimitExceeded,
    SplitResolutionOverflow,
    InvalidRegionSize,
    RegionOutOfBounds {
        x: u32,
        y: u32,
        width: u32,
        height: u32,
    },
    ChildCoordinateOutOfBounds {
        x: u8,
        y: u8,
    },
    CellNotSplit {
        x: u32,
        y: u32,
    },
    CellNotExpanded {
        x: u32,
        y: u32,
    },
}

impl Canvas {
    /// {
    ///   責務: [from_parts: 検証済みの保持状態から履歴のないCanvasを組み立てる]
    ///   処理: [
    ///     1: 論理解像度・保持フィールド・分割記録を格納する
    ///     2: UndoとRedoを空にする
    ///   ]
    ///   引数: [
    ///     resolution: 対象の解像度
    ///     field: 保持フィールド
    ///     splits: 分割親色と展開状態の記録
    ///   ]
    ///   戻り値: [新しいCanvas]
    /// }
    pub(crate) fn from_parts(
        resolution: Resolution,
        field: ResolutionField,
        splits: Vec<SplitCell>,
    ) -> Self {
        Self {
            resolution,
            field,
            splits: Arc::new(splits),
            history: Vec::new(),
            future: Vec::new(),
        }
    }

    /// {
    ///   責務: [new: 予算内の透明Canvasを作る]
    ///   処理: [
    ///     1: 解像度に応じた透明ラスタを確保する
    ///     2: 保持フィールドとしてCanvasへ格納する
    ///   ]
    ///   引数: [
    ///     resolution: 対象の解像度
    ///   ]
    ///   戻り値: [Canvasまたはラスタ確保エラー]
    /// }
    pub fn new(resolution: Resolution) -> Result<Self, CanvasError> {
        Ok(Self::from_raster(Raster::new(resolution)?))
    }

    /// {
    ///   責務: [stored_pixels: このCanvasが保持する元画素数の合計を求める（保持細部を含む）]
    ///   処理: [保持フィールドの保持画素数を返す。履歴と分割記録は数えない]
    ///   引数: [self: 対象のCanvas]
    ///   戻り値: [保持画素数の合計]
    /// }
    pub(crate) fn stored_pixels(&self) -> u64 {
        self.field.stored_pixels()
    }

    /// {
    ///   責務: [from_raster: 入力ラスタを保持するCanvasを作る]
    ///   処理: [
    ///     1: ラスタの解像度を取得する
    ///     2: 保持フィールドを作り分割記録と履歴を空にする
    ///   ]
    ///   引数: [
    ///     raster: 元となるRGBAラスタ
    ///   ]
    ///   戻り値: [新しいCanvas]
    /// }
    pub fn from_raster(raster: Raster) -> Self {
        let resolution = raster.resolution();
        Self {
            resolution,
            field: ResolutionField::from_raster(raster),
            splits: Arc::new(Vec::new()),
            history: Vec::new(),
            future: Vec::new(),
        }
    }

    /// {
    ///   責務: [clear_history: 作品単位の履歴へ移した後のCanvas内履歴を破棄する]
    ///   処理: [
    ///     1: UndoとRedoを空にして古い保持状態の共有を解放する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [なし]
    /// }
    pub(crate) fn clear_history(&mut self) {
        self.history.clear();
        self.future.clear();
    }

    /// {
    ///   責務: [resolution: 現在の論理解像度を取得する]
    ///   処理: [
    ///     1: 保持している論理解像度を返す
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [論理解像度]
    /// }
    pub const fn resolution(&self) -> Resolution {
        self.resolution
    }

    /// {
    ///   責務: [retained_resolution: 保持中の細部を表す最大解像度を取得する]
    ///   処理: [
    ///     1: 保持フィールドの解像度要約を取得する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [保持解像度の要約]
    /// }
    pub fn retained_resolution(&self) -> Resolution {
        self.field.retained_resolution()
    }

    /// {
    ///   責務: [child_resolution: 子セル描画用解像度の安全性を検証する]
    ///   処理: [
    ///     1: 2倍の解像度を計算する
    ///     2: 辺長と画素数の描画予算を検査する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [子解像度または描画予算エラー]
    /// }
    fn child_resolution(&self) -> Result<Resolution, CanvasError> {
        let resolution = self.child_sampling_resolution()?;
        let width = resolution.width();
        let height = resolution.height();
        if width > MAX_DIMENSION || height > MAX_DIMENSION {
            return Err(CanvasError::Raster(RasterError::DimensionLimitExceeded {
                width,
                height,
            }));
        }
        if u64::from(width) * u64::from(height) > MAX_PIXELS as u64 {
            return Err(CanvasError::Raster(RasterError::PixelBudgetExceeded));
        }
        Ok(resolution)
    }

    /// {
    ///   責務: [child_sampling_resolution: バッファ確保なしで子セルの座標系を求める]
    ///   処理: [
    ///     1: 縦横の2倍計算でオーバーフローを検査する
    ///     2: 正の子解像度を構成する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [子解像度または整数範囲エラー]
    /// }
    fn child_sampling_resolution(&self) -> Result<Resolution, CanvasError> {
        let width = self
            .resolution
            .width()
            .checked_mul(2)
            .ok_or(CanvasError::SplitResolutionOverflow)?;
        let height = self
            .resolution
            .height()
            .checked_mul(2)
            .ok_or(CanvasError::SplitResolutionOverflow)?;
        Resolution::new(width, height).map_err(|_| CanvasError::SplitResolutionOverflow)
    }

    /// {
    ///   責務: [validate_parent: 親セル座標がCanvas内にあるか検査する]
    ///   処理: [
    ///     1: 縦横の論理範囲と座標を比較する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///   ]
    ///   戻り値: [成功時は単位値、範囲外なら座標エラー]
    /// }
    fn validate_parent(&self, x: u32, y: u32) -> Result<(), CanvasError> {
        if x >= self.resolution.width() || y >= self.resolution.height() {
            return Err(CanvasError::Raster(RasterError::CoordinateOutOfBounds {
                x,
                y,
            }));
        }
        Ok(())
    }

    /// {
    ///   責務: [validate_child: 子座標が2×2内にあるか検査する]
    ///   処理: [
    ///     1: 各成分が0または1であることを確認する
    ///   ]
    ///   引数: [
    ///     child: 2×2内の子セル座標
    ///   ]
    ///   戻り値: [成功時は単位値、範囲外なら子座標エラー]
    /// }
    fn validate_child(child: ChildCoordinate) -> Result<(), CanvasError> {
        if child.0 > 1 || child.1 > 1 {
            return Err(CanvasError::ChildCoordinateOutOfBounds {
                x: child.0,
                y: child.1,
            });
        }
        Ok(())
    }
}

impl From<RasterError> for CanvasError {
    /// {
    ///   責務: [from: 元のエラーをこの型の対応する種別へ変換する]
    ///   処理: [
    ///     1: 入力エラーを対応する列挙値に包む
    ///   ]
    ///   引数: [
    ///     error: 変換する元エラー
    ///   ]
    ///   戻り値: [変換後のエラー]
    /// }
    fn from(error: RasterError) -> Self {
        Self::Raster(error)
    }
}

impl From<ResolutionFieldError> for CanvasError {
    /// {
    ///   責務: [from: 元のエラーをこの型の対応する種別へ変換する]
    ///   処理: [
    ///     1: 入力エラーを対応する列挙値に包む
    ///   ]
    ///   引数: [
    ///     error: 変換する元エラー
    ///   ]
    ///   戻り値: [変換後のエラー]
    /// }
    fn from(error: ResolutionFieldError) -> Self {
        Self::Field(error)
    }
}

impl Display for CanvasError {
    /// {
    ///   責務: [fmt: エラー種別に対応する診断文を出力する]
    ///   処理: [
    ///     1: 種別を判定し内部エラーまたは説明文をformatterへ書く
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     formatter: 診断文の出力先
    ///   ]
    ///   戻り値: [書き込み結果、出力に失敗するとfmt::Error]
    /// }
    fn fmt(&self, formatter: &mut Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Raster(error) => Display::fmt(error, formatter),
            Self::Field(error) => Display::fmt(error, formatter),
            Self::AllocationFailed => formatter.write_str("unable to allocate canvas state"),
            Self::HistoryAllocationFailed => {
                formatter.write_str("unable to allocate canvas history")
            }
            Self::SplitLimitExceeded => formatter.write_str("canvas exceeds its split-cell limit"),
            Self::SplitResolutionOverflow => {
                formatter.write_str("split resolution exceeds the integer range")
            }
            Self::InvalidRegionSize => formatter.write_str("region dimensions must be positive"),
            Self::RegionOutOfBounds {
                x,
                y,
                width,
                height,
            } => {
                write!(
                    formatter,
                    "region ({x}, {y}, {width}, {height}) is outside the canvas"
                )
            }
            Self::ChildCoordinateOutOfBounds { x, y } => {
                write!(formatter, "child coordinate ({x}, {y}) is out of bounds")
            }
            Self::CellNotSplit { x, y } => write!(formatter, "cell ({x}, {y}) is not split"),
            Self::CellNotExpanded { x, y } => {
                write!(formatter, "cell ({x}, {y}) is not expanded")
            }
        }
    }
}

impl Error for CanvasError {
    /// {
    ///   責務: [source: 連鎖する内部エラーを取得する]
    ///   処理: [
    ///     1: 内部エラーを持つ種別なら参照を返し、それ以外はNoneを返す
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [内部エラーの参照またはNone]
    /// }
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        match self {
            Self::Raster(error) => Some(error),
            Self::Field(error) => Some(error),
            Self::AllocationFailed
            | Self::HistoryAllocationFailed
            | Self::SplitLimitExceeded
            | Self::SplitResolutionOverflow
            | Self::InvalidRegionSize
            | Self::RegionOutOfBounds { .. }
            | Self::ChildCoordinateOutOfBounds { .. }
            | Self::CellNotSplit { .. }
            | Self::CellNotExpanded { .. } => None,
        }
    }
}
