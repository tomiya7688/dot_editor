//! JS非依存の編集セッション。wasm-bindgenの薄い包みから呼ばれ、ネイティブでも試験できる。

use hyper_dot_core::layered_canvas::LayeredCanvas;
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::resolution_field::DetailPolicy;

/// {
///   責務: [Session: 1つの作品を保持し、編集・描画・書出の入口を提供する]
///   処理: [
///     1: 責務の内容を実行して結果を返す
///   ]
///   フィールド: [
///     doc: レイヤー付き作品
///   ]
///   引数: []
/// }
pub struct Session {
    doc: LayeredCanvas,
}

/// {
///   責務: [err: 表示可能なエラーを文字列へ変換する]
///   処理: [
///     1: 責務の内容を実行して結果を返す
///   ]
///   引数: [e: エラー]
///   戻り値: [表示文字列]
/// }
fn err<E: std::fmt::Display>(e: E) -> String {
    e.to_string()
}

impl Session {
    /// {
    ///   責務: [new: 空の作品を作る]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   引数: [width: 幅, height: 高さ]
    ///   戻り値: [セッション、寸法が不正ならエラー文字列]
    /// }
    pub fn new(width: u32, height: u32) -> Result<Self, String> {
        let res = Resolution::new(width, height).map_err(err)?;
        Ok(Self {
            doc: LayeredCanvas::new(res).map_err(err)?,
        })
    }

    /// {
    ///   責務: [from_json: JSON文字列から作品を読み込む]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   引数: [text: 作品JSON]
    ///   戻り値: [セッション、不正ならエラー文字列]
    /// }
    pub fn from_json(text: &str) -> Result<Self, String> {
        Ok(Self {
            doc: LayeredCanvas::from_json(text).map_err(err)?,
        })
    }

