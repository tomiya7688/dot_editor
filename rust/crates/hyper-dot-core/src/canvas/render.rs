use crate::field_bounds::FieldBounds;
use crate::raster::Color;
use crate::raster::Raster;
use crate::raster::RasterError;
use crate::rational_coordinate::RationalCoordinate as Coordinate;
use crate::resolution::Resolution;

use super::{Canvas, CanvasError, ChildCoordinate};

impl Canvas {
    /// {
    ///   責務: [sample: 論理セルの保存済み親色または保持色を読む]
    ///   処理: [
    ///     1: 同じ解像度の分割記録を探す
    ///     2: 親色がなければ保持フィールドをサンプリングする
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///   ]
    ///   戻り値: [RGBA色または座標範囲エラー]
    /// }
    pub fn sample(&self, x: u32, y: u32) -> Result<Color, RasterError> {
        if x < self.resolution.width()
            && y < self.resolution.height()
            && let Some(split) = self
                .splits
                .iter()
                .find(|split| split.matches(self.resolution, x, y))
        {
            return Ok(split.base);
        }
        self.field.sample(self.resolution, x, y)
    }

    /// {
    ///   責務: [sample_child: 保存された分割セルの子色を読む]
    ///   処理: [
    ///     1: 親座標・子座標と分割記録を検証する
    ///     2: 確保不要の子解像度を計算して保持色を読む
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///     child: 2×2内の子セル座標
    ///   ]
    ///   戻り値: [RGBA色または座標・分割状態のエラー]
    /// }
    pub fn sample_child(
        &self,
        x: u32,
        y: u32,
        child: ChildCoordinate,
    ) -> Result<Color, CanvasError> {
        self.validate_parent(x, y)?;
        Self::validate_child(child)?;
        if !self
            .splits
            .iter()
            .any(|split| split.matches(self.resolution, x, y))
        {
            return Err(CanvasError::CellNotSplit { x, y });
        }
        // Sampling a collapsed child does not allocate a doubled raster.
        let grid = self.child_sampling_resolution()?;
        Ok(self
            .field
            .sample(grid, 2 * x + u32::from(child.0), 2 * y + u32::from(child.1))?)
    }

    /// {
    ///   責務: [render: 現在の論理表示を描画する]
    ///   処理: [
    ///     1: 現在の解像度で保持色と分割親色を投影する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [新しいラスタまたは描画予算エラー]
    /// }
    pub fn render(&self) -> Result<Raster, RasterError> {
        self.projection(self.resolution)
    }

    /// {
    ///   責務: [render_at: 指定解像度で保持中の細部を直接描画する]
    ///   処理: [
    ///     1: 保持フィールドを指定解像度へ投影する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     resolution: 対象の解像度
    ///   ]
    ///   戻り値: [新しいラスタまたは描画予算エラー]
    /// }
    pub fn render_at(&self, resolution: Resolution) -> Result<Raster, RasterError> {
        self.field.render(resolution)
    }

    /// {
    ///   責務: [native_resolution: 展開状態に応じた描画解像度を求める]
    ///   処理: [
    ///     1: 現在の解像度の展開セルを探す
    ///     2: 展開があれば予算検査済みの2倍解像度を返す
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [描画解像度または子解像度エラー]
    /// }
    pub fn native_resolution(&self) -> Result<Resolution, CanvasError> {
        if self
            .splits
            .iter()
            .any(|split| split.resolution == self.resolution && split.expanded)
        {
            self.child_resolution()
        } else {
            Ok(self.resolution)
        }
    }

    /// {
    ///   責務: [render_native: 展開セルの子色を含む描画を作る]
    ///   処理: [
    ///     1: 描画解像度を決めて論理表示を複製する
    ///     2: 展開セルだけ子色で置き換える
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [描画ラスタまたは描画・分割エラー]
    /// }
    pub fn render_native(&self) -> Result<Raster, CanvasError> {
        let target = self.native_resolution()?;
        if target == self.resolution {
            return Ok(self.render()?);
        }
        let source = self.render()?;
        let mut output = Raster::new(target)?;
        for y in 0..self.resolution.height() {
            for x in 0..self.resolution.width() {
                let color = source.sample(x, y)?;
                for child_y in 0..2 {
                    for child_x in 0..2 {
                        output.paint(2 * x + child_x, 2 * y + child_y, color);
                    }
                }
            }
        }
        for split in self
            .splits
            .iter()
            .copied()
            .filter(|split| split.resolution == self.resolution && split.expanded)
        {
            for child_y in 0..2u8 {
                for child_x in 0..2u8 {
                    let color = self.sample_child(split.x, split.y, (child_x, child_y))?;
                    output.paint(
                        2 * split.x + u32::from(child_x),
                        2 * split.y + u32::from(child_y),
                        color,
                    );
                }
            }
        }
        Ok(output)
    }

    /// {
    ///   責務: [has_detail_at: セル領域に細部や分割情報が残っているか判定する]
    ///   処理: [
    ///     1: 保持フィールドの細部を調べる
    ///     2: 交差する分割領域と中心位置の親色を調べる
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///   ]
    ///   戻り値: [細部があればtrue、範囲外ならエラー]
    /// }
    pub fn has_detail_at(&self, x: u32, y: u32) -> Result<bool, RasterError> {
        if self.field.has_detail_at(self.resolution, x, y)? {
            return Ok(true);
        }
        let bounds = FieldBounds::cell(self.resolution, x, y);
        for split in self.splits.iter().copied() {
            let split_bounds = split.bounds();
            if let Some(overlap) = split_bounds.intersection(bounds) {
                if overlap == split_bounds {
                    return Ok(true);
                }
                let center_x = Coordinate::center(split.x, split.resolution.width());
                let center_y = Coordinate::center(split.y, split.resolution.height());
                if bounds.contains(center_x, center_y)
                    && split.base != self.field.sample(split.resolution, split.x, split.y)?
                {
                    return Ok(true);
                }
            }
        }
        Ok(false)
    }

    /// {
    ///   責務: [is_split: 現在の解像度でセルが展開中か判定する]
    ///   処理: [
    ///     1: 解像度と座標が一致する展開記録を探す
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///   ]
    ///   戻り値: [展開中ならtrue]
    /// }
    pub fn is_split(&self, x: u32, y: u32) -> bool {
        self.splits
            .iter()
            .any(|split| split.matches(self.resolution, x, y) && split.expanded)
    }

    /// {
    ///   責務: [projection: 保持色に対象解像度の親色上書きを重ねる]
    ///   処理: [
    ///     1: 保持フィールドを描画する
    ///     2: 同じ解像度の保存親色を上書きする
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     resolution: 対象の解像度
    ///   ]
    ///   戻り値: [投影ラスタまたは描画エラー]
    /// }
    pub(super) fn projection(&self, resolution: Resolution) -> Result<Raster, RasterError> {
        let mut raster = self.field.render(resolution)?;
        for split in self
            .splits
            .iter()
            .filter(|split| split.resolution == resolution)
        {
            raster.paint(split.x, split.y, split.base);
        }
        Ok(raster)
    }
}
