//! 比率プリセット関連のC ABI関数。lib.rs から分割したもの。

use super::*;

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
