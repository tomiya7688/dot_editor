//! Hyper Dot の C ABI 組み込みライブラリ。
//!
//! 安全な Rust 本体とは別の成果物。unsafe を許すのはこの crate だけで、
//! 生ポインタの検査はこのファイルに閉じ込める。

// 安全条件は各関数の宣言コメント「補足」に日本語で書くため、英語の `# Safety` 節の要求は外す。
#![allow(clippy::missing_safety_doc)]

use hyper_dot_core::dot_art_png::DotArtMeta;
use hyper_dot_core::image_fit::add_image_layer;
use hyper_dot_core::image_import::decode_raster;
use hyper_dot_core::layered_canvas::LayeredCanvas;
use hyper_dot_core::png_import::decode_png;
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::resolution_field::DetailPolicy;
use hyper_dot_core::webp_codec::{decode_webp, is_webp};
use std::cell::RefCell;
use std::ffi::{CStr, CString, c_char};

/// 成功（変更なし、または値なし）。
pub const HD_OK: i32 = 0;
/// 引数の不正（範囲外・バッファ不足など）。
pub const HD_ERR_ARG: i32 = -2;
/// NULL ポインタが渡された。
pub const HD_ERR_NULL: i32 = -1;
/// Core の操作が失敗した。
pub const HD_ERR_OP: i32 = -3;

/// {
///   責務: [HdDoc: C側へ渡す作品の不透明ハンドル]
///   フィールド: [canvas: 作品本体]
/// }
pub struct HdDoc {
    canvas: LayeredCanvas,
}

/// {
///   責務: [HdBuffer: Rustが確保したバイト列。hd_buffer_freeで解放する]
///   フィールド: [ptr: 先頭, len: 長さ（失敗時はptrがNULLで長さ0）]
/// }
#[repr(C)]
pub struct HdBuffer {
    pub ptr: *mut u8,
    pub len: usize,
}

thread_local! {
    static LAST_ERROR: RefCell<Option<CString>> = const { RefCell::new(None) };
}

/// {
///   責務: [set_error: 直近のエラー文をスレッドごとに記録する]
///   処理: [
///     1: メッセージのNULを除いてCStringにする
///     2: スレッド固有の保存場所へ置く
///   ]
///   引数: [
///     message: エラー文
///   ]
///   戻り値: [値は返さない]
/// }
fn set_error(message: &str) {
    let text = CString::new(message.replace('\0', " ")).unwrap_or_default();
    LAST_ERROR.with(|slot| *slot.borrow_mut() = Some(text));
}

/// {
///   責務: [hd_last_error: 直近のエラー文を返す]
///   処理: [
///     1: 保存場所を読む
///     2: あればそのポインタを返す
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [NUL終端のUTF-8文字列。無ければNULL。次のエラーまで有効]
/// }
#[unsafe(no_mangle)]
pub extern "C" fn hd_last_error() -> *const c_char {
    LAST_ERROR.with(|slot| {
        slot.borrow()
            .as_ref()
            .map_or(std::ptr::null(), |s| s.as_ptr())
    })
}

/// {
///   責務: [boxed: 作品をハンドルにする]
///   処理: [
///     1: 作品をBoxに入れる
///     2: 生ポインタへ変換する
///   ]
///   引数: [
///     canvas: 作品
///   ]
///   戻り値: [所有権をCへ渡す生ポインタ]
/// }
fn boxed(canvas: LayeredCanvas) -> *mut HdDoc {
    Box::into_raw(Box::new(HdDoc { canvas }))
}

/// {
///   責務: [into_buffer: バイト列をC所有のバッファにする]
///   処理: [
///     1: Boxスライスにして長さを揃える
///     2: 生ポインタと長さを組にする
///   ]
///   引数: [
///     bytes: 中身
///   ]
///   戻り値: [HdBuffer]
/// }
fn into_buffer(bytes: Vec<u8>) -> HdBuffer {
    let slice: Box<[u8]> = bytes.into_boxed_slice();
    let len = slice.len();
    HdBuffer {
        ptr: Box::into_raw(slice).cast::<u8>(),
        len,
    }
}

