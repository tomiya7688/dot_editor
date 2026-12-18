//! WebAssembly embedding library for the Hyper Dot core.
//!
//! JavaScript and Node.js call `Project` to create, edit, render, undo and
//! export a work. The logic lives in `session`; this file only adapts it.

#![forbid(unsafe_code)]

mod session;

use session::Session;
use wasm_bindgen::prelude::*;

/// {
///   責務: [Project: JavaScriptへ公開する作品ハンドル]
///   処理: [
///     1: 責務の内容を実行して結果を返す
///   ]
///   フィールド: [
///     inner: JS非依存の編集セッション
///   ]
///   引数: []
/// }
#[wasm_bindgen]
pub struct Project {
    inner: Session,
}

/// {
///   責務: [js: 文字列エラーをJSの例外値へ変換する]
///   処理: [
///     1: 責務の内容を実行して結果を返す
///   ]
///   引数: [r: 結果]
///   戻り値: [同じ結果（エラーはJsError）]
/// }
fn js<T>(r: Result<T, String>) -> Result<T, JsError> {
    r.map_err(|e| JsError::new(&e))
}

#[wasm_bindgen]
impl Project {
    /// {
    ///   責務: [new: 空の作品を作る]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   引数: [width: 幅, height: 高さ]
    ///   戻り値: [作品、不正な寸法なら例外]
    /// }
    #[wasm_bindgen(constructor)]
    pub fn new(width: u32, height: u32) -> Result<Project, JsError> {
        Ok(Project {
            inner: js(Session::new(width, height))?,
        })
    }

    /// {
    ///   責務: [fromJson: JSONから作品を読み込む]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   引数: [text: 作品JSON]
    ///   戻り値: [作品、不正なら例外]
    /// }
    #[wasm_bindgen(js_name = fromJson)]
    pub fn from_json(text: &str) -> Result<Project, JsError> {
        Ok(Project {
            inner: js(Session::from_json(text))?,
        })
    }

    /// {
    ///   責務: [toJson: 作品をJSONへ書き出す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [JSON文字列、失敗なら例外]
    ///   引数: [self: 現在の値・状態]
    /// }
    #[wasm_bindgen(js_name = toJson)]
    pub fn to_json(&self) -> Result<String, JsError> {
        js(self.inner.to_json())
    }

    /// {
    ///   責務: [width: 幅を返す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [幅、失敗なら例外]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn width(&self) -> Result<u32, JsError> {
        js(self.inner.width())
    }

    /// {
    ///   責務: [height: 高さを返す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [高さ、失敗なら例外]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn height(&self) -> Result<u32, JsError> {
        js(self.inner.height())
    }

    /// {
    ///   責務: [paint: 1画素を塗る]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   引数: [x: 横, y: 縦, r: 赤, g: 緑, b: 青, a: 不透明度]
    ///   戻り値: [変更があればtrue、失敗なら例外]
    /// }
    pub fn paint(&mut self, x: u32, y: u32, r: u8, g: u8, b: u8, a: u8) -> Result<bool, JsError> {
        js(self.inner.paint(x, y, r, g, b, a))
    }

    /// {
    ///   責務: [erase: 1画素を透明にする]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   引数: [x: 横, y: 縦]
    ///   戻り値: [変更があればtrue、失敗なら例外]
    /// }
    pub fn erase(&mut self, x: u32, y: u32) -> Result<bool, JsError> {
        js(self.inner.erase(x, y))
    }

    /// {
    ///   責務: [undo: 取り消す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [取り消したらtrue、失敗なら例外]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn undo(&mut self) -> Result<bool, JsError> {
        js(self.inner.undo())
    }

    /// {
    ///   責務: [redo: やり直す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [やり直したらtrue、失敗なら例外]
    ///   引数: [self: 現在の値・状態]
    /// }
    pub fn redo(&mut self) -> Result<bool, JsError> {
        js(self.inner.redo())
    }

    /// {
    ///   責務: [layerNames: レイヤー名を返す]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [self: 現在の値・状態]
    ///   戻り値: [文字列配列]
    /// }
    #[wasm_bindgen(js_name = layerNames)]
    pub fn layer_names(&self) -> Result<Vec<String>, JsError> {
        js(self.inner.layer_names())
    }

    /// {
    ///   責務: [addLayer: レイヤーを追加する]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [name: 名前]
    ///   戻り値: [なし、失敗なら例外]
    /// }
    #[wasm_bindgen(js_name = addLayer)]
    pub fn add_layer(&mut self, name: &str) -> Result<(), JsError> {
        js(self.inner.add_layer(name))
    }

    /// {
    ///   責務: [selectLayer: 編集対象を選ぶ]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [name: 名前]
    ///   戻り値: [なし、失敗なら例外]
    /// }
    #[wasm_bindgen(js_name = selectLayer)]
    pub fn select_layer(&mut self, name: &str) -> Result<(), JsError> {
        js(self.inner.select_layer(name))
    }

    /// {
    ///   責務: [removeLayer: レイヤーを削除する]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [name: 名前]
    ///   戻り値: [なし、失敗なら例外]
    /// }
    #[wasm_bindgen(js_name = removeLayer)]
    pub fn remove_layer(&mut self, name: &str) -> Result<(), JsError> {
        js(self.inner.remove_layer(name))
    }

    /// {
    ///   責務: [setLayerVisible: 表示を切り替える]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [name: 名前, visible: 表示するか]
    ///   戻り値: [変更があればtrue]
    /// }
    #[wasm_bindgen(js_name = setLayerVisible)]
    pub fn set_layer_visible(&mut self, name: &str, visible: bool) -> Result<bool, JsError> {
        js(self.inner.set_layer_visible(name, visible))
    }

    /// {
    ///   責務: [fill: 塗りつぶす]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [x: 横, y: 縦, r: 赤, g: 緑, b: 青, a: 不透明度]
    ///   戻り値: [対象にしたセル数]
    /// }
    pub fn fill(&mut self, x: u32, y: u32, r: u8, g: u8, b: u8, a: u8) -> Result<u32, JsError> {
        js(self.inner.fill(x, y, r, g, b, a)).map(|n| u32::try_from(n).unwrap_or(u32::MAX))
    }

    /// {
    ///   責務: [setResolution: 解像度を変える]
    ///   処理: [
    ///     1: 中核の同名の操作へ委譲しエラーを文字列にする
    ///   ]
    ///   引数: [width: 幅, height: 高さ]
    ///   戻り値: [変更があればtrue]
    /// }
    #[wasm_bindgen(js_name = setResolution)]
    pub fn set_resolution(&mut self, width: u32, height: u32) -> Result<bool, JsError> {
        js(self.inner.set_resolution(width, height))
    }

    /// {
    ///   責務: [renderRgba: 合成結果のRGBAバイト列を返す]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [Uint8Array、失敗なら例外]
    ///   引数: [self: 現在の値・状態]
    /// }
    #[wasm_bindgen(js_name = renderRgba)]
    pub fn render_rgba(&self) -> Result<Vec<u8>, JsError> {
        js(self.inner.render_rgba())
    }

    /// {
    ///   責務: [toPng: 合成結果をPNGにする]
    ///   処理: [
    ///     1: 責務の内容を実行して結果を返す
    ///   ]
    ///   戻り値: [Uint8Array、失敗なら例外]
    ///   引数: [self: 現在の値・状態]
    /// }
    #[wasm_bindgen(js_name = toPng)]
    pub fn to_png(&self) -> Result<Vec<u8>, JsError> {
        js(self.inner.to_png())
    }
}
