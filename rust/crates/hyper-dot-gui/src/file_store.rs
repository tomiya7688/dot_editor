//! 作品（JSON v2）とパレットの読み書きの差し替え口（trait）と、デスクトップの実装。画面は差し替え口だけを呼び、デスクトップの実装は従来の std::fs とCoreの保存関数へ委ねる。

use std::path::Path;

use hyper_dot_core::palette_store::{self, PaletteStoreError, Rgb, SavedPalette};

use crate::session::Session;

#[cfg(any(target_arch = "wasm32", test))]
use std::{cell::RefCell, collections::HashMap, path::PathBuf, rc::Rc};

///  {
///    責務: [WorkStore: 作品を読み書きする差し替え口。デスクトップ以外の環境では別の実装を入れる]
///    処理: [読込は作品を新しく作って返し、保存は作品の保存済み状態を更新する（実装の責任）]
///    引数: []
///    戻り値: []
///    フィールド: [なし（差し替え口のみで状態を持たない）]
///    補足: [Session は保存先のパスと保存済みの版番号を持つため、保存は作品を可変で受け取る]
/// }
pub trait WorkStore {
    ///  {
    ///    責務: [load_work: 保存先から作品を読み込み、新しいSessionを作る]
    ///    処理: [実装が保存先を読み、JSON v2として解釈する。失敗時は何も変えない]
    ///    引数: [path: 読込元の保存先]
    ///    戻り値: [読み込んだ作品。失敗は説明の文字列]
    /// }
    fn load_work(&self, path: &Path) -> Result<Session, String>;

    ///  {
    ///    責務: [save_work: 作品を保存先へ書き、保存済みとして扱えるようにする]
    ///    処理: [実装が作品をJSON v2へ変換して保存先へ書く。失敗時は作品と保存先を変えない]
    ///    引数: [session: 保存する作品, path: 保存先]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    fn save_work(&self, session: &mut Session, path: &Path) -> Result<(), String>;
}

///  {
///    責務: [PaletteStore: 保存済みパレットを読み、保存し、削除する差し替え口]
///    処理: [一覧の読込、同名の規則を含む保存、名前による削除を実装へ委ねる]
///    引数: []
///    戻り値: []
///    フィールド: [なし（差し替え口のみで状態を持たない）]
///    補足: [同名の扱い（置き換えの確認）と上限の規則は実装が守る。失敗は PaletteStoreError で返す]
/// }
pub trait PaletteStore {
    ///  {
    ///    責務: [load_palettes: 保存先の保存済みパレットを一覧として読む]
    ///    処理: [実装が保存先を読み、検証してから一覧を返す。壊れていればエラーを返す]
    ///    引数: [path: 保存先]
    ///    戻り値: [保存済みパレットの一覧。失敗は PaletteStoreError]
    /// }
    fn load_palettes(&self, path: &Path) -> Result<Vec<SavedPalette>, PaletteStoreError>;

    ///  {
    ///    責務: [save_palette: 名前付きパレットを保存する。同名は置き換えを明示された時だけ置き換える]
    ///    処理: [実装が同名を確かめ、無ければ追加し、あれば replace に従う。失敗時は保存先を変えない]
    ///    引数: [path: 保存先, name: パレットの名前, colors: RGBの色の並び, replace: 同名を置き換えるなら真]
    ///    戻り値: [成功は Ok(())。同名の拒否は NameExists、その他は PaletteStoreError]
    /// }
    fn save_palette(
        &self,
        path: &Path,
        name: &str,
        colors: &[Rgb],
        replace: bool,
    ) -> Result<(), PaletteStoreError>;

    ///  {
    ///    責務: [delete_palette: 名前の一致する保存済みパレットを1件消す]
    ///    処理: [実装が同名を探して取り除く。無ければ NotFound を返す]
    ///    引数: [path: 保存先, name: 消すパレットの名前]
    ///    戻り値: [成功は Ok(())。失敗は PaletteStoreError]
    /// }
    fn delete_palette(&self, path: &Path, name: &str) -> Result<(), PaletteStoreError>;
}

