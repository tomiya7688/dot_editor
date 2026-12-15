//! 任意の色を選ぶダイアログの色の計算（RGB・HSV・カラーコード）。画面には依存しない。
//! 挙動は `src/color_model.py` と同じにし、テストで境界の値を確かめる。

/// {
///   責務: [CODE_FORMAT_HINT: カラーコードの不正時に出す正しい形式の案内]
///   処理: [固定の文字列を保持する]
///   フィールド: [日本語の案内文（「正しい形式: #RRGGBB」を含む）]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [Python版の CODE_FORMAT_HINT と同じ文字列]
/// }
pub const CODE_FORMAT_HINT: &str = "正しい形式: #RRGGBB";

/// {
///   責務: [HUE_MAX: 色相の上限（度）]
///   処理: [色相は0以上360未満で扱う]
///   フィールド: [360.0]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [Python版の HUE_MAX と同じ単位]
/// }
pub const HUE_MAX: f32 = 360.0;

/// {
///   責務: [PERCENT_MAX: 彩度と明度の上限（%）]
///   処理: [彩度と明度は0〜100で扱う]
///   フィールド: [100.0]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [Python版の PERCENT_MAX と同じ単位]
/// }
pub const PERCENT_MAX: f32 = 100.0;

/// {
///   責務: [ColorCodeError: カラーコードを解析できなかった理由を種類で表す]
///   フィールド: [
///     Empty: 空の入力,
///     Length: 桁数が3桁でも6桁でもない（入力の桁数を持つ）,
///     NotHex: 16進数でない文字を含む
///   ]
///   副作用: [なし]
///   エラー: [なし（この列挙体自体が失敗を表す）]
///   補足: [message で利用者向けの日本語の説明を得る。説明には CODE_FORMAT_HINT を含む]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ColorCodeError {
    Empty,
    Length(usize),
    NotHex,
}

impl ColorCodeError {
    /// {
    ///   責務: [message: 失敗の理由を利用者向けの日本語の説明にする]
    ///   処理: [種類ごとの説明を作り、正しい形式の案内を末尾に付ける]
    ///   引数: [なし]
    ///   戻り値: [日本語の説明の文字列]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn message(&self) -> String {
        match self {
            Self::Empty => format!("カラーコードが空です。{CODE_FORMAT_HINT}"),
            Self::Length(count) => {
                format!("カラーコードの桁数が違います（{count}桁）。{CODE_FORMAT_HINT}")
            }
            Self::NotHex => {
                format!("カラーコードに16進数でない文字があります。{CODE_FORMAT_HINT}")
            }
        }
    }
}

/// {
///   責務: [rgb_to_hsv: RGBの色を色相・彩度・明度へ変える]
///   処理: [
///     1: 各成分を0〜1へ直す
///     2: 最大値と最小値の差から色相を求める（無彩色の色相は0）
///     3: 色相を0〜360、彩度と明度を0〜100へ広げる
///   ]
///   引数: [rgb: 赤・緑・青（0〜255）]
///   戻り値: [色相（0〜360）・彩度（0〜100）・明度（0〜100）の組。丸めはしない]
///   副作用: [なし]
///   エラー: [なし]
/// }
pub fn rgb_to_hsv(rgb: [u8; 3]) -> [f32; 3] {
    let red = f32::from(rgb[0]) / 255.0;
    let green = f32::from(rgb[1]) / 255.0;
    let blue = f32::from(rgb[2]) / 255.0;
    let max = red.max(green).max(blue);
    let min = red.min(green).min(blue);
    let delta = max - min;
    let saturation = if max == 0.0 { 0.0 } else { delta / max };
    let hue_sector = if delta == 0.0 {
        0.0
    } else if max == red {
        ((green - blue) / delta).rem_euclid(6.0)
    } else if max == green {
        (blue - red) / delta + 2.0
    } else {
        (red - green) / delta + 4.0
    };
    [
        hue_sector * 60.0,
        saturation * PERCENT_MAX,
        max * PERCENT_MAX,
    ]
}

/// {
///   責務: [hsv_to_rgb: 色相・彩度・明度の色をRGBへ変える]
///   処理: [
///     1: 色相を60度ずつの区間に分け、区間ごとの式で0〜1のRGBを求める
///     2: 各成分を四捨五入して0〜255の整数にする
///   ]
///   引数: [h: 色相（0〜360。範囲外は360で割った余りとして扱う）, s: 彩度（0〜100）, v: 明度（0〜100）]
///   戻り値: [赤・緑・青（0〜255）]
///   副作用: [なし]
///   エラー: [なし（範囲外の値は端へ収める）]
/// }
pub fn hsv_to_rgb(h: f32, s: f32, v: f32) -> [u8; 3] {
    let hue = h.rem_euclid(HUE_MAX) / 60.0;
    let saturation = (s / PERCENT_MAX).clamp(0.0, 1.0);
    let value = (v / PERCENT_MAX).clamp(0.0, 1.0);
    let sector = hue.floor();
    let fraction = hue - sector;
    let p = value * (1.0 - saturation);
    let q = value * (1.0 - fraction * saturation);
    let t = value * (1.0 - (1.0 - fraction) * saturation);
    let (red, green, blue) = match (sector as u32) % 6 {
        0 => (value, t, p),
        1 => (q, value, p),
        2 => (p, value, t),
        3 => (p, q, value),
        4 => (t, p, value),
        _ => (value, p, q),
    };
    [to_channel(red), to_channel(green), to_channel(blue)]
}

