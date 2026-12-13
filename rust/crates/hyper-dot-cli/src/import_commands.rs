//! `import` commands: add a PNG, WebP, BMP, JPEG, or GIF image fitted to the canvas as a new normal layer.

use std::fs::File;
use std::io::Read;
use std::path::Path;

use hyper_dot_core::image_fit::add_image_layer;
use hyper_dot_core::image_import::decode_raster;
use hyper_dot_core::layered_canvas::LayeredCanvas;
use hyper_dot_core::png_import::{MAX_PNG_FILE_BYTES, PngImportError, decode_png};
use hyper_dot_core::raster::Raster;
use hyper_dot_core::webp_codec::{decode_webp, is_webp};
use serde_json::json;

use crate::cli_error::CliError;
use crate::command_spec::EditResult;
use crate::document_summary::{layer_list, size};
use crate::parsed_command::ParsedCommand;
use crate::project_file::io_failure;

/// {
///   責務: [read_image_file: 画像ファイルを大きさの上限つきで読む]
///   処理: [
///     1: 通常のファイルであることと、読む前の大きさが上限以下であることを確認する
///     2: 上限+1バイトまでだけ読み、増えていた場合も上限超えにする
///   ]
///   引数: [
///     path: 画像ファイルのパス
///   ]
///   戻り値: [生バイト列、読めなければio_error・file_not_found、上限超えはresource_limit]
/// }
fn read_image_file(path: &Path) -> Result<Vec<u8>, CliError> {
    let too_large = || {
        CliError::failure(
            "resource_limit",
            format!(
                "{} exceeds the image file limit of {MAX_PNG_FILE_BYTES} bytes",
                path.display()
            ),
        )
    };
    let mut file = File::open(path).map_err(|error| io_failure("read", path, &error))?;
    let metadata = file
        .metadata()
        .map_err(|error| io_failure("read", path, &error))?;
    if !metadata.is_file() {
        return Err(CliError::failure(
            "invalid_image",
            format!("{} is not a regular file", path.display()),
        ));
    }
    if metadata.len() > MAX_PNG_FILE_BYTES as u64 {
        return Err(too_large());
    }
    let mut bytes = Vec::new();
    file.by_ref()
        .take(MAX_PNG_FILE_BYTES as u64 + 1)
        .read_to_end(&mut bytes)
        .map_err(|error| io_failure("read", path, &error))?;
    if bytes.len() > MAX_PNG_FILE_BYTES {
        return Err(too_large());
    }
    Ok(bytes)
}

/// {
///   責務: [png_failure: PNG復号の失敗をCLIの種別へ対応づける]
///   処理: [
///     1: PNGでない（署名の不一致）と非対応の形式はunsupported_imageにする
///     2: 上限超えはresource_limitにする
///     3: それ以外の壊れた入力はinvalid_imageにする
///   ]
///   引数: [
///     error: 復号器の失敗
///   ]
///   戻り値: [CLIの実行失敗]
/// }
fn png_failure(error: PngImportError) -> CliError {
    let code = match error {
        PngImportError::Signature | PngImportError::Unsupported => "unsupported_image",
        PngImportError::LimitExceeded(_) => "resource_limit",
        _ => "invalid_image",
    };
    CliError::failure(code, error.to_string())
}

/// {
///   責務: [is_raster_signature: BMP・JPEG・GIFのいずれかの先頭署名か判定する]
///   処理: [
///     1: "BM"、FF D8 FF、"GIF87a"、"GIF89a"のどれかで始まるか確かめる（WebPのRIFFやPNGの署名とは衝突しない）
///   ]
///   引数: [
///     bytes: 画像ファイルの全バイト列
///   ]
///   戻り値: [該当すればtrue]
/// }
fn is_raster_signature(bytes: &[u8]) -> bool {
    bytes.starts_with(b"BM")
        || bytes.starts_with(&[0xFF, 0xD8, 0xFF])
        || bytes.starts_with(b"GIF87a")
        || bytes.starts_with(b"GIF89a")
}

/// {
///   責務: [decode_image: 先頭の署名でWebP・BMP/JPEG/GIF・PNGを選んで復号する]
///   処理: [
///     1: RIFF...WEBPならWebP復号器を使い、失敗は種別に応じたCLIの失敗にする
///     2: BMP・JPEG・GIFの署名ならdecode_rasterで復号する（GIFは先頭1フレーム）
///     3: それ以外はPNG復号器を使う（PNGでなければunsupported_image）
///   ]
///   引数: [
///     bytes: 画像ファイルの全バイト列
///   ]
///   戻り値: [RGBAラスタ、失敗はCLIの失敗]
/// }
fn decode_image(bytes: &[u8]) -> Result<Raster, CliError> {
    if is_webp(bytes) {
        return Ok(decode_webp(bytes)?);
    }
    if is_raster_signature(bytes) {
        return Ok(decode_raster(bytes)?);
    }
    decode_png(bytes).map_err(png_failure)
}

/// {
///   責務: [import_image: PNG・WebP・BMP・JPEG・GIF画像をキャンバスへ合わせ、通常のレイヤーとして最上位へ追加する]
///   処理: [
///     1: --input（-i）の画像を大きさの上限つきで読み、先頭の署名でWebPならdecode_webp、BMP・JPEG・GIFならdecode_raster、それ以外はdecode_pngで復号する
///     2: キャンバスの解像度を保ち、縮小・中央配置（拡大なし）で合わせる
///     3: 既存のレイヤー・解像度・選択は変えず、画像を最上位の通常レイヤーとして追加する（失敗時は作品を変えない）
///   ]
///   引数: [
///     command: 解析済みコマンド
///     document: 変更する作品
///   ]
///   戻り値: [入力・元の大きさ・合わせた大きさ・レイヤー一覧を含む結果と変更あり]
/// }
pub fn import_image(command: &ParsedCommand, document: &mut LayeredCanvas) -> EditResult {
    let input = command
        .flag_values("--input")
        .ok_or_else(|| CliError::usage("import image needs --input PATH"))?;
    let bytes = read_image_file(Path::new(&input[0]))?;
    let image = decode_image(&bytes)?;
    let canvas = document.resolution();
    add_image_layer(document, &image)?;
    Ok((
        json!({
            "input": input[0],
            "source_size": size(image.resolution()),
            "size": size(canvas),
            "layers": layer_list(document),
            "changed": true,
        }),
        true,
    ))
}