/// {
///   責務: [null_buffer: 失敗を表す空のバッファ]
///   処理: [
///     1: NULLと長さ0の組を作る
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [ptrがNULLのHdBuffer]
/// }
fn null_buffer() -> HdBuffer {
    HdBuffer {
        ptr: std::ptr::null_mut(),
        len: 0,
    }
}

/// {
///   責務: [hd_doc_new: 空の作品を作る]
///   処理: [
///     1: 解像度を検査する
///     2: 空の作品を作ってハンドルにする
///   ]
///   引数: [
///     width: 幅
///     height: 高さ
///   ]
///   戻り値: [ハンドル。失敗時はNULL（hd_last_error参照）]
/// }
#[unsafe(no_mangle)]
pub extern "C" fn hd_doc_new(width: u32, height: u32) -> *mut HdDoc {
    let resolution = match Resolution::new(width, height) {
        Ok(r) => r,
        Err(e) => {
            set_error(&format!("{e:?}"));
            return std::ptr::null_mut();
        }
    };
    match LayeredCanvas::new(resolution) {
        Ok(canvas) => boxed(canvas),
        Err(e) => {
            set_error(&e.to_string());
            std::ptr::null_mut()
        }
    }
}

/// {
///   責務: [hd_doc_free: 作品を解放する。NULLは何もしない]
///   処理: [
///     1: NULLなら何もしない
///     2: Boxへ戻して破棄する
///   ]
///   引数: [
///     doc: hd_doc_new/hd_doc_from_jsonで得たハンドル。二重解放は不可
///   ]
///   戻り値: [値は返さない]
///   補足: [安全条件: `doc` は本ライブラリが返し未解放のポインタか NULL であること。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_free(doc: *mut HdDoc) {
    if !doc.is_null() {
        drop(unsafe { Box::from_raw(doc) });
    }
}

/// {
///   責務: [hd_doc_from_json: JSON(UTF-8)から作品を読み込む]
///   処理: [
///     1: NULLとUTF-8を検査する
///     2: Coreのfrom_jsonで読み込む
///   ]
///   引数: [
///     data: JSONバイト列
///     len: 長さ
///   ]
///   戻り値: [ハンドル。失敗時はNULL]
///   補足: [安全条件: `data` は `len` バイト読めること。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_from_json(data: *const u8, len: usize) -> *mut HdDoc {
    if data.is_null() {
        set_error("null pointer");
        return std::ptr::null_mut();
    }
    let bytes = unsafe { std::slice::from_raw_parts(data, len) };
    let Ok(text) = std::str::from_utf8(bytes) else {
        set_error("invalid utf-8");
        return std::ptr::null_mut();
    };
    match LayeredCanvas::from_json(text) {
        Ok(canvas) => boxed(canvas),
        Err(e) => {
            set_error(&e.to_string());
            std::ptr::null_mut()
        }
    }
}

/// {
///   責務: [hd_doc_to_json: 作品をJSON(UTF-8、NUL無し)に書き出す]
///   処理: [
///     1: ハンドルを検査する
///     2: Coreのto_jsonで書き出す
///   ]
///   引数: [
///     doc: ハンドル
///   ]
///   戻り値: [バッファ。失敗時はptrがNULL。hd_buffer_freeで解放]
///   補足: [安全条件: `doc` は有効なハンドルか NULL。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_to_json(doc: *const HdDoc) -> HdBuffer {
    let Some(doc) = (unsafe { doc.as_ref() }) else {
        set_error("null pointer");
        return null_buffer();
    };
    match doc.canvas.to_json() {
        Ok(text) => into_buffer(text.into_bytes()),
        Err(e) => {
            set_error(&e.to_string());
            null_buffer()
        }
    }
}

