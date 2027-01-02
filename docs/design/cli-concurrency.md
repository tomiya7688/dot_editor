# Rust CLI 同時更新・保存安全性の詳細設計（一部実装）

> 目的: 同時更新の保護（revision・ロック・原子的保存）の契約を定める。
>
> 状態: 検討中。最終確認日: 2026-12-17。

対象: [Issue #63](https://github.com/tomiya7688/dot_editor/issues/63)。本書は実装のための契約案です。**実装済み**: `result.revision`、`--if-revision`（`revision_conflict`）、`--lock-timeout-ms`（`project_busy`）、sidecarロック、一意な一時ファイル、置換禁止の原子的な新規作成、同一ファイル判定による書き出し拒否。`unsafe_path`（書き込み先がsymlink・通常でないもの・Unixで複数のhardlinkを持つファイルのときの拒否。PNG書き出し先を含む）も実装済み。Unixでは置換後に親フォルダを同期し、失敗を`commit_uncertain`として返す部分も実装済みです。Windowsのhardlink判定（リンク数を調べられない場合は拒否）と、置換後のフォルダ同期（努力目標、失敗は無視）も実装済みです。**未実装**: OS別の耐久性（実際にディスクへ流れること）と権限の実機検証、障害注入テスト、macOS/Windowsでの実機確認。外部CLIの既存契約は[CLI契約](../CLI契約.md)を正本とします。ここでは複数ゲーム開発ツールが同じJSON作品を操作するときの更新消失を防ぎます。

## 背景・入口・非対象

現行の`project_file.rs`は、作品を読み込んで編集した後、PID由来の一時名へ書き、`fs::rename`で置換します。`runner.rs`の読込→編集→保存には排他区間がなく、別プロセスが間に保存すると後勝ちになります。原子的な置換と、編集全体の競合検出は別の機能です。

入口は`pixel-cli --json -p art.json status`によるrevision取得と、`pixel-cli --json -p art.json --if-revision sha256:<64文字のhex> pixel paint ...`です。従来のコマンド、終了値0/1/2、JSON v2、Python参照実装との意味的互換性を維持します。

対象外: 協調しない外部アプリまで含むグローバルな直列化、ネットワークファイルシステムでの保証、永続Undo、作品のJSON形式へのrevisionフィールド追加、バッチ操作の実装（[#64](https://github.com/tomiya7688/dot_editor/issues/64)）。

## 正本・revisionの定義

- revisionは**現在のディスク上のJSONの生バイト列**のSHA-256で、表記は`sha256:` + 小文字16進64文字。JSONのキー順・空白が変わっても別revisionとなります。描画意味の同一性を表すIDではありません。
- `status`と`project info`の`result.revision`へ読み込んだスナップショットのrevisionを追加します。既存の`result`項目は削除しません。存在しない作品にrevisionはありません。
- 変更コマンドと`project new --force`は共通`--if-revision`を受け付けます。指定されたrevisionがロック取得後の生バイト列と違う場合、編集も保存も行わず`revision_conflict`（exit 1）を返します。存在しないファイルに既存revisionを要求した場合も競合です。形式が不正な引数は`usage`（exit 2）。
- 未指定の場合でも、**同じCLIの協調プロセス間**はロック下で再読込して編集を順次適用します。外部の非協調ライターがロックを無視して書き換えた場合の完全防止は主張しません。
- 一切変更しないコマンドでは旧バイト列・mtimeを維持し、`saved=false`にします。確定した保存後のrevisionは確定したバイト列から取得します。

## ロックの所有とパスの正規化

1. まず対象の親ディレクトリを正規化し、既存ファイルの実体と種類を確認します。相対/絶対パス・`.`/`..`・OSごとの大文字小文字・Unicode表記・別名の扱いを明示し、**異なる文字列で同じ作品が別ロックを取得できない**ことをテストします。
2. 協調するプロセスは正規化した同一作品キーのsidecar lockにOSの**自動解放されるファイルロック**を取得します。ロックファイルはプロセス終了のたびに削除しません（削除と再作成の競合を回避）。単なる存在チェックや古いロックファイルの削除をロック代わりにしません。
3. ファイル自身のsymlink・複数hardlinkなど、作品同一性を安全に判定できない書込経路は原則として拒否します。安全と実証したOS別の取り扱いのみ許容します。ディレクトリ・デバイスなど通常ファイル以外は拒否します。
4. ロックは**読込より前に取得し、保存確定/失敗処理が済むまで保持**します。取得タイムアウトの既定は5秒、`--lock-timeout-ms`は0〜60000の整数を提案します。取得できなければ`project_busy`（exit 1）。
5. 読取専用の`status`等は、atomic replaceされたファイルの完全なスナップショットを読みます。読取時点と後続編集時点の一致が必要な呼び出し側は`--if-revision`を使用します。
6. `--dry-run`は新しいlock sidecarや一時ファイルを作成せず、スナップショット上で同じ入力/操作検証を行います。結果は**予約された編集成功**ではありません。既存lockがある場合も含め、作品やlockの内容・mtimeを変えません。

## 保存トランザクション（協調プロセス）

```text
入力検証
 → パス同一性検証
 → lock取得（編集時）
 → ロック下でファイル再読込 + raw SHA-256
 → --if-revision検証
 → Rust Coreで編集・全不変条件検証
 → 変更なしなら書込なし
 → 同じ親ディレクトリへ衝突しないtmpを排他的に作成
 → 全バイト書込・flush・fsync
 → 既存ファイルの権限/ACL等の扱いを検証
 → OS別のatomic replaceまたはatomic no-clobber create
 → OSが対応する場合は親ディレクトリの同期
 → lock解放、JSON結果
```

- 一時名はPID単独で決めず、一意性を確保し`create_new`相当で原子的に作成します。既存のtmpやsymlinkを開いて切り詰めません。
- `project new`（`--force`なし）は**同一作品キーのロックに加えて、置換禁止の原子的作成**を使います。存在確認だけで後から`rename`する処理は禁止です。`--force`はロック下で存在・revisionを再検証します。
- POSIXとWindowsでは置換/ディレクトリ同期のAPIと保証が異なるため、実装候補のライブラリ・システム呼び出しは**各OSの実テストで決める**こととします。`std::fs::rename`を無条件のクロスOS耐久性保証と見なしません。
- **現時点の保証範囲（実装の事実のみ。電源断の検証は未実施）**: 一時ファイルは書いて`sync_all`し、同一フォルダ内で置換します。Unix（Linux/macOS）は置換後に親フォルダも`sync_all`し、失敗は`commit_uncertain`です。Windowsは親フォルダの同期を努力目標で試み、失敗しても成功扱いなので、電源断までの耐久性は保証しません。ネットワークドライブなど親フォルダを開けない環境も同様です。いずれのOSも、実際にディスクへ流れたことは確認しておらず、確認するには電源断・障害注入を伴う実機試験が必要です。`\n- 確定前の失敗では元ファイル不変を確認しtmpを掃除します。**rename/置換後に同期等が失敗した場合は、ファイルが既に変更された可能性があるため`commit_uncertain`とし、旧状態維持を約束しません。** 呼び出し側はrevisionを読み直してから再試行します。
- メタデータ（権限/ACL）、同じファイルを指す別名、親ディレクトリのアクセス権、クラッシュ後のtmp回収方針をOS別に検証します。保証できない環境は安全側に拒否し、契約上の制限を明示します。
- PNG exportは作品ファイルと書き出し先が実際に同一なら拒否します。symlink・hardlink・相対/絶対を含む同一性確認を、単なる`Path`文字列比較で済ませません。

## エラー契約（追加提案）

| 状態 | error | exit | 作品に対する保証 |
| --- | --- | --- | --- |
| 期待revisionの不一致 | `revision_conflict` | 1 | 保存なし |
| 取得期限までロックできない | `project_busy` | 1 | 保存なし |
| 危険なパス・同一性不明 | `unsafe_path` | 1 | 保存なし |
| 置換後の確定状態が不明 | `commit_uncertain` | 1 | 変更された可能性あり。再読込必須 |
| 一時ファイル生成/確定前I/O失敗 | `io_error` | 1 | 元ファイル不変 |
| 引数のrevision表記不正 | `usage` | 2 | 保存なし |

既存の`status/operation/project/result/dry_run/saved`とエラーの`status/operation/error/message`を維持し、追加フィールドは後方互換の形で入れます。

## 実装単位・検証計画

- **C1** `project_file.rs`の一意tmp、上書き禁止作成、パス同一性/OS別置換、障害注入を分割実装。ソース機能の変更とコメントを一致させる。
- **C2** `GlobalOptions`へ`--if-revision`とlock timeout、`report`へrevision/新エラーを追加。既存JSON成功/失敗スキーマの回帰テスト。
- **C3** `runner.rs`に編集時のロック所有者（guard）を導入し、読込から確定までの排他境界を単一経路へまとめる。
- **C4** 2つの実`pixel-cli`プロセスへバリアを挿入し、競合/revision・順次編集・同時新規作成・kill・disk full相当・失敗注入・`dry-run`・同一ファイル別名を検証する。
  - 検証済み(2026-11-07時点、`tests/concurrency.rs`): 古いrevisionの競合、並行編集の全適用、同時new、ロック競合時のバイト不変とdry-runの無生成、同一revisionの同時編集で勝者が1つ(`same_revision_race_has_one_winner`)、残骸の一時ファイルがあっても保存できる(`stale_temporary_files_do_not_break_saving`)、置換後の同期失敗=`commit_uncertain`、リンク・別名の拒否。
  - 追加検証済み: dry-runで作品の更新日時と内容が変わらない(`dry_run_keeps_modification_time`)、Windowsで置換(rename)が実際に失敗した時にio_error・作品バイト不変・一時ファイル残骸なし(`replace_failure_keeps_project_and_cleans_temporary`)、編集中に40回強制終了しても作品が読め、その後の編集がロック待ちにならない(`killed_edits_leave_a_valid_project_and_release_the_lock`、終了時点は遅延で散らす確率的な検証)。
  - 追加検証済み(Unix): 作品のフォルダが読み取り専用で書込みが始まる前に失敗する時、io_error・作品バイト不変・一時ファイル残骸なし・権限回復後の編集成功(`unwritable_folder_fails_before_writing_and_keeps_project`。管理者権限等で書けてしまう環境では何もしない。Linux/macOSのCIで実行)。
  - 障害注入E2E(`tests/fault_injection.rs`): テスト専用の`fault-injection`機能(`src/fault.rs`、通常のビルドでは無効)が、環境変数`PIXEL_CLI_FAULT=<段階>=<fail|pause>`で保存の段階(open/write/flush/fsync/rename/after_rename/dir_sync)に失敗や停止を注入する。停止は`PIXEL_CLI_FAULT_DIR`の合図ファイル(`<段階>.reached`、`<段階>.go`)で行い、時間合わせのsleepは使わない。固定したシナリオは次の6件です。
    1. `pre_replace_failures_keep_project`: open/write/flush/fsync/renameの各失敗で、io_error・作品バイト不変・一時ファイル残骸なし・次の編集成功。
    2. `dir_sync_failure_is_commit_uncertain`: 置換後の同期失敗はcommit_uncertain。旧ファイル維持は仮定せず、新しい内容に変わっていること・再読込案内・復帰を確認。
    3. `temporary_name_collision_does_not_touch_existing_file`: 一時名の最初の候補を既存ファイルと衝突させても、既存ファイルを壊さず保存できる。
    4. `kill_at_each_stage_leaves_valid_project`: write/fsync/rename/after_renameで停止させて強制終了。置換前は旧バイト、置換後は新内容で、いずれも読めてロックが残らない。
    5. `held_lock_blocks_second_process_then_sequences`: 保存途中の1つ目が2つ目を`project_busy`で締め出し(作品不変)、再開後は待っていた2つ目も成功して両方の画素が残る。
    6. `waiting_process_with_stale_revision_conflicts`: ロック待ちの間に1つ目が保存すると、古いrevisionを付けた2つ目は`revision_conflict`で何も保存しない。
  - 未検証: 実際のdisk full・I/Oエラー(注入は擬似的な失敗)、Unixでの実OSによる置換失敗。`project new`(置換禁止の作成)の途中停止は`fault_injection.rs`の`kill_during_new_leaves_nothing_or_valid_project`で検証済み（#396）。
- **C5** Ubuntu/Windows/macOSで実ファイルを使って動作を確認。公開JSON v2をPythonで往復し、画素/レイヤー/保持細部/PNGが一致することを確認する。
  - 検証済み(CIの3 OSで`cargo test`、実ファイルを使う): シンボリックリンク・共有ハードリンク・同一ファイルの別名(`./`経由)・読み取り専用フォルダの拒否や失敗で作品が変わらないこと(`unsafe_path.rs`、`concurrency.rs`)。大文字小文字だけ違う綴りへの書出しは、区別しないファイルシステムで`invalid_output`になり作品が変わらない(`export_to_a_differently_cased_name_of_the_project_is_rejected`。区別するファイルシステムでは条件が起きないため何もしない)。
  - 保証範囲: 置換(rename)の原子性までを保証する。電源断後の耐久性は、Linux/macOSは親フォルダの同期の成功時、Windowsは努力目標で失敗しても成功扱い。確定不明は`commit_uncertain`で知らせる。
  - 未確認(隔離した検証ディスク/VMが必要。開発PCの実データでは行わない): 電源断・強制停止後の実機での保持、ネットワークドライブ、ACL/ファイル権限の細部、各FS(ext4/APFS/NTFS以外)での測定。

完了条件はIssue #63。成功例だけでなく競合・失敗注入の根拠をPRへ記録してください。既存Python 3.10〜3.14とRustの必須CIは維持します。
