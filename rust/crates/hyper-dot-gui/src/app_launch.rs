//! 起動引数つきの起動（--open など）の実行側。作品を開く・「書き出して終了」・閉じる操作の終了値・結果ファイルの書き込みを担う。
//! 引数の解析は launch_args.rs、読込・書き出しは既存の Session と image_file を使う（新しい経路は作らない）。

use std::cell::Cell;
use std::path::Path;
use std::rc::Rc;

use eframe::egui;
use hyper_dot_core::resolution::Resolution;

use crate::GuiApp;
use crate::app_discard::{DiscardAction, needs_confirm};
use crate::image_file::read_image;
use crate::launch_args::{LaunchArgs, LaunchStatus, check_export_target, exit_code, write_result};
use crate::session::{Session, pixel_budget};

///  {
///    責務: [IMAGE_EXTENSIONS: --open で開ける画像の拡張子（小文字）]
///    フィールド: [なし（定数）]
/// }
const IMAGE_EXTENSIONS: &[&str] = &["png", "webp", "bmp", "jpg", "jpeg", "gif"];

///  {
///    責務: [LaunchState: 起動引数つきの起動の間だけ持つ状態]
///    フィールド: [
///   args: 解析済みの起動引数,
///   exit: プロセスの終了値の置き場（main が窓を閉じた後に読む）,
///   export_error: 「書き出して終了」が失敗した理由（閉じた時に終了値2にする）,
///   close_approved: 窓を閉じてよいと決まったか（決まったあとの閉じる要求は止めない）,
///   want_close: 次の描画の終わりに窓を閉じる命令を出すか
///   ]
/// }
pub struct LaunchState {
    pub args: LaunchArgs,
    pub exit: Rc<Cell<i32>>,
    pub export_error: Option<String>,
    pub close_approved: bool,
    pub want_close: bool,
}

///  {
///    責務: [open_session: --open の対象から作品を作る]
///    処理: [拡張子が json なら既存の作品の読込。画像なら --canvas（無ければ画像の大きさ）の空の作品を作り、既存の画像の取り込みで最上位へ加える]
///    引数: [args: 解析済みの起動引数]
///    戻り値: [開いた作品。読めない・形式が違うなら理由]
/// }
pub fn open_session(args: &LaunchArgs) -> Result<Session, String> {
    let extension = args
        .open
        .extension()
        .map(|ext| ext.to_string_lossy().to_ascii_lowercase())
        .unwrap_or_default();
    if extension == "json" {
        return Session::load(&args.open)
            .map_err(|error| format!("作品を開けません: {}: {error}", args.open.display()));
    }
    if !IMAGE_EXTENSIONS.contains(&extension.as_str()) {
        return Err(format!(
            "開けない形式です（json・png・webp・bmp・jpg・jpeg・gif）: {}",
            args.open.display()
        ));
    }
    let open_error = |error: String| format!("画像を開けません: {}: {error}", args.open.display());
    let image = read_image(&args.open).map_err(open_error)?;
    let (width, height) = args
        .canvas
        .unwrap_or((image.resolution().width(), image.resolution().height()));
    let resolution = Resolution::new(width, height).map_err(|error| error.to_string())?;
    let mut session = Session::new(resolution).map_err(open_error)?;
    session.set_max_pixels(pixel_budget()?);
    session.import_image(&args.open).map_err(open_error)?;
    Ok(session)
}

///  {
///    責務: [export_for_launch: 「書き出して終了」のPNG書き出しを行う]
///    処理: [書き出し先の既存ファイルを確かめ、既存の書き出し（一時ファイル経由）で --export-size の解像度（無ければ作品の大きさ）へ書く]
///    引数: [session: 作品, args: 解析済みの起動引数（--export が必要）]
///    戻り値: [書き出した画像の(幅, 高さ)。失敗は理由]
/// }
pub fn export_for_launch(session: &Session, args: &LaunchArgs) -> Result<(u32, u32), String> {
    let Some(path) = args.export.as_deref() else {
        return Err("--export が指定されていません".to_owned());
    };
    check_export_target(args)?;
    let size = match args.export_size {
        Some((width, height)) => Some(Resolution::new(width, height).map_err(|e| e.to_string())?),
        None => None,
    };
    session.export_png_sized(path, size)
}

