//! 取り込んだ画像をキャンバスへ合わせる（参照実装 `PixelBackend.import_image` と同じ規則）。

use crate::layer_error::LayerError;
use crate::layered_canvas::LayeredCanvas;
use crate::raster::{Raster, RasterError};
use crate::resolution::Resolution;

/// 取り込んだ画像のレイヤーに付ける基本の名前。
const IMAGE_LAYER_NAME: &str = "画像";

/// {
///   責務: [fit_dimensions: 画像をキャンバスへ収める縮小後の大きさを求める（拡大はしない）]
///   処理: [
///     1: ratio = min(1.0, W/w, H/h) を倍精度で求める（参照実装と同じ）
///     2: 各辺を w*ratio・h*ratio にして偶数丸め（Pythonのround）し、最小1にする
///   ]
///   引数: [
///     image: 画像の幅と高さ
///     canvas: キャンバスの幅と高さ
///   ]
///   戻り値: [縮小後の幅と高さ]
/// }
fn fit_dimensions(image: (u32, u32), canvas: (u32, u32)) -> (u32, u32) {
    let (w, h) = (f64::from(image.0), f64::from(image.1));
    let ratio = 1.0_f64
        .min(f64::from(canvas.0) / w)
        .min(f64::from(canvas.1) / h);
    let side = |value: f64| (value * ratio).round_ties_even().max(1.0) as u32;
    (side(w), side(h))
}

/// {
///   責務: [nearest_sources: 縮小後の各位置が参照する元の位置を、Pillowの最近傍と同じ計算で求める]
///   処理: [
///     1: scale = 元の長さ / 縮小後の長さ を倍精度で求める
///     2: 開始位置 scale * 0.5 から scale ずつ足し込み、各位置を切り捨てる（Pillowの実装と同じ。掛け算や整数の式は境界で1ずれる）
///     3: 元の範囲を超えないよう丸める
///   ]
///   引数: [
///     source_len: 元の長さ
///     target_len: 縮小後の長さ
///   ]
///   戻り値: [縮小後の各位置に対する元の位置]
/// }
fn nearest_sources(source_len: u32, target_len: u32) -> Vec<u32> {
    let scale = f64::from(source_len) / f64::from(target_len);
    let mut position = scale * 0.5;
    (0..target_len)
        .map(|_| {
            let index = (position as u32).min(source_len - 1);
            position += scale;
            index
        })
        .collect()
}

/// {
///   責務: [fit_image: 画像を縦横比を保って最近傍で縮小し、透明のキャンバスの中央へ置く]
///   処理: [
///     1: 縮小後の大きさを求める（拡大しない）
///     2: 出力の画素xは入力の floor((x + 0.5) * w / target_w) を、Pillowと同じ倍精度の足し込みで求めて使う
///     3: 透明のキャンバスの ((W - tw) / 2, (H - th) / 2)（切り捨て）へ置く
///   ]
///   引数: [
///     image: 取り込んだRGBA画像
///     canvas: キャンバスの解像度
///   ]
///   戻り値: [キャンバスと同じ大きさのラスタ、確保できなければ失敗]
/// }
pub fn fit_image(image: &Raster, canvas: Resolution) -> Result<Raster, RasterError> {
    let (w, h) = (image.resolution().width(), image.resolution().height());
    let (tw, th) = fit_dimensions((w, h), (canvas.width(), canvas.height()));
    let mut fitted = Raster::new(canvas)?;
    let left = (canvas.width() - tw) / 2;
    let top = (canvas.height() - th) / 2;
    let columns = nearest_sources(w, tw);
    let rows = nearest_sources(h, th);
    for (y, &sy) in (0..th).zip(&rows) {
        for (x, &sx) in (0..tw).zip(&columns) {
            fitted.paint(left + x, top + y, image.sample(sx, sy)?);
        }
    }
    Ok(fitted)
}

