//! 新規作品の比率プリセット（比率名と大きさの対応）を定める。
//!
//! 表の正本は docs/design/canvas-size-8k.md の3.8節。JS公開は lib.rs が行う。

/// {
///   責務: [RatioPreset: 比率名と、その比率の大きさ（幅・高さ）の組]
///   処理: [
///     1: 表の1行を保持する。値は固定で、実行時に変えない
///   ]
///   フィールド: [
///     name: 比率名（例: "16:9"）,
///     width: 幅（画素）,
///     height: 高さ（画素）
///   ]
///   補足: [上限（辺8192、総画素33,177,600）内であることはテストで確認する]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct RatioPreset {
    pub name: &'static str,
    pub width: u32,
    pub height: u32,
}

/// {
///   責務: [RATIO_PRESETS: 新規作品の比率プリセットの表（設計書3.8節）を固定する]
///   処理: [
///     1: 表の順（1:1、16:9、9:16、3:2、2:3）で行を並べる
///   ]
///   引数: []
///   戻り値: [比率プリセットの配列]
/// }
pub const RATIO_PRESETS: [RatioPreset; 5] = [
    RatioPreset {
        name: "1:1",
        width: 5760,
        height: 5760,
    },
    RatioPreset {
        name: "16:9",
        width: 7680,
        height: 4320,
    },
    RatioPreset {
        name: "9:16",
        width: 4320,
        height: 7680,
    },
    RatioPreset {
        name: "3:2",
        width: 6912,
        height: 4608,
    },
    RatioPreset {
        name: "2:3",
        width: 4608,
        height: 6912,
    },
];

/// {
///   責務: [ratio_preset_names: 比率名の一覧を表の順で返す]
///   処理: [
///     1: RATIO_PRESETSの名前を順に集める
///   ]
///   引数: []
///   戻り値: [比率名の配列]
/// }
pub fn ratio_preset_names() -> Vec<&'static str> {
    RATIO_PRESETS.iter().map(|preset| preset.name).collect()
}

/// {
///   責務: [ratio_preset_size: 比率名から大きさ（幅・高さ）を求める]
///   処理: [
///     1: RATIO_PRESETSから名前が一致する行を探す
///     2: 一致すれば幅と高さの組を返し、無ければNoneを返す
///   ]
///   引数: [name: 比率名（例: "16:9"）]
///   戻り値: [(幅, 高さ)の組、未知の名前ならNone]
/// }
pub fn ratio_preset_size(name: &str) -> Option<(u32, u32)> {
    RATIO_PRESETS
        .iter()
        .find(|preset| preset.name == name)
        .map(|preset| (preset.width, preset.height))
}

#[cfg(test)]
mod tests {
    use super::{RATIO_PRESETS, ratio_preset_names, ratio_preset_size};
    use hyper_dot_core::raster::{MAX_DIMENSION, MAX_PIXELS};

    /// {
    ///   責務: [presets_match_design_table: 比率の大きさが設計書3.8節の表と一致することを回帰検証する]
    ///   処理: [
    ///     1: 比率名ごとに期待する幅・高さを並べ、ratio_preset_sizeの結果と比べる
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn presets_match_design_table() {
        let expected = [
            ("1:1", 5760, 5760),
            ("16:9", 7680, 4320),
            ("9:16", 4320, 7680),
            ("3:2", 6912, 4608),
            ("2:3", 4608, 6912),
        ];
        assert_eq!(RATIO_PRESETS.len(), expected.len());
        for (name, width, height) in expected {
            assert_eq!(ratio_preset_size(name), Some((width, height)), "{name}");
        }
    }

    /// {
    ///   責務: [presets_fit_core_limits: 全プリセットが辺と総画素数の上限内であることを回帰検証する]
    ///   処理: [
    ///     1: 各プリセットの幅・高さをcoreのMAX_DIMENSIONと総画素数のMAX_PIXELSで比べる
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、超過があればテストを失敗させる]
    /// }
    #[test]
    fn presets_fit_core_limits() {
        for preset in RATIO_PRESETS {
            assert!(preset.width <= MAX_DIMENSION, "{}", preset.name);
            assert!(preset.height <= MAX_DIMENSION, "{}", preset.name);
            let pixels = u64::from(preset.width) * u64::from(preset.height);
            assert!(pixels <= MAX_PIXELS as u64, "{}", preset.name);
        }
    }

    /// {
    ///   責務: [pixel_counts_match_design_table: 画素数が設計書の表の値と一致することを回帰検証する]
    ///   処理: [
    ///     1: 比率名ごとに幅×高さを計算し、表の画素数と比べる
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn pixel_counts_match_design_table() {
        let expected = [
            ("1:1", 33_177_600u64),
            ("16:9", 33_177_600),
            ("9:16", 33_177_600),
            ("3:2", 31_850_496),
            ("2:3", 31_850_496),
        ];
        for (name, pixels) in expected {
            let (width, height) = ratio_preset_size(name).unwrap();
            assert_eq!(u64::from(width) * u64::from(height), pixels, "{name}");
        }
    }

    /// {
    ///   責務: [names_follow_table_order: 比率名の一覧が表の順序どおりであることを回帰検証する]
    ///   処理: [
    ///     1: ratio_preset_namesの結果を期待する順序の配列と比べる
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致ならテストを失敗させる]
    /// }
    #[test]
    fn names_follow_table_order() {
        assert_eq!(
            ratio_preset_names(),
            vec!["1:1", "16:9", "9:16", "3:2", "2:3"]
        );
    }

    /// {
    ///   責務: [unknown_name_is_none: 未知の比率名はNoneになることを回帰検証する]
    ///   処理: [
    ///     1: 表にない名前と空文字でratio_preset_sizeを呼び、Noneを確認する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、Noneでなければテストを失敗させる]
    /// }
    #[test]
    fn unknown_name_is_none() {
        assert_eq!(ratio_preset_size("4:3"), None);
        assert_eq!(ratio_preset_size(""), None);
    }
}
