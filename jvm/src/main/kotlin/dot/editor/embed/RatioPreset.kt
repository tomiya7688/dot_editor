package dot.editor.embed

// {
//   責務: [RatioPreset: 新規作品の比率プリセット1件（比率名と大きさ）]
//   フィールド: [name: 比率名, width/height: 画素数, pixels: 総画素数]
//   補足: [上限（1辺8192・総画素33,177,600）内であることはALLの定義で保証する]
// }
data class RatioPreset(val name: String, val width: Int, val height: Int) {
    val pixels: Long get() = width.toLong() * height

    companion object {
        // {
        //   責務: [ALL: 仕様の順（1:1・16:9・9:16・3:2・2:3）の一覧。3:2と2:3は上限内で最大の7053x4702]
        // }
        val ALL: List<RatioPreset> = listOf(
            RatioPreset("1:1", 5760, 5760),
            RatioPreset("16:9", 7680, 4320),
            RatioPreset("9:16", 4320, 7680),
            RatioPreset("3:2", 7053, 4702),
            RatioPreset("2:3", 4702, 7053),
        )

        // {
        //   責務: [find: 比率名（完全一致）からプリセットを探す]
        //   引数: [name: 比率名]
        //   戻り値: [見つかったプリセット。無ければnull]
        // }
        fun find(name: String): RatioPreset? = ALL.firstOrNull { it.name == name }
    }
}