/// {
///   責務: [image_layer_name: 既存の名前と重ならない画像レイヤー名を決める]
///   処理: [
///     1: 「画像」が空いていればそれを使う
///     2: 使われていれば「画像2」「画像3」…と、最初に空いた名前を使う
///   ]
///   引数: [
///     existing: 既存のレイヤー名
///   ]
///   戻り値: [重ならないレイヤー名]
/// }
fn image_layer_name(existing: &[&str]) -> String {
    let mut name = IMAGE_LAYER_NAME.to_owned();
    let mut number = 2_u32;
    while existing.contains(&name.as_str()) {
        name = format!("{IMAGE_LAYER_NAME}{number}");
        number += 1;
    }
    name
}

/// {
///   責務: [add_image_layer: 画像を通常のレイヤーとして最上位へ追加する]
///   処理: [
///     1: 画像を作品の解像度へ合わせる（縮小・中央配置・拡大なし）
///     2: 重ならない名前で通常の（背景でない）レイヤーを最上位へ追加し、追加前の状態を履歴へ記録する
///     3: 既存のレイヤー・解像度・選択は変えない。失敗した場合は作品を変えない
///   ]
///   引数: [
///     document: 変更する作品
///     image: 取り込んだRGBA画像
///   ]
///   戻り値: [成功時は単位値、確保・層数上限の失敗は作品を変えずエラー]
/// }
pub fn add_image_layer(document: &mut LayeredCanvas, image: &Raster) -> Result<(), LayerError> {
    let fitted = fit_image(image, document.resolution())?;
    let name = image_layer_name(&document.layer_names());
    document.add_raster_layer(&name, fitted)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// {
    ///   責務: [gradient: 各画素が座標を表すラスタを作る]
    ///   処理: [
    ///     1: 画素ごとに[x, y, 255, 255]を置く
    ///   ]
    ///   引数: [
    ///     w: 幅
    ///     h: 高さ
    ///   ]
    ///   戻り値: [ラスタ]
    /// }
    fn gradient(w: u32, h: u32) -> Raster {
        let mut raster = Raster::new(Resolution::new(w, h).unwrap()).unwrap();
        for y in 0..h {
            for x in 0..w {
                raster.paint(x, y, [x as u8, y as u8, 255, 255]);
            }
        }
        raster
    }

    /// {
    ///   責務: [small_image_is_centered_not_enlarged: 小さい画像が拡大されず切り捨ての中央へ置かれる]
    ///   処理: [
    ///     1: 3x2を8x7へ置き、位置(2,2)から画素が並び周りが透明なことを確認する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし]
    /// }
    #[test]
    fn small_image_is_centered_not_enlarged() {
        let fitted = fit_image(&gradient(3, 2), Resolution::new(8, 7).unwrap()).unwrap();
        assert_eq!(fitted.sample(2, 2).unwrap(), [0, 0, 255, 255]);
        assert_eq!(fitted.sample(4, 3).unwrap(), [2, 1, 255, 255]);
        assert_eq!(fitted.sample(1, 2).unwrap(), [0, 0, 0, 0]);
        assert_eq!(fitted.sample(5, 3).unwrap(), [0, 0, 0, 0]);
        assert_eq!(fitted.sample(2, 4).unwrap(), [0, 0, 0, 0]);
    }

    /// {
    ///   責務: [large_image_is_shrunk_keeping_aspect: 大きい画像が縦横比を保って縮小される]
    ///   処理: [
    ///     1: 20x10を4x4へ合わせると4x2になり、上下1行ずつが透明なことを確認する
    ///     2: 最近傍の元座標が floor((x+0.5)*w/tw) と一致することを確認する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし]
    /// }
    #[test]
    fn large_image_is_shrunk_keeping_aspect() {
        let fitted = fit_image(&gradient(20, 10), Resolution::new(4, 4).unwrap()).unwrap();
        assert_eq!(fit_dimensions((20, 10), (4, 4)), (4, 2));
        assert_eq!(fitted.sample(0, 0).unwrap(), [0, 0, 0, 0]);
        assert_eq!(fitted.sample(0, 3).unwrap(), [0, 0, 0, 0]);
        assert_eq!(fitted.sample(0, 1).unwrap(), [2, 2, 255, 255]);
        assert_eq!(fitted.sample(3, 2).unwrap(), [17, 7, 255, 255]);
    }

    /// {
    ///   責務: [rounding_uses_banker_and_minimum_one: 偶数丸めと最小1が参照実装と同じ]
    ///   処理: [
    ///     1: 5x1を2x2へ（ratio=0.4、幅2.0・高さ0.4）合わせると高さが1になる
    ///     2: 丸めが0.5ちょうどになる場合は偶数へ寄る
    ///   ]
    ///   引数: []
    ///   戻り値: [なし]
    /// }
    #[test]
    fn rounding_uses_banker_and_minimum_one() {
        assert_eq!(fit_dimensions((5, 1), (2, 2)), (2, 1));
        assert_eq!(fit_dimensions((5, 3), (1, 1)), (1, 1));
        // ratio=0.5: 2.5 は偶数の2、1.5 は偶数の2へ丸める。
        assert_eq!(fit_dimensions((5, 6), (3, 3)), (2, 3));
        assert_eq!(fit_dimensions((3, 6), (4, 3)), (2, 3));
        assert_eq!(fit_dimensions((3, 5), (4, 4)), (2, 4));
    }

    /// {
    ///   責務: [nearest_matches_pillow_at_float_boundary: 掛け算では1ずれる境界でPillowと同じ元位置になる]
    ///   処理: [
    ///     1: 32から21への縮小で、位置10がPillow（Python）の結果である15を参照することを確認する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし]
    /// }
    #[test]
    fn nearest_matches_pillow_at_float_boundary() {
        let sources = nearest_sources(32, 21);
        assert_eq!(sources[10], 15);
        assert_eq!(sources[9], 14);
        assert_eq!(sources[11], 17);
    }

    /// {
    ///   責務: [add_layer_keeps_existing_and_selection: 画像が最上位の通常レイヤーとして加わり、既存が残る]
    ///   処理: [
    ///     1: 背景に1画素を塗った作品へ2x2の画像を追加する
    ///     2: 層数・名前・解像度・選択・背景の画素・透明部分を確認し、Undoで元へ戻ることを確認する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし]
    /// }
    #[test]
    fn add_layer_keeps_existing_and_selection() {
        let canvas = Resolution::new(6, 4).unwrap();
        let mut document = LayeredCanvas::new(canvas).unwrap();
        document
            .paint(
                0,
                0,
                [1, 2, 3, 255],
                crate::resolution_field::DetailPolicy::Preserve,
            )
            .unwrap();
        let mut image = Raster::new(Resolution::new(2, 2).unwrap()).unwrap();
        image.paint(0, 0, [9, 9, 9, 255]);
        add_image_layer(&mut document, &image).unwrap();
        assert_eq!(document.resolution(), canvas);
        assert_eq!(document.layer_names(), ["背景", "画像"]);
        assert_eq!(document.active_layer(), "背景");
        assert_eq!(
            document.layer("背景").unwrap().sample(0, 0).unwrap(),
            [1, 2, 3, 255]
        );
        let top = document.layer("画像").unwrap();
        assert_eq!(top.sample(2, 1).unwrap(), [9, 9, 9, 255]);
        assert_eq!(top.sample(3, 1).unwrap()[3], 0);
        assert!(document.undo().unwrap());
        assert_eq!(document.layer_names(), ["背景"]);
    }

    /// {
    ///   責務: [image_layer_names_do_not_collide: 画像レイヤー名が既存と重ならない]
    ///   処理: [
    ///     1: 「画像」「画像2」が使われている場合に「画像3」になることを確認する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし]
    /// }
    #[test]
    fn image_layer_names_do_not_collide() {
        assert_eq!(image_layer_name(&["背景"]), "画像");
        assert_eq!(image_layer_name(&["背景", "画像", "画像2"]), "画像3");
    }
}
