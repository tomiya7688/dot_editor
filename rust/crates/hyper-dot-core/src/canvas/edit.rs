use std::sync::Arc;

use crate::field_bounds::FieldBounds;
use crate::flood_region::flood_region;
use crate::raster::Color;
use crate::raster::Raster;
use crate::rational_coordinate::RationalCoordinate as Coordinate;
use crate::resolution::Resolution;
use crate::resolution_field::DetailPolicy;
use crate::resolution_field::ResolutionField;
use crate::split_cell::SplitCell;

use super::{Canvas, CanvasError, ChildCoordinate, MAX_SPLIT_CELLS};

impl Canvas {
    /// {
    ///   責務: [split_cell: 1セルを子セルへ展開する]
    ///   処理: [
    ///     1: 範囲外と展開済みを変更なしとして扱う
    ///     2: 1セルの領域分割へ委譲する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///   ]
    ///   戻り値: [変更有無または分割予算エラー]
    /// }
    pub fn split_cell(&mut self, x: u32, y: u32) -> Result<bool, CanvasError> {
        if x >= self.resolution.width() || y >= self.resolution.height() || self.is_split(x, y) {
            return Ok(false);
        }
        Ok(self.split_region(x, y, 1, 1)? != 0)
    }

    /// Expands every cell in a positive, fully contained rectangle. Returns the
    /// number newly expanded, including previously collapsed cells. Existing
    /// parent overrides and children survive re-expansion. The whole operation
    /// is one undo step; invalid bounds or budgets leave state/history intact.
    /// {
    ///   責務: [split_region: 長方形内のセルを一括展開する]
    ///   処理: [
    ///     1: 範囲・子解像度・追加記録数を事前検証する
    ///     2: 親色と既存子色を保持して展開する
    ///     3: 1回の編集として確定する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///     width: 対象領域の幅
    ///     height: 対象領域の高さ
    ///   ]
    ///   戻り値: [新たに展開したセル数または検証・確保エラー]
    /// }
    pub fn split_region(
        &mut self,
        x: u32,
        y: u32,
        width: u32,
        height: u32,
    ) -> Result<usize, CanvasError> {
        if width == 0 || height == 0 {
            return Err(CanvasError::InvalidRegionSize);
        }
        let end_x = x.checked_add(width);
        let end_y = y.checked_add(height);
        let (Some(end_x), Some(end_y)) = (end_x, end_y) else {
            return Err(CanvasError::RegionOutOfBounds {
                x,
                y,
                width,
                height,
            });
        };
        if end_x > self.resolution.width() || end_y > self.resolution.height() {
            return Err(CanvasError::RegionOutOfBounds {
                x,
                y,
                width,
                height,
            });
        }
        self.child_resolution()?;
        let area = u64::from(width) * u64::from(height);
        let mut retained = 0;
        let mut expanded = 0;
        for split in self.splits.iter().filter(|split| {
            split.resolution == self.resolution
                && (x..end_x).contains(&split.x)
                && (y..end_y).contains(&split.y)
        }) {
            retained += 1;
            expanded += u64::from(split.expanded);
        }
        let additional = area - retained;
        if additional > (MAX_SPLIT_CELLS - self.splits.len()) as u64 {
            return Err(CanvasError::SplitLimitExceeded);
        }
        let changed = area - expanded;
        if changed == 0 {
            return Ok(0);
        }
        // The budget check bounds both conversions and iteration to 4096 cells.
        let mut splits = self.copy_splits(additional as usize)?;
        for py in y..end_y {
            for px in x..end_x {
                if let Some(split) = splits
                    .iter_mut()
                    .find(|split| split.matches(self.resolution, px, py))
                {
                    split.expanded = true;
                } else {
                    splits.push(SplitCell {
                        resolution: self.resolution,
                        x: px,
                        y: py,
                        base: self.field.sample(self.resolution, px, py)?,
                        expanded: true,
                    });
                }
            }
        }
        self.commit(self.resolution, self.field.clone(), Arc::new(splits))?;
        Ok(changed as usize)
    }

    /// {
    ///   責務: [collapse_cell: 子色を残してセル表示を親へ折りたたむ]
    ///   処理: [
    ///     1: 対象の展開記録を探す
    ///     2: 展開状態だけを変更して履歴へ確定する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///   ]
    ///   戻り値: [変更有無または履歴確保エラー]
    /// }
    pub fn collapse_cell(&mut self, x: u32, y: u32) -> Result<bool, CanvasError> {
        if x >= self.resolution.width() || y >= self.resolution.height() {
            return Ok(false);
        }
        let Some(index) = self
            .splits
            .iter()
            .position(|split| split.matches(self.resolution, x, y) && split.expanded)
        else {
            return Ok(false);
        };
        let mut splits = self.copy_splits(0)?;
        splits[index].expanded = false;
        self.commit(self.resolution, self.field.clone(), Arc::new(splits))?;
        Ok(true)
    }

