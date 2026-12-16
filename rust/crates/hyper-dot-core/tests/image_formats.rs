use hyper_dot_core::DEFAULT_JPEG_QUALITY;
use hyper_dot_core::image_codec_error::ImageCodecError;
use hyper_dot_core::image_import::decode_raster;
use hyper_dot_core::png_import::decode_png;
use hyper_dot_core::raster::{Color, Raster};
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::webp_codec::{DEFAULT_WEBP_QUALITY, decode_webp, is_webp};

/// {
///   責務: [build: 指定した式で各画素を決めたテスト用ラスタを作る]
///   処理: [
///     1: 解像度を作り、透明黒のラスタを確保する
///     2: 全画素に式の結果を書き込む
///   ]
///   引数: [
///     width: 幅
///     height: 高さ
///     color: 座標から色を決める式
///   ]
///   戻り値: [テスト用のラスタ、失敗ならテストを失敗させる]
/// }
fn build(width: u32, height: u32, color: impl Fn(u32, u32) -> Color) -> Raster {
    let mut raster = Raster::new(Resolution::new(width, height).unwrap()).unwrap();
    for y in 0..height {
        for x in 0..width {
            raster.paint(x, y, color(x, y));
        }
    }
    raster
}

/// {
///   責務: [pixels: ラスタの全画素を行優先の配列で読み出す]
///   処理: [
///     1: 各座標の色を順に読む
///   ]
///   引数: [
///     raster: 読み出すラスタ
///   ]
///   戻り値: [行優先のRGBA配列]
/// }
fn pixels(raster: &Raster) -> Vec<Color> {
    let resolution = raster.resolution();
    let mut out = Vec::new();
    for y in 0..resolution.height() {
        for x in 0..resolution.width() {
            out.push(raster.sample(x, y).unwrap());
        }
    }
    out
}

/// {
///   責務: [photo_like: 滑らかな色の変化を持つテスト画像の色を返す]
///   処理: [
///     1: 座標に応じて各成分をゆるやかに変える
///   ]
///   引数: [
///     x: 横座標
///     y: 縦座標
///   ]
///   戻り値: [不透明なRGBA色]
/// }
fn photo_like(x: u32, y: u32) -> Color {
    // 255を超えないよう値を抑え、急な段差のない滑らかな変化にする。
    [
        (x * 5 + y * 2) as u8,
        (x * 3 + y * 5 + 40) as u8,
        (200 - x * 4) as u8,
        255,
    ]
}

/// {
///   責務: [patch_bmp_size: BMPヘッダーの幅と高さを書き換え、復号前の上限検査を狙う]
///   処理: [
///     1: 幅と高さの位置（18・22バイト目）へ値を書く
///   ]
///   引数: [
///     bytes: 元のBMPのバイト列
///     width: 書き込む幅
///     height: 書き込む高さ
///   ]
///   戻り値: [書き換えたバイト列]
/// }
fn patch_bmp_size(mut bytes: Vec<u8>, width: i32, height: i32) -> Vec<u8> {
    bytes[18..22].copy_from_slice(&width.to_le_bytes());
    bytes[22..26].copy_from_slice(&height.to_le_bytes());
    bytes
}

/// {
///   責務: [bmp_round_trip_keeps_every_rgba_value: BMPの書き出しと復号で、透明度を含む全画素が一致することを確認する]
///   処理: [
///     1: 7x5の画素を書き出して復号する
///     2: 解像度と全画素を元と比べる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn bmp_round_trip_keeps_every_rgba_value() {
    let source = build(7, 5, |x, y| {
        [
            (x * 40) as u8,
            (y * 50) as u8,
            (x + y) as u8,
            (x * 36) as u8,
        ]
    });
    let bytes = source.to_bmp().unwrap();
    assert_eq!(&bytes[..2], b"BM");
    let decoded = decode_raster(&bytes).unwrap();
    assert_eq!(decoded.resolution(), source.resolution());
    assert_eq!(pixels(&decoded), pixels(&source));
}

