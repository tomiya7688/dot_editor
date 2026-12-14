//! 色の既定パレット（14色）。値は shared/default_palette.json と一致させ、テストで確かめる。

/// {
///   責務: [DEFAULT_PALETTE: 既定パレットの14色（RGB）を保持する]
///   処理: [既存の8色を先頭に、灰色の6段を後ろに並べる]
///   フィールド: [RGBの3成分。並び順はパレットの番号（1〜14）に対応する]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [Python版の DEFAULT_PALETTE_COLORS と同じ値。共通の表は shared/default_palette.json]
/// }
pub const DEFAULT_PALETTE: [[u8; 3]; 14] = [
    [255, 255, 255],
    [0, 0, 0],
    [255, 80, 80],
    [255, 190, 70],
    [255, 240, 100],
    [90, 210, 130],
    [80, 180, 255],
    [170, 110, 255],
    [64, 64, 64],
    [96, 96, 96],
    [128, 128, 128],
    [160, 160, 160],
    [192, 192, 192],
    [224, 224, 224],
];

#[cfg(test)]
mod tests {
    use super::DEFAULT_PALETTE;

    /// {
    ///   責務: [SHARED_PALETTE: 共通の表のJSONをコンパイル時に取り込む]
    ///   処理: [リポジトリ直下の shared/default_palette.json の内容を文字列として持つ]
    ///   フィールド: [JSON文字列]
    ///   副作用: [なし]
    ///   エラー: [なし]
    ///   補足: [実行時のファイル読込を避けるため include_str! を使う]
    /// }
    const SHARED_PALETTE: &str = include_str!("../../../../shared/default_palette.json");

    /// {
    ///   責務: [parse_hex_list: 16進色の文字列配列をRGBの配列へ変換する]
    ///   処理: [
    ///     1: 引用符で区切った奇数番目の要素のうち、#で始まるものを取り出す
    ///     2: 各色を#RRGGBBとして成分ごとに16進数で読む
    ///   ]
    ///   引数: [text: JSON配列の文字列]
    ///   戻り値: [RGBの3成分の配列。形式が違えばpanicする（テスト専用）]
    /// }
    fn parse_hex_list(text: &str) -> Vec<[u8; 3]> {
        text.split('"')
            .enumerate()
            .filter(|(index, _)| index % 2 == 1)
            .map(|(_, value)| value)
            .filter(|value| value.starts_with('#'))
            .map(|value| {
                assert_eq!(value.len(), 7, "色は#RRGGBB形式であること: {value}");
                let channel = |start: usize| {
                    u8::from_str_radix(&value[start..start + 2], 16).expect("16進数の成分")
                };
                [channel(1), channel(3), channel(5)]
            })
            .collect()
    }

    /// {
    ///   責務: [default_palette_matches_shared_table: Rust版の既定パレットが共通の表と同じ値・並びであることを検証する]
    ///   処理: [
    ///     1: 共通の表のJSONを色の配列へ変換する
    ///     2: Rust版の既定パレットと要素数・順序・値を照合する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn default_palette_matches_shared_table() {
        assert_eq!(parse_hex_list(SHARED_PALETTE), DEFAULT_PALETTE.to_vec());
    }
}
