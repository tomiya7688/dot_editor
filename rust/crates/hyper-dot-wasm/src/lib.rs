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
