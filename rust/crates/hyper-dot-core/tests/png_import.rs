//! PNG復号器（png_import）の統合テスト。
//!
//! 参照PNGは tests/fixtures/png_import にあり、PythonとPillowの照合付きスクリプトで作った
//! （画素は元の値から計算した期待RGBAを `.rgba` に併置）。壊れた入力はテスト内で組み立てる。

use std::fs;
use std::path::PathBuf;

use hyper_dot_core::png_import::{
    MAX_PNG_DIMENSION, MAX_PNG_FILE_BYTES, MAX_PNG_PIXELS, PngImportError, PngLimit, decode_png,
};

const SIGNATURE: [u8; 8] = [0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A];

/// {
///   責務: [crc32: 検査用にCRC32を独立した実装（表引き）で求める]
///   処理: [1: 初回だけ256項目の表を作る 2: 表で畳み込む]
///   引数: [bytes: 対象]
///   戻り値: [CRC32値]
/// }
fn crc32(bytes: &[u8]) -> u32 {
    static TABLE: std::sync::OnceLock<[u32; 256]> = std::sync::OnceLock::new();
    let table = TABLE.get_or_init(|| {
        let mut table = [0u32; 256];
        for (index, slot) in table.iter_mut().enumerate() {
            let mut value = index as u32;
            for _ in 0..8 {
                value = if value & 1 == 1 {
                    0xEDB8_8320 ^ (value >> 1)
                } else {
                    value >> 1
                };
            }
            *slot = value;
        }
        table
    });
    let mut value = 0xFFFF_FFFFu32;
    for byte in bytes {
        value = table[((value ^ u32::from(*byte)) & 0xFF) as usize] ^ (value >> 8);
    }
    !value
}

/// {
///   責務: [adler32: 検査用にAdler-32を求める]
///   処理: [1: 素朴に加算して剰余を取る]
///   引数: [bytes: 対象]
///   戻り値: [検査和]
/// }
fn adler32(bytes: &[u8]) -> u32 {
    let (mut a, mut b) = (1u32, 0u32);
    for byte in bytes {
        a = (a + u32::from(*byte)) % 65_521;
        b = (b + a) % 65_521;
    }
    (b << 16) | a
}

/// {
///   責務: [chunk: チャンクをCRC付きで組み立てる]
///   処理: [1: 長さ・種別・データ・CRCを並べる]
///   引数: [kind: 種別 data: データ]
///   戻り値: [チャンクのバイト列]
/// }
fn chunk(kind: &[u8; 4], data: &[u8]) -> Vec<u8> {
    let mut out = (data.len() as u32).to_be_bytes().to_vec();
    out.extend_from_slice(kind);
    out.extend_from_slice(data);
    let mut body = kind.to_vec();
    body.extend_from_slice(data);
    out.extend_from_slice(&crc32(&body).to_be_bytes());
    out
}

/// {
///   責務: [zlib_stored: ストアドブロックだけのzlib列を作る]
///   処理: [1: ヘッダ、65535バイト以下のブロック、Adler-32を並べる]
///   引数: [raw: 生データ]
///   戻り値: [zlib列]
/// }
fn zlib_stored(raw: &[u8]) -> Vec<u8> {
    let mut out = vec![0x78, 0x01];
    let blocks: Vec<&[u8]> = if raw.is_empty() {
        vec![raw]
    } else {
        raw.chunks(65_535).collect()
    };
    for (index, block) in blocks.iter().enumerate() {
        out.push(u8::from(index + 1 == blocks.len()));
        out.extend_from_slice(&(block.len() as u16).to_le_bytes());
        out.extend_from_slice(&(!(block.len() as u16)).to_le_bytes());
        out.extend_from_slice(block);
    }
    out.extend_from_slice(&adler32(raw).to_be_bytes());
    out
}

/// {
///   責務: [ihdr: IHDRのデータを作る]
///   処理: [1: 寸法と5つの1バイト項目を並べる]
///   引数: [width: 幅 height: 高さ depth: 深度 color: 色種別 interlace: 走査方式]
///   戻り値: [13バイト]
/// }
fn ihdr(width: u32, height: u32, depth: u8, color: u8, interlace: u8) -> Vec<u8> {
    let mut data = width.to_be_bytes().to_vec();
    data.extend_from_slice(&height.to_be_bytes());
    data.extend_from_slice(&[depth, color, 0, 0, interlace]);
    data
}

