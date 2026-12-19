/**
 * {
 *   "責務": "ライブラリが投げるエラーの種別名を、CLI契約の種別名と同じ文字列で表す",
 *   "処理": [
 *     "1: 種別名（code）と説明（message）を保持する",
 *     "2: 利用者が種別名で分岐できるようにする"
 *   ],
 *   "フィールド": {
 *     "code": "種別名（usage・out_of_bounds・invalid_project・invalid_color・resource_limit のいずれか）"
 *   },
 *   "補足": "種別名はCLI契約（docs/CLI契約.md）の error と同じ語を使う。resource_limit は上限超過（終了値1）"
 * }
 */
export type DotEditorErrorCode =
  | "usage"
  | "out_of_bounds"
  | "invalid_project"
  | "invalid_color"
  | "resource_limit";

export class DotEditorError extends Error {
  /**
   * {
   *   "責務": "種別名と説明を持つエラーを作る",
   *   "処理": ["1: 種別名と説明をフィールドに格納する"],
   *   "引数": {
   *     "code": "種別名",
   *     "message": "利用者に示す説明（日本語）"
   *   },
   *   "戻り値": "DotEditorError のインスタンス",
   *   "エラー": "なし"
   * }
   */
  constructor(
    readonly code: DotEditorErrorCode,
    message: string,
  ) {
    super(message);
    this.name = "DotEditorError";
  }
}