///  {
///    責務: [file_label: 書き出し先のファイル名の表記を返す]
///    処理: [最後の要素の文字列にする。無ければパス全体]
///    引数: [path: 書き出し先]
///    戻り値: [表示用の文字列]
/// }
fn file_label(path: &Path) -> String {
    path.file_name().map_or_else(
        || path.display().to_string(),
        |name| name.to_string_lossy().into_owned(),
    )
}

///  {
///    責務: [launch_startup: 起動引数から、開始前の確認を済ませた作品を作る]
///    処理: [書き出し先の既存ファイルを確かめ、--open の対象を開く。--export-size が作品の大きさより小さければ誤りにする（拡大のみ）。どれも開始前に行う]
///    引数: [args: 解析済みの起動引数]
///    戻り値: [開いた作品。誤りは理由（呼び出し側が終了値2で終わる）]
/// }
pub fn launch_startup(args: &LaunchArgs) -> Result<Session, String> {
    check_export_target(args)?;
    let session = open_session(args)?;
    if let Some((width, height)) = args.export_size
        && (width < session.resolution().width() || height < session.resolution().height())
    {
        return Err(format!(
            "--export-size は作品の大きさ（{}x{}）以上にしてください",
            session.resolution().width(),
            session.resolution().height()
        ));
    }
    Ok(session)
}

///  {
///    責務: [close_approval_id: 通常起動の閉じる許可を描画の文脈へ置くための識別子を返す]
///    処理: [固定の名前から識別子を作る]
///    引数: []
///    戻り値: [識別子]
/// }
fn close_approval_id() -> egui::Id {
    egui::Id::unique("hyper_dot_close_approved")
}

///  {
///    責務: [approve_close: 通常起動で、次の閉じる要求を止めないと記録する]
///    処理: [描画の文脈の一時データへ真を置く]
///    引数: [ctx: 描画の文脈]
///    戻り値: [なし]
/// }
pub(crate) fn approve_close(ctx: &egui::Context) {
    ctx.data_mut(|data| data.insert_temp(close_approval_id(), true));
}

impl GuiApp {
    ///  {
    ///    責務: [with_launch: 起動引数で開いた作品をもつGUIを作る]
    ///    処理: [通常の起動と同じGUIを作り、作品・保存先欄・PNG欄を引数に合わせ、--export があればメニューへ「書き出して終了」を出す]
    ///    引数: [session: 開いた作品, args: 解析済みの起動引数, exit: 終了値の置き場]
    ///    戻り値: [GuiApp]
    /// }
    pub(super) fn with_launch(session: Session, args: LaunchArgs, exit: Rc<Cell<i32>>) -> Self {
        let mut app = Self::new();
        app.session = session;
        if args
            .open
            .extension()
            .is_some_and(|ext| ext.eq_ignore_ascii_case("json"))
        {
            app.path = args.open.display().to_string();
        } else {
            app.image_path = args.open.display().to_string();
        }
        if let Some(export) = &args.export {
            app.png_path = export.display().to_string();
            app.menu.enable_export_quit();
        }
        app.message = format!("開きました: {}", args.open.display());
        app.launch = Some(LaunchState {
            args,
            exit,
            export_error: None,
            close_approved: false,
            want_close: false,
        });
        app
    }

    ///  {
    ///    責務: [export_quit_label: 「書き出して終了」の項目の表示名を返す]
    ///    処理: [--export があれば「<ファイル名> へ書き出して終了」にする]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [表示名。--export が無ければNone（項目を出さない）]
    /// }
    pub(super) fn export_quit_label(&self) -> Option<String> {
        let export = self.launch.as_ref()?.args.export.as_deref()?;
        Some(format!("{} へ書き出して終了", file_label(export)))
    }