    /// {
    ///   責務: [to_json: 作品をJSONへ書き出す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [JSON文字列またはエラー文字列]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn to_json(&self) -> Result<String, String> {
        self.doc.to_json().map_err(err)
    }

    /// {
    ///   責務: [width: 作品の幅を返す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [幅またはエラー文字列]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn width(&self) -> Result<u32, String> {
        Ok(self.doc.native_resolution().map_err(err)?.width())
    }

    /// {
    ///   責務: [height: 作品の高さを返す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [高さまたはエラー文字列]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn height(&self) -> Result<u32, String> {
        Ok(self.doc.native_resolution().map_err(err)?.height())
    }

    /// {
    ///   責務: [paint: 選択中レイヤーの1画素を塗る]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   引数: [x: 横, y: 縦, r: 赤, g: 緑, b: 青, a: 不透明度]
    ///   戻り値: [変更があればtrue、失敗ならエラー文字列]
    /// }
    pub fn paint(&mut self, x: u32, y: u32, r: u8, g: u8, b: u8, a: u8) -> Result<bool, String> {
        self.doc
            .paint(x, y, [r, g, b, a], DetailPolicy::Preserve)
            .map_err(err)
    }

    /// {
    ///   責務: [erase: 選択中レイヤーの1画素を透明にする]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   引数: [x: 横, y: 縦]
    ///   戻り値: [変更があればtrue、失敗ならエラー文字列]
    /// }
    pub fn erase(&mut self, x: u32, y: u32) -> Result<bool, String> {
        self.doc.erase(x, y, DetailPolicy::Preserve).map_err(err)
    }

    /// {
    ///   責務: [undo: 直前の編集を取り消す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [取り消したらtrue、履歴が無ければfalse]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn undo(&mut self) -> Result<bool, String> {
        self.doc.undo().map_err(err)
    }

    /// {
    ///   責務: [redo: 取り消した編集をやり直す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [やり直したらtrue、無ければfalse]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn redo(&mut self) -> Result<bool, String> {
        self.doc.redo().map_err(err)
    }

    /// {
    ///   責務: [layer_names: レイヤー名を下から順に返す]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [self: 現在の値・状態]
    ///   戻り値: [名前の一覧]
    /// }
    pub fn layer_names(&self) -> Result<Vec<String>, String> {
        Ok(self
            .doc
            .layer_names()
            .into_iter()
            .map(String::from)
            .collect())
    }

    /// {
    ///   責務: [add_layer: 新しいレイヤーを追加する]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [name: 新しい名前]
    ///   戻り値: [なし、失敗ならエラー文字列]
    /// }
    pub fn add_layer(&mut self, name: &str) -> Result<(), String> {
        self.doc.add_layer(name).map_err(err)
    }

    /// {
    ///   責務: [select_layer: 編集対象のレイヤーを選ぶ]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [name: 対象名]
    ///   戻り値: [なし、無ければエラー文字列]
    /// }
    pub fn select_layer(&mut self, name: &str) -> Result<(), String> {
        self.doc.select_layer(name).map_err(err)
    }

    /// {
    ///   責務: [remove_layer: 指定レイヤーを削除する]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [name: 対象名]
    ///   戻り値: [なし、失敗ならエラー文字列]
    /// }
    pub fn remove_layer(&mut self, name: &str) -> Result<(), String> {
        self.doc.remove_layer(Some(name)).map_err(err)
    }

    /// {
    ///   責務: [set_layer_visible: レイヤーの表示を切り替える]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [name: 対象名, visible: 表示するか]
    ///   戻り値: [変更があればtrue]
    /// }
    pub fn set_layer_visible(&mut self, name: &str, visible: bool) -> Result<bool, String> {
        self.doc
            .set_layer_visibility(visible, Some(name))
            .map_err(err)
    }

    /// {
    ///   責務: [fill: 選択中レイヤーで同色の連続領域を塗りつぶす]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [x: 横, y: 縦, r: 赤, g: 緑, b: 青, a: 不透明度]
    ///   戻り値: [対象にしたセル数]
    /// }
    pub fn fill(&mut self, x: u32, y: u32, r: u8, g: u8, b: u8, a: u8) -> Result<usize, String> {
        self.doc
            .fill(x, y, [r, g, b, a], DetailPolicy::Preserve)
            .map_err(err)
    }

    /// {
    ///   責務: [set_resolution: 作品の解像度を変える（細部は保持）]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [width: 新しい幅, height: 新しい高さ]
    ///   戻り値: [変更があればtrue]
    /// }
    pub fn set_resolution(&mut self, width: u32, height: u32) -> Result<bool, String> {
        let res = Resolution::new(width, height).map_err(err)?;
        self.doc
            .set_resolution(res, DetailPolicy::Preserve)
            .map_err(err)
    }

    /// {
    ///   責務: [render_rgba: 合成結果を行優先のRGBAバイト列にする]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [幅x高さx4バイトまたはエラー文字列]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn render_rgba(&self) -> Result<Vec<u8>, String> {
        let raster = self.doc.composite().map_err(err)?;
        let res = raster.resolution();
        let mut out = Vec::new();
        out.try_reserve(res.width() as usize * res.height() as usize * 4)
            .map_err(err)?;
        for y in 0..res.height() {
            for x in 0..res.width() {
                out.extend_from_slice(&raster.sample(x, y).map_err(err)?);
            }
        }
        Ok(out)
    }

    /// {
    ///   責務: [to_png: 合成結果をPNGバイト列にする]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [PNGバイト列またはエラー文字列]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn to_png(&self) -> Result<Vec<u8>, String> {
        self.doc.composite().map_err(err)?.to_png().map_err(err)
    }
}

#[cfg(test)]
mod tests {
    use super::Session;