/// {
///   責務: [png: 追加チャンクと生データからPNGを組み立てる]
///   処理: [1: 署名・IHDR・追加チャンク・IDAT・IENDを並べる]
///   引数: [header: IHDRデータ extra: IDATの前に置くチャンク raw: フィルタ付き生データ]
///   戻り値: [PNGのバイト列]
/// }
fn png(header: &[u8], extra: &[Vec<u8>], raw: &[u8]) -> Vec<u8> {
    let mut out = SIGNATURE.to_vec();
    out.extend(chunk(b"IHDR", header));
    for item in extra {
        out.extend_from_slice(item);
    }
    out.extend(chunk(b"IDAT", &zlib_stored(raw)));
    out.extend(chunk(b"IEND", &[]));
    out
}

/// {
///   責務: [refix_crc: 全チャンクのCRCを計算し直す（内容の破損をCRCに隠させない）]
///   処理: [1: 長さが読める間、チャンクごとにCRCを上書きする]
///   引数: [bytes: PNGのバイト列]
///   戻り値: [CRCを直したバイト列]
/// }
fn refix_crc(bytes: &[u8]) -> Vec<u8> {
    let mut out = bytes.to_vec();
    let mut at = 8;
    while at + 12 <= out.len() {
        let length = u32::from_be_bytes([out[at], out[at + 1], out[at + 2], out[at + 3]]) as usize;
        let end = at + 8 + length;
        if end + 4 > out.len() {
            break;
        }
        let crc = crc32(&out[at + 4..end]).to_be_bytes();
        out[end..end + 4].copy_from_slice(&crc);
        at = end + 4;
    }
    out
}

/// {
///   責務: [fixtures: 参照PNGの名前一覧を読む]
///   処理: [1: fixturesを走査して.pngの名前を整列する]
///   引数: []
///   戻り値: [拡張子を除いた名前の配列]
/// }
fn fixtures() -> Vec<String> {
    let mut names: Vec<String> = fs::read_dir(fixture_dir())
        .unwrap()
        .filter_map(|entry| {
            let name = entry.unwrap().file_name().into_string().unwrap();
            name.strip_suffix(".png").map(str::to_string)
        })
        .collect();
    names.sort();
    names
}

/// {
///   責務: [fixture_dir: 参照PNGのディレクトリを返す]
///   処理: [1: CARGO_MANIFEST_DIRからの相対で組み立てる]
///   引数: []
///   戻り値: [パス]
/// }
fn fixture_dir() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/png_import")
}

/// {
///   責務: [flatten: ラスタを行優先のRGBAバイト列にする]
///   処理: [1: 全画素を順に連結する]
///   引数: [raster: 画像]
///   戻り値: [RGBAバイト列]
/// }
fn flatten(raster: &hyper_dot_core::raster::Raster) -> Vec<u8> {
    let resolution = raster.resolution();
    let mut out = Vec::new();
    for y in 0..resolution.height() {
        for x in 0..resolution.width() {
            out.extend_from_slice(&raster.sample(x, y).unwrap());
        }
    }
    out
}

/// {
///   責務: [all_fixtures_match_expected_pixels: 色種別・深度の全15組合せ、tRNS、圧縮方式の参照PNGが期待画素と一致する]
///   処理: [1: 各PNGを復号し、併置の.rgbaと比較する 2: 件数を固定する]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn all_fixtures_match_expected_pixels() {
    let names = fixtures();
    assert_eq!(names.len(), 25, "fixture count changed: {names:?}");
    let combos = names.iter().filter(|n| n.starts_with("ct")).count();
    assert_eq!(combos, 15, "color type x bit depth combinations");
    for name in &names {
        let bytes = fs::read(fixture_dir().join(format!("{name}.png"))).unwrap();
        let expected = fs::read(fixture_dir().join(format!("{name}.rgba"))).unwrap();
        let raster = decode_png(&bytes).unwrap_or_else(|error| panic!("{name}: {error}"));
        assert_eq!(raster.resolution().width(), 37, "{name}");
        assert_eq!(raster.resolution().height(), 23, "{name}");
        assert_eq!(flatten(&raster), expected, "{name}");
    }
}

