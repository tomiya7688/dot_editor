//! 新規作品の比率プリセット（1:1・16:9・9:16・3:2・2:3）の大きさを定める。設計書 3.8 節の表と一致させる。

/// {
///   責務: [RatioPreset: 比率のプリセット1件（比率名と、上限内で選ぶ幅・高さ）を保持する]
///   フィールド: [
///     label: 比率名（例: "16:9"）,
///     width: 幅（画素）,
///     height: 高さ（画素）
///   ]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [画素数は width × height で、上限（MAX_PIXELS）以内になるよう表で定めている]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct RatioPreset {
    /// 比率名（表示と照合に使う）
    pub label: &'static str,
    /// 幅（画素）
    pub width: u32,
    /// 高さ（画素）
    pub height: u32,
}

/// {
///   責務: [RATIO_PRESETS: 新規作品の比率プリセットの表を固定する]
///   処理: [設計書 3.8 節の5件（1:1, 16:9, 9:16, 3:2, 2:3）を、表の順で並べる]
///   フィールド: [RatioPreset の配列]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [3:2 と 2:3 は上限内で比率を保つ最大（7053×4702）。上限を変えたら表を計算し直す]
/// }
pub const RATIO_PRESETS: [RatioPreset; 5] = [
    RatioPreset {
        label: "1:1",
        width: 5760,
        height: 5760,
    },
    RatioPreset {
        label: "16:9",
        width: 7680,
        height: 4320,
    },
    RatioPreset {
        label: "9:16",
        width: 4320,
        height: 7680,
    },
    RatioPreset {
        label: "3:2",
        width: 7053,
        height: 4702,
    },
    RatioPreset {
        label: "2:3",
        width: 4702,
        height: 7053,
    },
];

/// {
///   責務: [ratio_size: 比率名から、そのプリセットの幅と高さを返す]
///   処理: [
///     1: RATIO_PRESETS を先頭から見て、比率名が完全に一致する項目を探す
///     2: 見つかれば (幅, 高さ) を返し、無ければ None を返す
///   ]
///   引数: [
///     label: 比率名（例: "16:9"）。前後の空白は含めない
///   ]
///   戻り値: [プリセットの (幅, 高さ)。未知の比率名なら None]
///   副作用: [なし]
///   エラー: [なし。未知の比率名は None で表す]
/// }
pub fn ratio_size(label: &str) -> Option<(u32, u32)> {
    RATIO_PRESETS
        .iter()
        .find(|preset| preset.label == label)
        .map(|preset| (preset.width, preset.height))
}