/// {
///   責務: [to_channel: 0〜1の小数を0〜255の整数へ四捨五入で変える]
///   処理: [255倍して0.5を足し、切り捨てる。範囲外は0か255に収める]
///   引数: [value: 0〜1の小数]
///   戻り値: [0〜255の整数]
///   副作用: [なし]
///   エラー: [なし]
/// }
fn to_channel(value: f32) -> u8 {
    (value * 255.0 + 0.5).floor().clamp(0.0, 255.0) as u8
}

/// {
///   責務: [format_hex: 色を #RRGGBB の表示文字列にする]
///   処理: [各成分を2桁の大文字の16進数にして先頭に#を付ける]
///   引数: [rgb: 赤・緑・青（0〜255）]
///   戻り値: [例 #FF8000 の7文字の文字列]
///   副作用: [なし]
///   エラー: [なし]
/// }
pub fn format_hex(rgb: [u8; 3]) -> String {
    format!("#{:02X}{:02X}{:02X}", rgb[0], rgb[1], rgb[2])
}

/// {
///   責務: [parse_hex: カラーコード（#RRGGBB・#RGB・#は省略可）を色にする]
///   処理: [
///     1: 前後の空白を除き、先頭の#が1つあれば外す
///     2: 空なら Empty、桁数が3でも6でもなければ Length を返す
///     3: 16進数でない文字があれば NotHex を返す
///     4: 3桁は各桁を2回並べて6桁にし、大文字・小文字は区別しない
///   ]
///   引数: [text: 入力された文字列]
///   戻り値: [成功時は赤・緑・青（0〜255）、失敗時は ColorCodeError]
///   副作用: [なし]
///   エラー: [ColorCodeError（空・桁数違い・16進数でない文字）]
/// }
pub fn parse_hex(text: &str) -> Result<[u8; 3], ColorCodeError> {
    let trimmed = text.trim();
    let body = trimmed.strip_prefix('#').unwrap_or(trimmed);
    if body.is_empty() {
        return Err(ColorCodeError::Empty);
    }
    let count = body.chars().count();
    if count != 3 && count != 6 {
        return Err(ColorCodeError::Length(count));
    }
    if !body.chars().all(|ch| ch.is_ascii_hexdigit()) {
        return Err(ColorCodeError::NotHex);
    }
    let digits: Vec<u8> = body
        .chars()
        .map(|ch| ch.to_digit(16).map(|value| value as u8).unwrap_or(0))
        .collect();
    if count == 3 {
        Ok([digits[0] * 17, digits[1] * 17, digits[2] * 17])
    } else {
        Ok([
            digits[0] * 16 + digits[1],
            digits[2] * 16 + digits[3],
            digits[4] * 16 + digits[5],
        ])
    }
}

#[cfg(test)]
mod tests {
    use super::{ColorCodeError, format_hex, hsv_to_rgb, parse_hex, rgb_to_hsv};