/// {
///   責務: [gif_round_trip_is_exact_for_a_palette_image: GIFの書き出しと復号で、256色以下・完全透明と不透明だけの画像が一致することを確認する]
///   処理: [
///     1: パレット画像を書き出して復号する
///     2: 解像度と全画素を元と比べる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn gif_round_trip_is_exact_for_a_palette_image() {
    let source = build(6, 4, |x, y| match (x + y) % 3 {
        0 => [0, 0, 0, 0],
        1 => [200, 30, 30, 255],
        _ => [(x * 40) as u8, (y * 60) as u8, 90, 255],
    });
    let bytes = source.to_gif().unwrap();
    assert_eq!(&bytes[..6], b"GIF89a");
    let decoded = decode_raster(&bytes).unwrap();
    assert_eq!(decoded.resolution(), source.resolution());
    assert_eq!(pixels(&decoded), pixels(&source));
}

/// {
///   責務: [gif_rejects_more_than_256_colors_and_semi_transparency: GIFで表せない画像（257色以上、半透明）が書き出し時に拒否されることを確認する]
///   処理: [
///     1: 257色の画像を書き出そうとする
///     2: 半透明の画素を含む画像を書き出そうとする
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn gif_rejects_more_than_256_colors_and_semi_transparency() {
    let many = build(17, 16, |x, y| [(x * 15) as u8, (y * 15) as u8, 7, 255]);
    assert_eq!(many.to_gif(), Err(ImageCodecError::PaletteLimitExceeded));
    let semi = build(2, 2, |x, _| [10, 20, 30, if x == 0 { 128 } else { 255 }]);
    assert_eq!(semi.to_gif(), Err(ImageCodecError::PaletteLimitExceeded));
}

/// {
///   責務: [gif_decodes_only_the_first_frame: 複数フレームのGIFを復号すると先頭の1フレームだけになることを確認する]
///   処理: [
///     1: 2フレームのGIFを手組みする
///     2: 復号結果が先頭フレームの色になることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn gif_decodes_only_the_first_frame() {
    let mut output = Vec::new();
    {
        let palette = [255, 0, 0, 0, 0, 255];
        let mut encoder = gif::Encoder::new(&mut output, 2, 1, &palette).unwrap();
        let first = gif::Frame {
            width: 2,
            height: 1,
            buffer: std::borrow::Cow::Owned(vec![0, 0]),
            ..gif::Frame::default()
        };
        let second = gif::Frame {
            width: 2,
            height: 1,
            buffer: std::borrow::Cow::Owned(vec![1, 1]),
            ..gif::Frame::default()
        };
        encoder.write_frame(&first).unwrap();
        encoder.write_frame(&second).unwrap();
    }
    let decoded = decode_raster(&output).unwrap();
    assert_eq!(pixels(&decoded), vec![[255, 0, 0, 255]; 2]);
}

/// {
///   責務: [jpeg_round_trip_stays_within_tolerance: JPEGの書き出しと復号で、品質95の誤差が許容範囲（各成分6以内）に収まることを確認する]
///   処理: [
///     1: 滑らかな画像を品質95で書き出して復号する
///     2: 各成分の差の最大値を6以下と比べる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn jpeg_round_trip_stays_within_tolerance() {
    let source = build(32, 24, photo_like);
    let bytes = source.to_jpeg(95).unwrap();
    assert_eq!(&bytes[..2], &[0xFF, 0xD8]);
    let decoded = decode_raster(&bytes).unwrap();
    assert_eq!(decoded.resolution(), source.resolution());
    // JPEGは損失がある。品質95で、各成分の差は最大でも6以内に収まることを確認する。
    let worst = pixels(&source)
        .iter()
        .zip(pixels(&decoded))
        .flat_map(|(a, b)| (0..3).map(move |i| (i32::from(a[i]) - i32::from(b[i])).abs()))
        .max()
        .unwrap();
    assert!(worst <= 6, "largest channel difference was {worst}");
    assert!(pixels(&decoded).iter().all(|pixel| pixel[3] == 255));
}