/// {
///   責務: [hd_doc_to_png: 合成結果をPNGに書き出す]
///   処理: [
///     1: ハンドルを検査する
///     2: 合成してPNGに符号化する
///   ]
///   引数: [
///     doc: ハンドル
///   ]
///   戻り値: [バッファ。失敗時はptrがNULL。hd_buffer_freeで解放]
///   補足: [安全条件: `doc` は有効なハンドルか NULL。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_to_png(doc: *const HdDoc) -> HdBuffer {
    let Some(doc) = (unsafe { doc.as_ref() }) else {
        set_error("null pointer");
        return null_buffer();
    };
    let result = doc
        .canvas
        .composite()
        .map_err(|e| e.to_string())
        .and_then(|raster| raster.to_png().map_err(|e| format!("{e:?}")));
    match result {
        Ok(bytes) => into_buffer(bytes),
        Err(e) => {
            set_error(&e);
            null_buffer()
        }
    }
}

/// {
///   責務: [hd_buffer_free: HdBufferを解放する]
///   処理: [
///     1: NULLなら何もしない
///     2: Boxスライスへ戻して破棄する
///   ]
///   引数: [
///     buf: 本ライブラリが返したバッファ。NULLは何もしない
///   ]
///   戻り値: [値は返さない]
///   補足: [安全条件: `buf` は本ライブラリが返した未解放のバッファであること。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_buffer_free(buf: HdBuffer) {
    if !buf.ptr.is_null() {
        let slice = std::ptr::slice_from_raw_parts_mut(buf.ptr, buf.len);
        drop(unsafe { Box::from_raw(slice) });
    }
}

/// {
///   責務: [hd_doc_width: 論理幅を返す]
///   処理: [
///     1: ハンドルを検査する
///     2: 論理幅を返す
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [幅。docがNULLなら0]
///   補足: [安全条件: `doc` は有効なハンドルか NULL。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_width(doc: *const HdDoc) -> u32 {
    unsafe { doc.as_ref() }.map_or(0, |d| d.canvas.resolution().width())
}

/// {
///   責務: [hd_doc_height: 論理高さを返す]
///   処理: [
///     1: ハンドルを検査する
///     2: 論理高さを返す
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [高さ。docがNULLなら0]
///   補足: [安全条件: `doc` は有効なハンドルか NULL。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_height(doc: *const HdDoc) -> u32 {
    unsafe { doc.as_ref() }.map_or(0, |d| d.canvas.resolution().height())
}

/// {
///   責務: [with_doc: ハンドルを検査して変更操作を行い、結果を状態コードにする]
///   処理: [
///     1: ハンドルを検査する
///     2: 操作を実行する
///     3: 結果を状態コードにする
///   ]
///   引数: [
///     doc: ハンドル
///     op: 作品を操作し変更の有無を返す処理
///   ]
///   戻り値: [1=変更あり, 0=変更なし, 負=エラー]
/// }
fn with_doc(doc: *mut HdDoc, op: impl FnOnce(&mut LayeredCanvas) -> Result<bool, String>) -> i32 {
    let Some(doc) = (unsafe { doc.as_mut() }) else {
        set_error("null pointer");
        return HD_ERR_NULL;
    };
    match op(&mut doc.canvas) {
        Ok(changed) => i32::from(changed),
        Err(e) => {
            set_error(&e);
            HD_ERR_OP
        }
    }
}

/// {
///   責務: [check_bounds: 座標が作品の論理解像度内か検査する（Coreは範囲外を黙って無視するため）]
///   処理: [
///     1: 解像度と座標を比べる
///   ]
///   引数: [
///     c: 作品
///     x/y: 座標
///   ]
///   戻り値: [範囲内ならOk、範囲外ならエラー文]
/// }
fn check_bounds(c: &LayeredCanvas, x: u32, y: u32) -> Result<(), String> {
    let res = c.resolution();
    if x < res.width() && y < res.height() {
        Ok(())
    } else {
        Err("coordinate out of bounds".to_string())
    }
}

