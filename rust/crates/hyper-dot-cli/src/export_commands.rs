//! `export` commands: render the visible layers to a PNG, BMP, JPEG, GIF, or WebP file.

use std::path::{Path, PathBuf};

use hyper_dot_core::DEFAULT_JPEG_QUALITY;
use hyper_dot_core::dot_art_png::{DotArtError, DotArtMeta};
use hyper_dot_core::layered_canvas::LayeredCanvas;
use hyper_dot_core::raster::Raster;
use hyper_dot_core::webp_codec::DEFAULT_WEBP_QUALITY;
use serde_json::json;

use crate::cli_error::CliError;
use crate::command_input::resolution_of;
use crate::command_spec::ExportPlan;
use crate::document_summary::size;
use crate::parsed_command::{ParsedCommand, parse_unsigned};

/// {
///   責務: [render_png: 表示中のレイヤーを合成した画像の書き出し内容を作る]
///   処理: [
///     1: --outputの有無と、--sizeと--resolutionの同時指定を検査する
///     2: 自然な解像度・指定解像度の保持細部・正方形への拡大のいずれかで合成する
///     3: 出力先の拡張子に応じた形式のバイト列と結果の概要を書き出し計画にまとめる
///   ]
///   引数: [
///     command: 解析済みコマンド
///     document: 読み込み済みの作品
///   ]
///   戻り値: [書き出し計画、指定の誤りや描画予算超過は失敗]
/// }
pub fn render_png(
    command: &ParsedCommand,
    document: &LayeredCanvas,
) -> Result<ExportPlan, CliError> {
    let output = command
        .flag_values("--output")
        .ok_or_else(|| CliError::usage("export render needs --output PATH"))?;
    let (raster, mode) = match (
        command.flag_values("--size"),
        command.flag_values("--resolution"),
    ) {
        (Some(_), Some(_)) => {
            return Err(CliError::usage("choose --size or --resolution, not both"));
        }
        (Some(values), None) => {
            let side = resolution_of(
                parse_unsigned("--size", &values[0])?,
                parse_unsigned("--size", &values[0])?,
            )?;
            (document.composite_scaled(side)?, "scaled")
        }
        (None, Some(values)) => {
            let target = resolution_of(
                parse_unsigned("--resolution width", &values[0])?,
                parse_unsigned("--resolution height", &values[1])?,
            )?;
            (document.render_at(target)?, "resolution")
        }
        (None, None) => (document.composite()?, "native"),
    };
    let webp = webp_mode(command, &output[0])?;
    let bytes = encode_for(&output[0], &raster, webp)?;
    Ok(ExportPlan {
        path: PathBuf::from(&output[0]),
        result: json!({
            "output": output[0],
            "mode": mode,
            "size": size(raster.resolution()),
            "bytes": bytes.len(),
        }),
        bytes,
    })
}

/// {
///   責務: [encode_for: 出力先の拡張子に応じて合成結果をPNG・BMP・JPEG・GIF・WebPのいずれかへ符号化する]
///   処理: [
///     1: 拡張子を小文字にして判定する（.bmp・.jpg・.jpeg・.gif・.webp）
///     2: それ以外（.pngや拡張子なしを含む）はPNGにし、補助チャンクdtEdを付ける（色数が上限を超えるときは付けない）
///     3: JPEGは既定の品質で符号化する。WebPは指定に従い可逆または非可逆にする
///   ]
///   引数: [
///     path: 出力先のパス文字列
///     raster: 合成済みのラスタ
///     webp: WebPの方式（Noneは可逆、Some(品質)は非可逆）
///   ]
///   戻り値: [符号化したバイト列、符号化できなければCLIの失敗]
/// }
fn encode_for(path: &str, raster: &Raster, webp: Option<u8>) -> Result<Vec<u8>, CliError> {
    let extension = Path::new(path)
        .extension()
        .and_then(|extension| extension.to_str())
        .map(str::to_ascii_lowercase);
    Ok(match extension.as_deref() {
        Some("bmp") => raster.to_bmp()?,
        Some("jpg" | "jpeg") => raster.to_jpeg(DEFAULT_JPEG_QUALITY)?,
        Some("gif") => raster.to_gif()?,
        Some("webp") => match webp {
            Some(quality) => raster.to_webp_lossy(quality)?,
            None => raster.to_webp_lossless()?,
        },
        // 既定のPNGには完成絵形式のdtEdを付ける。色が多すぎる等で付けられなければ従来のPNGにする。
        _ => match raster.to_png_with_dot_art(&DotArtMeta::default()) {
            Ok(bytes) => bytes,
            Err(DotArtError::Raster(error)) => return Err(error.into()),
            Err(_) => raster.to_png()?,
        },
    })
}

/// {
///   責務: [webp_mode: --lossyと--qualityを検査し、WebPの符号化方式を決める]
///   処理: [
///     1: --qualityが--lossyなしなら使い方の誤りにする
///     2: --lossyか--qualityが.webp以外の出力先に付いていたら使い方の誤りにする
///     3: --qualityを整数として読み、1から100の範囲外は使い方の誤りにする（既定80）
///   ]
///   引数: [
///     command: 解析済みコマンド
///     path: 出力先のパス文字列
///   ]
///   戻り値: [None=可逆、Some(品質)=非可逆。誤りは使い方の失敗]
/// }
fn webp_mode(command: &ParsedCommand, path: &str) -> Result<Option<u8>, CliError> {
    let lossy = command.has_flag("--lossy");
    let quality = command.flag_values("--quality");
    if quality.is_some() && !lossy {
        return Err(CliError::usage("--quality can be used only with --lossy"));
    }
    if !lossy {
        return Ok(None);
    }
    let is_webp = Path::new(path)
        .extension()
        .and_then(|extension| extension.to_str())
        .is_some_and(|extension| extension.eq_ignore_ascii_case("webp"));
    if !is_webp {
        return Err(CliError::usage(
            "--lossy and --quality apply only to a .webp output",
        ));
    }
    let Some(values) = quality else {
        return Ok(Some(DEFAULT_WEBP_QUALITY));
    };
    let number = parse_unsigned("--quality", &values[0])?;
    match u8::try_from(number) {
        Ok(value) if (1..=100).contains(&value) => Ok(Some(value)),
        _ => Err(CliError::usage("--quality must be 1 to 100")),
    }
}
