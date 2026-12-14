//! WebPの符号化・復号の契約テスト（可逆の完全一致、非可逆の誤差、壊れた入力、上限）。

use hyper_dot_core::image_codec_error::ImageCodecError;
use hyper_dot_core::raster::{Color, Raster};
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::webp_codec::{decode_webp, is_webp};

/// {
///   責務: [sample: 決定的な擬似乱数で作った、アルファを含む作例のラスタを返す]
///   処理: [
///     1: 線形合同法で各画素のRGBAを作る
///     2: 画素ごとにアルファを0・128・255のいずれかにする
///   ]
///   引数: [
///     width: 幅
///     height: 高さ
///     smooth: 真なら隣り合う画素が滑らかに変わる絵にする
///   ]
///   戻り値: [ラスタ]
/// }
fn sample(width: u32, height: u32, smooth: bool) -> Raster {
    let mut state: u32 = 12345;
    let mut raster = Raster::new(Resolution::new(width, height).unwrap()).unwrap();
    for y in 0..height {
        for x in 0..width {
            state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
            let noise = (state >> 24) as u8;
            let alpha = [0u8, 128, 255][((state >> 16) % 3) as usize];
            if smooth {
                let alpha = if x < width / 3 { 0 } else { 255 };
                raster.paint(
                    x,
                    y,
                    [
                        (x * 255 / width) as u8,
                        (y * 255 / height) as u8,
                        ((x + y) * 255 / (width + height)) as u8,
                        alpha,
                    ],
                );
            } else {
                raster.paint(
                    x,
                    y,
                    [noise, noise.wrapping_mul(3), noise.wrapping_add(90), alpha],
                );
            }
        }
    }
    raster
}

/// {
///   責務: [pixels: ラスタの全画素を行優先の配列で読み出す]
///   処理: [
///     1: 全座標をsampleで読む
///   ]
///   引数: [
///     raster: 読み出すラスタ
///   ]
///   戻り値: [画素の配列]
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
///   責務: [lossless_roundtrip_is_exact: 可逆の書き出しと読込で、アルファを含め画素が完全一致することを検証する]
///   処理: [
///     1: 作例を可逆で書き出して復号し、全画素を比べる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn lossless_roundtrip_is_exact() {
    let raster = sample(13, 9, false);
    let bytes = raster.to_webp_lossless().unwrap();
    assert!(is_webp(&bytes));
    let decoded = decode_webp(&bytes).unwrap();
    assert_eq!(decoded.resolution(), raster.resolution());
    assert_eq!(pixels(&decoded), pixels(&raster));
}

/// {
///   責務: [lossy_roundtrip_is_close_and_keeps_alpha: 非可逆の誤差が許容範囲で、アルファが保たれることを検証する]
///   処理: [
///     1: 滑らかな絵を品質95で書き出して復号する
///     2: 不透明な画素のRGBの差が小さいこと、アルファが完全一致することを確かめる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn lossy_roundtrip_is_close_and_keeps_alpha() {
    let raster = sample(64, 48, true);
    let bytes = raster.to_webp_lossy(95).unwrap();
    let decoded = decode_webp(&bytes).unwrap();
    assert_eq!(decoded.resolution(), raster.resolution());
    let mut worst = 0u8;
    for (a, b) in pixels(&raster).iter().zip(pixels(&decoded)) {
        assert_eq!(a[3], b[3], "alpha must be kept");
        if a[3] == 255 {
            for c in 0..3 {
                worst = worst.max(a[c].abs_diff(b[c]));
            }
        }
    }
    assert!(worst <= 24, "lossy color error too large: {worst}");
}

/// {
///   責務: [lossy_quality_range_is_checked: 非可逆の品質が1から100以外ならエラーになることを検証する]
///   処理: [
///     1: 0と101を渡してInvalidQualityを確認し、1と100は成功を確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn lossy_quality_range_is_checked() {
    let raster = sample(8, 8, true);
    assert_eq!(
        raster.to_webp_lossy(0).unwrap_err(),
        ImageCodecError::InvalidQuality(0)
    );
    assert_eq!(
        raster.to_webp_lossy(101).unwrap_err(),
        ImageCodecError::InvalidQuality(101)
    );
    assert!(raster.to_webp_lossy(1).is_ok());
    assert!(raster.to_webp_lossy(100).is_ok());
}