///  {
///    責務: [DesktopStore: デスクトップの実装。作品は std::fs、パレットは Core の保存関数で読み書きする]
///    フィールド: [なし（状態を持たない）]
///    補足: [従来の挙動をそのまま残す。Web 版の実装は別に作る]
/// }
pub struct DesktopStore;

impl WorkStore for DesktopStore {
    ///  {
    ///    責務: [load_work: デスクトップの作品読込（Session::load）へ委ねる]
    ///    処理: [Session::load を呼び、結果をそのまま返す]
    ///    引数: [path: 読込元のファイルパス]
    ///    戻り値: [読み込んだ作品。失敗は説明の文字列]
    /// }
    fn load_work(&self, path: &Path) -> Result<Session, String> {
        Session::load(path)
    }

    ///  {
    ///    責務: [save_work: デスクトップの作品保存（Session::save）へ委ねる]
    ///    処理: [Session::save を呼び、結果をそのまま返す（一時ファイルから置き換える）]
    ///    引数: [session: 保存する作品, path: 保存先のファイルパス]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    fn save_work(&self, session: &mut Session, path: &Path) -> Result<(), String> {
        session.save(path)
    }
}

impl PaletteStore for DesktopStore {
    ///  {
    ///    責務: [load_palettes: Coreのパレット読込へ委ねる]
    ///    処理: [palette_store::load_palettes を呼び、結果をそのまま返す]
    ///    引数: [path: 保存先のファイルパス]
    ///    戻り値: [保存済みパレットの一覧。失敗は PaletteStoreError]
    /// }
    fn load_palettes(&self, path: &Path) -> Result<Vec<SavedPalette>, PaletteStoreError> {
        palette_store::load_palettes(path)
    }

    ///  {
    ///    責務: [save_palette: Coreのパレット保存へ委ねる]
    ///    処理: [palette_store::save_palette を呼び、結果をそのまま返す]
    ///    引数: [path: 保存先, name: 名前, colors: 色の並び, replace: 同名を置き換えるなら真]
    ///    戻り値: [成功は Ok(())。失敗は PaletteStoreError]
    /// }
    fn save_palette(
        &self,
        path: &Path,
        name: &str,
        colors: &[Rgb],
        replace: bool,
    ) -> Result<(), PaletteStoreError> {
        palette_store::save_palette(path, name, colors, replace)
    }

    ///  {
    ///    責務: [delete_palette: Coreのパレット削除へ委ねる]
    ///    処理: [palette_store::delete_palette を呼び、結果をそのまま返す]
    ///    引数: [path: 保存先, name: 消すパレットの名前]
    ///    戻り値: [成功は Ok(())。失敗は PaletteStoreError]
    /// }
    fn delete_palette(&self, path: &Path, name: &str) -> Result<(), PaletteStoreError> {
        palette_store::delete_palette(path, name)
    }
}

///  {
///    責務: [MemoryStore: メモリ上の仮想ファイルで作品とパレットを読み書きする実装。Web版が使う]
///    フィールド: [files: 保存先の名前から中身（バイト列）への表。複製は同じ表を共有する]
///    補足: [ブラウザには自由なファイルパスが無いため、名前を鍵にした表で代用する。ダウンロードとアップロードは呼び出し側（Web版の接着部）が表との間で行う]
/// }
#[cfg(any(target_arch = "wasm32", test))]
#[derive(Clone, Default)]
pub struct MemoryStore {
    files: Rc<RefCell<HashMap<PathBuf, Vec<u8>>>>,
}

#[cfg(any(target_arch = "wasm32", test))]
impl MemoryStore {
    ///  {
    ///    責務: [put: 仮想ファイルの中身を置く（アップロードされたファイルの受け入れ）]
    ///    処理: [同名があれば置き換える]
    ///    引数: [path: 名前, bytes: 中身]
    ///    戻り値: [なし]
    /// }
    pub fn put(&self, path: &Path, bytes: Vec<u8>) {
        self.files.borrow_mut().insert(path.to_path_buf(), bytes);
    }

    ///  {
    ///    責務: [get: 仮想ファイルの中身を複製して返す（ダウンロードする内容の取り出し）]
    ///    処理: [名前で表を引く]
    ///    引数: [path: 名前]
    ///    戻り値: [中身。無ければNone]
    /// }
    pub fn get(&self, path: &Path) -> Option<Vec<u8>> {
        self.files.borrow().get(path).cloned()
    }

