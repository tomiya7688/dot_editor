//! ブラウザ（wasm32）向けの入口と、ファイルの出し入れの接着部。作品の保存はダウンロード、読込はドラッグ＆ドロップ、パレットはlocalStorageへ。

use std::cell::RefCell;
use std::path::{Path, PathBuf};
use std::rc::Rc;

use eframe::egui;
use hyper_dot_core::palette_store::{PaletteStoreError, Rgb, SavedPalette};
use wasm_bindgen::JsCast;

use crate::GuiApp;
use crate::app_discard::DiscardAction;
use crate::file_store::{MemoryStore, PaletteStore, WorkStore};
use crate::session::Session;

/// キャンバス要素のid（index.html と合わせる）
const CANVAS_ID: &str = "hyper_dot_canvas";
/// パレットを入れるlocalStorageの鍵
const PALETTE_KEY: &str = "hyper-dot-palettes";
/// パレットの仮想ファイル名
const PALETTE_FILE: &str = "palettes.json";

///  {
///    責務: [WebStore: ブラウザ用の保存先。メモリ上の仮想ファイルを土台に、保存でダウンロード、パレットでlocalStorageへの書き込みを足す]
///    フィールド: [mem: 土台のメモリ実装（アップロードの受け口でもある）]
///    補足: [作品の読込は、ドロップされたファイルを mem へ置いてから load_work を呼ぶ]
/// }
#[derive(Clone, Default)]
struct WebStore {
    mem: MemoryStore,
}

impl WebStore {
    ///  {
    ///    責務: [persist_palettes: パレットの仮想ファイルをlocalStorageへ写す]
    ///    処理: [中身を文字列にして保存する。使えない環境では何もしない（画面内の保存は有効のまま）]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn persist_palettes(&self) {
        let Some(bytes) = self.mem.get(Path::new(PALETTE_FILE)) else {
            return;
        };
        if let (Some(storage), Ok(text)) = (local_storage(), String::from_utf8(bytes)) {
            let _ = storage.set_item(PALETTE_KEY, &text);
        }
    }

    ///  {
    ///    責務: [restore_palettes: 起動時にlocalStorageのパレットを仮想ファイルへ戻す]
    ///    処理: [保存があれば仮想ファイルに置く。無ければ何もしない]
    ///    引数: []
    ///    戻り値: [なし]
    /// }
    fn restore_palettes(&self) {
        if let Some(Ok(Some(text))) = local_storage().map(|storage| storage.get_item(PALETTE_KEY)) {
            self.mem.put(Path::new(PALETTE_FILE), text.into_bytes());
        }
    }
}

impl WorkStore for WebStore {
    ///  {
    ///    責務: [load_work: 仮想ファイル（ドロップ済み）から作品を読む]
    ///    処理: [メモリ実装へ委ねる]
    ///    引数: [path: 名前]
    ///    戻り値: [作品。失敗は説明の文字列]
    /// }
    fn load_work(&self, path: &Path) -> Result<Session, String> {
        self.mem.load_work(path)
    }

    ///  {
    ///    責務: [save_work: 作品を仮想ファイルへ書き、同じ内容をダウンロードさせる]
    ///    処理: [メモリ実装で保存し、その中身をBlobにしてダウンロードする]
    ///    引数: [session: 保存する作品, path: ダウンロード名]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    fn save_work(&self, session: &mut Session, path: &Path) -> Result<(), String> {
        self.mem.save_work(session, path)?;
        let bytes = self.mem.get(path).unwrap_or_default();
        let name = path.file_name().map_or_else(
            || "art.json".to_owned(),
            |name| name.to_string_lossy().into_owned(),
        );
        download(&name, &bytes)
    }
}

impl PaletteStore for WebStore {
    ///  {
    ///    責務: [load_palettes: パレット一覧を読む]
    ///    処理: [メモリ実装へ委ねる]
    ///    引数: [path: 名前]
    ///    戻り値: [一覧。失敗は PaletteStoreError]
    /// }
    fn load_palettes(&self, path: &Path) -> Result<Vec<SavedPalette>, PaletteStoreError> {
        self.mem.load_palettes(path)
    }

    ///  {
    ///    責務: [save_palette: パレットを保存し、localStorageへ写す]
    ///    処理: [メモリ実装で保存し、成功したらlocalStorageへ写す]
    ///    引数: [path: 名前, name: パレット名, colors: 色の並び, replace: 同名を置き換えるなら真]
    ///    戻り値: [成功は Ok(())。失敗は PaletteStoreError]
    /// }
    fn save_palette(
        &self,
        path: &Path,
        name: &str,
        colors: &[Rgb],
        replace: bool,
    ) -> Result<(), PaletteStoreError> {
        self.mem.save_palette(path, name, colors, replace)?;
        self.persist_palettes();
        Ok(())
    }

    ///  {
    ///    責務: [delete_palette: パレットを消し、localStorageへ写す]
    ///    処理: [メモリ実装で削除し、成功したらlocalStorageへ写す]
    ///    引数: [path: 名前, name: 消すパレット名]
    ///    戻り値: [成功は Ok(())。失敗は PaletteStoreError]
    /// }
    fn delete_palette(&self, path: &Path, name: &str) -> Result<(), PaletteStoreError> {
        self.mem.delete_palette(path, name)?;
        self.persist_palettes();
        Ok(())
    }
}

