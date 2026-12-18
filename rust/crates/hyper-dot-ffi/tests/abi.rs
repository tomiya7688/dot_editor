//! ヘッダと Rust の型・関数の一致を、Cコンパイラで確かめる。ccが無ければ飛ばす。

use hyper_dot_ffi::*;
use std::path::PathBuf;
use std::process::Command;

/// {
///   責務: [header_matches_rust: ヘッダの宣言とRustの定義が一致することを確かめる]
///   処理: [
///     1: Rust側の関数型を明示した代入で検査する
///     2: Cのテストを -Werror でコンパイルし、型サイズを実行して照合する
///   ]
///   引数: [
///     なし: 引数はない
///   ]
///   戻り値: [なし]
/// }
#[test]
fn header_matches_rust() {
    let _: extern "C" fn(u32, u32) -> *mut HdDoc = hd_doc_new;
    let _: unsafe extern "C" fn(*mut HdDoc, u32, u32, u8, u8, u8, u8) -> i32 = hd_doc_paint;
    let _: unsafe extern "C" fn(*mut HdDoc, u32, u32, u8, u8, u8, u8) -> i32 = hd_doc_fill;
    let _: unsafe extern "C" fn(*mut HdDoc, u32, u32) -> i32 = hd_doc_set_resolution;
    let _: unsafe extern "C" fn(*mut HdDoc, *const std::ffi::c_char) -> i32 = hd_doc_add_layer;
    let _: unsafe extern "C" fn(*mut HdDoc, *const std::ffi::c_char) -> i32 = hd_doc_remove_layer;
    let _: unsafe extern "C" fn(*mut HdDoc, *const std::ffi::c_char) -> i32 = hd_doc_select_layer;
    let _: unsafe extern "C" fn(*mut HdDoc, *const std::ffi::c_char, i32) -> i32 =
        hd_doc_set_layer_visible;
    let _: unsafe extern "C" fn(*const HdDoc) -> u32 = hd_doc_layer_count;
    let _: unsafe extern "C" fn(*const HdDoc) -> HdBuffer = hd_doc_to_png;

    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let out = std::env::temp_dir().join(format!("hd_abi_{}", std::process::id()));
    let decls = Command::new("cc")
        .args(["-Wall", "-Werror", "-DCHECK_DECLS", "-c", "-I"])
        .arg(root.join("include"))
        .arg(root.join("tests/abi_check.c"))
        .arg("-o")
        .arg(out.with_extension("o"))
        .output();
    let Ok(decls) = decls else {
        eprintln!("cc が無いので飛ばす");
        return;
    };
    let _ = std::fs::remove_file(out.with_extension("o"));
    assert!(
        decls.status.success(),
        "{}",
        String::from_utf8_lossy(&decls.stderr)
    );
    let compile = Command::new("cc")
        .args(["-Wall", "-Werror", "-I"])
        .arg(root.join("include"))
        .arg(root.join("tests/abi_check.c"))
        .arg("-o")
        .arg(&out)
        .output();
    let Ok(compile) = compile else {
        eprintln!("cc が無いので飛ばす");
        return;
    };
    assert!(
        compile.status.success(),
        "{}",
        String::from_utf8_lossy(&compile.stderr)
    );
    let run = Command::new(&out).output().expect("run");
    let _ = std::fs::remove_file(&out);
    // Windows の C 出力は CRLF になるため、比較の前に改行を LF に揃える。
    let text = String::from_utf8_lossy(&run.stdout).replace("\r\n", "\n");
    let expect = format!(
        "{} {}\n{} {} {} {}\n",
        std::mem::size_of::<HdBuffer>(),
        std::mem::align_of::<HdBuffer>(),
        HD_OK,
        HD_ERR_NULL,
        HD_ERR_ARG,
        HD_ERR_OP
    );
    assert_eq!(text, expect);
}
