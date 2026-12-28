//! 作成が中断されて残った一時ファイルの名前の判定と、その片付けを行う。

use std::fs;
use std::path::Path;

use super::CliError;
#[cfg(unix)]
use super::io_failure;
#[cfg(unix)]
use std::io::ErrorKind;

/// {
///   責務: [is_interrupted_temporary_name: 名前が、作成の途中で残る一時ファイルの形かを調べる]
///   処理: [
///     1: 「.作品名.プロセス番号.連番.時刻.tmp」の形（数字3つ）かを確かめる
///     2: 利用者が付けた似た名前は対象にしない
///   ]
///   引数: [
///     name: 一覧にあるファイル名
///     target_name: 作品のファイル名
///   ]
///   戻り値: [一時ファイルの形なら真]
/// }
#[cfg(unix)]
fn is_interrupted_temporary_name(name: &str, target_name: &str) -> bool {
    let Some(middle) = name
        .strip_prefix('.')
        .and_then(|rest| rest.strip_prefix(target_name))
        .and_then(|rest| rest.strip_prefix('.'))
        .and_then(|rest| rest.strip_suffix(".tmp"))
    else {
        return false;
    };
    let parts: Vec<&str> = middle.split('.').collect();
    parts.len() == 3
        && parts
            .iter()
            .all(|part| !part.is_empty() && part.bytes().all(|byte| byte.is_ascii_digit()))
}

/// {
///   責務: [remove_interrupted_temporaries: 作成が中断されて残った、作品と同じファイルへの一時名のリンクを片付ける]
///   処理: [
///     1: 作品のフォルダで、一時ファイルの形の名前を持つ通常のファイルを集める
///     2: 作品と同じ機器・同じinodeのものだけを消す（同じ中身への別名を外すだけなので、作品のデータは残る）
///     3: 別名のリンクや別のファイルは消さない
///   ]
///   引数: [
///     path: 作品のパス
///     target: 作品のメタデータ（機器番号とinodeの比較に使う）
///   ]
///   戻り値: [成功時は単位値、フォルダを読めない・消せない場合は実行失敗]
/// }
#[cfg(unix)]
pub(super) fn remove_interrupted_temporaries(
    path: &Path,
    target: &fs::Metadata,
) -> Result<(), CliError> {
    use std::os::unix::fs::MetadataExt;
    let Some(target_name) = path
        .file_name()
        .map(|name| name.to_string_lossy().into_owned())
    else {
        return Ok(());
    };
    let folder = match path.parent() {
        Some(parent) if !parent.as_os_str().is_empty() => parent,
        _ => Path::new("."),
    };
    let entries = fs::read_dir(folder).map_err(|error| io_failure("inspect", folder, &error))?;
    for entry in entries {
        let entry = entry.map_err(|error| io_failure("inspect", folder, &error))?;
        let name = entry.file_name().to_string_lossy().into_owned();
        if !is_interrupted_temporary_name(&name, &target_name) {
            continue;
        }
        let candidate = entry.path();
        let metadata = match fs::symlink_metadata(&candidate) {
            Ok(metadata) => metadata,
            Err(error) if error.kind() == ErrorKind::NotFound => continue,
            Err(error) => return Err(io_failure("inspect", &candidate, &error)),
        };
        let same_file =
            metadata.is_file() && metadata.dev() == target.dev() && metadata.ino() == target.ino();
        if same_file {
            match fs::remove_file(&candidate) {
                Ok(()) => {}
                Err(error) if error.kind() == ErrorKind::NotFound => {}
                Err(error) => return Err(io_failure("write", &candidate, &error)),
            }
        }
    }
    Ok(())
}

/// {
///   責務: [remove_interrupted_temporaries: 一時名のリンクの片付けは、Unix以外では行わない（安全側に残す）]
///   処理: [
///     1: 何もせず成功を返す
///   ]
///   引数: [
///     _path: 使わない
///     _target: 使わない
///   ]
///   戻り値: [常に成功]
///   補足: [Windowsでは同じ問題が残るため、未対応として報告する]
/// }
#[cfg(not(unix))]
pub(super) fn remove_interrupted_temporaries(
    _path: &Path,
    _target: &fs::Metadata,
) -> Result<(), CliError> {
    Ok(())
}

#[cfg(all(test, unix))]
mod tests {
    use super::is_interrupted_temporary_name;

    /// {
    ///   責務: [temporary_name_shape_is_strict: 中断された作成の一時名だけを片付け対象とし、利用者の別名は対象にしないことを検証する]
    ///   処理: [
    ///     1: 一時ファイルの形（数字3つ）の名前は真になることを確認する
    ///     2: 数字でない部分や余分な部分がある名前は偽になることを確認する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし。不一致ならテストが失敗する]
    /// }
    #[test]
    fn temporary_name_shape_is_strict() {
        assert!(is_interrupted_temporary_name(
            ".art.json.12.3.456.tmp",
            "art.json"
        ));
        assert!(!is_interrupted_temporary_name("art.json", "art.json"));
        assert!(!is_interrupted_temporary_name(
            ".art.json.backup.tmp",
            "art.json"
        ));
        assert!(!is_interrupted_temporary_name(
            ".art.json.1.2.tmp",
            "art.json"
        ));
        assert!(!is_interrupted_temporary_name(
            ".art.json.1.2.3.4.tmp",
            "art.json"
        ));
        assert!(!is_interrupted_temporary_name(
            ".other.json.1.2.3.tmp",
            "art.json"
        ));
    }
}
