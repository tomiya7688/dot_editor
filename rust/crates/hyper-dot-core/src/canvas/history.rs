use std::sync::Arc;

use crate::resolution::Resolution;
use crate::resolution_field::ResolutionField;
use crate::split_cell::SplitCell;

use super::{Canvas, CanvasError, CanvasState};

impl Canvas {
    /// {
    ///   責務: [can_undo: 取り消せる編集があるか判定する]
    ///   処理: [
    ///     1: Undo履歴が空か確認する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [取り消し可能ならtrue]
    /// }
    pub fn can_undo(&self) -> bool {
        self.history.can_undo()
    }

    /// {
    ///   責務: [can_redo: やり直せる編集があるか判定する]
    ///   処理: [
    ///     1: Redo履歴が空か確認する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [やり直し可能ならtrue]
    /// }
    pub fn can_redo(&self) -> bool {
        self.history.can_redo()
    }

    /// {
    ///   責務: [undo: 最後の編集前状態へ戻す]
    ///   処理: [
    ///     1: 取り消せる編集がなければ何もしない
    ///     2: 現在状態を履歴へ渡し、Undo状態を復元する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [復元有無または履歴確保エラー]
    /// }
    pub fn undo(&mut self) -> Result<bool, CanvasError> {
        if !self.history.can_undo() {
            return Ok(false);
        }
        let current = self.snapshot();
        let state = self
            .history
            .undo(current)
            .map_err(|_| CanvasError::HistoryAllocationFailed)?;
        self.restore(state);
        Ok(true)
    }

    /// {
    ///   責務: [redo: 取り消した編集後状態へ進む]
    ///   処理: [
    ///     1: やり直せる編集がなければ何もしない
    ///     2: 現在状態を履歴へ渡し、Redo状態を復元する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [復元有無または履歴確保エラー]
    /// }
    pub fn redo(&mut self) -> Result<bool, CanvasError> {
        if !self.history.can_redo() {
            return Ok(false);
        }
        let current = self.snapshot();
        let state = self
            .history
            .redo(current)
            .map_err(|_| CanvasError::HistoryAllocationFailed)?;
        self.restore(state);
        Ok(true)
    }

    /// {
    ///   責務: [commit: 準備済み編集状態を1回の履歴として確定する]
    ///   処理: [
    ///     1: 履歴の確保と最大50操作の制限を処理する
    ///     2: 現在状態をUndoへ保存しRedoを消す
    ///     3: 準備した解像度・保持色・分割記録を採用する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     resolution: 対象の解像度
    ///     field: 保持フィールド
    ///     splits: 分割親色と展開状態の記録
    ///   ]
    ///   戻り値: [成功時は単位値、履歴確保に失敗した場合はエラー]
    /// }
    pub(super) fn commit(
        &mut self,
        resolution: Resolution,
        field: ResolutionField,
        splits: Arc<Vec<SplitCell>>,
    ) -> Result<(), CanvasError> {
        self.history
            .reserve_undo_slot()
            .map_err(|_| CanvasError::HistoryAllocationFailed)?;
        let before = self.snapshot();
        self.history.record(before);
        self.resolution = resolution;
        self.field = field;
        self.splits = splits;
        Ok(())
    }

    /// {
    ///   責務: [snapshot: 現在の編集状態を共有可能なスナップショットにする]
    ///   処理: [
    ///     1: 解像度と共有保持データ・分割記録を複製する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [CanvasState]
    /// }
    fn snapshot(&self) -> CanvasState {
        CanvasState {
            resolution: self.resolution,
            field: self.field.clone(),
            splits: self.splits.clone(),
        }
    }

    /// {
    ///   責務: [restore: 保存状態を現在の編集状態へ戻す]
    ///   処理: [
    ///     1: 解像度・保持フィールド・分割記録を取り替える
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     state: 復元する保存状態
    ///   ]
    ///   戻り値: [なし]
    /// }
    fn restore(&mut self, state: CanvasState) {
        self.resolution = state.resolution;
        self.field = state.field;
        self.splits = state.splits;
    }
}