    /// {
    ///   責務: [rgb_to_hsv_known_values: 代表的な色のHSVの値を確かめる]
    ///   処理: [赤・黄・緑・白・黒・灰色の値を期待値と比べる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn rgb_to_hsv_known_values() {
        assert_eq!(rgb_to_hsv([255, 0, 0]), [0.0, 100.0, 100.0]);
        assert_eq!(rgb_to_hsv([255, 255, 0]), [60.0, 100.0, 100.0]);
        assert_eq!(rgb_to_hsv([0, 255, 0]), [120.0, 100.0, 100.0]);
        assert_eq!(rgb_to_hsv([0, 0, 255]), [240.0, 100.0, 100.0]);
        assert_eq!(rgb_to_hsv([255, 255, 255]), [0.0, 0.0, 100.0]);
        assert_eq!(rgb_to_hsv([0, 0, 0]), [0.0, 0.0, 0.0]);
        assert_eq!(
            rgb_to_hsv([128, 128, 128]),
            [0.0, 0.0, 128.0 / 255.0 * 100.0]
        );
    }

    /// {
    ///   責務: [rgb_to_hsv_hue_wraps_into_range: 赤寄りの紫が負の色相にならないことを確かめる]
    ///   処理: [色相の区間の境界の色を変換し、0以上360未満に収まることを見る]
    ///   引数: []
    ///   戻り値: [なし、範囲外があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn rgb_to_hsv_hue_wraps_into_range() {
        let hue = rgb_to_hsv([255, 0, 128])[0];
        assert!((0.0..360.0).contains(&hue), "{hue}");
        assert!((hue - 329.88).abs() < 0.01, "{hue}");
    }

    /// {
    ///   責務: [hsv_round_trip_is_exact_for_all_channels: RGB→HSV→RGBで全成分の値が戻ることを確かめる]
    ///   処理: [0〜255を刻みで変えた色を変換し往復させ、元の色と一致するかを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn hsv_round_trip_is_exact_for_all_channels() {
        for red in (0..=255).step_by(17) {
            for green in (0..=255).step_by(17) {
                for blue in (0..=255).step_by(5) {
                    let rgb = [red, green, blue];
                    let [h, s, v] = rgb_to_hsv(rgb);
                    assert_eq!(hsv_to_rgb(h, s, v), rgb, "{rgb:?} hsv=({h},{s},{v})");
                }
            }
        }
    }

    /// {
    ///   責務: [hsv_to_rgb_hue_360_is_red: 色相360を0と同じ赤として扱うことを確かめる]
    ///   処理: [色相360と0と負の色相の結果を比べる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn hsv_to_rgb_hue_360_is_red() {
        assert_eq!(hsv_to_rgb(360.0, 100.0, 100.0), [255, 0, 0]);
        assert_eq!(hsv_to_rgb(0.0, 100.0, 100.0), [255, 0, 0]);
        assert_eq!(
            hsv_to_rgb(-120.0, 100.0, 100.0),
            hsv_to_rgb(240.0, 100.0, 100.0)
        );
    }

    /// {
    ///   責務: [hsv_to_rgb_clamps_out_of_range: 範囲外の彩度・明度を端へ収めることを確かめる]
    ///   処理: [彩度と明度に範囲外の値を与え、端の値と同じ色になるかを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn hsv_to_rgb_clamps_out_of_range() {
        assert_eq!(hsv_to_rgb(0.0, 150.0, 100.0), hsv_to_rgb(0.0, 100.0, 100.0));
        assert_eq!(hsv_to_rgb(0.0, -5.0, 100.0), [255, 255, 255]);
        assert_eq!(hsv_to_rgb(0.0, 0.0, 120.0), [255, 255, 255]);
    }

    /// {
    ///   責務: [format_hex_is_uppercase_seven_chars: 表示文字列が#と大文字の6桁になることを確かめる]
    ///   処理: [代表的な色を文字列にして期待値と比べる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn format_hex_is_uppercase_seven_chars() {
        assert_eq!(format_hex([255, 128, 0]), "#FF8000");
        assert_eq!(format_hex([0, 0, 10]), "#00000A");
    }

    /// {
    ///   責務: [parse_hex_accepts_long_and_short_forms: 6桁と3桁の形式、#の省略、大小文字を受け付けることを確かめる]
    ///   処理: [同じ色を複数の書き方で解析し、同じ結果になるかを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn parse_hex_accepts_long_and_short_forms() {
        assert_eq!(parse_hex("#ff8000"), Ok([255, 128, 0]));
        assert_eq!(parse_hex("FF8000"), Ok([255, 128, 0]));
        assert_eq!(parse_hex("  #Ff8000 "), Ok([255, 128, 0]));
        assert_eq!(parse_hex("#f80"), Ok([255, 136, 0]));
        assert_eq!(parse_hex("f80"), Ok([255, 136, 0]));
    }

    /// {
    ///   責務: [parse_hex_rejects_bad_input: 空・桁数違い・16進数でない文字を種類つきで退けることを確かめる]
    ///   処理: [不正な入力ごとに期待する ColorCodeError を比べる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn parse_hex_rejects_bad_input() {
        assert_eq!(parse_hex(""), Err(ColorCodeError::Empty));
        assert_eq!(parse_hex("#"), Err(ColorCodeError::Empty));
        assert_eq!(parse_hex("   "), Err(ColorCodeError::Empty));
        assert_eq!(parse_hex("#ff"), Err(ColorCodeError::Length(2)));
        assert_eq!(parse_hex("#ff80001"), Err(ColorCodeError::Length(7)));
        assert_eq!(parse_hex("#ggg000"), Err(ColorCodeError::NotHex));
        assert_eq!(parse_hex("##ff8000"), Err(ColorCodeError::Length(7)));
        assert_eq!(parse_hex("#ff80g0"), Err(ColorCodeError::NotHex));
    }

    /// {
    ///   責務: [error_message_contains_format_hint: どの失敗の説明にも正しい形式の案内が入ることを確かめる]
    ///   処理: [3種類の失敗の説明を作り、案内の文字列を含むかを見る]
    ///   引数: []
    ///   戻り値: [なし、含まなければassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn error_message_contains_format_hint() {
        for error in [
            ColorCodeError::Empty,
            ColorCodeError::Length(4),
            ColorCodeError::NotHex,
        ] {
            assert!(error.message().contains("正しい形式: #RRGGBB"), "{error:?}");
        }
    }
}