/// {
///   責務: [filter_row: 検査用にPNGフィルタを順方向で掛ける]
///   処理: [1: 種別ごとの予測値を引く（Paethを含む）]
///   引数: [kind: 種別 row: 現在行 prev: 直前行 bpp: 画素あたりバイト数]
///   戻り値: [種別バイトを先頭に付けた行]
/// }
fn filter_row(kind: u8, row: &[u8], prev: &[u8], bpp: usize) -> Vec<u8> {
    let mut out = vec![kind];
    for i in 0..row.len() {
        let a = if i >= bpp { i32::from(row[i - bpp]) } else { 0 };
        let b = i32::from(prev[i]);
        let c = if i >= bpp {
            i32::from(prev[i - bpp])
        } else {
            0
        };
        let predictor = match kind {
            0 => 0,
            1 => a,
            2 => b,
            3 => (a + b) / 2,
            _ => {
                let p = a + b - c;
                let (pa, pb, pc) = ((p - a).abs(), (p - b).abs(), (p - c).abs());
                if pa <= pb && pa <= pc {
                    a
                } else if pb <= pc {
                    b
                } else {
                    c
                }
            }
        };
        out.push((i32::from(row[i]) - predictor) as u8);
    }
    out
}

/// {
///   責務: [every_filter_type_restores_pixels: フィルタ0〜4をそれぞれ全行に使って画素が戻る]
///   処理: [1: RGB 8bitの勾配画像を5種のフィルタで符号化して復号する]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn every_filter_type_restores_pixels() {
    let (w, h) = (9usize, 6usize);
    let rows: Vec<Vec<u8>> = (0..h)
        .map(|y| {
            (0..w * 3)
                .map(|i| ((i * 37 + y * 91 + (i * y) % 13) % 256) as u8)
                .collect()
        })
        .collect();
    for kind in 0..=4u8 {
        let mut raw = Vec::new();
        let mut prev = vec![0u8; w * 3];
        for row in &rows {
            raw.extend(filter_row(kind, row, &prev, 3));
            prev = row.clone();
        }
        let bytes = png(&ihdr(w as u32, h as u32, 8, 2, 0), &[], &raw);
        let raster = decode_png(&bytes).unwrap();
        for (y, row) in rows.iter().enumerate() {
            for x in 0..w {
                let px = &row[x * 3..x * 3 + 3];
                assert_eq!(
                    raster.sample(x as u32, y as u32).unwrap(),
                    [px[0], px[1], px[2], 255],
                    "filter {kind} at {x},{y}"
                );
            }
        }
    }
}

/// {
///   責務: [sixteen_bit_uses_high_byte: 16bitは上位バイトを使う]
///   処理: [1: グレー16bitとRGBA 16bitの1画素を復号する]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn sixteen_bit_uses_high_byte() {
    let gray = png(&ihdr(1, 1, 16, 0, 0), &[], &[0, 0xAB, 0xFF]);
    assert_eq!(
        decode_png(&gray).unwrap().sample(0, 0).unwrap(),
        [0xAB; 3].iter().copied().chain([255]).collect::<Vec<u8>>()[..]
    );
    let rgba = png(
        &ihdr(1, 1, 16, 6, 0),
        &[],
        &[0, 0x12, 0xFF, 0x34, 0x00, 0x56, 0x80, 0x78, 0x7F],
    );
    assert_eq!(
        decode_png(&rgba).unwrap().sample(0, 0).unwrap(),
        [0x12, 0x34, 0x56, 0x78]
    );
}

/// {
///   責務: [palette_and_transparency_are_applied: パレットとtRNS（パレット・単色）が反映される]
///   処理: [1: 2bitパレットのalpha（不足分は255）を確認する 2: グレーとRGBの透過色を確認する]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn palette_and_transparency_are_applied() {
    let plte = chunk(b"PLTE", &[10, 20, 30, 40, 50, 60, 70, 80, 90]);
    let trns = chunk(b"tRNS", &[0, 128]);
    // 2bit・4画素: 索引 0,1,2,0
    let bytes = png(&ihdr(4, 1, 2, 3, 0), &[plte, trns], &[0, 0b0001_1000]);
    let raster = decode_png(&bytes).unwrap();
    assert_eq!(raster.sample(0, 0).unwrap(), [10, 20, 30, 0]);
    assert_eq!(raster.sample(1, 0).unwrap(), [40, 50, 60, 128]);
    assert_eq!(raster.sample(2, 0).unwrap(), [70, 80, 90, 255]);
    assert_eq!(raster.sample(3, 0).unwrap(), [10, 20, 30, 0]);

    let gray = png(&ihdr(2, 1, 8, 0, 0), &[chunk(b"tRNS", &[0, 7])], &[0, 7, 8]);
    let raster = decode_png(&gray).unwrap();
    assert_eq!(raster.sample(0, 0).unwrap(), [7, 7, 7, 0]);
    assert_eq!(raster.sample(1, 0).unwrap(), [8, 8, 8, 255]);

    let rgb = png(
        &ihdr(2, 1, 8, 2, 0),
        &[chunk(b"tRNS", &[0, 1, 0, 2, 0, 3])],
        &[0, 1, 2, 3, 1, 2, 4],
    );
    let raster = decode_png(&rgb).unwrap();
    assert_eq!(raster.sample(0, 0).unwrap(), [1, 2, 3, 0]);
    assert_eq!(raster.sample(1, 0).unwrap(), [1, 2, 4, 255]);
}

