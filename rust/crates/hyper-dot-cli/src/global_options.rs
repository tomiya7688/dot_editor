//! Options accepted before or after any command: `-p`, `--json`, `--dry-run`, help and version.

use hyper_dot_core::canvas_limits::{CanvasLimits, MAX_MAX_MEMORY_MIB, MIN_MAX_MEMORY_MIB};

use crate::cli_error::CliError;

/// {
///   責務: [GlobalOptions: すべてのコマンドに共通するオプションを保持する]
///   フィールド: [
///     project: 対象のプロジェクトファイルのパス
///     json: 標準出力をJSONだけにするか
///     dry_run: 保存せずに結果だけを評価するか
///     help: ヘルプを表示するか
///     version: バージョンを表示するか
///     if_revision: 保存の前提とするrevision（sha256:付き）。違えば競合として失敗する
///     lock_timeout_ms: 作品のロックを待つ最長時間（ミリ秒）
///     commands_json: コマンド表をJSONで表示するか（他の引数とは併用できない）,
///     max_memory: この1回の実行だけ使う合計画素数の上限（--max-memory-mib。未指定ならNone）
///   ]
/// }
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct GlobalOptions {
    pub project: Option<String>,
    pub json: bool,
    pub dry_run: bool,
    pub help: bool,
    pub version: bool,
    pub if_revision: Option<String>,
    pub lock_timeout_ms: u64,
    pub commands_json: bool,
    pub max_memory: Option<CanvasLimits>,
}

/// ロックを待つ既定の時間（ミリ秒）。
pub const DEFAULT_LOCK_TIMEOUT_MS: u64 = 5000;

/// ロックを待つ時間として指定できる上限（ミリ秒）。
const MAX_LOCK_TIMEOUT_MS: u64 = 60000;

impl Default for GlobalOptions {
    /// {
    ///   責務: [default: すべてのオプションが未指定の状態を作る]
    ///   処理: [
    ///     1: 真偽値を偽、値を空にし、ロック待ちを既定の時間にする
    ///   ]
    ///   引数: []
    ///   戻り値: [未指定の共通オプション]
    /// }
    fn default() -> Self {
        Self {
            project: None,
            json: false,
            dry_run: false,
            help: false,
            version: false,
            if_revision: None,
            lock_timeout_ms: DEFAULT_LOCK_TIMEOUT_MS,
            commands_json: false,
            max_memory: None,
        }
    }
}

impl GlobalOptions {
    /// {
    ///   責務: [extract: 引数の列から共通オプションを取り出し、残りを返す]
    ///   処理: [
    ///     1: 先頭から順に共通オプションを判定し、値を取るオプションは次の語を読む
    ///     2: 共通でない語は順序を保ったまま残りへ移す
    ///   ]
    ///   引数: [
    ///     arguments: プログラム名を除いたコマンド行の語
    ///   ]
    ///   戻り値: [共通オプションと残りの語、値の欠落や重複は使い方の誤り]
    /// }
    pub fn extract(arguments: &[String]) -> Result<(Self, Vec<String>), CliError> {
        let mut options = Self::default();
        let mut rest = Vec::new();
        let mut words = arguments.iter();
        while let Some(word) = words.next() {
            match word.as_str() {
                "--json" => options.json = true,
                "--dry-run" => options.dry_run = true,
                "--help" | "-h" => options.help = true,
                "--version" | "-V" => options.version = true,
                "--commands-json" => options.commands_json = true,
                "--project" | "-p" => {
                    let value = words
                        .next()
                        .ok_or_else(|| CliError::usage(format!("{word} needs a path")))?;
                    options.set_project(value.clone())?;
                }
                "--if-revision" => {
                    let value = words
                        .next()
                        .ok_or_else(|| CliError::usage(format!("{word} needs a revision")))?;
                    options.set_if_revision(value)?;
                }
                "--lock-timeout-ms" => {
                    let value = words
                        .next()
                        .ok_or_else(|| CliError::usage(format!("{word} needs milliseconds")))?;
                    options.set_lock_timeout(value)?;
                }
                "--max-memory-mib" => {
                    let value = words
                        .next()
                        .ok_or_else(|| CliError::usage(format!("{word} needs MiB")))?;
                    options.set_max_memory(value)?;
                }
                other => {
                    if let Some(value) = other.strip_prefix("--project=") {
                        options.set_project(value.to_owned())?;
                    } else if let Some(value) = other.strip_prefix("--if-revision=") {
                        options.set_if_revision(value)?;
                    } else if let Some(value) = other.strip_prefix("--lock-timeout-ms=") {
                        options.set_lock_timeout(value)?;
                    } else if let Some(value) = other.strip_prefix("--max-memory-mib=") {
                        options.set_max_memory(value)?;
                    } else {
                        rest.push(word.clone());
                    }
                }
            }
        }
        Ok((options, rest))
    }

    /// {
    ///   責務: [set_if_revision: 期待するrevisionを1回だけ設定する]
    ///   処理: [
    ///     1: 表記が「sha256:」+小文字16進64文字であることを確認する
    ///     2: 二重指定を拒否して保存する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     value: 指定された文字列
    ///   ]
    ///   戻り値: [成功時は単位値、不正な表記や二重指定は使い方の誤り]
    /// }
    fn set_if_revision(&mut self, value: &str) -> Result<(), CliError> {
        if !crate::sha256::is_revision(value) {
            return Err(CliError::usage(
                "--if-revision needs sha256: followed by 64 lowercase hex digits",
            ));
        }
        if self.if_revision.is_some() {
            return Err(CliError::usage("--if-revision was given more than once"));
        }
        self.if_revision = Some(value.to_owned());
        Ok(())
    }