/// {
///   責務: [jpeg_composites_transparent_parts_onto_white: JPEG書き出しで透明部分が白、半透明部分が白との合成になることを確認する]
///   処理: [
///     1: 完全透明と半透明の黒の画素を書き出して復号する
///     2: 完全透明が白に近く、半透明が中間の明るさになることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn jpeg_composites_transparent_parts_onto_white() {
    let source = build(
        2,
        1,
        |x, _| if x == 0 { [0, 0, 0, 0] } else { [0, 0, 0, 128] },
    );
    let decoded = decode_raster(&source.to_jpeg(100).unwrap()).unwrap();
    let [transparent, half] = [pixels(&decoded)[0], pixels(&decoded)[1]];
    // 完全透明は白、半透明の黒（alpha 128）は約半分の明るさになる。JPEGの誤差を見込む。
    assert!(transparent[..3].iter().all(|value| *value >= 250));
    assert!(half[..3].iter().all(|value| (120..=136).contains(value)));
}

/// {
///   責務: [jpeg_default_quality_and_invalid_quality: JPEGの既定品質が使えることと、範囲外の品質が拒否されることを確認する]
///   処理: [
///     1: 既定の品質で書き出せることを確認する
///     2: 品質0と101が InvalidQuality になることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn jpeg_default_quality_and_invalid_quality() {
    let source = build(4, 4, photo_like);
    assert!(source.to_jpeg(DEFAULT_JPEG_QUALITY).is_ok());
    assert_eq!(source.to_jpeg(0), Err(ImageCodecError::InvalidQuality(0)));
    assert_eq!(
        source.to_jpeg(101),
        Err(ImageCodecError::InvalidQuality(101))
    );
}

/// {
///   責務: [unsupported_inputs_are_classified: PNG・空・文字列などの非対応入力がUnsupportedFormatになることを確認する]
///   処理: [
///     1: PNGの署名付きデータを復号する
///     2: 空と文字列の入力を復号する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn unsupported_inputs_are_classified() {
    let png = build(2, 2, |_, _| [1, 2, 3, 255]).to_png().unwrap();
    assert_eq!(decode_raster(&png), Err(ImageCodecError::UnsupportedFormat));
    assert_eq!(decode_raster(&[]), Err(ImageCodecError::UnsupportedFormat));
    assert_eq!(
        decode_raster(b"plain text, not an image"),
        Err(ImageCodecError::UnsupportedFormat)
    );
}

/// {
///   責務: [truncated_and_corrupt_inputs_fail_without_panicking: 途中で切れた画像や壊れた画像が、パニックせずエラーになることを確認する]
///   処理: [
///     1: BMP・JPEG・GIFを半分や先頭だけに切って復号する
///     2: BMPの末尾を1バイト欠いて復号する
///     3: 壊れたGIFとBMPのヘッダーを復号する
///   ]
///   引数: []
///   戻り値: [なし、エラーでなければテストを失敗させる]
/// }
#[test]
fn truncated_and_corrupt_inputs_fail_without_panicking() {
    let bmp = build(8, 8, photo_like).to_bmp().unwrap();
    let jpeg = build(8, 8, photo_like).to_jpeg(80).unwrap();
    let gif = build(8, 8, |x, _| {
        if x % 2 == 0 {
            [9, 9, 9, 255]
        } else {
            [0, 0, 0, 0]
        }
    })
    .to_gif()
    .unwrap();
    for bytes in [&bmp, &jpeg, &gif] {
        assert!(decode_raster(&bytes[..1]).is_err());
        assert!(decode_raster(&bytes[..bytes.len() / 2]).is_err());
    }
    // BMPは末尾を1バイト欠くだけでも失敗する。JPEGとGIFは終端マーカーの欠落を許す（画素は揃っている）ため、この検査から外す。
    assert!(decode_raster(&bmp[..bmp.len() - 1]).is_err());
    let mut garbage_gif = gif.clone();
    for byte in garbage_gif.iter_mut().skip(13) {
        *byte = 0xFF;
    }
    assert!(decode_raster(&garbage_gif).is_err());
    assert!(decode_raster(b"BM\x00\x00").is_err());
}

