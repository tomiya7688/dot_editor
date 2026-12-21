//! Undo/Redo の積み重ねを、Canvas と LayeredCanvas で共有する。
//!
//! 状態の中身（解像度・保持色・レイヤーなど）は知らず、積む・取り出す・上限を守る処理だけを担う。

use std::collections::TryReserveError;

/// {
///   責務: [HistoryStack: 上限付きのUndo履歴とRedo履歴を1組の積み重ねとして管理する]
///   フィールド: [
///     undo: 編集前の状態。末尾が直前の状態
///     redo: 取り消した状態。末尾が次にやり直す状態
///     limit: Undo履歴の上限件数
///   ]
///   補足: [Redo履歴に上限はない。上限で捨てるのは古いUndo履歴だけ]
/// }
#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct HistoryStack<S> {
    undo: Vec<S>,
    redo: Vec<S>,
    limit: usize,
}

impl<S> HistoryStack<S> {
    /// {
    ///   責務: [new: 上限件数を指定した空の履歴を作る]
    ///   処理: [
    ///     1: UndoとRedoを空にし、上限件数を保持する
    ///   ]
    ///   引数: [
    ///     limit: Undo履歴の上限件数
    ///   ]
    ///   戻り値: [空のHistoryStack]
    /// }
    pub(crate) fn new(limit: usize) -> Self {
        Self {
            undo: Vec::new(),
            redo: Vec::new(),
            limit,
        }
    }

    /// {
    ///   責務: [can_undo: 取り消せる編集があるか判定する]
    ///   処理: [
    ///     1: Undo履歴が空か確認する
    ///   ]
    ///   引数: [
    ///     self: 現在の履歴
    ///   ]
    ///   戻り値: [取り消し可能ならtrue]
    /// }
    pub(crate) fn can_undo(&self) -> bool {
        !self.undo.is_empty()
    }

    /// {
    ///   責務: [can_redo: やり直せる編集があるか判定する]
    ///   処理: [
    ///     1: Redo履歴が空か確認する
    ///   ]
    ///   引数: [
    ///     self: 現在の履歴
    ///   ]
    ///   戻り値: [やり直し可能ならtrue]
    /// }
    pub(crate) fn can_redo(&self) -> bool {
        !self.redo.is_empty()
    }

    /// {
    ///   責務: [clear: UndoとRedoの両方を破棄する]
    ///   処理: [
    ///     1: 両方の履歴を空にする
    ///   ]
    ///   引数: [
    ///     self: 現在の履歴
    ///   ]
    ///   戻り値: [なし]
    /// }
    pub(crate) fn clear(&mut self) {
        self.undo.clear();
        self.redo.clear();
    }

    /// {
    ///   責務: [reserve_undo_slot: 状態変更の前にUndo履歴の保存領域を確保する]
    ///   処理: [
    ///     1: 履歴が上限未満なら1件分の容量を確保する
    ///   ]
    ///   引数: [
    ///     self: 現在の履歴
    ///   ]
    ///   戻り値: [成功時は単位値、確保失敗時はTryReserveError]
    /// }
    pub(crate) fn reserve_undo_slot(&mut self) -> Result<(), TryReserveError> {
        if self.undo.len() < self.limit {
            self.undo.try_reserve(1)?;
        }
        Ok(())
    }

    /// {
    ///   責務: [record: 確定した編集の編集前状態を1回の履歴として記録する]
    ///   処理: [
    ///     1: 編集前の状態をUndo履歴へ積む
    ///     2: Redo履歴を消す
    ///   ]
    ///   引数: [
    ///     self: 現在の履歴
    ///     before: 編集前の状態
    ///   ]
    ///   戻り値: [なし]
    /// }
    pub(crate) fn record(&mut self, before: S) {
        self.push_undo(before);
        self.redo.clear();
    }

    /// {
    ///   責務: [undo: 直前の状態を取り出し、現在の状態をRedoへ積む]
    ///   処理: [
    ///     1: 現在の状態を入れるRedo領域を確保する（失敗時は何も変えない）
    ///     2: 現在の状態をRedoへ積む
    ///     3: Undo履歴の末尾を取り出して返す
    ///   ]
    ///   引数: [
    ///     self: 現在の履歴
    ///     current: 取り消し前の現在の状態
    ///   ]
    ///   戻り値: [復元する状態、確保失敗時はTryReserveError]
    ///   補足: [呼び出し側は can_undo が真のときだけ呼ぶ]
    /// }
    pub(crate) fn undo(&mut self, current: S) -> Result<S, TryReserveError> {
        self.redo.try_reserve(1)?;
        self.redo.push(current);
        Ok(self
            .undo
            .pop()
            .expect("undo history was checked as nonempty"))
    }

    /// {
    ///   責務: [redo: 取り消した状態を取り出し、現在の状態をUndoへ積む]
    ///   処理: [
    ///     1: Undo履歴の保存領域を確保する（失敗時は何も変えない）
    ///     2: 現在の状態を上限を守ってUndo履歴へ積む
    ///     3: Redo履歴の末尾を取り出して返す
    ///   ]
    ///   引数: [
    ///     self: 現在の履歴
    ///     current: やり直し前の現在の状態
    ///   ]
    ///   戻り値: [復元する状態、確保失敗時はTryReserveError]
    ///   補足: [呼び出し側は can_redo が真のときだけ呼ぶ]
    /// }
    pub(crate) fn redo(&mut self, current: S) -> Result<S, TryReserveError> {
        self.reserve_undo_slot()?;
        self.push_undo(current);
        Ok(self
            .redo
            .pop()
            .expect("redo history was checked as nonempty"))
    }

    /// {
    ///   責務: [push_undo: 上限を守って状態をUndo履歴へ積む]
    ///   処理: [
    ///     1: 上限に達していれば最も古い状態を捨てる
    ///     2: 状態を末尾へ追加する
    ///   ]
    ///   引数: [
    ///     self: 現在の履歴
    ///     state: 積む状態
    ///   ]
    ///   戻り値: [なし]
    /// }
    fn push_undo(&mut self, state: S) {
        if self.undo.len() == self.limit {
            self.undo.remove(0);
        }
        self.undo.push(state);
    }
}