    ///  {
    ///    責務: [export_and_quit: 「書き出して終了」を実行する]
    ///    処理: [書き出しに成功したら結果ファイルへ exported を書いて終了値0で閉じる。失敗したら画面にエラーを出し、終了しない]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし。結果は message へ入る]
    /// }
    pub(super) fn export_and_quit(&mut self) {
        let Some(launch) = self.launch.as_ref() else {
            return;
        };
        let output = launch.args.export.as_deref().map(Path::to_path_buf);
        match export_for_launch(&self.session, &launch.args) {
            Ok((width, height)) => {
                let output = output
                    .map(|path| path.display().to_string())
                    .unwrap_or_default();
                self.finish_launch(LaunchStatus::Exported {
                    output,
                    width,
                    height,
                });
            }
            Err(error) => {
                self.message = format!("書き出せません: {error}");
                if let Some(launch) = self.launch.as_mut() {
                    launch.export_error = Some(error);
                }
            }
        }
    }

    ///  {
    ///    責務: [finish_launch: 結果ファイルを書き、終了値を決めて、窓を閉じる準備をする]
    ///    処理: [結果ファイルが指定されていれば一時ファイル経由で書く。書けなければstderrへ出す（終了値は変えない。終了値は書き出しの結果で決まる）。終了値を置き場へ入れ、閉じてよいと記録する]
    ///    引数: [status: 終了の種類]
    ///    戻り値: [なし]
    /// }
    fn finish_launch(&mut self, status: LaunchStatus) {
        let Some(launch) = self.launch.as_mut() else {
            return;
        };
        if let Some(path) = &launch.args.result
            && let Err(error) = write_result(path, &status)
        {
            eprintln!("結果ファイルを書けません: {error}");
        }
        launch.exit.set(exit_code(&status));
        launch.close_approved = true;
        launch.want_close = true;
    }

    ///  {
    ///    責務: [close_without_export: 書き出さずに閉じる確認を終えた後の終了処理を行う]
    ///    処理: [書き出しの失敗が残っていれば error（終了値2）、無ければ cancelled（終了値3）で終わる]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし]
    /// }
    pub(super) fn close_without_export(&mut self) {
        let error = self
            .launch
            .as_ref()
            .and_then(|launch| launch.export_error.clone());
        match error {
            Some(error) => self.finish_launch(LaunchStatus::Error(format!(
                "書き出しに失敗しました: {error}"
            ))),
            None => self.finish_launch(LaunchStatus::Cancelled),
        }
    }

    ///  {
    ///    責務: [launch_frame: 1フレームの終わりに、閉じる操作と窓を閉じる命令を処理する]
    ///    処理: [起動引数なしの起動は normal_close_frame へ任せる。起動引数つきでは、閉じてよいと決まっていれば窓を閉じる命令を出す。そうでなく閉じる要求が来たら止め、未保存なら既存の確認、無ければ cancelled で終わる]
    ///    引数: [self: 現在の状態, ctx: 描画の文脈]
    ///    戻り値: [なし]
    /// }
    pub(super) fn launch_frame(&mut self, ctx: &egui::Context) {
        let Some(launch) = self.launch.as_mut() else {
            self.normal_close_frame(ctx);
            return;
        };
        if launch.want_close {
            launch.want_close = false;
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            return;
        }
        if launch.close_approved || !ctx.input(|input| input.viewport().close_requested()) {
            return;
        }
        ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
        if self.discard_confirm.is_none() {
            self.request_discard(DiscardAction::CloseWindow);
        }
        if self.launch.as_ref().is_some_and(|launch| launch.want_close) {
            ctx.request_repaint();
        }
    }