/// {
///   責務: [oversized_headers_are_refused_before_decoding: 上限を超える寸法のヘッダーが、画素を復号する前に拒否されることを確認する]
///   処理: [
///     1: 幅8193のBMPヘッダーを復号する（DimensionLimitExceeded）
///     2: 8192×8192のBMPヘッダーを復号する（PixelBudgetExceeded）
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn oversized_headers_are_refused_before_decoding() {
    let bmp = build(2, 2, photo_like).to_bmp().unwrap();
    // 幅が上限8192を超える。画素データが無くても、ヘッダーの検査で失敗する。
    let too_wide = patch_bmp_size(bmp.clone(), 8193, 1);
    assert_eq!(
        decode_raster(&too_wide),
        Err(ImageCodecError::DimensionLimitExceeded {
            width: 8193,
            height: 1
        })
    );
    // 辺は上限内だが、画素数が33177600を超える（8192×8192）。
    let too_many = patch_bmp_size(bmp, 8192, 8192);
    assert_eq!(
        decode_raster(&too_many),
        Err(ImageCodecError::PixelBudgetExceeded)
    );
}

/// {
///   責務: [raster_limits_are_the_import_limits: 取込の辺の上限（8192）ちょうどの画像は受け入れられることを確認する]
///   処理: [
///     1: 幅8192・高さ1のBMPを復号する
///   ]
///   引数: []
///   戻り値: [なし、失敗ならテストを失敗させる]
/// }
#[test]
fn raster_limits_are_the_import_limits() {
    let max_side = build(8192, 1, |_, _| [1, 1, 1, 255]).to_bmp().unwrap();
    assert!(decode_raster(&max_side).is_ok());
}

/// {
///   責務: [eight_k_bmp_header_passes_the_import_limits: 8K（7680×4320）のBMPヘッダーが寸法の検査を通り、上限で拒否されないことを確認する]
///   処理: [
///     1: 2×2のBMPのヘッダーを7680×4320に書き換えて復号する（画素データは作らない）
///     2: 寸法の上限（辺・総画素数）で拒否されていないことを確かめる
///   ]
///   引数: []
///   戻り値: [なし、上限で拒否されたらテストを失敗させる]
/// }
#[test]
fn eight_k_bmp_header_passes_the_import_limits() {
    let bmp = build(2, 2, photo_like).to_bmp().unwrap();
    // 画素データは無いので復号は失敗するが、失敗の理由が寸法の上限でないことを確かめる。
    let eight_k = patch_bmp_size(bmp, 7680, 4320);
    let result = decode_raster(&eight_k);
    assert!(
        !matches!(
            result,
            Err(ImageCodecError::DimensionLimitExceeded { .. })
                | Err(ImageCodecError::PixelBudgetExceeded)
        ),
        "8K header was refused by a limit: {result:?}"
    );
}

/// {
///   責務: [solid_eight_k: 全面が同じ色の7680×4320のテスト用ラスタを作る]
///   処理: [
///     1: 8K UHDの解像度で透明のラスタを確保する
///     2: 全画素を同じ色で塗る（単色なので符号化は軽い）
///   ]
///   引数: [
///     color: 全画素の色
///   ]
///   戻り値: [8Kのラスタ、失敗ならテストを失敗させる]
/// }
fn solid_eight_k(color: Color) -> Raster {
    let mut raster = Raster::new(Resolution::new(7680, 4320).unwrap()).unwrap();
    for y in 0..4320 {
        for x in 0..7680 {
            raster.paint(x, y, color);
        }
    }
    raster
}

/// {
///   責務: [assert_eight_k_size: 復号したラスタの寸法が8K（7680×4320）であることを確認する]
///   処理: [
///     1: 復号結果の解像度を7680×4320と比べる
///   ]
///   引数: [
///     decoded: 復号したラスタ
///   ]
///   戻り値: [なし、寸法が違えばテストを失敗させる]
/// }
fn assert_eight_k_size(decoded: &Raster) {
    assert_eq!(decoded.resolution(), Resolution::new(7680, 4320).unwrap());
}