    ///  {
    ///    責務: [palettes_at: 仮想ファイルのパレット一覧を読む。無ければ空]
    ///    処理: [無ければ空の一覧。あれば検証して読む（壊れていればエラー）]
    ///    引数: [path: 名前]
    ///    戻り値: [一覧。失敗は PaletteStoreError]
    /// }
    fn palettes_at(&self, path: &Path) -> Result<Vec<SavedPalette>, PaletteStoreError> {
        match self.get(path) {
            None => Ok(Vec::new()),
            Some(bytes) => {
                let text = String::from_utf8(bytes)
                    .map_err(|error| PaletteStoreError::InvalidFile(error.to_string()))?;
                palette_store::parse_palettes(&text)
            }
        }
    }
}

#[cfg(any(target_arch = "wasm32", test))]
impl WorkStore for MemoryStore {
    ///  {
    ///    責務: [load_work: 仮想ファイルのJSON v2から作品を作る]
    ///    処理: [名前の中身を文字列として読み、設定の上限内で解釈する。無ければ説明を返す]
    ///    引数: [path: 名前]
    ///    戻り値: [作品。失敗は説明の文字列]
    /// }
    fn load_work(&self, path: &Path) -> Result<Session, String> {
        let bytes = self.get(path).ok_or_else(|| {
            format!(
                "{}がありません。先にファイルを選んでください",
                path.display()
            )
        })?;
        let text = String::from_utf8(bytes).map_err(|error| error.to_string())?;
        Session::from_json_text(&text, path, crate::session::pixel_budget()?)
    }

    ///  {
    ///    責務: [save_work: 作品をJSON v2にして仮想ファイルへ置く]
    ///    処理: [Session::save_to_text で文字列にし、名前の中身を置き換える]
    ///    引数: [session: 保存する作品, path: 名前]
    ///    戻り値: [成功はOk(())。失敗は説明の文字列]
    /// }
    fn save_work(&self, session: &mut Session, path: &Path) -> Result<(), String> {
        let text = session.save_to_text(path)?;
        self.put(path, text.into_bytes());
        Ok(())
    }
}

#[cfg(any(target_arch = "wasm32", test))]
impl PaletteStore for MemoryStore {
    ///  {
    ///    責務: [load_palettes: 仮想ファイルのパレット一覧を読む]
    ///    処理: [palettes_at へ委ねる]
    ///    引数: [path: 名前]
    ///    戻り値: [一覧。失敗は PaletteStoreError]
    /// }
    fn load_palettes(&self, path: &Path) -> Result<Vec<SavedPalette>, PaletteStoreError> {
        self.palettes_at(path)
    }

