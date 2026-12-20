use hyper_dot_core::raster::{MAX_DIMENSION, MAX_PIXELS, check_resolution_limits};
use hyper_dot_core::ratio_preset::{RATIO_PRESETS, ratio_size};
use hyper_dot_core::resolution::Resolution;

/// {
///   責務: [expected_table: 設計書3.8節の表（比率、幅、高さ、画素数）を返す]
///   処理: [表の値をそのまま並べる]
///   引数: []
///   戻り値: [比率名・幅・高さ・画素数の配列]
/// }
fn expected_table() -> [(&'static str, u32, u32, u64); 5] {
    [
        ("1:1", 5760, 5760, 33_177_600),
        ("16:9", 7680, 4320, 33_177_600),
        ("9:16", 4320, 7680, 33_177_600),
        ("3:2", 7053, 4702, 33_163_206),
        ("2:3", 4702, 7053, 33_163_206),
    ]
}

/// {
///   責務: [presets_match_design_table: RATIO_PRESETS が設計書の表と同じ件数・比率名・幅・高さであることを確かめる]
///   処理: [表と定数を先頭から組にして比べる]
///   引数: []
///   戻り値: [なし。失敗はassertで落とす]
/// }
#[test]
fn presets_match_design_table() {
    let table = expected_table();
    assert_eq!(RATIO_PRESETS.len(), table.len());
    for (preset, (label, width, height, _)) in RATIO_PRESETS.iter().zip(table) {
        assert_eq!(preset.label, label);
        assert_eq!(preset.width, width);
        assert_eq!(preset.height, height);
    }
}

/// {
///   責務: [ratio_size_returns_table_values: ratio_size が表の5件すべてで表の幅と高さを返すことを確かめる]
///   処理: [比率名ごとに ratio_size の結果を表の値と比べる]
///   引数: []
///   戻り値: [なし。失敗はassertで落とす]
/// }
#[test]
fn ratio_size_returns_table_values() {
    for (label, width, height, _) in expected_table() {
        assert_eq!(ratio_size(label), Some((width, height)), "{label}");
    }
}

/// {
///   責務: [ratio_size_rejects_unknown_label: 表にない比率名や空白つきの名前は None になることを確かめる]
///   処理: [4:3・空文字・末尾に空白のある名前を渡す]
///   引数: []
///   戻り値: [なし。失敗はassertで落とす]
/// }
#[test]
fn ratio_size_rejects_unknown_label() {
    assert_eq!(ratio_size("4:3"), None);
    assert_eq!(ratio_size(""), None);
    assert_eq!(ratio_size("16:9 "), None);
}

/// {
///   責務: [each_preset_is_within_limits_and_has_table_pixel_count: 各プリセットが辺と総画素数の上限内で、表の画素数と一致することを確かめる]
///   処理: [辺・画素数を表と比べ、check_resolution_limits で上限を確かめる]
///   引数: []
///   戻り値: [なし。失敗はassertで落とす]
/// }
#[test]
fn each_preset_is_within_limits_and_has_table_pixel_count() {
    for (label, width, height, pixels) in expected_table() {
        assert!(width <= MAX_DIMENSION && height <= MAX_DIMENSION, "{label}");
        assert_eq!(u64::from(width) * u64::from(height), pixels, "{label}");
        assert!(pixels <= MAX_PIXELS as u64, "{label}");
        let resolution = Resolution::new(width, height).unwrap();
        assert!(check_resolution_limits(resolution).is_ok(), "{label}");
    }
}

/// {
///   責務: [preset_ratios_are_exact: 各プリセットの幅と高さが指定の比率と一致することを確かめる]
///   処理: [幅×比の高さと高さ×比の幅を交差して比べる]
///   引数: []
///   戻り値: [なし。失敗はassertで落とす]
/// }
#[test]
fn preset_ratios_are_exact() {
    // 比率の検算: 1:1, 16:9, 9:16, 3:2, 2:3 のそれぞれで、幅×比の高さ・幅の対応が成り立つ
    for (label, width, height, _) in expected_table() {
        let (a, b): (u32, u32) = match label {
            "1:1" => (1, 1),
            "16:9" => (16, 9),
            "9:16" => (9, 16),
            "3:2" => (3, 2),
            "2:3" => (2, 3),
            _ => panic!("unknown label {label}"),
        };
        assert_eq!(
            u64::from(width) * u64::from(b),
            u64::from(height) * u64::from(a),
            "{label}"
        );
    }
}