/// {
///   責務: [hd_doc_paint: 選択中レイヤーの1画素を塗る]
///   処理: [
///     1: 座標を検査する
///     2: 選択中レイヤーへ塗る
///   ]
///   引数: [
///     doc: ハンドル
///     x/y: 座標
///     r/g/b/a: 色
///   ]
///   戻り値: [1=変更あり, 0=変更なし, 負=エラー]
///   補足: [安全条件: `doc` は有効なハンドルか NULL。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_paint(
    doc: *mut HdDoc,
    x: u32,
    y: u32,
    r: u8,
    g: u8,
    b: u8,
    a: u8,
) -> i32 {
    with_doc(doc, |c| {
        check_bounds(c, x, y)?;
        c.paint(x, y, [r, g, b, a], DetailPolicy::Preserve)
            .map_err(|e| e.to_string())
    })
}

/// {
///   責務: [hd_doc_erase: 選択中レイヤーの1画素を透明にする]
///   処理: [
///     1: 座標を検査する
///     2: 選択中レイヤーの画素を消す
///   ]
///   引数: [
///     doc: ハンドル
///     x/y: 座標
///   ]
///   戻り値: [1=変更あり, 0=変更なし, 負=エラー]
///   補足: [安全条件: `doc` は有効なハンドルか NULL。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_erase(doc: *mut HdDoc, x: u32, y: u32) -> i32 {
    with_doc(doc, |c| {
        check_bounds(c, x, y)?;
        c.erase(x, y, DetailPolicy::Preserve)
            .map_err(|e| e.to_string())
    })
}

/// {
///   責務: [hd_doc_undo: 直前の編集を取り消す]
///   処理: [
///     1: Coreのundoを呼ぶ
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [1=取り消した, 0=履歴なし, 負=エラー]
///   補足: [安全条件: `doc` は有効なハンドルか NULL。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_undo(doc: *mut HdDoc) -> i32 {
    with_doc(doc, |c| c.undo().map_err(|e| e.to_string()))
}

/// {
///   責務: [hd_doc_redo: 取り消した編集をやり直す]
///   処理: [
///     1: Coreのredoを呼ぶ
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [1=やり直した, 0=履歴なし, 負=エラー]
///   補足: [安全条件: `doc` は有効なハンドルか NULL。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_redo(doc: *mut HdDoc) -> i32 {
    with_doc(doc, |c| c.redo().map_err(|e| e.to_string()))
}

/// {
///   責務: [hd_doc_render_rgba: 論理解像度の合成結果をRGBA8で書き込む]
///   処理: [
///     1: ハンドルと容量を検査する
///     2: 合成して全画素をバッファへ書く
///   ]
///   引数: [
///     doc: ハンドル
///     out: 出力先
///     cap: 出力先のバイト数（幅*高さ*4以上）
///   ]
///   戻り値: [0=成功, 負=エラー]
///   補足: [安全条件: `out` は `cap` バイト書き込めること。]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_render_rgba(doc: *const HdDoc, out: *mut u8, cap: usize) -> i32 {
    let Some(doc) = (unsafe { doc.as_ref() }) else {
        set_error("null pointer");
        return HD_ERR_NULL;
    };
    if out.is_null() {
        set_error("null pointer");
        return HD_ERR_NULL;
    }
    let res = doc.canvas.resolution();
    let (w, h) = (res.width(), res.height());
    let need = (w as usize) * (h as usize) * 4;
    if cap < need {
        set_error("buffer too small");
        return HD_ERR_ARG;
    }
    let raster = match doc.canvas.composite_scaled(res) {
        Ok(r) => r,
        Err(e) => {
            set_error(&e.to_string());
            return HD_ERR_OP;
        }
    };
    let dst = unsafe { std::slice::from_raw_parts_mut(out, need) };
    for y in 0..h {
        for x in 0..w {
            let Ok(px) = raster.sample(x, y) else {
                set_error("sample failed");
                return HD_ERR_OP;
            };
            let i = ((y as usize) * (w as usize) + x as usize) * 4;
            dst[i..i + 4].copy_from_slice(&px);
        }
    }
    HD_OK
}

