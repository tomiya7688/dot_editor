# モバイル版（Android・Kotlin）の詳細設計

> 目的: Android 版を、Godot を介さず Kotlin（ネイティブ言語）で作る方針を定め、未決事項に答え、実装の順序・テスト観点・受け入れ条件を決める。
> 状態: 設計（未決事項への回答を本文に書いた）。土台（`android/` の純粋な Kotlin 部分）は実装済み。APK のビルドと実機の確認は未確認。iOS は対象外。
> 最終確認日: 2026-12-25
> 関連: [タブレット・スマホ版の設計](mobile-version.md)、[JVM版](jvm-version.md)、[画像形式の対応](image-formats.md)

対象: [Issue #198](https://github.com/tomiya7688/dot_editor/issues/198)。未決事項の決定は [Issue #345](https://github.com/tomiya7688/dot_editor/issues/345) の範囲です。[タブレット・スマホ版の設計](mobile-version.md)は「Godot の書き出し」を前提にしていますが、2026-12-20 の方針決定で Android は Kotlin ネイティブを正とし、Godot 方式は併設版として残すことになりました。この文書は、その Android 側の設計です。iOS は [範囲外](#未決リスク対象外)です。

## 背景・目的・入口

利用者の要求は、Python・Rust 版と同じ機能を、スマホとタブレットで使えることです。Rust の本体にタッチ専用の処理は入れません。Android は Kotlin で作り、[JVM版](jvm-version.md)（`jvm/`）の作法（作品の持ち方、取り消し履歴、JSON v2）に合わせます。

利用者の入口は次のとおりです。

1. アプリを開き、新規作品の大きさを選びます。
2. 指でなぞって描きます。1本指のドラッグで描き、指を離すと1ストロークが確定します。
3. メニューの「PNG を保存」で、端末の保存先を選んで書き出します。

## 現状（2026-12-25、ソースで確認）

| 項目 | 状態 |
| --- | --- |
| `jvm/` | PixelCanvas（描画・消去・塗りつぶし・取り消し）と作品JSON v2（ProjectJson）がある。PNG の書き出し（PngCodec.exportPng）もある。PNG の読込（PngCodec.decode）は `javax.imageio` を使う |
| `android/` | 土台。Gradle の JVM モジュールで、Android SDK は不要。`jvm/src/main/kotlin` を srcDir で共有し、`dot.editor.mobile` の Viewport・StrokeTracker・PngWriter を足している。JVM テストは8件（`MobileTest.kt`） |
| Android SDK | この作業環境には無い。APK のビルドと実機の確認は未確認 |
| 共有の不整合 | `jvm/` の PngCodec.kt は `javax.imageio` を使うが、これは Android に無い。JVM では通るため、現在のテストでは見つからない（決定2） |
| 他の参照 | PngCodec の `DotArtMeta`・`DecodedImage` などは、`jvm/src/test` の PngAndLimitTest からだけ使われる。`jvm/src/main` と `android/src` からは参照されない（2026-12-25 に検索で確認） |

## 決定（未決事項への回答）

| # | 未決 | 決定 | 理由 |
| --- | --- | --- | --- |
| 1 | Godot 方式と Kotlin 方式のどちらを正とするか | Android の正は Kotlin。Godot 書き出し版は併設できる（[mobile-version.md](mobile-version.md) の方針決定どおり） | Mac や Godot の書き出しを要さず、APK を直接配って試せる。Godot 版の subprocess 記述の見直しは別の単位で行う |
| 2 | `jvm/` のソースを共有するか、共通モジュールへ切り出すか | A-1 は現行の srcDir 共有を維持する。A-2 では Android 側のビルドで `PngCodec.kt` を共有元から外す。PNG の読込と dtEd は後続で、Android の標準 API（`BitmapFactory`）で作る | 共通モジュールへの切り出しは作業が大きい。今の対象（JSON v2 と PNG の書き出し）は PngCodec の読込を要さない。外すと `javax.imageio` の参照が Android のビルドから消える |
| 3 | 最低の Android 版 | minSdk は 26（Android 8.0）を既定とする | SAF（保存先の選択）と Kotlin の標準 API が安定して使える下限として選ぶ。対応機種の最終確認は A-2 の実機で行う（未確認） |
| 4 | 2本目の指の扱い | 描画は ACTION_DOWN（1本目）だけで始める。ACTION_POINTER_DOWN（2本目以降）で描画を止め、線は残す | 現行の `StrokeTracker.down` と一致する。2本の指がほぼ同時に触れた場合は、1点ぶんの線が残るが、1ストローク単位の取り消しで消せる |
| 5 | 入力の取り消し（ACTION_CANCEL） | 全ての指を離した扱いにし、`up` を呼んで線を確定する | 回転や通知で OS が入力を取り消すと、ストロークが閉じられないまま残るため |
| 6 | 画面の回転と作品の保持 | 作品（PixelCanvas）と取り消し履歴は ViewModel に持ち、回転で作り直さない。回転後は `Viewport.fit` で倍率を計算し直す | 回転のたびに作品を失うと、利用者が描いた内容を守れないため |
| 7 | 作品が画面に収まらない大きさ | `fit` は倍率を最低1にするため、収まらない作品は倍率1で中央に置き、はみ出す分はパン（A-3）で見る | `Viewport.fit` の仕様（倍率は最低1）に従う。A-2 では、はみ出した作品を一部だけ見る状態を許す |
| 8 | PNG の出し方 | A-2 は SAF の作成（`ACTION_CREATE_DOCUMENT`、MIME `image/png`）で保存する。共有（ACTION_SEND）は後続 | FileProvider の設定を要さず、利用者が保存先を選べる |
| 9 | 自動保存 | A-2 と A-4 では行わない。未保存の作品をアプリの終了時に失う危険は、リスクとして残す | 自動保存は保存先の選択と衝突しやすく、A-2 の範囲を広げるため。A-4 で再検討する |
| 10 | タブレットの画面 | A-2 は1画面の単一レイアウト。タブレット向けの2ペインや大画面専用の操作は後続 | 最初の縦串を短くして、実機で確かめる範囲を絞るため |
| 11 | iOS の扱い | この文書では扱わない（範囲外）。[mobile-version.md](mobile-version.md) の M-7 に従い、費用と審査と Mac の確認の後に決める | iOS の配布には年会費・審査・Mac が要り、この文書では金額を決めない |

## 契約／仕様

### タッチ操作

| 操作 | 動作 |
| --- | --- |
| 1本指のドラッグ | 描画。ペン・液タブと同じ扱いで、筆圧は使わない。移動の間は直線で補間し、途切れさせない |
| スタイラス（ペン） | 指と同じ扱い。筆圧は使わない。手のひらの誤接触は A-2 では除外しない（リスク） |
| 描画中に2本目の指（ACTION_POINTER_DOWN） | 描画を止め、そこまでの線は残す。以降の2本指はパン・拡大縮小（A-3） |
| 指を離す（ACTION_UP） | 1回のストロークを終える。取り消しは1ストローク単位 |
| 入力の取り消し（ACTION_CANCEL） | 全ての指を離した扱いにする。線は残し、1ストロークとして確定する（決定5） |
| 範囲外の押下 | 線を始めない。範囲に入ってから描き始める |
| 消去 | ツールバーの消しゴム切り替え |
| スポイト | キーが無いため、ツールバーの「スポイト」ボタンで切り替え、次の1タップで色を取る（A-3） |

### 画面の大きさ

画面の点（dp）を画素へ変換する `Viewport`（1画素の表示倍率と原点）を持ちます。初期倍率は、作品が画面に収まる最大の整数倍です（倍率は最低1）。作品の上限は JVM 版と同じ `PixelCanvas.MAX_PIXELS` です。モバイル用の低い既定は、メモリを計測した後に決めます（[mobile-version.md](mobile-version.md) 未決5）。上限を超える大きさは、作成の画面で選べないようにします。

### 保存・読込

| 操作 | 形式 | 保存先・読込元 | 単位 |
| --- | --- | --- | --- |
| PNG の書き出し | PNG（RGBA 8 ビット）。`PngWriter` が書く | SAF の作成（`ACTION_CREATE_DOCUMENT`） | A-2 |
| 作品の保存・開く | JSON v2（デスクトップ版と同じ） | SAF の作成と開く（`ACTION_OPEN_DOCUMENT`）。バイト列で受け渡す | A-4 |
| dtEd チャンク・既存 PNG の取り込み | PNG | 後続の単位（Android の `BitmapFactory`） | 未起票 |

SAF は、ファイルのパスではなく、`ContentResolver` の入出力ストリームで読み書きします。

## 流れ／部品の責務

| 部品 | 責務 |
| --- | --- |
| `Viewport` | 画面座標から画素座標への変換。範囲外は null。`fit` で初期の倍率と位置を決める |
| `StrokeTracker` | 指の押下・移動・離し・取り消しを受け、画素列へ補間して `PixelCanvas` を塗る。2本目の指で中断。1ストロークの取り消し |
| `PngWriter` | `PixelCanvas` を PNG のバイト列にする（`java.util.zip` のみ。Android にも在る） |
| `PixelCanvas`・`ProjectJson`（`jvm/` の共有） | 作品の持ち方と JSON v2 の読み書き |
| （A-2）Activity・描画 View・ViewModel | Android SDK に依存する部分。MotionEvent の action と pointerId を `StrokeTracker` の down・move・up・cancel へ変換する。作品と履歴は ViewModel が持つ |

Android SDK に依存しない論理は `android/` の JVM テストで確認できるようにします。Android SDK に依存するのは、Activity と描画 View と ViewModel だけです。

## 失敗時の扱い

| 場合 | 扱い |
| --- | --- |
| 範囲外の座標 | 無視する。例外にしない |
| PNG の保存が失敗（書込みの例外） | 作品を変えず、呼び出し側へ例外を返し、画面で失敗を伝える |
| PNG の保存をキャンセル | 失敗として扱わない。作品は変えない |
| 入力の取り消し（ACTION_CANCEL） | 線を確定する。作品と履歴は失わない |
| 画面の回転 | 作品と履歴は ViewModel が保つ。描画中の回転は、入力の取り消しとして扱う |
| 上限を超える大きさ | 作成の画面で選べないようにする。`PixelCanvas` の例外（IllegalArgumentException）を画面に出さない |
| 未保存の作品がある状態でアプリが終了する | 失われる（リスク。決定9）。A-4 で対策を再検討する |

## 検証

### 自動（JVM テスト）

`cd android && gradle --offline test` を実行します（`--offline` で依存が解決できるかは未確認）。既存の8件は次を確かめます。

| 観点 | テスト名（`MobileTest.kt`） |
| --- | --- |
| 画面座標から画素座標への変換 | `viewportMapsScreenToPixel` |
| 初期倍率が収まる最大の整数になる | `fitScaleIsLargestInteger` |
| ドラッグが途切れず補間される | `dragInterpolatesWithoutGaps` |
| 1ストロークが1回の取り消しになる | `strokeIsOneUndoStep` |
| 2本目の指で描画を止め、線は残る | `secondFingerStopsDrawingButKeepsLine` |
| 範囲外の入力を無視する | `outOfRangeIsIgnored` |
| 消去が画素を消す | `eraserClearsPixel` |
| PNG の書き出しが読み戻せる | `pngRoundTrips` |

A-2 では、次のテストを追加します（A-2 の PR に含める）。

| 観点 | 確認方法 |
| --- | --- |
| ACTION_CANCEL で線が確定し、履歴が1段になる | 描画中に全ての指へ `up` を呼び、`undoStroke` が1回で戻す |
| 2本目の指が押下でも描画を始めない | `down` の後に別の id で `down` すると、2つ目の線が作られない |
| PNG の保存が失敗しても作品が変わらない | 書込みの代わりに例外を返す出力先で、作品の画素と履歴が同じ |
| 上限超過の大きさを拒否する | `MAX_PIXELS` を超える幅・高さを作成の部品に渡し、例外を返す |

### 人が行う確認（実機）

| 観点 | 確認 |
| --- | --- |
| 指描画の感触、スタイラス、手のひらの誤接触 | 1台以上の実機で描く（未確認） |
| 回転で作品と履歴が残る | 描いた後に回転し、取り消しが効く（未確認） |
| PNG の保存 | SAF で保存し、他の画像ソフトで開く（未確認） |

## 実装の順序・受け入れ条件

| 実装単位 | 対応Issue番号 | 依存Issue | 対象コード/テスト | 完了条件 |
| --- | --- | --- | --- | --- |
| A-1 縦串の論理（実装済み） | #198 | なし | `android/src`、`android/src/test` | JVM テストが通る（8件） |
| A-2 Activity・描画View・ViewModel・APKビルド | #301 | #198（SDK の用意） | `android/`（Android モジュールの追加）。`PngCodec.kt` を共有元から外す。上の検証表のテストを追加 | 実機で描き、PNG を SAF で保存できる。入力の取り消しと回転で作品を失わない |
| A-3 パン・拡大縮小・スポイト | #302 | A-2 | Activity の操作層（2本指の処理、スポイトのボタン） | 2本指の操作が安定する。はみ出す作品を見られる |
| A-4 JSON v2 の開く・保存 | #303 | A-2 | SAF の保存層（バイト列の読み書き） | `pixel-cli` で読める。JSON v2 の往復が一致する |

- A-1 は土台として実装済みです。
- A-3 と A-4 は、A-2 の後に並列で進められます。A-3 は操作層、A-4 は保存層で、対象のファイルを分けます。同じファイルを両方が編集しないように分けます。
- dtEd チャンク・既存 PNG の取り込み、2ペインのタブレット画面、共有（ACTION_SEND）、自動保存は、この表に無い後続の単位です。表に載せる時点で Issue を起票します（未起票のまま載せません）。

## 未決・リスク・対象外

### 未決・リスク

1. APK のビルドと実機の確認は未確認です。Android SDK のある環境で A-2 の PR を検証します。
2. minSdk 26 は既定値です。A-2 の実機で、対応できない機種があれば変えます。
3. 手のひらの誤接触は、A-2 では除外しません。実機で誤って線が出るなら、A-3 で対策を決めます。
4. 未保存の作品をアプリの終了で失う危険が残ります（決定9）。
5. Godot 方式の文書（[mobile-version.md](mobile-version.md)）の subprocess 記述の見直しは、別の単位です。
6. Godot 版を併設するかどうかは、[mobile-version.md](mobile-version.md) の方針に従います。併設の判断は所有者が行います。

### 対象外

- iOS（iPhone・iPad）。[mobile-version.md](mobile-version.md) の M-7 で、費用・審査・Mac の確認の後に扱います。この文書の範囲ではありません。
- 筆圧、レイヤー操作、保存済みパレット。
- dtEd チャンクと既存 PNG の取り込み（後続）。
- タブレット向けの2ペイン画面（後続）。
- 共有（ACTION_SEND）と自動保存（後続）。
