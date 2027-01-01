//! 作成が中断されて残った一時ファイルの名前の判定と、その片付けを行う。

use std::fs;
use std::path::Path;

use super::CliError;
#[cfg(any(unix, windows))]
use super::io_failure;
#[cfg(any(unix, windows))]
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
#[cfg(any(unix, windows))]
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
///   責務: [remove_interrupted_temporaries: 作成が中断されて残った、作品と同じ実体への一時名のリンクを片付ける（Windows）]
///   処理: [
///     1: 作品を開き、ボリューム番号とファイル索引を取り出す
///     2: 作品のフォルダで、一時ファイルの形の名前を持つ通常のファイルだけを候補にする
///     3: 候補を開いて同じボリューム番号・同じファイル索引なら消す（別名のリンクや別のファイルは消さない）
///   ]
///   引数: [
///     path: 作品のパス
///     _target: 使わない（Windowsでは開いたファイルから同一性を取る）
///   ]
///   戻り値: [成功時は単位値、フォルダを読めない・消せない場合は実行失敗]
///   補足: [開けない・同一性を取れない場合は何も消さずに続ける（安全側）。削除の前に候補のハンドルを閉じる]
/// }
#[cfg(windows)]
pub(super) fn remove_interrupted_temporaries(
    path: &Path,
    _target: &fs::Metadata,
) -> Result<(), CliError> {
    use std::fs::File;
    let Ok(target_file) = File::open(path) else {
        return Ok(());
    };
    let Ok(target_info) = winapi_util::file::information(&target_file) else {
        return Ok(());
    };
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
        // シンボリックリンクやフォルダは片付けの対象にしない（別名のリンクを消さないため）。
        if !metadata.is_file() || metadata.file_type().is_symlink() {
            continue;
        }
        let Ok(candidate_file) = File::open(&candidate) else {
            continue;
        };
        let Ok(candidate_info) = winapi_util::file::information(&candidate_file) else {
            continue;
        };
        let same_file = candidate_info.volume_serial_number() == target_info.volume_serial_number()
            && candidate_info.file_index() == target_info.file_index();
        // 削除する前にハンドルを閉じる（Windowsでは開いたままだと消せない）。
        drop(candidate_file);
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
///   責務: [remove_interrupted_temporaries: 一時名のリンクの片付けは、UnixとWindows以外では行わない（安全側に残す）]
///   処理: [
///     1: 何もせず成功を返す
///   ]
///   引数: [
///     _path: 使わない
///     _target: 使わない
///   ]
///   戻り値: [常に成功]
/// }
#[cfg(not(any(unix, windows)))]
pub(super) fn remove_interrupted_temporaries(
    _path: &Path,
    _target: &fs::Metadata,
) -> Result<(), CliError> {
    Ok(())
}

#[cfg(all(test, any(unix, windows)))]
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
