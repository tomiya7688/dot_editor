use hyper_dot_core::canvas::CanvasError;
use hyper_dot_core::layer_error::LayerError;
use hyper_dot_core::layered_canvas::LayeredCanvas;
use hyper_dot_core::raster::{Color, RasterError};
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::resolution_field::DetailPolicy;

const RED: Color = [255, 0, 0, 255];

/// {
///   責務: [grid: テスト用の正の解像度を作る]
///   処理: [
///     1: 幅と高さを検証してResolutionを生成する
///   ]
///   引数: [
///     width: 対象領域の幅
///     height: 対象領域の高さ
///   ]
///   戻り値: [解像度、不正な寸法ならテストを失敗させる]
/// }
fn grid(width: u32, height: u32) -> Resolution {
    Resolution::new(width, height).unwrap()
}

/// {
///   責務: [canvas_of: 指定解像度の空の作品を作る]
///   処理: [
///     1: LayeredCanvasを生成し、失敗すればテストを失敗させる
///   ]
///   引数: [
///     width: 作品の幅
///     height: 作品の高さ
///   ]
///   戻り値: [空の作品]
/// }
fn canvas_of(width: u32, height: u32) -> LayeredCanvas {
    LayeredCanvas::new(grid(width, height)).unwrap()
}

/// {
///   責務: [upscale_doubles_both_sides: 解像度アップが縦横を2倍にし履歴へ記録することを検証する]
///   処理: [
///     1: 16×8の作品を用意する
///     2: upscaleを呼び、32×16になり変更ありを返すことをassertで比較する
///     3: undoで元の解像度へ戻ることをassertで比較する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn upscale_doubles_both_sides() {
    let mut canvas = canvas_of(16, 8);
    assert_eq!(canvas.upscale(), Ok(true));
    assert_eq!(canvas.resolution(), grid(32, 16));
    assert!(canvas.undo().unwrap());
    assert_eq!(canvas.resolution(), grid(16, 8));
}

/// {
///   責務: [upscale_over_dimension_limit_keeps_work: 辺の上限を超える解像度アップは変更せずエラーにすることを検証する]
///   処理: [
///     1: 8192×1の作品を用意する
///     2: upscaleを呼び、寸法超過のエラーになることをassertで比較する
///     3: 解像度と履歴（取り消し不可）が変わらないことをassertで比較する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn upscale_over_dimension_limit_keeps_work() {
    let mut canvas = canvas_of(8192, 1);
    assert_eq!(
        canvas.upscale(),
        Err(LayerError::Canvas(CanvasError::Raster(
            RasterError::DimensionLimitExceeded {
                width: 16384,
                height: 2,
            }
        )))
    );
    assert_eq!(canvas.resolution(), grid(8192, 1));
    assert!(!canvas.can_undo());
}

/// {
///   責務: [upscale_over_pixel_budget_keeps_work: 総画素数の上限を超える解像度アップは変更せずエラーにすることを検証する]
///   処理: [
///     1: 4096×4096の作品を用意する（上限内）
///     2: upscaleで8192×8192（総数超過）になりエラーになることをassertで比較する
///     3: 解像度が変わらないことをassertで比較する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn upscale_over_pixel_budget_keeps_work() {
    let mut canvas = canvas_of(4096, 4096);
    assert_eq!(
        canvas.upscale(),
        Err(LayerError::Canvas(CanvasError::Raster(
            RasterError::PixelBudgetExceeded
        )))
    );
    assert_eq!(canvas.resolution(), grid(4096, 4096));
}

/// {
///   責務: [halve_rounds_odd_sides_down: 奇数の辺を切り捨てて半分にすることを検証する]
///   処理: [
///     1: 15×9の作品を用意する
///     2: halveを呼び、7×4になり変更ありを返すことをassertで比較する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn halve_rounds_odd_sides_down() {
    let mut canvas = canvas_of(15, 9);
    assert_eq!(canvas.halve(), Ok(true));
    assert_eq!(canvas.resolution(), grid(7, 4));
}

/// {
///   責務: [halve_keeps_minimum_one: 減らしても各辺は最小1になることを検証する]
///   処理: [
///     1: 1×6の作品でhalveを呼び、1×3になることをassertで比較する
///     2: 1×3で再度halveを呼び、1×1になることをassertで比較する
///     3: 1×1でhalveを呼び、変更なし（false）になることをassertで比較する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn halve_keeps_minimum_one() {
    let mut canvas = canvas_of(1, 6);
    assert_eq!(canvas.halve(), Ok(true));
    assert_eq!(canvas.resolution(), grid(1, 3));
    assert_eq!(canvas.halve(), Ok(true));
    assert_eq!(canvas.resolution(), grid(1, 1));
    assert_eq!(canvas.halve(), Ok(false));
    assert_eq!(canvas.resolution(), grid(1, 1));
}

/// {
///   責務: [halve_then_undo_restores_detail: 減らした後の取り消しで、細部を含む元の画素へ戻ることを検証する]
///   処理: [
///     1: 4×4の作品の左上へ赤を描く
///     2: halveで2×2にし、変更ありを返すことをassertで比較する
///     3: undoで4×4へ戻り、左上の赤が残っていることをassertで比較する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
///   補足: [減らした直後の親画素の色は細部の見え方に依るため、ここでは比較しない]
/// }
#[test]
fn halve_then_undo_restores_detail() {
    let mut canvas = canvas_of(4, 4);
    canvas.paint(0, 0, RED, DetailPolicy::Preserve).unwrap();
    assert_eq!(canvas.halve(), Ok(true));
    assert_eq!(canvas.resolution(), grid(2, 2));
    assert!(canvas.undo().unwrap());
    assert_eq!(canvas.resolution(), grid(4, 4));
    assert_eq!(canvas.sample(0, 0).unwrap(), RED);
}

/// {
///   責務: [resize_within_limits_accepts_exact_pixel_budget: 総画素数の上限ちょうどの任意の大きさを受け付けることを検証する]
///   処理: [
///     1: 4×4の作品を用意する
///     2: 8192×4050（総数の上限ちょうど）へ変えてOk(true)になることをassertで比較する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn resize_within_limits_accepts_exact_pixel_budget() {
    let mut canvas = canvas_of(4, 4);
    assert_eq!(canvas.resize_within_limits(grid(8192, 4050)), Ok(true));
    assert_eq!(canvas.resolution(), grid(8192, 4050));
}

/// {
///   責務: [resize_within_limits_rejects_over_limit: 上限超過の任意の大きさを変更せずエラーにすることを検証する]
///   処理: [
///     1: 4×4の作品を用意する
///     2: 8192×8192（総数超過）へresize_within_limitsを呼び、エラーになることをassertで比較する
///     3: 解像度が変わらないことをassertで比較する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn resize_within_limits_rejects_over_limit() {
    let mut canvas = canvas_of(4, 4);
    assert!(canvas.resize_within_limits(grid(8192, 8192)).is_err());
    assert_eq!(canvas.resolution(), grid(4, 4));
}
