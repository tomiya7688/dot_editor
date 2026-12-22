//! 保存経路の障害注入口。`fault-injection` 機能を有効にしたビルド（テスト用）でだけ働く。
//!
//! 環境変数 `PIXEL_CLI_FAULT=<段階>=<動作>` で指定し、通常のビルドでは何もしない。
//! 動作: `fail`（その段階で入出力エラーを返す）、`pause`（同期フォルダに合図して再開を待つ）。
//! `pause` は `PIXEL_CLI_FAULT_DIR` の `<段階>.reached` を作り、`<段階>.go` ができるまで待つ。

use std::io;

/// {
///   責務: [point: 保存経路の段階で、指定された障害を起こす]
///   処理: [
///     1: 機能が無効なら何もしない
///     2: 環境変数が自分の段階を指していれば、failは入出力エラー、pauseは合図ファイルでの待機を行う
///   ]
///   引数: [
///     stage: 段階名（open, write, flush, fsync, rename, dir_sync, after_rename）
///   ]
///   戻り値: [障害が無ければ成功、failなら入出力エラー]
///   補足: [本体の挙動は変えない。機能が無効なら常に成功する]
/// }
#[cfg(feature = "fault-injection")]
pub fn point(stage: &str) -> io::Result<()> {
    let Ok(spec) = std::env::var("PIXEL_CLI_FAULT") else {
        return Ok(());
    };
    let Some((target, action)) = spec.split_once('=') else {
        return Ok(());
    };
    if target != stage {
        return Ok(());
    }
    match action {
        "fail" => Err(io::Error::other(format!("injected failure at {stage}"))),
        "pause" => {
            let Ok(directory) = std::env::var("PIXEL_CLI_FAULT_DIR") else {
                return Ok(());
            };
            let directory = std::path::Path::new(&directory);
            std::fs::write(directory.join(format!("{stage}.reached")), b"")?;
            // 合図ファイルが現れるまで待つ。時間合わせではなくファイルによる同期点。
            let go = directory.join(format!("{stage}.go"));
            while !go.exists() {
                std::thread::sleep(std::time::Duration::from_millis(2));
            }
            Ok(())
        }
        _ => Ok(()),
    }
}

/// {
///   責務: [point: 障害注入が無効なビルドで何もしない]
///   処理: [
///     1: 常に成功を返す
///   ]
///   引数: [
///     _stage: 段階名（使わない）
///   ]
///   戻り値: [常に成功]
/// }
#[cfg(not(feature = "fault-injection"))]
#[expect(clippy::unnecessary_wraps, reason = "有効なビルドと同じ形にそろえる")]
pub fn point(_stage: &str) -> io::Result<()> {
    Ok(())
}

/// {
///   責務: [collision_name: 一時ファイル名の衝突を再現するための固定名を返す]
///   処理: [
///     1: 環境変数 PIXEL_CLI_FAULT が tmp_collision=fixed のときだけ固定の接尾辞を返す
///   ]
///   引数: []
///   戻り値: [固定名を使うなら接尾辞、通常は無し]
/// }
#[cfg(feature = "fault-injection")]
pub fn collision_suffix() -> Option<&'static str> {
    (std::env::var("PIXEL_CLI_FAULT").as_deref() == Ok("tmp_collision=fixed")).then_some("collide")
}

/// {
///   責務: [collision_suffix: 障害注入が無効なビルドでは常に無し]
///   処理: [
///     1: 無しを返す
///   ]
///   引数: []
///   戻り値: [常に無し]
/// }
#[cfg(not(feature = "fault-injection"))]
pub fn collision_suffix() -> Option<&'static str> {
    None
}
