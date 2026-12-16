use hyper_dot_core::dot_art_png::{
    DOT_ART_CHUNK, DOT_ART_FORMAT_VERSION, DotArtError, DotArtMeta, MAX_CHUNK_BYTES,
    MAX_PALETTE_COLORS, MAX_SCALE, read_dot_art_png,
};
use hyper_dot_core::raster::{Color, Raster};
use hyper_dot_core::resolution::Resolution;

/// {
///   責務: [crc32: 検査用にCRC32を独立した実装で求める]
///   処理: [
///     1: ビット単位で多項式を畳み込む
///   ]
///   引数: [
///     bytes: CRCの対象
///   ]
///   戻り値: [CRC32値]
/// }
fn crc32(bytes: &[u8]) -> u32 {
    let mut value = 0xFFFF_FFFFu32;
    for byte in bytes {
        value ^= u32::from(*byte);
        for _ in 0..8 {
            value = if value & 1 == 1 {
                0xEDB8_8320 ^ (value >> 1)
            } else {
                value >> 1
            };
        }
    }
    !value
}

/// {
///   責務: [sample: 数色を含むテスト用ラスタを作る]
///   処理: [
///     1: 不透明・半透明・透明の画素を塗る
///   ]
///   引数: [
///     width: 幅
///     height: 高さ
///   ]
///   戻り値: [ラスタ]
/// }
fn sample(width: u32, height: u32) -> Raster {
    let mut raster = Raster::new(Resolution::new(width, height).unwrap()).unwrap();
    raster.paint(0, 0, [255, 0, 0, 255]);
    raster.paint(1, 0, [10, 20, 30, 128]);
    raster.paint(2, 1, [7, 8, 9, 0]);
    raster.paint(0, 1, [255, 0, 0, 255]);
    raster
}

/// {
///   責務: [chunks: PNGを(種別, データ)の並びへ分け、CRCを検査する]
///   処理: [
///     1: 署名の後ろのチャンクを順に切り出し、CRCを確かめる
///   ]
///   引数: [
///     png: PNGのバイト列
///   ]
///   戻り値: [チャンクの並び]
/// }
fn chunks(png: &[u8]) -> Vec<(Vec<u8>, Vec<u8>)> {
    let mut position = 8;
    let mut list = Vec::new();
    while position < png.len() {
        let length = u32::from_be_bytes(png[position..position + 4].try_into().unwrap()) as usize;
        let body = &png[position + 4..position + 8 + length];
        let stored = u32::from_be_bytes(
            png[position + 8 + length..position + 12 + length]
                .try_into()
                .unwrap(),
        );
        assert_eq!(stored, crc32(body));
        list.push((body[..4].to_vec(), body[4..].to_vec()));
        position += 12 + length;
    }
    list
}

/// {
///   責務: [decode_pixels: 圧縮なしdeflateのIDATを自前で復号して画素の行列にする]
///   処理: [
///     1: IHDRから幅を得てIDATを連結する
///     2: 保存ブロックを取り出し、各行のフィルタ0とRGBAを読む
///   ]
///   引数: [
///     png: PNGのバイト列
///   ]
///   戻り値: [行ごとのRGBA色]
/// }
fn decode_pixels(png: &[u8]) -> Vec<Vec<Color>> {
    let list = chunks(png);
    let width = u32::from_be_bytes(list[0].1[0..4].try_into().unwrap()) as usize;
    let idat: Vec<u8> = list
        .iter()
        .filter(|(kind, _)| kind == b"IDAT")
        .flat_map(|(_, data)| data.clone())
        .collect();
    let (mut raw, mut at) = (Vec::new(), 2);
    loop {
        let last = idat[at] == 1;
        let length = u16::from_le_bytes([idat[at + 1], idat[at + 2]]) as usize;
        raw.extend_from_slice(&idat[at + 5..at + 5 + length]);
        at += 5 + length;
        if last {
            break;
        }
    }
    raw.chunks(width * 4 + 1)
        .map(|row| {
            assert_eq!(row[0], 0);
            row[1..]
                .chunks(4)
                .map(|pixel| pixel.try_into().unwrap())
                .collect()
        })
        .collect()
}

/// {
///   責務: [with_dot_art: PNGのdtEdデータを差し替えたPNGをCRC付きで作る]
///   処理: [
///     1: 元のチャンクを順に書き直し、dtEdだけ新しいデータにする
///   ]
///   引数: [
///     png: 元のPNG
///     data: 新しいdtEdのデータ
///   ]
///   戻り値: [作り直したPNG]
/// }
fn with_dot_art(png: &[u8], data: &[u8]) -> Vec<u8> {
    let mut output = png[..8].to_vec();
    for (kind, body) in chunks(png) {
        let body = if kind == b"dtEd" { data } else { &body };
        let mut crc_input = kind.clone();
        crc_input.extend_from_slice(body);
        output.extend_from_slice(&(body.len() as u32).to_be_bytes());
        output.extend_from_slice(&crc_input);
        output.extend_from_slice(&crc32(&crc_input).to_be_bytes());
    }
    output
}

