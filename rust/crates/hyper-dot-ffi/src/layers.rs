//! レイヤー・解像度・画像取り込み関連のC ABI関数。lib.rs から分割したもの。

use super::*;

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
pub(crate) unsafe fn read_name<'a>(name: *const c_char) -> Result<&'a str, i32> {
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