/// {
///   責務: [read_name: NUL終端のUTF-8名前を読む]
///   処理: [
///     1: NULLを検査する
///     2: UTF-8として解釈する
///   ]
///   引数: [
///     name: NUL終端文字列
///   ]
///   戻り値: [名前。NULLやUTF-8不正ならエラーコード]
///   補足: [安全条件: nameはNUL終端の有効な文字列を指すこと]
/// }
unsafe fn read_name<'a>(name: *const c_char) -> Result<&'a str, i32> {
    if name.is_null() {
        set_error("null pointer");
        return Err(HD_ERR_NULL);
    }
    unsafe { std::ffi::CStr::from_ptr(name) }
        .to_str()
        .map_err(|_| {
            set_error("invalid utf-8");
            HD_ERR_ARG
        })
}

/// {
///   責務: [hd_doc_layer_count: レイヤー数を返す]
///   処理: [
///     1: ハンドルを検査して名前一覧の数を返す
///   ]
///   引数: [
///     doc: ハンドル
///   ]
///   戻り値: [レイヤー数。docがNULLなら0]
///   補足: [安全条件: docは有効なハンドルかNULL]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_layer_count(doc: *const HdDoc) -> u32 {
    unsafe { doc.as_ref() }.map_or(0, |d| d.canvas.layer_names().len() as u32)
}

/// {
///   責務: [hd_doc_add_layer: 名前付きの空レイヤーを追加する]
///   処理: [
///     1: 名前を読む
///     2: Coreのadd_layerを呼ぶ
///   ]
///   引数: [
///     doc: ハンドル
///     name: NUL終端のUTF-8名
///   ]
///   戻り値: [1=追加, 負=エラー（重複名など）]
///   補足: [安全条件: docは有効なハンドルかNULL、nameはNUL終端文字列]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_add_layer(doc: *mut HdDoc, name: *const c_char) -> i32 {
    let name = match unsafe { read_name(name) } {
        Ok(n) => n,
        Err(code) => return code,
    };
    with_doc(doc, |c| {
        c.add_layer(name).map(|()| true).map_err(|e| e.to_string())
    })
}

/// {
///   責務: [hd_doc_remove_layer: 名前のレイヤーを削除する。nameがNULLなら選択中]
///   処理: [
///     1: 名前を読む（NULLは選択中を表す）
///     2: Coreのremove_layerを呼ぶ
///   ]
///   引数: [
///     doc: ハンドル
///     name: NUL終端のUTF-8名、または選択中を表すNULL
///   ]
///   戻り値: [1=削除, 負=エラー（最後の1枚など）]
///   補足: [安全条件: docは有効なハンドルかNULL、nameはNULLかNUL終端文字列]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_remove_layer(doc: *mut HdDoc, name: *const c_char) -> i32 {
    let name = if name.is_null() {
        None
    } else {
        match unsafe { read_name(name) } {
            Ok(n) => Some(n),
            Err(code) => return code,
        }
    };
    with_doc(doc, |c| {
        c.remove_layer(name)
            .map(|()| true)
            .map_err(|e| e.to_string())
    })
}

/// {
///   責務: [hd_doc_select_layer: 編集対象のレイヤーを選ぶ]
///   処理: [
///     1: 名前を読む
///     2: Coreのselect_layerを呼ぶ
///   ]
///   引数: [
///     doc: ハンドル
///     name: NUL終端のUTF-8名
///   ]
///   戻り値: [1=選択, 負=エラー]
///   補足: [安全条件: docは有効なハンドルかNULL、nameはNUL終端文字列]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_select_layer(doc: *mut HdDoc, name: *const c_char) -> i32 {
    let name = match unsafe { read_name(name) } {
        Ok(n) => n,
        Err(code) => return code,
    };
    with_doc(doc, |c| {
        c.select_layer(name)
            .map(|()| true)
            .map_err(|e| e.to_string())
    })
}