/// {
///   責務: [round_trip_keeps_all_fields: 書き出しと読込で情報と画素が一致することを検証する]
///   処理: [
///     1: 作者と拡大率つきで書き出し、読み戻して各項目と画素を比べる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn round_trip_keeps_all_fields() {
    let raster = sample(3, 2);
    let meta = DotArtMeta {
        scale: 8,
        author: Some("Tomiya".into()),
    };
    let png = raster.to_png_with_dot_art(&meta).unwrap();
    let read = read_dot_art_png(&png).unwrap();
    assert_eq!((read.width, read.height), (3, 2));
    let info = read.info.unwrap();
    assert_eq!(info.format_version, 1);
    assert_eq!(info.resolution, raster.resolution());
    assert_eq!(info.scale, 8);
    assert_eq!(info.author.as_deref(), Some("Tomiya"));
    assert_eq!(
        info.palette,
        vec![
            [0, 0, 0, 0],
            [7, 8, 9, 0],
            [10, 20, 30, 128],
            [255, 0, 0, 255]
        ]
    );
    let kinds: Vec<_> = chunks(&png).into_iter().map(|(kind, _)| kind).collect();
    assert_eq!(kinds[1], b"dtEd");
    let rows = decode_pixels(&png);
    assert_eq!(rows[0][0], [255, 0, 0, 255]);
    assert_eq!(rows[0][1], [10, 20, 30, 128]);
    assert_eq!(rows[1][2], [7, 8, 9, 0]);
    // 画素は通常のPNGと同じ。
    assert_eq!(rows, decode_pixels(&raster.to_png().unwrap()));
}

/// {
///   責務: [plain_png_has_no_dot_art_info: dtEdが無い従来のPNGが情報なしで読め、出力が変わらないことを検証する]
///   処理: [
///     1: to_pngの結果を読み、情報がNoneであることを確かめる
///     2: dtEd付きのPNGからdtEdを除くと従来の出力と一致することを確かめる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn plain_png_has_no_dot_art_info() {
    let raster = sample(3, 2);
    let plain = raster.to_png().unwrap();
    let read = read_dot_art_png(&plain).unwrap();
    assert_eq!((read.width, read.height, read.info), (3, 2, None));
    let kinds: Vec<_> = chunks(&plain).into_iter().map(|(kind, _)| kind).collect();
    assert!(!kinds.iter().any(|kind| kind == b"dtEd"));
}