    ///  {
    ///    責務: [save_palette: 一覧へ追加または置き換えて書き戻す]
    ///    処理: [読み、Coreの upsert_palette の規則で更新し、書き戻す。失敗時は中身を変えない]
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
        let mut palettes = self.palettes_at(path)?;
        palette_store::upsert_palette(&mut palettes, name, colors, replace)?;
        self.put(path, palette_store::dump_palettes(&palettes).into_bytes());
        Ok(())
    }

    ///  {
    ///    責務: [delete_palette: 一覧から1件消して書き戻す]
    ///    処理: [読み、Coreの remove_palette の規則で更新し、書き戻す。失敗時は中身を変えない]
    ///    引数: [path: 名前, name: 消すパレット名]
    ///    戻り値: [成功は Ok(())。失敗は PaletteStoreError]
    /// }
    fn delete_palette(&self, path: &Path, name: &str) -> Result<(), PaletteStoreError> {
        let mut palettes = self.palettes_at(path)?;
        palette_store::remove_palette(&mut palettes, name)?;
        self.put(path, palette_store::dump_palettes(&palettes).into_bytes());
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use hyper_dot_core::resolution::Resolution;

    ///  {
    ///    責務: [temp_path: テスト用の一時ファイルのパスを作る（衝突しない名前）]
    ///    処理: [一時フォルダに、プロセス番号と名前を含むパスを作る]
    ///    引数: [name: 用途を表す名前]
    ///    戻り値: [一時ファイルのパス（まだ作らない）]
    /// }
    fn temp_path(name: &str) -> std::path::PathBuf {
        std::env::temp_dir().join(format!("hdgui-store-{}-{name}", std::process::id()))
    }

    ///  {
    ///    責務: [desktop_store_round_trips_palettes: デスクトップの実装でパレットを保存して読み直せることを確かめる]
    ///    処理: [一時ファイルへ保存し、読み直した一覧と削除後の一覧を調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn desktop_store_round_trips_palettes() {
        let path = temp_path("palettes.json");
        let store = DesktopStore;
        store
            .save_palette(&path, "red", &[[255, 0, 0]], false)
            .expect("保存できる");
        let loaded = store.load_palettes(&path).expect("読める");
        assert_eq!(loaded.len(), 1);
        assert_eq!(loaded[0].name, "red");
        assert_eq!(loaded[0].colors, vec![[255, 0, 0]]);
        store.delete_palette(&path, "red").expect("削除できる");
        let remaining = store.load_palettes(&path).expect("読める");
        let _ = std::fs::remove_file(&path);
        assert!(remaining.is_empty());
    }

    ///  {
    ///    責務: [desktop_store_round_trips_work: デスクトップの実装で作品を保存して読み直せることを確かめる]
    ///    処理: [既定の大きさの作品を保存し、読み直して解像度を比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn desktop_store_round_trips_work() {
        let path = temp_path("work.json");
        let store = DesktopStore;
        let resolution = Resolution::new(4, 3).expect("解像度は正");
        let mut session = Session::new(resolution).expect("作品は作れる");
        store.save_work(&mut session, &path).expect("保存できる");
        let loaded = store.load_work(&path);
        let _ = std::fs::remove_file(&path);
        let loaded = loaded.expect("読み込める");
        assert_eq!(loaded.resolution().width(), 4);
        assert_eq!(loaded.resolution().height(), 3);
        assert!(!loaded.is_dirty());
    }

    ///  {
    ///    責務: [memory_store_round_trips_palettes: メモリ実装でパレットの保存・同名拒否・削除ができることを確かめる]
    ///    処理: [保存、同名の拒否、置き換え、削除、無い名前の削除を順に調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn memory_store_round_trips_palettes() {
        let store = MemoryStore::default();
        let path = Path::new("palettes.json");
        assert!(store.load_palettes(path).expect("無ければ空").is_empty());
        store
            .save_palette(path, "red", &[[255, 0, 0]], false)
            .expect("保存できる");
        assert!(matches!(
            store.save_palette(path, "red", &[[1, 2, 3]], false),
            Err(PaletteStoreError::NameExists(_))
        ));
        store
            .save_palette(path, "red", &[[1, 2, 3]], true)
            .expect("置き換えられる");
        assert_eq!(
            store.load_palettes(path).expect("読める")[0].colors,
            vec![[1, 2, 3]]
        );
        store.delete_palette(path, "red").expect("削除できる");
        assert!(matches!(
            store.delete_palette(path, "red"),
            Err(PaletteStoreError::NotFound(_))
        ));
    }

    ///  {
    ///    責務: [memory_store_round_trips_work: メモリ実装で作品を保存して読み直せることと、無い名前の読込が失敗することを確かめる]
    ///    処理: [保存後に中身が取り出せ、読み直した解像度が同じで未保存でないこと、壊れた中身が失敗することを調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn memory_store_round_trips_work() {
        let store = MemoryStore::default();
        let path = Path::new("art.json");
        assert!(store.load_work(path).is_err());
        let resolution = Resolution::new(4, 3).expect("解像度は正");
        let mut session = Session::new(resolution).expect("作品は作れる");
        store.save_work(&mut session, path).expect("保存できる");
        assert!(store.get(path).is_some());
        let loaded = store.load_work(path).expect("読み込める");
        assert_eq!(
            (loaded.resolution().width(), loaded.resolution().height()),
            (4, 3)
        );
        assert!(!loaded.is_dirty());
        store.put(path, b"{".to_vec());
        assert!(store.load_work(path).is_err());
    }
}