/// {
///   責務: [hd_doc_set_layer_visible: レイヤーの表示・非表示を切り替える]
///   処理: [
///     1: 名前を読む
///     2: Coreのset_layer_visibilityを呼ぶ
///   ]
///   引数: [
///     doc: ハンドル
///     name: NUL終端のUTF-8名
///     visible: 0以外で表示
///   ]
///   戻り値: [1=変更あり, 0=変更なし, 負=エラー]
///   補足: [安全条件: docは有効なハンドルかNULL、nameはNUL終端文字列]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_set_layer_visible(
    doc: *mut HdDoc,
    name: *const c_char,
    visible: i32,
) -> i32 {
    let name = match unsafe { read_name(name) } {
        Ok(n) => n,
        Err(code) => return code,
    };
    with_doc(doc, |c| {
        c.set_layer_visibility(visible != 0, Some(name))
            .map_err(|e| e.to_string())
    })
}

/// {
///   責務: [hd_doc_fill: 選択中レイヤーの連続領域を塗りつぶす]
///   処理: [
///     1: 座標を検査する
///     2: Coreのfillを呼ぶ
///   ]
///   引数: [
///     doc: ハンドル
///     x/y: 起点座標
///     r/g/b/a: 色
///   ]
///   戻り値: [1=変更あり, 0=変更なし, 負=エラー]
///   補足: [安全条件: docは有効なハンドルかNULL]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_fill(
    doc: *mut HdDoc,
    x: u32,
    y: u32,
    r: u8,
    g: u8,
    b: u8,
    a: u8,
) -> i32 {
    with_doc(doc, |c| {
        check_bounds(c, x, y)?;
        c.fill(x, y, [r, g, b, a], DetailPolicy::Preserve)
            .map(|n| n > 0)
            .map_err(|e| e.to_string())
    })
}

/// {
///   責務: [hd_doc_set_resolution: 論理解像度を変える]
///   処理: [
///     1: 解像度を検査する
///     2: Coreのset_resolutionを呼ぶ
///   ]
///   引数: [
///     doc: ハンドル
///     width/height: 新しい幅と高さ
///   ]
///   戻り値: [1=変更あり, 0=変更なし, 負=エラー]
///   補足: [安全条件: docは有効なハンドルかNULL]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_set_resolution(doc: *mut HdDoc, width: u32, height: u32) -> i32 {
    with_doc(doc, |c| {
        let res = Resolution::new(width, height).map_err(|e| format!("{e:?}"))?;
        c.set_resolution(res, DetailPolicy::Preserve)
            .map_err(|e| e.to_string())
    })
}

/// {
///   責務: [hd_doc_resize: 上限（辺8192・総画素33,177,600）を守って論理解像度を変える]
///   処理: [
///     1: Coreのresize_within_limitsを呼ぶ
///   ]
///   引数: [
///     doc: ハンドル
///     width/height: 新しい幅と高さ
///   ]
///   戻り値: [1=変更あり, 0=変更なし, 負=エラー（上限超過は状態を変えずHD_ERR_OP）]
///   補足: [安全条件: docは有効なハンドルかNULL]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_resize(doc: *mut HdDoc, width: u32, height: u32) -> i32 {
    with_doc(doc, |c| {
        let res = Resolution::new(width, height).map_err(|e| format!("{e:?}"))?;
        c.resize_within_limits(res).map_err(|e| e.to_string())
    })
}