    /// {
    ///   責務: [new_session_renders_transparent_rgba: 該当の挙動を回帰検証する]
    ///   処理: [
    ///     1: 状態を用意し操作を実行して期待結果をassertで比較する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn new_session_renders_transparent_rgba() {
        let s = Session::new(3, 2).unwrap();
        assert_eq!((s.width().unwrap(), s.height().unwrap()), (3, 2));
        assert_eq!(s.render_rgba().unwrap(), vec![0u8; 3 * 2 * 4]);
    }

    /// {
    ///   責務: [zero_size_is_rejected: 該当の挙動を回帰検証する]
    ///   処理: [
    ///     1: 状態を用意し操作を実行して期待結果をassertで比較する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn zero_size_is_rejected() {
        assert!(Session::new(0, 2).is_err());
    }

    /// {
    ///   責務: [paint_then_undo_redo: 該当の挙動を回帰検証する]
    ///   処理: [
    ///     1: 状態を用意し操作を実行して期待結果をassertで比較する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn paint_then_undo_redo() {
        let mut s = Session::new(2, 2).unwrap();
        assert!(s.paint(1, 0, 10, 20, 30, 255).unwrap());
        assert_eq!(&s.render_rgba().unwrap()[4..8], &[10, 20, 30, 255]);
        assert!(s.undo().unwrap());
        assert_eq!(s.render_rgba().unwrap(), vec![0u8; 16]);
        assert!(s.redo().unwrap());
        assert_eq!(&s.render_rgba().unwrap()[4..8], &[10, 20, 30, 255]);
        assert!(s.erase(1, 0).unwrap());
    }

    /// {
    ///   責務: [json_round_trip: 該当の挙動を回帰検証する]
    ///   処理: [
    ///     1: 状態を用意し操作を実行して期待結果をassertで比較する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn json_round_trip() {
        let mut s = Session::new(2, 2).unwrap();
        s.paint(0, 0, 1, 2, 3, 255).unwrap();
        let json = s.to_json().unwrap();
        let t = Session::from_json(&json).unwrap();
        assert_eq!(t.render_rgba().unwrap(), s.render_rgba().unwrap());
        assert!(Session::from_json("{").is_err());
    }

    /// {
    ///   責務: [png_has_signature: 該当の挙動を回帰検証する]
    ///   処理: [
    ///     1: 状態を用意し操作を実行して期待結果をassertで比較する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn png_has_signature() {
        let s = Session::new(2, 2).unwrap();
        assert_eq!(&s.to_png().unwrap()[..8], b"\x89PNG\r\n\x1a\n");
    }

    /// {
    ///   責務: [layers_add_hide_remove: レイヤーの追加・表示切替・削除を回帰検証する]
    ///   処理: [
    ///     1: レイヤーを追加し選択して塗り、非表示で描画から消えることを比べる
    ///     2: 削除後の一覧を比べる
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn layers_add_hide_remove() {
        let mut s = Session::new(2, 2).unwrap();
        let first = s.layer_names().unwrap();
        assert_eq!(first.len(), 1);
        s.add_layer("top").unwrap();
        s.select_layer("top").unwrap();
        s.paint(0, 0, 9, 9, 9, 255).unwrap();
        assert_eq!(&s.render_rgba().unwrap()[0..4], &[9, 9, 9, 255]);
        assert!(s.set_layer_visible("top", false).unwrap());
        assert_eq!(&s.render_rgba().unwrap()[0..4], &[0, 0, 0, 0]);
        s.remove_layer("top").unwrap();
        assert_eq!(s.layer_names().unwrap(), first);
        assert!(s.select_layer("nope").is_err());
    }

    /// {
    ///   責務: [fill_and_resize: 塗りつぶしと解像度変更を回帰検証する]
    ///   処理: [
    ///     1: 全面を塗りつぶし、対象セル数と描画を比べる
    ///     2: 解像度を変え寸法を比べる
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn fill_and_resize() {
        let mut s = Session::new(2, 2).unwrap();
        assert!(s.fill(0, 0, 1, 2, 3, 255).unwrap() > 0);
        assert_eq!(&s.render_rgba().unwrap()[12..16], &[1, 2, 3, 255]);
        assert!(s.set_resolution(4, 4).unwrap());
        assert_eq!((s.width().unwrap(), s.height().unwrap()), (4, 4));
        assert!(s.set_resolution(0, 4).is_err());
    }
}
