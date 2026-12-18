//! C ABI関数をRustから呼んで、作成・描画・取り消し・JSON・PNGの往復を確かめる。

use hyper_dot_ffi::*;
use std::ptr;

/// {
///   責務: [take_bytes: HdBufferの中身をコピーして解放する]
///   処理: [
///     1: 中身をコピーする
///     2: hd_buffer_freeで解放する
///   ]
///   引数: [
///     buf: 取り出す対象
///   ]
///   戻り値: [コピーしたバイト列]
/// }
fn take_bytes(buf: HdBuffer) -> Vec<u8> {
    let v = unsafe { std::slice::from_raw_parts(buf.ptr, buf.len) }.to_vec();
    unsafe { hd_buffer_free(buf) };
    v
}

/// {
///   責務: [paint_undo_redo_and_render: 塗り・取り消し・やり直し・描画の一致を確かめる]
///   処理: [
///     1: 各C ABI関数を呼んで結果を検査する
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [なし]
/// }
#[test]
fn paint_undo_redo_and_render() {
    unsafe {
        let doc = hd_doc_new(4, 3);
        assert!(!doc.is_null());
        assert_eq!(hd_doc_paint(doc, 1, 2, 10, 20, 30, 255), 1);
        let mut out = vec![0u8; 4 * 3 * 4];
        assert_eq!(hd_doc_render_rgba(doc, out.as_mut_ptr(), out.len()), 0);
        let i = (2 * 4 + 1) * 4;
        assert_eq!(&out[i..i + 4], &[10, 20, 30, 255]);
        assert_eq!(hd_doc_undo(doc), 1);
        assert_eq!(hd_doc_render_rgba(doc, out.as_mut_ptr(), out.len()), 0);
        assert_eq!(&out[i..i + 4], &[0, 0, 0, 0]);
        assert_eq!(hd_doc_redo(doc), 1);
        assert_eq!(hd_doc_erase(doc, 1, 2), 1);
        assert_eq!(hd_doc_width(doc), 4);
        assert_eq!(hd_doc_height(doc), 3);
        hd_doc_free(doc);
    }
}

/// {
///   責務: [errors_are_reported_not_panicked: 不正入力がエラーコードで返りパニックしないことを確かめる]
///   処理: [
///     1: 各C ABI関数を呼んで結果を検査する
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [なし]
/// }
#[test]
fn errors_are_reported_not_panicked() {
    unsafe {
        assert!(hd_doc_new(0, 3).is_null());
        assert!(!hd_last_error().is_null());
        assert_eq!(hd_doc_paint(ptr::null_mut(), 0, 0, 0, 0, 0, 0), HD_ERR_NULL);
        let doc = hd_doc_new(2, 2);
        assert!(hd_doc_paint(doc, 9, 9, 0, 0, 0, 255) < 0);
        let mut small = [0u8; 4];
        assert_eq!(hd_doc_render_rgba(doc, small.as_mut_ptr(), 4), HD_ERR_ARG);
        assert!(hd_doc_from_json(ptr::null(), 0).is_null());
        let bad = b"{not json";
        assert!(hd_doc_from_json(bad.as_ptr(), bad.len()).is_null());
        hd_doc_free(doc);
        hd_doc_free(ptr::null_mut());
    }
}

/// {
///   責務: [json_roundtrip_and_png: JSON往復とPNG署名を確かめる]
///   処理: [
///     1: 各C ABI関数を呼んで結果を検査する
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [なし]
/// }
#[test]
fn json_roundtrip_and_png() {
    unsafe {
        let doc = hd_doc_new(2, 2);
        hd_doc_paint(doc, 0, 1, 1, 2, 3, 255);
        let json = take_bytes(hd_doc_to_json(doc));
        let doc2 = hd_doc_from_json(json.as_ptr(), json.len());
        assert!(!doc2.is_null());
        let mut a = vec![0u8; 16];
        let mut b = vec![0u8; 16];
        hd_doc_render_rgba(doc, a.as_mut_ptr(), 16);
        hd_doc_render_rgba(doc2, b.as_mut_ptr(), 16);
        assert_eq!(a, b);
        let png = take_bytes(hd_doc_to_png(doc));
        assert_eq!(&png[..8], &[0x89, b'P', b'N', b'G', 13, 10, 26, 10]);
        hd_doc_free(doc);
        hd_doc_free(doc2);
    }
}