/// {
///   責務: [apng_uses_only_first_idat: acTL・fcTL・fdATがあっても先頭のIDATだけで復号する]
///   処理: [1: IDATの前にacTL・fcTL、後にfdATを置く]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn apng_uses_only_first_idat() {
    let mut bytes = SIGNATURE.to_vec();
    bytes.extend(chunk(b"IHDR", &ihdr(1, 1, 8, 0, 0)));
    bytes.extend(chunk(b"acTL", &[0, 0, 0, 2, 0, 0, 0, 0]));
    bytes.extend(chunk(b"fcTL", &[0; 26]));
    bytes.extend(chunk(b"IDAT", &zlib_stored(&[0, 99])));
    bytes.extend(chunk(b"fdAT", &[0, 0, 0, 1, 1, 2, 3]));
    bytes.extend(chunk(b"IEND", &[]));
    assert_eq!(
        decode_png(&bytes).unwrap().sample(0, 0).unwrap(),
        [99, 99, 99, 255]
    );
}

/// {
///   責務: [broken_inputs_are_rejected_by_kind: 壊れた入力の表が種別どおりのエラーになる]
///   処理: [1: 署名・CRC・長さ・IHDR・inflate・データ量・上限・非対応を順に確認する]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn broken_inputs_are_rejected_by_kind() {
    let good = png(&ihdr(2, 2, 8, 0, 0), &[], &[0, 1, 2, 0, 3, 4]);
    assert!(decode_png(&good).is_ok());
    let mut table: Vec<(&str, Vec<u8>, PngImportError)> = Vec::new();

    let mut bad = good.clone();
    bad[1] = b'X';
    table.push(("署名", bad, PngImportError::Signature));
    table.push(("空", vec![], PngImportError::Signature));

    let mut bad = good.clone();
    let last = bad.len() - 20; // IDATのデータ内
    bad[last] ^= 0xFF;
    table.push(("CRC(IDAT)", bad, PngImportError::Crc));
    let mut bad = good.clone();
    bad[8 + 8 + 2] ^= 1; // IHDRのデータ
    table.push(("CRC(IHDR)", bad, PngImportError::Crc));

    table.push(("署名だけ", SIGNATURE.to_vec(), PngImportError::ChunkLength));
    table.push((
        "IEND欠落",
        good[..good.len() - 12].to_vec(),
        PngImportError::ChunkLength,
    ));
    table.push(("途中切れ", good[..30].to_vec(), PngImportError::ChunkLength));
    let mut bad = SIGNATURE.to_vec();
    bad.extend_from_slice(&[0xFF, 0xFF, 0xFF, 0xFF]);
    bad.extend_from_slice(b"IHDR");
    bad.extend_from_slice(&[0; 20]);
    table.push(("巨大長", bad, PngImportError::ChunkLength));
    let mut bad = SIGNATURE.to_vec();
    bad.extend_from_slice(&[0x7F, 0xFF, 0xFF, 0xFF]);
    bad.extend_from_slice(b"IDAT");
    table.push(("長さが入力を超える", bad, PngImportError::ChunkLength));

    for (label, header, expected) in [
        ("幅0", ihdr(0, 1, 8, 0, 0), PngImportError::InvalidHeader),
        ("高さ0", ihdr(1, 0, 8, 0, 0), PngImportError::InvalidHeader),
        ("深度3", ihdr(1, 1, 3, 0, 0), PngImportError::InvalidHeader),
        (
            "色種別1",
            ihdr(1, 1, 8, 1, 0),
            PngImportError::InvalidHeader,
        ),
        (
            "RGB 4bit",
            ihdr(1, 1, 4, 2, 0),
            PngImportError::InvalidHeader,
        ),
        (
            "パレット16bit",
            ihdr(1, 1, 16, 3, 0),
            PngImportError::InvalidHeader,
        ),
        (
            "走査方式2",
            ihdr(1, 1, 8, 0, 2),
            PngImportError::InvalidHeader,
        ),
        ("Adam7", ihdr(1, 1, 8, 0, 1), PngImportError::Unsupported),
        (
            "幅が上限超え",
            ihdr(MAX_PNG_DIMENSION + 1, 1, 8, 0, 0),
            PngImportError::LimitExceeded(PngLimit::Dimension),
        ),
        (
            "高さが上限超え",
            ihdr(1, MAX_PNG_DIMENSION + 1, 8, 0, 0),
            PngImportError::LimitExceeded(PngLimit::Dimension),
        ),
        (
            "総画素数が上限超え",
            ihdr(MAX_PNG_DIMENSION, 4051, 8, 0, 0),
            PngImportError::LimitExceeded(PngLimit::Pixels),
        ),
        (
            "巨大寸法",
            ihdr(u32::MAX, u32::MAX, 16, 6, 0),
            PngImportError::LimitExceeded(PngLimit::Dimension),
        ),
    ] {
        table.push((label, png(&header, &[], &[0, 0]), expected));
    }
    let mut header = ihdr(1, 1, 8, 0, 0);
    header[10] = 1;
    table.push((
        "圧縮方式1",
        png(&header, &[], &[0, 0]),
        PngImportError::InvalidHeader,
    ));
    let mut header = ihdr(1, 1, 8, 0, 0);
    header[11] = 1;
    table.push((
        "フィルタ方式1",
        png(&header, &[], &[0, 0]),
        PngImportError::InvalidHeader,
    ));
    // 上限ぴったり（8192x1024）は上限超えにならない（データ不足になる）。
    table.push((
        "上限ぴったり",
        png(&ihdr(MAX_PNG_DIMENSION, 1024, 8, 0, 0), &[], &[0, 0]),
        PngImportError::DataTooShort,
    ));

    // inflate: 壊れたzlibヘッダ、予約ブロック、補数違い、Adler不一致、途中切れ
    let header = ihdr(1, 1, 8, 0, 0);
    let with_idat = |idat: Vec<u8>| {
        let mut out = SIGNATURE.to_vec();
        out.extend(chunk(b"IHDR", &header));
        out.extend(chunk(b"IDAT", &idat));
        out.extend(chunk(b"IEND", &[]));
        out
    };
    let stream = zlib_stored(&[0, 5]);
    let mut v = stream.clone();
    v[0] = 0x79;
    table.push(("zlibヘッダCM", with_idat(v), PngImportError::Inflate));
    let mut v = stream.clone();
    v[1] ^= 1;
    table.push(("zlibヘッダFCHECK", with_idat(v), PngImportError::Inflate));
    let mut v = stream.clone();
    v[2] = 0b111; // 最終・予約ブロック種別3
    table.push(("予約ブロック", with_idat(v), PngImportError::Inflate));
    let mut v = stream.clone();
    v[5] ^= 0xFF; // NLEN
    table.push(("LEN/NLEN不一致", with_idat(v), PngImportError::Inflate));
    let mut v = stream.clone();
    let end = v.len() - 1;
    v[end] ^= 1;
    table.push(("Adler不一致", with_idat(v), PngImportError::Inflate));
    table.push((
        "zlib途中切れ",
        with_idat(stream[..6].to_vec()),
        PngImportError::Inflate,
    ));
    table.push(("IDAT短すぎ", with_idat(vec![0x78]), PngImportError::Inflate));
    // 固定ハフマンで距離が窓より前（リテラル無しで距離1の一致を出す）
    table.push((
        "距離が窓より前",
        with_idat(vec![0x78, 0x01, 0x03, 0x02, 0x00, 0, 0, 0, 0]),
        PngImportError::Inflate,
    ));
    // 可変ハフマンで過剰割り当て（全19個の符号長を1にする）
    table.push((
        "不正なハフマン符号",
        with_idat(vec![
            0x78, 0x01, 0x05, 0xE0, 0x81, 0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
        ]),
        PngImportError::Inflate,
    ));
    // データ量
    let mut tail = stream.clone();
    tail.push(0);
    table.push((
        "zlib末尾に余り",
        with_idat(tail),
        PngImportError::DataTooLong,
    ));
    table.push((
        "行不足",
        png(&ihdr(1, 2, 8, 0, 0), &[], &[0, 1]),
        PngImportError::DataTooShort,
    ));
    table.push((
        "行過剰",
        png(&ihdr(1, 1, 8, 0, 0), &[], &[0, 1, 0, 2]),
        PngImportError::DataTooLong,
    ));
    table.push((
        "フィルタ種別5",
        png(&ihdr(1, 1, 8, 0, 0), &[], &[5, 1]),
        PngImportError::InvalidFilter,
    ));

    // チャンクの構成
    let mut bytes = SIGNATURE.to_vec();
    bytes.extend(chunk(b"IEND", &[]));
    table.push(("IHDRなし", bytes, PngImportError::ChunkOrder));
    let mut bytes = SIGNATURE.to_vec();
    bytes.extend(chunk(b"IHDR", &header));
    bytes.extend(chunk(b"IEND", &[]));
    table.push(("IDATなし", bytes, PngImportError::ChunkOrder));
    table.push((
        "パレットなし",
        png(&ihdr(1, 1, 8, 3, 0), &[], &[0, 0]),
        PngImportError::ChunkOrder,
    ));
    table.push((
        "パレット索引が範囲外",
        png(&ihdr(1, 1, 8, 3, 0), &[chunk(b"PLTE", &[1, 2, 3])], &[0, 1]),
        PngImportError::InvalidPalette,
    ));
    table.push((
        "PLTE長が3の倍数でない",
        png(&ihdr(1, 1, 8, 3, 0), &[chunk(b"PLTE", &[1, 2])], &[0, 0]),
        PngImportError::InvalidPalette,
    ));
    table.push((
        "未知の必須チャンク",
        png(&header, &[chunk(b"ABCD", &[])], &[0, 0]),
        PngImportError::Unsupported,
    ));

    assert!(table.len() >= 40, "table size {}", table.len());
    for (label, bytes, expected) in &table {
        assert_eq!(decode_png(bytes), Err(*expected), "{label}");
    }
    // 入力ファイルの上限
    let huge = vec![0u8; MAX_PNG_FILE_BYTES + 1];
    assert_eq!(
        decode_png(&huge),
        Err(PngImportError::LimitExceeded(PngLimit::FileBytes))
    );
    assert_eq!(MAX_PNG_PIXELS, 33_177_600);
}