/// {
///   責務: [hd_doc_upscale: 論理解像度の縦横を2倍にする]
///   処理: [
///     1: Coreのupscaleを呼ぶ
///   ]
///   引数: [
///     doc: ハンドル
///   ]
///   戻り値: [1=変更あり, 負=エラー（上限超過は状態を変えずHD_ERR_OP）]
///   補足: [安全条件: docは有効なハンドルかNULL]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_upscale(doc: *mut HdDoc) -> i32 {
    with_doc(doc, |c| c.upscale().map_err(|e| e.to_string()))
}

/// {
///   責務: [hd_doc_halve: 論理解像度の縦横を2で割り切り捨てる（最小1）]
///   処理: [
///     1: Coreのhalveを呼ぶ
///   ]
///   引数: [
///     doc: ハンドル
///   ]
///   戻り値: [1=変更あり, 0=変更なし(1x1), 負=エラー]
///   補足: [安全条件: docは有効なハンドルかNULL]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_halve(doc: *mut HdDoc) -> i32 {
    with_doc(doc, |c| c.halve().map_err(|e| e.to_string()))
}

/// {
///   責務: [hd_doc_to_png_dot_art: dtEdチャンク付きの完成絵PNGを書き出す]
///   処理: [
///     1: ハンドルと作者名を検査する
///     2: 合成してCoreのto_png_with_dot_artで符号化する
///   ]
///   引数: [
///     doc: ハンドル
///     scale: ドットの拡大率（1以上1024以下）
///     author: NUL終端のUTF-8作者表記。無ければNULL
///   ]
///   戻り値: [バッファ。失敗時はptrがNULL（hd_last_error参照）。hd_buffer_freeで解放]
///   補足: [安全条件: docは有効なハンドルかNULL、authorはNULLかNUL終端文字列]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_to_png_dot_art(
    doc: *const HdDoc,
    scale: u32,
    author: *const c_char,
) -> HdBuffer {
    let Some(doc) = (unsafe { doc.as_ref() }) else {
        set_error("null pointer");
        return null_buffer();
    };
    let author = if author.is_null() {
        None
    } else {
        match unsafe { read_name(author) } {
            Ok(a) => Some(a.to_owned()),
            Err(_) => return null_buffer(),
        }
    };
    let meta = DotArtMeta { scale, author };
    let result = doc
        .canvas
        .composite()
        .map_err(|e| e.to_string())
        .and_then(|raster| raster.to_png_with_dot_art(&meta).map_err(|e| e.to_string()));
    match result {
        Ok(bytes) => into_buffer(bytes),
        Err(e) => {
            set_error(&e);
            null_buffer()
        }
    }
}

/// {
///   責務: [hd_doc_import_image: PNG・WebP・BMP・JPEG・GIFを作品へ新しいレイヤーとして取り込む]
///   処理: [
///     1: ポインタを検査し、先頭の署名で復号器を選ぶ
///     2: 作品の解像度へ合わせて最上位へ追加する（取り消し可能）
///   ]
///   引数: [
///     doc: ハンドル
///     data: 画像ファイルの全バイト列
///     len: 長さ
///   ]
///   戻り値: [1=追加, 負=エラー（壊れた画像・非対応・上限超えはHD_ERR_OP）]
///   補足: [安全条件: docは有効なハンドルかNULL、dataはlenバイト読めること]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_import_image(doc: *mut HdDoc, data: *const u8, len: usize) -> i32 {
    if data.is_null() {
        set_error("null pointer");
        return HD_ERR_NULL;
    }
    // 呼び出し側が data を len バイト読めると保証する契約のため、スライス化は安全。
    let bytes = unsafe { std::slice::from_raw_parts(data, len) };
    with_doc(doc, |c| {
        let image = if is_webp(bytes) {
            decode_webp(bytes).map_err(|e| e.to_string())?
        } else if bytes.starts_with(b"BM")
            || bytes.starts_with(&[0xFF, 0xD8, 0xFF])
            || bytes.starts_with(b"GIF8")
        {
            decode_raster(bytes).map_err(|e| e.to_string())?
        } else {
            decode_png(bytes).map_err(|e| e.to_string())?
        };
        add_image_layer(c, &image)
            .map(|()| true)
            .map_err(|e| e.to_string())
    })
}

