use crate::layer_error::LayerError;

use super::LayeredCanvas;

impl LayeredCanvas {
    /// {
    ///   責務: [can_undo: 取り消せる作品編集があるか判定する]
    ///   処理: [
    ///     1: 作品のUndo履歴が空か確認する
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
    ///   責務: [can_redo: やり直せる作品編集があるか判定する]
    ///   処理: [
    ///     1: 作品のRedo履歴が空か確認する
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
    ///   責務: [undo: 直前の作品編集前の状態へ戻す]
    ///   処理: [
    ///     1: 取り消せる編集がなければ何もしない
    ///     2: 現在の作品状態を履歴へ渡し、Undo状態を復元する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [復元したらtrue、履歴がなければfalse、確保失敗ならエラー]
    /// }
    pub fn undo(&mut self) -> Result<bool, LayerError> {
        if !self.history.can_undo() {
            return Ok(false);
        }
        let current = self.snapshot();
        let state = self
            .history
            .undo(current)
            .map_err(|_| LayerError::HistoryAllocationFailed)?;
        self.restore(state);
        Ok(true)
    }

    /// {
    ///   責務: [redo: Undoで戻した作品編集を再適用する]
    ///   処理: [
    ///     1: やり直せる編集がなければ何もしない
    ///     2: 現在の作品状態を履歴へ渡し、Redo状態を復元する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [復元したらtrue、履歴がなければfalse、確保失敗ならエラー]
    /// }
    pub fn redo(&mut self) -> Result<bool, LayerError> {
        if !self.history.can_redo() {
            return Ok(false);
        }
        let current = self.snapshot();
        let state = self
            .history
            .redo(current)
            .map_err(|_| LayerError::HistoryAllocationFailed)?;
        self.restore(state);
        Ok(true)
    }
}