    /// {
    ///   責務: [set_lock_timeout: ロックを待つ最長時間を設定する]
    ///   処理: [
    ///     1: 0以上の整数で上限以内であることを確認して保存する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     value: 指定された文字列
    ///   ]
    ///   戻り値: [成功時は単位値、範囲外や整数でない値は使い方の誤り]
    /// }
    fn set_lock_timeout(&mut self, value: &str) -> Result<(), CliError> {
        match value.parse::<u64>() {
            Ok(milliseconds) if milliseconds <= MAX_LOCK_TIMEOUT_MS => {
                self.lock_timeout_ms = milliseconds;
                Ok(())
            }
            _ => Err(CliError::usage(format!(
                "--lock-timeout-ms needs an integer from 0 to {MAX_LOCK_TIMEOUT_MS}"
            ))),
        }
    }

    /// {
    ///   責務: [set_max_memory: この1回の実行だけ使う合計画素数の上限を設定する]
    ///   処理: [
    ///     1: 整数として読み、128以上16384以下のMiBであることを確かめる
    ///     2: 二重指定を拒否して保存する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態,
    ///     value: 指定された文字列（MiB）
    ///   ]
    ///   戻り値: [成功時は単位値、範囲外・整数でない値・二重指定は使い方の誤り]
    /// }
    fn set_max_memory(&mut self, value: &str) -> Result<(), CliError> {
        let limits = value
            .parse::<u64>()
            .ok()
            .and_then(|mib| CanvasLimits::new(mib).ok())
            .ok_or_else(|| {
                CliError::usage(format!(
                    "--max-memory-mib needs an integer from {MIN_MAX_MEMORY_MIB} to {MAX_MAX_MEMORY_MIB}"
                ))
            })?;
        if self.max_memory.is_some() {
            return Err(CliError::usage("--max-memory-mib was given more than once"));
        }
        self.max_memory = Some(limits);
        Ok(())
    }

    /// {
    ///   責務: [set_project: プロジェクトのパスを1回だけ設定する]
    ///   処理: [
    ///     1: 空のパスと二重指定を拒否する
    ///     2: パスを保存する
    ///   ]
    ///   引数: [
    ///     self: 現在の値・状態
    ///     path: 指定されたパス
    ///   ]
    ///   戻り値: [成功時は単位値、不正な指定は使い方の誤り]
    /// }
    fn set_project(&mut self, path: String) -> Result<(), CliError> {
        if path.is_empty() {
            return Err(CliError::usage("--project needs a non-empty path"));
        }
        if self.project.is_some() {
            return Err(CliError::usage("--project was given more than once"));
        }
        self.project = Some(path);
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// {
    ///   責務: [words: テスト用に文字列の列を作る]
    ///   処理: [各語を所有する文字列にして並べる]
    ///   引数: [list: 語の配列]
    ///   戻り値: [所有する文字列の列]
    /// }
    fn words(list: &[&str]) -> Vec<String> {
        list.iter().map(|word| (*word).to_owned()).collect()
    }

    /// {
    ///   責務: [max_memory_accepts_both_forms_and_range_edges: 空白形式と=形式、範囲の両端を受理することを検証する]
    ///   処理: [128と16384を2つの形式で解析し、上限のMiB値と残りの語を確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn max_memory_accepts_both_forms_and_range_edges() {
        let (options, rest) =
            GlobalOptions::extract(&words(&["--max-memory-mib", "128", "project", "info"]))
                .expect("下限は通る");
        assert_eq!(
            options.max_memory.map(|limits| limits.max_memory_mib()),
            Some(128)
        );
        assert_eq!(rest, words(&["project", "info"]));
        let (options, _) =
            GlobalOptions::extract(&words(&["--max-memory-mib=16384"])).expect("上限は通る");
        assert_eq!(
            options.max_memory.map(|limits| limits.max_memory_mib()),
            Some(16_384)
        );
    }

    /// {
    ///   責務: [max_memory_rejects_bad_values: 範囲外・整数でない値・値の欠落・二重指定を使い方の誤り（終了値2）にすることを検証する]
    ///   処理: [不正な指定を順に解析し、すべて終了値2のエラーになることを確かめる]
    ///   引数: []
    ///   戻り値: [なし、受け入れてしまえばassertionで失敗する]
    /// }
    #[test]
    fn max_memory_rejects_bad_values() {
        let cases: [&[&str]; 7] = [
            &["--max-memory-mib", "127"],
            &["--max-memory-mib", "16385"],
            &["--max-memory-mib", "0"],
            &["--max-memory-mib", "4.5"],
            &["--max-memory-mib=abc"],
            &["--max-memory-mib"],
            &["--max-memory-mib", "256", "--max-memory-mib", "512"],
        ];
        for case in cases {
            let error = GlobalOptions::extract(&words(case)).expect_err("不正な指定は拒否する");
            assert_eq!(error.exit_code, 2, "{case:?}");
        }
    }
}