    /// {
    ///   責務: [paint_child: 独立した親色を保持して指定の子セルを描く]
    ///   処理: [
    ///     1: 座標・展開状態と変更の必要性を検証する
    ///     2: 保持色と対象外の親記録を更新する
    ///     3: 編集を履歴へ確定する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///     child: 2×2内の子セル座標
    ///     color: 適用するRGBA色
    ///     policy: 細部を保持または破棄する方針
    ///   ]
    ///   戻り値: [変更有無または座標・保持予算・履歴エラー]
    /// }
    pub fn paint_child(
        &mut self,
        x: u32,
        y: u32,
        child: ChildCoordinate,
        color: Color,
        policy: DetailPolicy,
    ) -> Result<bool, CanvasError> {
        if x >= self.resolution.width() || y >= self.resolution.height() {
            return Ok(false);
        }
        Self::validate_child(child)?;
        if !self.is_split(x, y) {
            return Err(CanvasError::CellNotExpanded { x, y });
        }
        let grid = self.child_resolution()?;
        let child_x = 2 * x + u32::from(child.0);
        let child_y = 2 * y + u32::from(child.1);
        let has_detail = self.field.has_detail_at(grid, child_x, child_y)?;
        let current = self.field.sample(grid, child_x, child_y)?;
        if current == color && !(policy == DetailPolicy::Discard && has_detail) {
            return Ok(false);
        }
        let raw = self.field.sample_raw_cell(grid, child_x, child_y)?;
        let delta = std::array::from_fn(|i| i64::from(color[i]) - raw[i]);
        let mut field = self.field.clone();
        let field_changed = field.paint(grid, child_x, child_y, color, policy)?;
        let mut splits = self.copy_splits(0)?;
        let metadata_changed = Self::update_splits(
            &mut splits,
            FieldBounds::cell(grid, child_x, child_y),
            policy,
            color,
            delta,
            Some((self.resolution, x, y)),
        );
        if !field_changed && !metadata_changed {
            return Ok(false);
        }
        self.commit(self.resolution, field, Arc::new(splits))?;
        Ok(true)
    }

    /// {
    ///   責務: [erase_child: 指定の子セルを透明にする]
    ///   処理: [
    ///     1: 透明RGBAを使って子セル描画へ委譲する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///     child: 2×2内の子セル座標
    ///     policy: 細部を保持または破棄する方針
    ///   ]
    ///   戻り値: [変更有無または子セル描画エラー]
    /// }
    pub fn erase_child(
        &mut self,
        x: u32,
        y: u32,
        child: ChildCoordinate,
        policy: DetailPolicy,
    ) -> Result<bool, CanvasError> {
        self.paint_child(x, y, child, [0; 4], policy)
    }

    /// {
    ///   責務: [set_resolution: 細部方針に従って論理解像度を変更する]
    ///   処理: [
    ///     1: 保持なら既存状態を共有し、破棄なら対象表示を焼き込む
    ///     2: 解像度と分割記録を履歴へ確定する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     resolution: 対象の解像度
    ///     policy: 細部を保持または破棄する方針
    ///   ]
    ///   戻り値: [変更有無または描画・履歴エラー]
    /// }
    pub fn set_resolution(
        &mut self,
        resolution: Resolution,
        policy: DetailPolicy,
    ) -> Result<bool, CanvasError> {
        if resolution == self.resolution && policy == DetailPolicy::Preserve {
            return Ok(false);
        }
        let field = match policy {
            DetailPolicy::Preserve => self.field.clone(),
            DetailPolicy::Discard => ResolutionField::from_raster(self.projection(resolution)?),
        };
        let splits = match policy {
            DetailPolicy::Preserve => self.splits.clone(),
            DetailPolicy::Discard => Arc::new(Vec::new()),
        };
        self.commit(resolution, field, splits)?;
        Ok(true)
    }

