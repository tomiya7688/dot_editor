//! レイヤー・塗りつぶし・解像度変更のC ABIを確かめる。

use hyper_dot_ffi::*;
use std::ffi::CString;

/// {
///   責務: [layers_fill_and_resolution: レイヤー操作・塗りつぶし・解像度変更を通しで確かめる]
///   処理: [
///     1: レイヤーを追加・選択・非表示・削除する
///     2: 塗りつぶしと解像度変更を呼ぶ
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [なし]
/// }
#[test]
fn layers_fill_and_resolution() {
    unsafe {
        let doc = hd_doc_new(3, 3);
        let n = CString::new("top").unwrap();
        let count0 = hd_doc_layer_count(doc);
        assert_eq!(hd_doc_add_layer(doc, n.as_ptr()), 1);
        assert_eq!(hd_doc_layer_count(doc), count0 + 1);
        assert_eq!(hd_doc_add_layer(doc, n.as_ptr()), HD_ERR_OP);
        assert_eq!(hd_doc_select_layer(doc, n.as_ptr()), 1);
        assert_eq!(hd_doc_fill(doc, 0, 0, 9, 8, 7, 255), 1);
        assert_eq!(hd_doc_set_layer_visible(doc, n.as_ptr(), 0), 1);
        let mut out = vec![1u8; 36];
        hd_doc_render_rgba(doc, out.as_mut_ptr(), 36);
        assert_eq!(&out[..4], &[0, 0, 0, 0]);
        assert_eq!(hd_doc_set_layer_visible(doc, n.as_ptr(), 1), 1);
        hd_doc_render_rgba(doc, out.as_mut_ptr(), 36);
        assert_eq!(&out[..4], &[9, 8, 7, 255]);
        assert_eq!(hd_doc_set_resolution(doc, 5, 4), 1);
        assert_eq!((hd_doc_width(doc), hd_doc_height(doc)), (5, 4));
        assert_eq!(hd_doc_set_resolution(doc, 0, 4), HD_ERR_OP);
        assert_eq!(hd_doc_remove_layer(doc, n.as_ptr()), 1);
        assert_eq!(hd_doc_layer_count(doc), count0);
        assert_eq!(hd_doc_add_layer(doc, std::ptr::null()), HD_ERR_NULL);
        hd_doc_free(doc);
    }
}