///  {
///    責務: [WebApp: GuiApp を包み、ドロップされた作品ファイルを読み込む]
///    フィールド: [inner: 本体の画面, store: ドロップ内容の置き場, pending: 非同期に読めたドロップの中身（次のフレームで読み込む）]
/// }
struct WebApp {
    inner: GuiApp,
    store: WebStore,
    pending: Rc<RefCell<Option<Vec<u8>>>>,
}

impl eframe::App for WebApp {
    ///  {
    ///    責務: [ui: ドロップされたJSONを読み込んでから本体の画面を描く]
    ///    処理: [読み終えたドロップの中身があれば仮想ファイルに置いて作品として読み込む（未保存なら確認つき）。新しくドロップされたファイルは非同期で読み始める。その後 GuiApp::ui を呼ぶ]
    ///    引数: [ui: 描画先, frame: ウィンドウ]
    ///    戻り値: [なし]
    /// }
    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        let ready = self.pending.borrow_mut().take();
        if let Some(bytes) = ready {
            self.store.mem.put(Path::new(&self.inner.path), bytes);
            self.inner.request_discard(DiscardAction::LoadProject);
        }
        let dropped = ui.ctx().input(|input| input.raw.dropped_files.clone());
        if let Some(file) = dropped.into_iter().next() {
            let pending = Rc::clone(&self.pending);
            let ctx = ui.ctx().clone();
            wasm_bindgen_futures::spawn_local(async move {
                if let Ok(bytes) = file.bytes_async().await {
                    *pending.borrow_mut() = Some(bytes);
                    ctx.request_repaint();
                }
            });
        }
        eframe::App::ui(&mut self.inner, ui, frame);
    }
}

///  {
///    責務: [local_storage: ブラウザのlocalStorageを返す]
///    処理: [windowから取り出す。使えない（無効化されている）ならNone]
///    引数: []
///    戻り値: [Storage。使えなければNone]
/// }
fn local_storage() -> Option<web_sys::Storage> {
    web_sys::window()?.local_storage().ok()?
}

///  {
///    責務: [download: バイト列をファイルとしてダウンロードさせる]
///    処理: [Blobを作り、object URLを指す一時のa要素をクリックして、URLを解放する]
///    引数: [name: ダウンロード名, bytes: 中身]
///    戻り値: [成功はOk(())。失敗は説明の文字列]
/// }
fn download(name: &str, bytes: &[u8]) -> Result<(), String> {
    let fail = |what: &str| format!("ダウンロードを始められません: {what}");
    let array = js_sys::Uint8Array::from(bytes);
    let parts = js_sys::Array::of1(&array);
    let blob = web_sys::Blob::new_with_u8_array_sequence(&parts).map_err(|_| fail("Blob"))?;
    let url = web_sys::Url::create_object_url_with_blob(&blob).map_err(|_| fail("URL"))?;
    let document = web_sys::window()
        .and_then(|window| window.document())
        .ok_or_else(|| fail("document"))?;
    let anchor: web_sys::HtmlAnchorElement = document
        .create_element("a")
        .map_err(|_| fail("a要素"))?
        .dyn_into()
        .map_err(|_| fail("a要素の型"))?;
    anchor.set_href(&url);
    anchor.set_download(name);
    anchor.click();
    let _ = web_sys::Url::revoke_object_url(&url);
    Ok(())
}

///  {
///    責務: [start: キャンバス要素へ画面を載せて動かす（ブラウザの入口）]
///    処理: [localStorageのパレットを戻し、非同期でeframeのWebRunnerを起動する。失敗はコンソールへ出す]
///    引数: []
///    戻り値: [なし]
/// }
pub fn start() {
    let store = WebStore::default();
    store.restore_palettes();
    wasm_bindgen_futures::spawn_local(async move {
        let canvas = web_sys::window()
            .and_then(|window| window.document())
            .and_then(|document| document.get_element_by_id(CANVAS_ID))
            .and_then(|element| element.dyn_into::<web_sys::HtmlCanvasElement>().ok());
        let Some(canvas) = canvas else {
            web_sys::console::error_1(&format!("canvas#{CANVAS_ID} がありません").into());
            return;
        };
        let result = eframe::WebRunner::new()
            .start(
                canvas,
                eframe::WebOptions::default(),
                Box::new(move |_cc| {
                    let mut inner = GuiApp::new();
                    inner.works = Box::new(store.clone());
                    inner.palettes = Box::new(store.clone());
                    inner.palette_file = Some(PathBuf::from(PALETTE_FILE));
                    let _ = inner.reload_saved_palettes();
                    Ok(Box::new(WebApp {
                        inner,
                        store,
                        pending: Rc::default(),
                    }))
                }),
            )
            .await;
        if let Err(error) = result {
            web_sys::console::error_1(&format!("起動に失敗しました: {error:?}").into());
        }
    });
}