    /// {
    ///   責務: [paint: 指定セルの親色または保持領域を描く]
    ///   処理: [
    ///     1: 範囲と同色時の細部破棄を判定する
    ///     2: 複製した保持状態へ局所編集する
    ///     3: 変更があれば履歴へ確定する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///     color: 適用するRGBA色
    ///     policy: 細部を保持または破棄する方針
    ///   ]
    ///   戻り値: [変更有無または保持予算・履歴エラー]
    /// }
    pub fn paint(
        &mut self,
        x: u32,
        y: u32,
        color: Color,
        policy: DetailPolicy,
    ) -> Result<bool, CanvasError> {
        if x >= self.resolution.width() || y >= self.resolution.height() {
            return Ok(false);
        }
        let has_detail = self.has_detail_at(x, y)?;
        let current = self.sample(x, y)?;
        if current == color && !(policy == DetailPolicy::Discard && has_detail) {
            return Ok(false);
        }
        let mut splits = self.copy_splits(0)?;
        let mut field = self.field.clone();
        if !Self::edit_cell(
            self.resolution,
            &mut field,
            &mut splits,
            (x, y),
            color,
            policy,
        )? {
            return Ok(false);
        }
        self.commit(self.resolution, field, Arc::new(splits))?;
        Ok(true)
    }

    /// Fills a four-connected region of equal logical RGBA samples. Returns the
    /// number of targeted cells; same-color discard targets only detailed cells.
    /// All edits form one undo step. Any error leaves state and history intact.
    /// {
    ///   責務: [fill: 論理RGBAが同じ4近傍領域を一括で塗る]
    ///   処理: [
    ///     1: 変更前表示から領域と細部対象を調べる
    ///     2: 全面単色化または局所編集を準備する
    ///     3: 全編集を1回の履歴へ確定する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///     color: 適用するRGBA色
    ///     policy: 細部を保持または破棄する方針
    ///   ]
    ///   戻り値: [対象セル数または描画・保持予算・履歴エラー]
    /// }
    pub fn fill(
        &mut self,
        x: u32,
        y: u32,
        color: Color,
        policy: DetailPolicy,
    ) -> Result<usize, CanvasError> {
        if x >= self.resolution.width() || y >= self.resolution.height() {
            return Ok(0);
        }
        let original = self.sample(x, y)?;
        if original == color && policy == DetailPolicy::Preserve {
            return Ok(0);
        }
        let view = self.render()?;
        let mut points = flood_region(&view, x, y)?;
        let pixel_count = self.resolution.width() as usize * self.resolution.height() as usize;
        let mut has_detail = !self.splits.is_empty();
        let mut count = 0;
        for index in 0..points.len() {
            let (px, py) = points[index];
            let detail = self.has_detail_at(px, py)?;
            has_detail |= detail;
            if original != color || detail {
                points[count] = (px, py);
                count += 1;
            }
        }
        points.truncate(count);
        if count == 0 {
            return Ok(0);
        }
        // Avoid one patch per pixel for a uniform whole-canvas replacement.
        // Preserve must never flatten fine samples or saved split metadata.
        if count == pixel_count && (policy == DetailPolicy::Discard || !has_detail) {
            let mut solid = Raster::new(Resolution::new(1, 1).expect("positive resolution"))?;
            solid.paint(0, 0, color);
            self.commit(
                self.resolution,
                ResolutionField::from_raster(solid),
                Arc::new(Vec::new()),
            )?;
        } else {
            let mut field = self.field.clone();
            let mut splits = self.copy_splits(0)?;
            for point in points {
                Self::edit_cell(
                    self.resolution,
                    &mut field,
                    &mut splits,
                    point,
                    color,
                    policy,
                )?;
            }
            self.commit(self.resolution, field, Arc::new(splits))?;
        }
        Ok(count)
    }

    /// {
    ///   責務: [edit_cell: 履歴を確定せず候補状態の1セルを編集する]
    ///   処理: [
    ///     1: 保持時は同一セルの親色上書きを優先する
    ///     2: 保持フィールドと交差する分割記録を更新する
    ///   ]
    ///   引数: [
    ///     grid: 座標を解釈するグリッド
    ///     field: 保持フィールド
    ///     splits: 分割親色と展開状態の記録
    ///     (x, y): 対象セルの横・縦座標
    ///     color: 適用するRGBA色
    ///     policy: 細部を保持または破棄する方針
    ///   ]
    ///   戻り値: [候補状態の変更有無または保持編集エラー]
    /// }
    fn edit_cell(
        grid: Resolution,
        field: &mut ResolutionField,
        splits: &mut Vec<SplitCell>,
        (x, y): (u32, u32),
        color: Color,
        policy: DetailPolicy,
    ) -> Result<bool, CanvasError> {
        if policy == DetailPolicy::Preserve
            && let Some(split) = splits.iter_mut().find(|split| split.matches(grid, x, y))
        {
            let changed = split.base != color;
            split.base = color;
            return Ok(changed);
        }
        let raw = field.sample_raw_cell(grid, x, y)?;
        let delta = std::array::from_fn(|i| i64::from(color[i]) - raw[i]);
        let field_changed = field.paint(grid, x, y, color, policy)?;
        let metadata_changed = Self::update_splits(
            splits,
            FieldBounds::cell(grid, x, y),
            policy,
            color,
            delta,
            None,
        );
        Ok(field_changed || metadata_changed)
    }

