use hyper_dot_core::canvas::Canvas;
use hyper_dot_core::canvas_limits::DEFAULT_MAX_PIXELS;
use hyper_dot_core::layer_error::LayerError;
use hyper_dot_core::layered_canvas::LayeredCanvas;
use hyper_dot_core::project_json::ProjectJsonError;
use hyper_dot_core::raster::Raster;
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::resolution_field::DetailPolicy;

const RED: [u8; 4] = [255, 0, 0, 255];

/// {
///   責務: [grid: テスト用の正の解像度を作る]
///   処理: [幅と高さを検証してResolutionを生成する]
///   引数: [
///     width: 幅,
///     height: 高さ
///   ]
///   戻り値: [解像度。不正な寸法ならテストを失敗させる]
/// }
fn grid(width: u32, height: u32) -> Resolution {
    Resolution::new(width, height).unwrap()
}

/// {
///   責務: [with_budget: 指定した合計画素数の上限を持つ作品を、公開のJSON読込で作る]
///   処理: [
///     1: 与えた作品をJSONにする
///     2: その上限でJSONを読み直し、上限を格納した作品を返す
///   ]
///   引数: [
///     document: 元になる作品,
///     max_pixels: 合計画素数の上限（画素数）
///   ]
///   戻り値: [上限を持つ作品。読めなければテストを失敗させる]
/// }
fn with_budget(document: &LayeredCanvas, max_pixels: u64) -> LayeredCanvas {
    let text = document.to_json().unwrap();
    LayeredCanvas::from_json_within(&text, max_pixels).unwrap()
}

/// {
///   責務: [new_document_uses_default_budget: 新しい作品は既定の上限（8192 MiB）を持つことを検証する]
///   処理: [4×4の作品を作り、上限と現在の合計画素数を確かめる]
///   引数: []
///   戻り値: [なし、不一致があればassertionで失敗する]
/// }
#[test]
fn new_document_uses_default_budget() {
    let document = LayeredCanvas::new(grid(4, 4)).unwrap();
    assert_eq!(document.pixel_budget(), DEFAULT_MAX_PIXELS);
    assert_eq!(document.pixel_budget(), 2_147_483_648);
    assert_eq!(document.total_pixels(), 16);
}

/// {
///   責務: [add_layer_accepts_exact_budget_and_rejects_one_over: 上限ちょうどは追加でき、超える追加は拒否して状態を変えないことを検証する]
///   処理: [上限32の作品に2層目まで追加し、3層目は拒否され、層数と合計が変わらないことを確かめる]
///   引数: []
///   戻り値: [なし、不一致があればassertionで失敗する]
/// }
#[test]
fn add_layer_accepts_exact_budget_and_rejects_one_over() {
    let mut document = with_budget(&LayeredCanvas::new(grid(4, 4)).unwrap(), 32);
    document.add_layer("上").unwrap();
    assert_eq!(document.total_pixels(), 32);
    assert_eq!(
        document.add_layer("さらに上"),
        Err(LayerError::PixelBudgetExceeded {
            needed_pixels: 48,
            max_pixels: 32,
        })
    );
    assert_eq!(document.layer_names().len(), 2);
    assert_eq!(document.total_pixels(), 32);
}

/// {
///   責務: [add_raster_layer_is_checked: 取込むラスタの画素数も合計に足して判定することを検証する]
///   処理: [上限20の作品に4×4のラスタを取り込むと拒否され、上限32なら通ることを確かめる]
///   引数: []
///   戻り値: [なし、不一致があればassertionで失敗する]
/// }
#[test]
fn add_raster_layer_is_checked() {
    let raster = || Raster::new(grid(4, 4)).unwrap();
    let mut small = with_budget(&LayeredCanvas::new(grid(4, 4)).unwrap(), 20);
    assert_eq!(
        small.add_raster_layer("取込", raster()),
        Err(LayerError::PixelBudgetExceeded {
            needed_pixels: 32,
            max_pixels: 20,
        })
    );
    assert_eq!(small.layer_names().len(), 1);
    let mut exact = with_budget(&LayeredCanvas::new(grid(4, 4)).unwrap(), 32);
    exact.add_raster_layer("取込", raster()).unwrap();
    assert_eq!(exact.total_pixels(), 32);
}

/// {
///   責務: [load_rejects_when_total_exceeds_budget: 読込は全レイヤーの合計が上限を超えると拒否することを検証する]
///   処理: [2層（合計32）の作品を作り、上限31では拒否、上限32では通り、上限が格納されることを確かめる]
///   引数: []
///   戻り値: [なし、不一致があればassertionで失敗する]
/// }
#[test]
fn load_rejects_when_total_exceeds_budget() {
    let mut source = LayeredCanvas::new(grid(4, 4)).unwrap();
    source.add_layer("上").unwrap();
    let text = source.to_json().unwrap();
    assert!(matches!(
        LayeredCanvas::from_json_within(&text, 31),
        Err(ProjectJsonError::PixelBudgetExceeded {
            needed_pixels: 32,
            max_pixels: 31,
        })
    ));
    let loaded = LayeredCanvas::from_json_within(&text, 32).unwrap();
    assert_eq!(loaded.pixel_budget(), 32);
    assert_eq!(loaded.total_pixels(), 32);
}

/// {
///   責務: [from_canvas_within_checks_single_canvas: 単一Canvasの読込も上限で判定することを検証する]
///   処理: [4×4のCanvasを上限15で包むと拒否し、上限16では通ることを確かめる]
///   引数: []
///   戻り値: [なし、不一致があればassertionで失敗する]
/// }
#[test]
fn from_canvas_within_checks_single_canvas() {
    let canvas = || Canvas::new(grid(4, 4)).unwrap();
    assert_eq!(
        LayeredCanvas::from_canvas_within(canvas(), 15),
        Err(LayerError::PixelBudgetExceeded {
            needed_pixels: 16,
            max_pixels: 15,
        })
    );
    let document = LayeredCanvas::from_canvas_within(canvas(), 16).unwrap();
    assert_eq!(document.total_pixels(), 16);
    assert_eq!(document.pixel_budget(), 16);
}

/// {
///   責務: [detail_counts_toward_total: 保持細部の追加が合計画素数を増やすことを検証する]
///   処理: [4×4の作品で細部を分割して子セルを描き、合計が増えることを確かめる]
///   引数: []
///   戻り値: [なし、不一致があればassertionで失敗する]
/// }
#[test]
fn detail_counts_toward_total() {
    let mut document = LayeredCanvas::new(grid(4, 4)).unwrap();
    let before = document.total_pixels();
    document.split_cell(1, 1).unwrap();
    document
        .paint_child(1, 1, (1, 0), RED, DetailPolicy::Preserve)
        .unwrap();
    assert!(
        document.total_pixels() > before,
        "細部の分だけ合計が増える: before={before} after={}",
        document.total_pixels()
    );
}