/// {
///   責務: [non_webp_is_unsupported: WebPでない入力がUnsupportedFormatになることを検証する]
///   処理: [
///     1: 空・PNG署名・短い入力を渡す
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn non_webp_is_unsupported() {
    for input in [&b""[..], b"\x89PNG\r\n\x1a\n", b"RIFF"] {
        assert_eq!(
            decode_webp(input).unwrap_err(),
            ImageCodecError::UnsupportedFormat
        );
    }
}

/// {
///   責務: [corrupt_inputs_never_panic: 切り詰めと1バイト変更の多数試行でパニックせずエラーか成功で終わることを検証する]
///   処理: [
///     1: 可逆・非可逆の両方で、全長未満の切り詰めがエラーになることを確かめる
///     2: ランダムな位置・値の1バイト変更を多数試す（パニックしないこと）
///   ]
///   引数: []
///   戻り値: [なし、パニックすればテストを失敗させる]
/// }
#[test]
fn corrupt_inputs_never_panic() {
    let raster = sample(16, 12, false);
    let lossy = sample(16, 12, true);
    let files = [
        raster.to_webp_lossless().unwrap(),
        lossy.to_webp_lossy(80).unwrap(),
        raster.to_webp_lossy(50).unwrap(),
    ];
    let mut state: u64 = 99;
    for bytes in &files {
        for length in 0..bytes.len() {
            assert!(
                decode_webp(&bytes[..length]).is_err(),
                "truncated to {length} must fail"
            );
        }
        for _ in 0..3000 {
            state = state
                .wrapping_mul(6_364_136_223_846_793_005)
                .wrapping_add(1_442_695_040_888_963_407);
            let position = (state >> 33) as usize % bytes.len();
            let value = (state >> 20) as u8;
            let mut copy = bytes.clone();
            copy[position] = value;
            let _ = decode_webp(&copy);
        }
    }
}

/// {
///   責務: [oversized_header_is_rejected_before_decoding: 上限超えの寸法がヘッダーだけでエラーになることを検証する]
///   処理: [
///     1: 幅8193・高さ1のVP8Lヘッダーだけの入力を作る
///     2: 辺の上限エラーを確認する
///     3: 8192x8192（総画素数超過）のヘッダーでも画素数エラーを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn oversized_header_is_rejected_before_decoding() {
    /// {
    ///   責務: [header: 寸法だけを持つ最小のVP8L WebPを作る]
    ///   処理: [
    ///     1: 署名と14bitずつの幅・高さを並べ、RIFFで包む
    ///   ]
    ///   引数: [
    ///     width: 幅
    ///     height: 高さ
    ///   ]
    ///   戻り値: [バイト列]
    /// }
    fn header(width: u32, height: u32) -> Vec<u8> {
        let bits: u32 = (width - 1) | ((height - 1) << 14);
        let mut payload = vec![0x2f];
        payload.extend_from_slice(&bits.to_le_bytes());
        payload.push(0);
        let mut bytes = b"RIFF".to_vec();
        bytes.extend_from_slice(&(4 + 8 + payload.len() as u32).to_le_bytes());
        bytes.extend_from_slice(b"WEBPVP8L");
        bytes.extend_from_slice(&(payload.len() as u32).to_le_bytes());
        bytes.extend_from_slice(&payload);
        bytes
    }
    assert_eq!(
        decode_webp(&header(8193, 1)).unwrap_err(),
        ImageCodecError::DimensionLimitExceeded {
            width: 8193,
            height: 1
        }
    );
    assert_eq!(
        decode_webp(&header(8192, 8192)).unwrap_err(),
        ImageCodecError::PixelBudgetExceeded
    );
}