    /// {
    ///   責務: [erase: 指定セルを透明にする]
    ///   処理: [
    ///     1: 透明RGBAを使って親セル描画へ委譲する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///     policy: 細部を保持または破棄する方針
    ///   ]
    ///   戻り値: [変更有無または描画エラー]
    /// }
    pub fn erase(&mut self, x: u32, y: u32, policy: DetailPolicy) -> Result<bool, CanvasError> {
        self.paint(x, y, [0; 4], policy)
    }

    /// {
    ///   責務: [discard_detail: 表示色を維持して指定セルの細部を破棄する]
    ///   処理: [
    ///     1: 細部の有無を調べて現在色を取得する
    ///     2: 破棄方針で親セルを描く
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     x: 横座標
    ///     y: 縦座標
    ///   ]
    ///   戻り値: [変更有無または座標・編集エラー]
    /// }
    pub fn discard_detail(&mut self, x: u32, y: u32) -> Result<bool, CanvasError> {
        if !self.has_detail_at(x, y)? {
            return Ok(false);
        }
        let color = self.sample(x, y)?;
        self.paint(x, y, color, DetailPolicy::Discard)
    }

    /// {
    ///   責務: [copy_splits: 追加容量を備えた独立した分割記録を作る]
    ///   処理: [
    ///     1: 追加容量を検証して確保する
    ///     2: 既存記録を複製する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     additional: 追加する分割記録の容量
    ///   ]
    ///   戻り値: [分割記録の配列または確保エラー]
    /// }
    fn copy_splits(&self, additional: usize) -> Result<Vec<SplitCell>, CanvasError> {
        let capacity = self
            .splits
            .len()
            .checked_add(additional)
            .ok_or(CanvasError::SplitLimitExceeded)?;
        let mut splits = Vec::new();
        splits
            .try_reserve_exact(capacity)
            .map_err(|_| CanvasError::AllocationFailed)?;
        splits.extend(self.splits.iter().copied());
        Ok(splits)
    }

    /// {
    ///   責務: [update_splits: 局所編集に交差する保存親色と分割記録を更新する]
    ///   処理: [
    ///     1: 除外する親記録を飛ばして領域交差を求める
    ///     2: 保持では中心を含む親色へ色差分を足す
    ///     3: 破棄では内包記録を削除し部分交差の親色を更新する
    ///   ]
    ///   引数: [
    ///     splits: 分割親色と展開状態の記録
    ///     target: 局所編集の対象範囲
    ///     policy: 細部を保持または破棄する方針
    ///     replacement: 置換するRGBA色
    ///     delta: RGBA成分ごとの色差分
    ///     skip: 更新から除外する分割記録
    ///   ]
    ///   戻り値: [分割記録を変更した場合true]
    /// }
    fn update_splits(
        splits: &mut Vec<SplitCell>,
        target: FieldBounds,
        policy: DetailPolicy,
        replacement: Color,
        delta: [i64; 4],
        skip: Option<(Resolution, u32, u32)>,
    ) -> bool {
        let mut changed = false;
        splits.retain_mut(|split| {
            if skip.is_some_and(|(resolution, x, y)| split.matches(resolution, x, y)) {
                return true;
            }
            let bounds = split.bounds();
            let Some(overlap) = bounds.intersection(target) else {
                return true;
            };
            let center_x = Coordinate::center(split.x, split.resolution.width());
            let center_y = Coordinate::center(split.y, split.resolution.height());
            match policy {
                DetailPolicy::Preserve => {
                    if target.contains(center_x, center_y) {
                        let updated = std::array::from_fn(|channel| {
                            (i64::from(split.base[channel]) + delta[channel]).clamp(0, 255) as u8
                        });
                        if updated != split.base {
                            split.base = updated;
                            changed = true;
                        }
                    }
                    true
                }
                DetailPolicy::Discard => {
                    if overlap == bounds {
                        changed = true;
                        false
                    } else {
                        if target.contains(center_x, center_y) && split.base != replacement {
                            split.base = replacement;
                            changed = true;
                        }
                        true
                    }
                }
            }
        });
        changed
    }
}
