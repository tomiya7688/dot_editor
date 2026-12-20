//! Python・Rust版との機能対等（上限つき解像度・倍/半・dtEd付きPNG・画像取込・比率プリセット）を確かめる。

use hyper_dot_ffi::*;
use std::ffi::{CStr, CString};

/// {
///   責務: [resize_upscale_halve_respect_limits: 上限つきの解像度変更と倍・半の規則を確かめる]
///   処理: [
///     1: 上限（辺8192・総画素33,177,600）の内外でresizeの結果を比べる
///     2: 倍にして半分に戻す
///   ]
///   引数: [なし: 引数はない]
///   戻り値: [なし]
/// }
#[test]
fn resize_upscale_halve_respect_limits() {
    unsafe {
        let doc = hd_doc_new(4, 3);
        assert_eq!(hd_doc_resize(doc, 8193, 1), HD_ERR_OP);
        assert_eq!(hd_doc_resize(doc, 8192, 8192), HD_ERR_OP);
        assert_eq!((hd_doc_width(doc), hd_doc_height(doc)), (4, 3));
        assert_eq!(hd_doc_resize(doc, 6, 5), 1);
        assert_eq!(hd_doc_resize(doc, 6, 5), 0);
        assert_eq!(hd_doc_upscale(doc), 1);
        assert_eq!((hd_doc_width(doc), hd_doc_height(doc)), (12, 10));
        assert_eq!(hd_doc_halve(doc), 1);
        assert_eq!((hd_doc_width(doc), hd_doc_height(doc)), (6, 5));
        assert_eq!(hd_doc_resize(std::ptr::null_mut(), 1, 1), HD_ERR_NULL);
        hd_doc_free(doc);
        let big = hd_doc_new(5760, 5760);
        assert!(!big.is_null());
        assert_eq!(hd_doc_upscale(big), HD_ERR_OP);
        hd_doc_free(big);
    }
}

/// {
///   責務: [png_with_dot_art_has_chunk: dtEd付きPNGの書き出しと引数検査を確かめる]
///   処理: [
///     1: 作者つきで書き出しdtEdチャンクの有無を調べる
///     2: 拡大率0は拒否される
///   ]
///   引数: [なし: 引数はない]
///   戻り値: [なし]
/// }
#[test]
fn png_with_dot_art_has_chunk() {
    unsafe {
        let doc = hd_doc_new(2, 2);
        hd_doc_paint(doc, 0, 0, 1, 2, 3, 255);
        let author = CString::new("Tomiya").unwrap();
        let buf = hd_doc_to_png_dot_art(doc, 4, author.as_ptr());
        assert!(!buf.ptr.is_null());
        let bytes = std::slice::from_raw_parts(buf.ptr, buf.len);
        assert!(bytes.windows(4).any(|w| w == b"dtEd"));
        hd_buffer_free(buf);
        let none = hd_doc_to_png_dot_art(doc, 1, std::ptr::null());
        assert!(!none.ptr.is_null());
        hd_buffer_free(none);
        let bad = hd_doc_to_png_dot_art(doc, 0, std::ptr::null());
        assert!(bad.ptr.is_null());
        assert!(!hd_last_error().is_null());
        hd_doc_free(doc);
    }
}

/// {
///   責務: [import_image_adds_layer: PNG読込で新しいレイヤーが増え、壊れた入力は拒否されることを確かめる]
///   処理: [
///     1: 書き出したPNGを別の作品へ取り込む
///     2: 不正なバイト列を渡す
///   ]
///   引数: [なし: 引数はない]
///   戻り値: [なし]
/// }
#[test]
fn import_image_adds_layer() {
    unsafe {
        let src = hd_doc_new(2, 2);
        hd_doc_paint(src, 1, 1, 9, 8, 7, 255);
        let png = hd_doc_to_png(src);
        let dst = hd_doc_new(2, 2);
        let before = hd_doc_layer_count(dst);
        assert_eq!(hd_doc_import_image(dst, png.ptr, png.len), 1);
        assert_eq!(hd_doc_layer_count(dst), before + 1);
        let mut out = vec![0u8; 16];
        assert_eq!(hd_doc_render_rgba(dst, out.as_mut_ptr(), 16), HD_OK);
        assert_eq!(&out[12..16], &[9, 8, 7, 255]);
        assert_eq!(hd_doc_undo(dst), 1);
        assert_eq!(hd_doc_layer_count(dst), before);
        let junk = [1u8, 2, 3];
        assert_eq!(hd_doc_import_image(dst, junk.as_ptr(), 3), HD_ERR_OP);
        assert_eq!(hd_doc_import_image(dst, std::ptr::null(), 0), HD_ERR_NULL);
        hd_buffer_free(png);
        hd_doc_free(src);
        hd_doc_free(dst);
    }
}

/// {
///   責務: [ratio_presets_match_table: 比率プリセットが設計書の表と一致し新規作成に使えることを確かめる]
///   処理: [
///     1: 件数・名前・大きさを表と比べる
///     2: 比率名から作品を作る
///   ]
///   引数: [なし: 引数はない]
///   戻り値: [なし]
/// }
#[test]
fn ratio_presets_match_table() {
    unsafe {
        assert_eq!(hd_ratio_preset_count(), 5);
        let name = CStr::from_ptr(hd_ratio_preset_name(1)).to_str().unwrap();
        assert_eq!(name, "16:9");
        assert!(hd_ratio_preset_name(5).is_null());
        let (mut w, mut h) = (0u32, 0u32);
        let n = CString::new("16:9").unwrap();
        assert_eq!(hd_ratio_preset_size(n.as_ptr(), &mut w, &mut h), HD_OK);
        assert_eq!((w, h), (7680, 4320));
        let bad = CString::new("5:4").unwrap();
        assert_eq!(
            hd_ratio_preset_size(bad.as_ptr(), &mut w, &mut h),
            HD_ERR_ARG
        );
        assert_eq!(
            hd_ratio_preset_size(std::ptr::null(), &mut w, &mut h),
            HD_ERR_NULL
        );
        let doc = hd_doc_new_ratio(n.as_ptr());
        assert!(!doc.is_null());
        assert_eq!((hd_doc_width(doc), hd_doc_height(doc)), (7680, 4320));
        hd_doc_free(doc);
        assert!(hd_doc_new_ratio(bad.as_ptr()).is_null());
    }
}