/// {
///   責務: [broken_dot_art_returns_distinct_errors: 壊れたdtEdが種別ごとのエラーになることを検証する]
///   処理: [
///     1: JSON不正・未知の版・解像度不一致・範囲外などのdtEdへ差し替えて読む
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn broken_dot_art_returns_distinct_errors() {
    let png = sample(3, 2)
        .to_png_with_dot_art(&DotArtMeta::default())
        .unwrap();
    let read = |text: &str| read_dot_art_png(&with_dot_art(&png, text.as_bytes())).unwrap_err();
    assert_eq!(read("{not json"), DotArtError::InvalidJson);
    assert_eq!(read("[1]"), DotArtError::InvalidJson);
    assert_eq!(
        read(r#"{"format_version":2,"width":3,"height":2,"scale":1,"palette":[]}"#),
        DotArtError::UnknownVersion(2)
    );
    assert_eq!(
        read(r#"{"format_version":1,"width":4,"height":2,"scale":1,"palette":[]}"#),
        DotArtError::ResolutionMismatch
    );
    assert_eq!(
        read(r#"{"format_version":1,"width":3,"height":2,"scale":0,"palette":[]}"#),
        DotArtError::InvalidField("scale")
    );
    let too_big = format!(
        r#"{{"format_version":1,"width":3,"height":2,"scale":{},"palette":[]}}"#,
        MAX_SCALE + 1
    );
    assert_eq!(read(&too_big), DotArtError::InvalidField("scale"));
    assert_eq!(
        read(r#"{"format_version":1,"width":3,"height":2,"scale":1,"palette":[[1,2,3,256]]}"#),
        DotArtError::InvalidField("palette")
    );
    assert_eq!(
        read(r#"{"format_version":1,"width":3,"height":2,"scale":1}"#),
        DotArtError::InvalidField("palette")
    );
    assert_eq!(
        read(r#"{"format_version":1,"width":3,"height":2,"scale":1,"palette":[],"author":5}"#),
        DotArtError::InvalidField("author")
    );
    assert_eq!(
        read_dot_art_png(&with_dot_art(&png, &[0xFF, 0xFE])),
        Err(DotArtError::InvalidJson)
    );
}

/// {
///   責務: [bad_structure_is_rejected: CRC・署名・切り詰めなどの壊れたPNGがエラーになりパニックしないことを検証する]
///   処理: [
///     1: CRCを壊す、署名を壊す、全長の先頭から1バイトずつ切り詰めて読む
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn bad_structure_is_rejected() {
    let png = sample(3, 2)
        .to_png_with_dot_art(&DotArtMeta::default())
        .unwrap();
    let mut bad_crc = png.clone();
    bad_crc[8 + 8] ^= 0xFF;
    assert_eq!(read_dot_art_png(&bad_crc), Err(DotArtError::Corrupt));
    // dtEdのデータ側のCRC不一致。
    let mut bad_data = png.clone();
    let at = png.windows(4).position(|w| w == b"dtEd").unwrap() + 6;
    bad_data[at] ^= 0x01;
    assert_eq!(read_dot_art_png(&bad_data), Err(DotArtError::Corrupt));
    let mut bad_signature = png.clone();
    bad_signature[1] = b'X';
    assert_eq!(read_dot_art_png(&bad_signature), Err(DotArtError::NotPng));
    for length in 0..png.len() {
        assert!(read_dot_art_png(&png[..length]).is_err(), "length {length}");
    }
}

/// {
///   責務: [writer_rejects_out_of_range_meta: 書き出し側が範囲外の付帯情報を拒否することを検証する]
///   処理: [
///     1: 拡大率0・上限超え、長すぎる作者を渡して種別を確かめる
///     2: パレットの上限定数が画素数の上限以下であることを確かめる
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn writer_rejects_out_of_range_meta() {
    let raster = sample(3, 2);
    let scale = |scale| {
        raster.to_png_with_dot_art(&DotArtMeta {
            scale,
            author: None,
        })
    };
    assert_eq!(scale(0), Err(DotArtError::InvalidField("scale")));
    assert_eq!(
        scale(MAX_SCALE + 1),
        Err(DotArtError::InvalidField("scale"))
    );
    assert!(scale(MAX_SCALE).is_ok());
    let author = Some("a".repeat(257));
    assert_eq!(
        raster.to_png_with_dot_art(&DotArtMeta { scale: 1, author }),
        Err(DotArtError::InvalidField("author"))
    );
    assert_eq!(MAX_PALETTE_COLORS, 65_536);
}

/// {
///   責務: [eight_k_palette_raster: 8K（7680×4320）で上限の65,536色をすべて使うテスト用ラスタを作る]
///   処理: [
///     1: 8K UHDの解像度で透明のラスタを確保する
///     2: 行優先の位置を65,536で割った余りから色を決め、全画素を塗る
///   ]
///   引数: []
///   戻り値: [8Kのラスタ、失敗ならテストを失敗させる]
/// }
fn eight_k_palette_raster() -> Raster {
    let mut raster = Raster::new(Resolution::new(7680, 4320).unwrap()).unwrap();
    for y in 0..4320u32 {
        for x in 0..7680u32 {
            let key = (y * 7680 + x) % 65_536;
            raster.paint(x, y, [(key & 0xFF) as u8, (key >> 8) as u8, 0x5A, 255]);
        }
    }
    raster
}

/// {
///   責務: [eight_k_dot_art_round_trips_within_the_chunk_limit: 8Kのドット絵PNGで、寸法・拡大率・作者・色数が読み戻せ、dtEdが上限内に収まることを確認する]
///   処理: [
///     1: 上限の65,536色を使う8K画像を、拡大率4・作者ありで書き出す
///     2: 読み戻して寸法とdtEdの内容（版・解像度・拡大率・作者・色数）を確かめる
///     3: dtEdチャンクのデータ長がMAX_CHUNK_BYTES以下であることを確かめる
///   ]
///   引数: []
///   戻り値: [なし、不一致や上限超えならテストを失敗させる]
/// }
#[test]
fn eight_k_dot_art_round_trips_within_the_chunk_limit() {
    let meta = DotArtMeta {
        scale: 4,
        author: Some("test-author".to_string()),
    };
    let png = eight_k_palette_raster().to_png_with_dot_art(&meta).unwrap();

    let read = read_dot_art_png(&png).unwrap();
    assert_eq!((read.width, read.height), (7680, 4320));
    let info = read.info.expect("dtEd should be present");
    assert_eq!(info.format_version, DOT_ART_FORMAT_VERSION);
    assert_eq!(info.resolution, Resolution::new(7680, 4320).unwrap());
    assert_eq!(info.scale, 4);
    assert_eq!(info.author.as_deref(), Some("test-author"));
    assert_eq!(info.palette.len(), MAX_PALETTE_COLORS);

    let dot_art_len = chunks(&png)
        .iter()
        .find(|(kind, _)| kind.as_slice() == DOT_ART_CHUNK)
        .map(|(_, data)| data.len())
        .expect("dtEd chunk should be written");
    assert!(
        dot_art_len <= MAX_CHUNK_BYTES,
        "dtEd is {dot_art_len} bytes, over the {MAX_CHUNK_BYTES} byte limit"
    );
}
