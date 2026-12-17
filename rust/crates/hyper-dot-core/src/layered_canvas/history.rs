use crate::layer_error::LayerError;

use super::{DocumentState, HISTORY_LIMIT, LayeredCanvas};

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
        !self.history.is_empty()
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
        !self.future.is_empty()
    }

    /// {
    ///   責務: [undo: 直前の作品編集前の状態へ戻す]
    ///   処理: [
    ///     1: Redo用の保存領域を確保する
    ///     2: 現在の作品状態をRedoへ積み、Undo状態を復元する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [復元したらtrue、履歴がなければfalse、確保失敗ならエラー]
    /// }
    pub fn undo(&mut self) -> Result<bool, LayerError> {
        if self.history.is_empty() {
            return Ok(false);
        }
        self.future
            .try_reserve(1)
            .map_err(|_| LayerError::HistoryAllocationFailed)?;
        let current = self.snapshot();
        self.future.push(current);
        let state = self.history.pop().expect("history was checked as nonempty");
        self.restore(state);
        Ok(true)
    }

    /// {
    ///   責務: [redo: Undoで戻した作品編集を再適用する]
    ///   処理: [
    ///     1: Undo履歴の保存領域を確保する
    ///     2: 現在の作品状態をUndoへ積み、Redo状態を復元する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///   ]
    ///   戻り値: [復元したらtrue、履歴がなければfalse、確保失敗ならエラー]
    /// }
    pub fn redo(&mut self) -> Result<bool, LayerError> {
        if self.future.is_empty() {
            return Ok(false);
        }
        self.reserve_history_slot()?;
        let current = self.snapshot();
        self.push_history(current);
        let state = self.future.pop().expect("future was checked as nonempty");
        self.restore(state);
        Ok(true)
    }

    /// {
    ///   責務: [push_history: 上限を守って編集前の状態をUndo履歴へ積む]
    ///   処理: [
    ///     1: 上限に達していれば最も古い状態を捨てる
    ///     2: 状態を末尾へ追加する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     state: 積む作品状態
    ///   ]
    ///   戻り値: [なし]
    /// }
    pub(super) fn push_history(&mut self, state: DocumentState) {
        if self.history.len() == HISTORY_LIMIT {
            self.history.remove(0);
        }
        self.history.push(state);
    }
}