/// {
///   責務: [eight_k_png_export_keeps_dimensions: 8KのPNGの書き出しと復号で寸法と画素が保たれることを確認する]
///   処理: [
///     1: 単色の8K画像をPNGに書き出す
///     2: 復号して寸法と四隅の画素を確かめる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn eight_k_png_export_keeps_dimensions() {
    let color = [40, 120, 200, 255];
    let bytes = solid_eight_k(color).to_png().unwrap();
    assert_eq!(
        &bytes[..8],
        &[0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A]
    );
    let decoded = decode_png(&bytes).unwrap();
    assert_eight_k_size(&decoded);
    assert_eq!(decoded.sample(0, 0).unwrap(), color);
    assert_eq!(decoded.sample(7679, 4319).unwrap(), color);
}

/// {
///   責務: [eight_k_bmp_export_keeps_dimensions: 8KのBMPの書き出しと復号で寸法と画素が保たれることを確認する]
///   処理: [
///     1: 単色の8K画像をBMPに書き出す
///     2: 復号して寸法と四隅の画素を確かめる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn eight_k_bmp_export_keeps_dimensions() {
    let color = [40, 120, 200, 128];
    let bytes = solid_eight_k(color).to_bmp().unwrap();
    assert_eq!(&bytes[..2], b"BM");
    let decoded = decode_raster(&bytes).unwrap();
    assert_eight_k_size(&decoded);
    assert_eq!(decoded.sample(0, 0).unwrap(), color);
    assert_eq!(decoded.sample(7679, 4319).unwrap(), color);
}

/// {
///   責務: [eight_k_jpeg_export_keeps_dimensions: 8KのJPEGの書き出しと復号で寸法が保たれることを確認する]
///   処理: [
///     1: 単色の8K画像を既定品質でJPEGに書き出す
///     2: 復号して寸法を確かめる（非可逆のため色は確かめない）
///   ]
///   引数: []
///   戻り値: [なし、寸法が違えばテストを失敗させる]
/// }
#[test]
fn eight_k_jpeg_export_keeps_dimensions() {
    let bytes = solid_eight_k([40, 120, 200, 255])
        .to_jpeg(DEFAULT_JPEG_QUALITY)
        .unwrap();
    assert_eq!(&bytes[..2], &[0xFF, 0xD8]);
    let decoded = decode_raster(&bytes).unwrap();
    assert_eight_k_size(&decoded);
}

/// {
///   責務: [eight_k_gif_export_keeps_dimensions: 8KのGIFの書き出しと復号で寸法と画素が保たれることを確認する]
///   処理: [
///     1: 単色（256色以内）の8K画像をGIFに書き出す
///     2: 復号して寸法と四隅の画素を確かめる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn eight_k_gif_export_keeps_dimensions() {
    let color = [40, 120, 200, 255];
    let bytes = solid_eight_k(color).to_gif().unwrap();
    assert_eq!(&bytes[..6], b"GIF89a");
    let decoded = decode_raster(&bytes).unwrap();
    assert_eight_k_size(&decoded);
    assert_eq!(decoded.sample(0, 0).unwrap(), color);
    assert_eq!(decoded.sample(7679, 4319).unwrap(), color);
}

/// {
///   責務: [eight_k_webp_export_keeps_dimensions: 8KのWebPの可逆・非可逆の書き出しと復号で寸法が保たれることを確認する]
///   処理: [
///     1: 単色の8K画像を可逆WebPに書き出し、復号して寸法と四隅の画素を確かめる
///     2: 同じ画像を既定品質の非可逆WebPに書き出し、復号して寸法を確かめる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn eight_k_webp_export_keeps_dimensions() {
    let color = [40, 120, 200, 255];
    let source = solid_eight_k(color);

    let lossless = source.to_webp_lossless().unwrap();
    assert!(is_webp(&lossless));
    let decoded = decode_webp(&lossless).unwrap();
    assert_eight_k_size(&decoded);
    assert_eq!(decoded.sample(0, 0).unwrap(), color);
    assert_eq!(decoded.sample(7679, 4319).unwrap(), color);

    let lossy = source.to_webp_lossy(DEFAULT_WEBP_QUALITY).unwrap();
    assert!(is_webp(&lossy));
    assert_eight_k_size(&decode_webp(&lossy).unwrap());
}