/// 比率プリセットの表（設計書 canvas-size-8k.md 3.8節）。名前はNUL終端のまま固定で持つ。
const RATIO_PRESETS: [(&CStr, u32, u32); 5] = [
    (c"1:1", 5760, 5760),
    (c"16:9", 7680, 4320),
    (c"9:16", 4320, 7680),
    (c"3:2", 6912, 4608),
    (c"2:3", 4608, 6912),
];

/// {
///   責務: [hd_ratio_preset_count: 比率プリセットの件数を返す]
///   処理: [
///     1: 表の長さを返す
///   ]
///   引数: [なし: 引数はない]
///   戻り値: [件数]
/// }
#[unsafe(no_mangle)]
pub extern "C" fn hd_ratio_preset_count() -> u32 {
    RATIO_PRESETS.len() as u32
}

/// {
///   責務: [hd_ratio_preset_name: 番号の比率名を返す]
///   処理: [
///     1: 表から番号の行を引く
///   ]
///   引数: [
///     index: 0始まりの番号
///   ]
///   戻り値: [NUL終端の静的文字列（解放不要）。範囲外はNULL]
/// }
#[unsafe(no_mangle)]
pub extern "C" fn hd_ratio_preset_name(index: u32) -> *const c_char {
    RATIO_PRESETS
        .get(index as usize)
        .map_or(std::ptr::null(), |p| p.0.as_ptr())
}

/// {
///   責務: [hd_ratio_preset_size: 比率名の大きさ（幅・高さ）を返す]
///   処理: [
///     1: 名前と出力先を検査する
///     2: 表から一致する行を探して書き込む
///   ]
///   引数: [
///     name: NUL終端の比率名（例 "16:9"）
///     out_width/out_height: 出力先
///   ]
///   戻り値: [0=成功, -1=NULL, -2=未知の名前]
///   補足: [安全条件: nameはNUL終端文字列、出力先は書き込めるu32を指すこと]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_ratio_preset_size(
    name: *const c_char,
    out_width: *mut u32,
    out_height: *mut u32,
) -> i32 {
    if out_width.is_null() || out_height.is_null() {
        set_error("null pointer");
        return HD_ERR_NULL;
    }
    let name = match unsafe { read_name(name) } {
        Ok(n) => n,
        Err(code) => return code,
    };
    let Some(p) = RATIO_PRESETS
        .iter()
        .find(|p| p.0.to_bytes() == name.as_bytes())
    else {
        set_error("unknown ratio preset");
        return HD_ERR_ARG;
    };
    // 出力先はNULLでないことを上で確かめ、呼び出し側が書き込める領域と保証する契約。
    unsafe {
        *out_width = p.1;
        *out_height = p.2;
    }
    HD_OK
}

/// {
///   責務: [hd_doc_new_ratio: 比率プリセットの大きさで空の作品を作る]
///   処理: [
///     1: 比率名から大きさを引く
///     2: hd_doc_newと同じ手順で作る
///   ]
///   引数: [
///     name: NUL終端の比率名
///   ]
///   戻り値: [ハンドル。未知の名前や失敗はNULL（hd_last_error参照）]
///   補足: [安全条件: nameはNUL終端文字列かNULL]
/// }
#[unsafe(no_mangle)]
pub unsafe extern "C" fn hd_doc_new_ratio(name: *const c_char) -> *mut HdDoc {
    let (mut w, mut h) = (0u32, 0u32);
    if unsafe { hd_ratio_preset_size(name, &mut w, &mut h) } != HD_OK {
        return std::ptr::null_mut();
    }
    hd_doc_new(w, h)
}