    ///  {
    ///    責務: [normal_close_frame: 起動引数なしの起動で、閉じる要求を処理する]
    ///    処理: [閉じる要求があり、閉じる許可がなく未保存なら、閉じるのを止めて保存・破棄・キャンセルの確認待ちにする（別の確認が出ていればそのまま）。それ以外は閉じるに任せる]
    ///    引数: [ctx: 描画の文脈]
    ///    戻り値: [なし]
    /// }
    fn normal_close_frame(&mut self, ctx: &egui::Context) {
        if !ctx.input(|input| input.viewport().close_requested())
            || ctx.data(|data| data.get_temp::<bool>(close_approval_id()).unwrap_or(false))
            || !needs_confirm(self.session.is_dirty())
        {
            return;
        }
        ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
        if self.discard_confirm.is_none() {
            self.request_discard(DiscardAction::QuitApp);
        }
        ctx.request_repaint();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::app_discard::DiscardChoice;
    use hyper_dot_core::raster::Raster;
    use std::path::PathBuf;

    ///  {
    ///    責務: [work_dir: テスト用の空のフォルダを作る]
    ///    処理: [一時フォルダを消してから空のフォルダを作り直す]
    ///    引数: [name: 名前の一部]
    ///    戻り値: [フォルダのパス]
    /// }
    fn work_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("hdgui-open-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).expect("フォルダを作れる");
        dir
    }

    ///  {
    ///    責務: [write_png: 左上だけ赤い幅×高さのPNGを書く]
    ///    処理: [左上の1画素だけ赤く塗った画像を作り、PNGとして書き出す]
    ///    引数: [path: 書き出し先, width: 幅, height: 高さ]
    ///    戻り値: [なし]
    /// }
    fn write_png(path: &Path, width: u32, height: u32) {
        let mut raster = Raster::new(Resolution::new(width, height).unwrap()).unwrap();
        raster.paint(0, 0, [255, 0, 0, 255]);
        std::fs::write(path, raster.to_png().unwrap()).unwrap();
    }

    ///  {
    ///    責務: [launch_for: テスト用の起動引数を作る]
    ///    処理: [開く対象だけを指定した既定の起動引数を組み立てる]
    ///    引数: [open: 開く対象]
    ///    戻り値: [起動引数]
    /// }
    fn launch_for(open: &Path) -> LaunchArgs {
        LaunchArgs {
            open: open.to_path_buf(),
            canvas: None,
            export: None,
            export_size: None,
            overwrite: false,
            result: None,
        }
    }

    ///  {
    ///    責務: [image_opens_at_its_own_size: --canvas が無ければ画像の大きさの作品になることを確かめる]
    ///    処理: [--canvas を付けずに画像を開き、作品の大きさと左上の色を比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn image_opens_at_its_own_size() {
        let dir = work_dir("size");
        let image = dir.join("a.png");
        write_png(&image, 6, 4);
        let session = open_session(&launch_for(&image)).expect("開ける");
        assert_eq!(
            (session.resolution().width(), session.resolution().height()),
            (6, 4)
        );
        assert_eq!(
            session.composite().unwrap().sample(0, 0).unwrap(),
            [255, 0, 0, 255]
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [canvas_option_sets_size: --canvas の大きさで作品が作られることを確かめる]
    ///    処理: [--canvas の大きさを付けて画像を開き、作品の大きさを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn canvas_option_sets_size() {
        let dir = work_dir("canvas");
        let image = dir.join("a.png");
        write_png(&image, 6, 4);
        let mut args = launch_for(&image);
        args.canvas = Some((10, 10));
        let session = open_session(&args).expect("開ける");
        assert_eq!(
            (session.resolution().width(), session.resolution().height()),
            (10, 10)
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [rejects_unreadable_targets: 読めない対象・形式違いが誤りになることを確かめる]
    ///    処理: [テキスト・無いファイル・壊れたJSON・画像でないPNGを順に開き、すべて失敗するかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn rejects_unreadable_targets() {
        let dir = work_dir("bad");
        let text = dir.join("a.txt");
        std::fs::write(&text, b"x").unwrap();
        assert!(open_session(&launch_for(&text)).is_err());
        assert!(open_session(&launch_for(&dir.join("none.png"))).is_err());
        let broken = dir.join("b.json");
        std::fs::write(&broken, b"{").unwrap();
        assert!(open_session(&launch_for(&broken)).is_err());
        let fake = dir.join("c.png");
        std::fs::write(&fake, b"not an image").unwrap();
        assert!(open_session(&launch_for(&fake)).is_err());
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [json_project_reopens: 保存した作品JSONを --open で開けることを確かめる]
    ///    処理: [1画素を塗った作品をJSONで保存し、--open で開いて同じ色と大きさになるかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn json_project_reopens() {
        let dir = work_dir("json");
        let project = dir.join("p.json");
        let mut session = Session::new(Resolution::new(3, 2).unwrap()).unwrap();
        session.paint(1, 1, [0, 0, 255, 255]).unwrap();
        session.save(&project).unwrap();
        let opened = open_session(&launch_for(&project)).expect("開ける");
        assert_eq!(opened.resolution().width(), 3);
        assert_eq!(
            opened.composite().unwrap().sample(1, 1).unwrap(),
            [0, 0, 255, 255]
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [export_writes_png_and_respects_overwrite: 書き出しの大きさ・上書きの扱い・一時ファイルの残らないことを確かめる]
    ///    処理: [書き出しの大きさ・既存ファイルの上書き・小さすぎる大きさ・フォルダの無い書き出し先を順に試し、結果とファイル数を比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn export_writes_png_and_respects_overwrite() {
        let dir = work_dir("export");
        let image = dir.join("a.png");
        write_png(&image, 4, 4);
        let out = dir.join("out.png");
        let mut args = launch_for(&image);
        args.export = Some(out.clone());
        let session = open_session(&args).unwrap();
        assert_eq!(export_for_launch(&session, &args), Ok((4, 4)));
        assert!(out.exists());
        // 既存のファイルは、--overwrite が無ければ書かない
        let before = std::fs::read(&out).unwrap();
        args.export_size = Some((8, 8));
        assert!(export_for_launch(&session, &args).is_err());
        assert_eq!(std::fs::read(&out).unwrap(), before);
        args.overwrite = true;
        assert_eq!(export_for_launch(&session, &args), Ok((8, 8)));
        assert_ne!(std::fs::read(&out).unwrap(), before);
        // 作品より小さい大きさは失敗し、元のファイルを変えない
        let after = std::fs::read(&out).unwrap();
        args.export_size = Some((2, 2));
        assert!(export_for_launch(&session, &args).is_err());
        assert_eq!(std::fs::read(&out).unwrap(), after);
        // 書き出し先のフォルダが無ければ失敗する
        args.export = Some(dir.join("none").join("o.png"));
        assert!(export_for_launch(&session, &args).is_err());
        let leftovers = std::fs::read_dir(&dir).unwrap().count();
        assert_eq!(leftovers, 2);
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [startup_rejects_existing_export: 既存の書き出し先は開始前の確認で誤りになることを確かめる]
    ///    処理: [既存の書き出し先を指定して開始前の確認を呼び、--overwrite の有無で結果を比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn startup_rejects_existing_export() {
        let dir = work_dir("startup");
        let image = dir.join("a.png");
        write_png(&image, 2, 2);
        let out = dir.join("out.png");
        std::fs::write(&out, b"x").unwrap();
        let mut args = launch_for(&image);
        args.export = Some(out);
        assert!(launch_startup(&args).is_err_and(|m| m.contains("--overwrite")));
        args.overwrite = true;
        assert!(launch_startup(&args).is_ok());
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [launch_app: 起動引数つきの状態のテスト用GUIと終了値の置き場を作る]
    ///    処理: [起動引数を持つテスト用のGUIと終了値の置き場を組み立てる]
    ///    引数: [args: 起動引数]
    ///    戻り値: [GuiAppと終了値の置き場]
    /// }
    fn launch_app(args: LaunchArgs) -> (GuiApp, Rc<Cell<i32>>) {
        let exit = Rc::new(Cell::new(-1));
        let mut app = crate::tests::test_app();
        app.session = open_session(&args).expect("開ける");
        app.launch = Some(LaunchState {
            args,
            exit: Rc::clone(&exit),
            export_error: None,
            close_approved: false,
            want_close: false,
        });
        (app, exit)
    }

    ///  {
    ///    責務: [export_and_quit_writes_result_and_exits_zero: 書き出して終了が結果ファイルを書き、終了値0になることを確かめる]
    ///    処理: [書き出して終了を実行し、結果ファイルの内容と終了値0を比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn export_and_quit_writes_result_and_exits_zero() {
        let dir = work_dir("quit");
        let image = dir.join("a.png");
        write_png(&image, 4, 2);
        let mut args = launch_for(&image);
        args.export = Some(dir.join("o.png"));
        args.result = Some(dir.join("r.json"));
        let (mut app, exit) = launch_app(args);
        assert_eq!(
            app.export_quit_label().as_deref(),
            Some("o.png へ書き出して終了")
        );
        app.export_and_quit();
        assert_eq!(exit.get(), 0);
        assert!(app.launch.as_ref().unwrap().want_close);
        let text = std::fs::read_to_string(dir.join("r.json")).unwrap();
        assert!(
            text.contains("\"exported\"") && text.contains("\"width\": 4"),
            "{text}"
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [failed_export_keeps_window_then_exits_two: 書き出しに失敗したら終了せず、閉じると終了値2になることを確かめる]
    ///    処理: [書き出し先が無い状態で書き出して終了を実行し、終了しないことと、閉じた後の終了値2と結果ファイルを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn failed_export_keeps_window_then_exits_two() {
        let dir = work_dir("fail");
        let image = dir.join("a.png");
        write_png(&image, 4, 2);
        let mut args = launch_for(&image);
        args.export = Some(dir.join("none").join("o.png"));
        args.result = Some(dir.join("r.json"));
        let (mut app, exit) = launch_app(args);
        app.export_and_quit();
        assert_eq!(exit.get(), -1);
        assert!(!app.launch.as_ref().unwrap().want_close);
        app.close_without_export();
        assert_eq!(exit.get(), 2);
        let text = std::fs::read_to_string(dir.join("r.json")).unwrap();
        assert!(text.contains("\"error\""), "{text}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [close_asks_when_dirty_then_cancels: 未保存なら確認を出し、確認後と未変更の閉じる操作が終了値3の cancelled になることを確かめる]
    ///    処理: [未保存の作品で閉じる要求を出し、確認の後に取り消すと終了せず、保存せず閉じると終了値3の結果になるかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn close_asks_when_dirty_then_cancels() {
        let dir = work_dir("cancel");
        let image = dir.join("a.png");
        write_png(&image, 4, 2);
        let mut args = launch_for(&image);
        args.result = Some(dir.join("r.json"));
        let (mut app, exit) = launch_app(args);
        // 画像を取り込んだ作品は未保存なので、確認が出て、まだ終了しない
        app.request_discard(DiscardAction::CloseWindow);
        assert_eq!(app.discard_confirm, Some(DiscardAction::CloseWindow));
        assert_eq!(exit.get(), -1);
        app.apply_discard_choice(crate::app_discard::DiscardChoice::Cancel);
        assert_eq!(exit.get(), -1);
        app.request_discard(DiscardAction::CloseWindow);
        app.apply_discard_choice(crate::app_discard::DiscardChoice::Discard);
        assert_eq!(exit.get(), 3);
        let text = std::fs::read_to_string(dir.join("r.json")).unwrap();
        assert!(text.contains("\"cancelled\""), "{text}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [small_export_size_fails_at_startup: --export-size が作品より小さければ開始前の誤りになることを確かめる]
    ///    処理: [作品より小さい書き出しの大きさを開始前の確認に通し、誤りになることと、作品以上なら通ることを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn small_export_size_fails_at_startup() {
        let dir = work_dir("small");
        let image = dir.join("a.png");
        write_png(&image, 4, 4);
        let mut args = launch_for(&image);
        args.export = Some(dir.join("o.png"));
        args.export_size = Some((2, 2));
        assert!(launch_startup(&args).is_err_and(|m| m.contains("--export-size")));
        args.export_size = Some((8, 4));
        assert!(launch_startup(&args).is_ok());
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [result_write_failure_keeps_exit_zero: 結果ファイルが書けなくても、書き出して終了の終了値は0のままであることを確かめる]
    ///    処理: [書けない結果ファイルを指定して書き出して終了を実行し、書き出しは済み終了値が0のままかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn result_write_failure_keeps_exit_zero() {
        let dir = work_dir("result-fail");
        let image = dir.join("a.png");
        write_png(&image, 4, 2);
        let mut args = launch_for(&image);
        args.export = Some(dir.join("o.png"));
        args.result = Some(dir.join("none").join("r.json"));
        let (mut app, exit) = launch_app(args);
        app.export_and_quit();
        assert!(dir.join("o.png").exists());
        assert_eq!(exit.get(), 0);
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [close_commands: 閉じる要求つきの1フレームを処理し、出た窓の命令を返す]
    ///    処理: [閉じる要求を入れた入力で launch_frame を呼び、主窓への命令を取り出す]
    ///    引数: [app: GUI, ctx: 描画の文脈]
    ///    戻り値: [命令の並び]
    /// }
    fn close_commands(app: &mut GuiApp, ctx: &egui::Context) -> Vec<egui::ViewportCommand> {
        let mut input = egui::RawInput::default();
        input
            .viewports
            .entry(egui::ViewportId::ROOT)
            .or_default()
            .events
            .push(egui::ViewportEvent::Close);
        let mut output = ctx.run_ui(input, |ui| app.launch_frame(ui.ctx()));
        output.textures_delta.clear();
        output.viewport_output[&egui::ViewportId::ROOT]
            .commands
            .clone()
    }

    ///  {
    ///    責務: [normal_close_asks_and_discard_closes: 起動引数なしの×が、未保存なら3択を出し、破棄の後は閉じられることを確かめる]
    ///    処理: [未変更では止めないこと、未保存では止めて確認待ちになること、キャンセルで残り、破棄で閉じる命令が出て次の要求を止めないことを順に調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn normal_close_asks_and_discard_closes() {
        let mut app = crate::tests::test_app();
        let ctx = egui::Context::default();
        assert!(!close_commands(&mut app, &ctx).contains(&egui::ViewportCommand::CancelClose));
        app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
        assert!(close_commands(&mut app, &ctx).contains(&egui::ViewportCommand::CancelClose));
        assert_eq!(app.discard_confirm, Some(DiscardAction::QuitApp));
        assert_eq!(
            crate::app_discard::discard_buttons(DiscardAction::QuitApp).len(),
            3
        );
        app.finish_dialog_choice(&ctx, DiscardAction::QuitApp, DiscardChoice::Cancel);
        assert!(app.discard_confirm.is_none());
        assert!(close_commands(&mut app, &ctx).contains(&egui::ViewportCommand::CancelClose));
        app.finish_dialog_choice(&ctx, DiscardAction::QuitApp, DiscardChoice::Discard);
        assert!(app.discard_confirm.is_none());
        assert!(!close_commands(&mut app, &ctx).contains(&egui::ViewportCommand::CancelClose));
    }

    ///  {
    ///    責務: [normal_close_save_failure_stays_in_dialog: 閉じる前の保存に失敗したら閉じず、確認待ちに戻ることを確かめる]
    ///    処理: [書けない保存先で保存を選び、確認待ちが残り、次の閉じる要求も止まることを調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn normal_close_save_failure_stays_in_dialog() {
        let dir = work_dir("quit-save-fail");
        let mut app = crate::tests::test_app();
        app.path = dir.join("none").join("p.json").display().to_string();
        app.works = Box::new(crate::file_store::DesktopStore);
        let ctx = egui::Context::default();
        app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
        close_commands(&mut app, &ctx);
        app.finish_dialog_choice(&ctx, DiscardAction::QuitApp, DiscardChoice::Save);
        assert_eq!(app.discard_confirm, Some(DiscardAction::QuitApp));
        assert!(app.message.contains("保存できません"), "{}", app.message);
        assert!(close_commands(&mut app, &ctx).contains(&egui::ViewportCommand::CancelClose));
        let _ = std::fs::remove_dir_all(&dir);
    }
}