/// {
///   責務: [mutated_inputs_never_panic: 切り詰め・全ビット反転・擬似乱数の入力でもpanicしない]
///   処理: [1: 代表の参照PNGで全長の切り詰めを試す 2: 全ビット位置を反転し、CRCを直した版も試す 3: 擬似乱数列と擬似乱数のIDATも試す]
///   引数: []
///   戻り値: [なし]
/// }
#[test]
fn mutated_inputs_never_panic() {
    let mut attempts = 0usize;
    for name in [
        "ct3_d2",
        "ct0_d1",
        "mode_fixed_ct0_d1",
        "trns_ct3_d4",
        "ct4_d8",
    ] {
        let original = fs::read(fixture_dir().join(format!("{name}.png"))).unwrap();
        for length in 0..original.len() {
            let _ = decode_png(&original[..length]);
            attempts += 1;
        }
        for index in 0..original.len() {
            for bit in 0..8 {
                let mut mutated = original.clone();
                mutated[index] ^= 1 << bit;
                let _ = decode_png(&mutated);
                let _ = decode_png(&refix_crc(&mutated));
                attempts += 2;
            }
        }
    }
    let mut state = 0x1234_5678u32;
    let mut next = move || {
        state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        (state >> 24) as u8
    };
    for round in 0..300 {
        let length = 1 + usize::from(next()) * (1 + round % 4);
        let data: Vec<u8> = (0..length).map(|_| next()).collect();
        let _ = decode_png(&data);
        let mut idat = vec![0x78, 0x01];
        idat.extend(data.iter());
        let mut bytes = SIGNATURE.to_vec();
        bytes.extend(chunk(b"IHDR", &ihdr(8, 8, 8, 6, 0)));
        bytes.extend(chunk(b"IDAT", &idat));
        bytes.extend(chunk(b"IEND", &[]));
        assert!(decode_png(&bytes).is_err());
        attempts += 2;
    }
    assert!(attempts > 40_000, "attempts {attempts}");
}
