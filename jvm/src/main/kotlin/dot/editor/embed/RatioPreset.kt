package dot.editor.embed

// {
//   責務: [RatioPreset: 新規作品の比率プリセット1件（比率名と幅・高さの組）を持つ]
//   フィールド: [name: 比率名（例: "16:9"）, width: 幅（画素）, height: 高さ（画素）]
//   補足: [大きさは設計書（canvas-size-8k.md の3.8節）の表と一致する。上限内で最大の大きさ]
// }
data class RatioPreset(val name: String, val width: Int, val height: Int) {
    // {
    //   責務: [pixels: 総画素数（幅×高さ）。Longで計算し、整数の乗算の溢れを避ける]
    //   戻り値: [総画素数]
    // }
    val pixels: Long get() = width.toLong() * height
}

// {
//   責務: [RatioPresets: 比率プリセットの上限値と一覧を定数として持つ]
//   補足: [MAX_DIMENSIONとMAX_PIXELSは8Kの上限（canvas-size-8k.md の3.4節）と同じ値]
// }
object RatioPresets {
    // {
    //   責務: [MAX_DIMENSION: 幅・高さの各辺の上限（8K）]
    // }
    const val MAX_DIMENSION = 8192

    // {
    //   責務: [MAX_PIXELS: 総画素数の上限（7680×4320）]
    // }
    const val MAX_PIXELS = 33_177_600L

    // {
    //   責務: [ALL: 比率プリセットの一覧（表示順。1:1、16:9、9:16、3:2、2:3）]
    // }
    val ALL: List<RatioPreset> = listOf(
        RatioPreset("1:1", 5760, 5760),
        RatioPreset("16:9", 7680, 4320),
        RatioPreset("9:16", 4320, 7680),
        RatioPreset("3:2", 7053, 4702),
        RatioPreset("2:3", 4702, 7053),
    )
}

// {
//   責務: [ratioPresets: 比率プリセットの一覧を返す]
//   戻り値: [RatioPresets.ALL の一覧（表示順）]
// }
fun ratioPresets(): List<RatioPreset> = RatioPresets.ALL

// {
//   責務: [findRatioPreset: 比率名に対応するプリセットを探す]
//   引数: [name: 比率名（例: "16:9"）]
//   戻り値: [対応するプリセット。無い名前ならnull]
// }
fun findRatioPreset(name: String): RatioPreset? = RatioPresets.ALL.firstOrNull { it.name == name }
