package dot.editor.embed

// {
//   責務: [DetailPolicy: 解像度変更時に保持細部を残すか破棄するかを表す]
//   補足: [画素編集は常にDISCARD相当で扱う（Rust版のDetailPolicy::Discardに対応）。PRESERVE編集は未対応]
// }
enum class DetailPolicy { PRESERVE, DISCARD }

// {
//   責務: [Retained: 1レイヤーの保持細部（retained_field・retained_splits・refined_cells）を不変値として持つ]
//   フィールド: [patches: 細部パッチの並び（全域を重なりなく覆う）, splits: 分割記録（検査済みのJSON値）, refined: 現在解像度の展開セル（導出値）]
//   補足: [画素編集は Rust版の DetailPolicy::Discard の規則で、重なるパッチを切り詰めて単色のパッチを足す]
// }
class Retained internal constructor(
    internal val patches: List<FieldPatch>,
    val splits: List<Any?>,
    val refined: List<Any?>,
) {
    // {
    //   責務: [equals / hashCode: 内容が同じなら等しいとする（履歴で変更有無を判定するため）]
    // }
    override fun equals(other: Any?) =
        other is Retained && patches == other.patches && splits == other.splits && refined == other.refined

    override fun hashCode() = (patches.hashCode() * 31 + splits.hashCode()) * 31 + refined.hashCode()

    // {
    //   責務: [hasDetailAt: セルに細部（2つ以上のパッチ、または元より細かい格子のパッチ）があるかを判定する]
    //   処理: [
    //     1: セルと正の面積で重なるパッチを数える
    //     2: 2つ以上、または最初のパッチの格子がセルの格子より大きければ細部あり
    //   ]
    //   引数: [x: 横のセル座標, y: 縦のセル座標, width: 現在の幅, height: 現在の高さ]
    //   戻り値: [細部があればtrue]
    // }
    fun hasDetailAt(x: Int, y: Int, width: Int, height: Int): Boolean {
        val cell = Box.cell(x, y, width, height)
        val overlapping = patches.filter { it.clip.intersection(cell) != null }
        val first = overlapping.firstOrNull() ?: return false
        return overlapping.size > 1 || first.gridWidth > width.toLong() || first.gridHeight > height.toLong()
    }

    // {
    //   責務: [discardCell: 1セルを単色にし、重なる保持細部を Rust 版の Discard の規則で失効させる]
    //   処理: [
    //     1: 重なるパッチは、セル以外の残り（上・下・左・右の帯）に切り詰めて並びの位置に残す。重ならないパッチは変えない
    //     2: セルを単色のパッチを並びの最後に足す（パッチ数・保存画素数の上限を超えれば失敗）
    //     3: 分割記録は、セルに完全に含まれるものを取り除き、はみ出すものは中心がセル内なら親色を置換色に変える
    //     4: 同じセルの展開セル（導出値）を取り除く
    //   ]
    //   引数: [x: 横のセル座標, y: 縦のセル座標, width: 現在の幅, height: 現在の高さ, replacement: 塗った色]
    //   戻り値: [新しい保持細部（呼び出し側で変更有無を判定する）]
    //   エラー: [上限超過は RetainedBudgetExceededException（何も変えない）]
    // }
    fun discardCell(x: Int, y: Int, width: Int, height: Int, replacement: Rgba): Retained {
        val target = Box.cell(x, y, width, height)
        val newPatches = ArrayList<FieldPatch>()
        var pixels = 0L
        val push = { patch: FieldPatch ->
            if (newPatches.size == MAX_PATCHES) throw RetainedBudgetExceededException("保持細部のパッチ数が上限を超えます")
            pixels += patch.storedPixels
            if (pixels > MAX_STORED_PIXELS) throw RetainedBudgetExceededException("保持細部の画素数が上限を超えます")
            newPatches.add(patch)
        }
        for (patch in patches) {
            val overlap = patch.clip.intersection(target)
            if (overlap == null) {
                push(patch)
            } else {
                for (piece in patch.clip.outside(overlap)) push(patch.cropped(piece))
            }
        }
        push(FieldPatch.solid(target, width.toLong(), height.toLong(), replacement))

        val newSplits = ArrayList<Any?>()
        for (entry in splits) {
            val split = entry as Map<*, *>
            val sw = (split["resolution"] as List<*>)[0] as Long
            val sh = (split["resolution"] as List<*>)[1] as Long
            val sx = split["x"] as Long
            val sy = split["y"] as Long
            val box = Box(Frac.of(sx, sw), Frac.of(sy, sh), Frac.of(sx + 1, sw), Frac.of(sy + 1, sh))
            if (box.intersection(target) == null) {
                newSplits.add(entry)
                continue
            }
            if (box.inside(target)) continue
            val centerInside = target.containsPoint(Frac.of(2 * sx + 1, 2 * sw), Frac.of(2 * sy + 1, 2 * sh))
            if (centerInside && split["base"] != replacement.toHex()) {
                val copy = LinkedHashMap<Any?, Any?>(split)
                copy["base"] = replacement.toHex()
                newSplits.add(copy)
            } else {
                newSplits.add(entry)
            }
        }
        val newRefined = refined.filter { entry ->
            val cell = entry as Map<*, *>
            cell["x"] != x.toLong() || cell["y"] != y.toLong()
        }
        return Retained(newPatches, newSplits, newRefined)
    }

    // {
    //   責務: [forResolutionChange: 解像度変更後の保持細部を返す]
    //   処理: [
    //     1: 保持（PRESERVE）は単位座標なので細部と分割記録を保ち、導出値の展開セルだけ捨てる
    //     2: 破棄（DISCARD）は細部と分割記録を捨て、変更後の画素を全域の1枚のパッチにする（Rust版の from_raster と同じ）
    //   ]
    //   引数: [policy: 保持か破棄か, resized: 変更後のキャンバス（画素を使う）]
    //   戻り値: [新しい保持細部]
    // }
    fun forResolutionChange(policy: DetailPolicy, resized: PixelCanvas): Retained =
        if (policy == DetailPolicy.DISCARD) {
            fromRaster(resized.width, resized.height, resized.rawPixels())
        } else {
            Retained(patches, splits, emptyList())
        }

    // {
    //   責務: [fieldJson: retained_field の保存形式（パッチの並び）を作る]
    //   戻り値: [パッチごとのMapの並び]
    // }
    fun fieldJson(): List<Map<String, Any?>> = patches.map { it.toJson() }

    companion object {
        // {
        //   責務: [MAX_PATCHES: 保持細部のパッチ数の上限（Rust版と同じ）]
        // }
        const val MAX_PATCHES = 4096

        // {
        //   責務: [fromRaster: 画素の配列を、全域を覆う1枚のパッチにした保持細部を作る（新規作品・読込の初期状態）]
        //   引数: [width: 幅, height: 高さ, pixels: 行優先のARGB]
        //   戻り値: [保持細部（分割記録・展開セルなし）]
        // }
        fun fromRaster(width: Int, height: Int, pixels: IntArray): Retained =
            Retained(listOf(FieldPatch.fullRaster(width, height, pixels)), emptyList(), emptyList())

        // {
        //   責務: [parse: 作品のsourceから保持細部を取り出し、形を検証する]
        //   処理: [
        //     1: retained_field が無い旧形式は、画素から全域の1枚のパッチを作る
        //     2: retained_field の各要素を検査してパッチにする。件数と画素数の上限を確かめる
        //     3: 分割記録・展開セルの形を検査する
        //   ]
        //   引数: [source: レイヤーまたは単一キャンバスのsource, canvas: 画素を読込んだキャンバス]
        //   戻り値: [検査済みの保持細部。形が不正ならProjectFormatException]
        // }
        fun parse(source: Map<*, *>, canvas: PixelCanvas): Retained {
            val patches = if (!source.containsKey("retained_field")) {
                listOf(FieldPatch.fullRaster(canvas.width, canvas.height, canvas.rawPixels()))
            } else {
                val entries = list(source, "retained_field")
                if (entries.size > MAX_PATCHES) invalid("too many retained patches")
                val parsed = entries.map { entry ->
                    val map = entry as? Map<*, *> ?: invalid("retained_field patch must be an object")
                    FieldPatch.parse(map)
                }
                if (parsed.sumOf { it.storedPixels } > MAX_STORED_PIXELS) invalid("retained_field exceeds its stored pixel budget")
                parsed
            }
            validatePartition(patches)
            val splits = list(source, "retained_splits")
            for (entry in splits) {
                val s = entry as? Map<*, *> ?: invalid("retained_splits entry must be an object")
                val res = s["resolution"] as? List<*>
                val w = res?.getOrNull(0) as? Long
                val h = res?.getOrNull(1) as? Long
                val x = s["x"] as? Long
                val y = s["y"] as? Long
                if (res == null || res.size != 2 || w == null || h == null || w <= 0 || h <= 0 ||
                    w > MAX_DENOMINATOR || h > MAX_DENOMINATOR ||
                    x == null || y == null || x < 0 || y < 0 || x >= w || y >= h ||
                    s["expanded"] !is Boolean
                ) invalid("invalid retained_splits entry")
                val base = s["base"]
                if (base != null && base !is String) invalid("invalid retained_splits entry")
                Rgba.fromHex(base as String?)
            }
            val refined = list(source, "refined_cells")
            for (entry in refined) {
                val c = entry as? Map<*, *> ?: invalid("refined_cells entry must be an object")
                if (c["x"] !is Long || c["y"] !is Long || c["children"] !is List<*>) invalid("invalid refined_cells entry")
            }
            return Retained(patches, splits, refined)
        }

        private const val MAX_DENOMINATOR = 1L shl 30

        // {
        //   責務: [validatePartition: パッチがCanvas全体を一度ずつ覆うか検査する（Rust版の validate_partition と同じ掃引）]
        //   処理: [
        //     1: 各矩形の左右端を開始・終了のイベントにし、x・開始の順に並べる（同じxでは終了を先に処理する）
        //     2: xが変わるたびに、有効な縦区間が y=0 から 1 まで重なりも穴もなく並ぶかを確かめる
        //     3: 同じ区間の二重追加・存在しない区間の削除を拒否し、最後は右端 x=1 で有効な区間が空であることを確かめる
        //   ]
        //   引数: [patches: 正の面積を持つパッチの並び]
        //   戻り値: [なし。被覆が不正ならProjectFormatException]
        //   補足: [画素を展開せず有理数の端だけで比べるので、大きな格子でも時間と記憶が増えない]
        // }
        private fun validatePartition(patches: List<FieldPatch>) {
            val zero = Frac.of(0, 1)
            val one = Frac.of(1, 1)
            val events = ArrayList<PartitionEvent>(patches.size * 2)
            for (p in patches) {
                events += PartitionEvent(p.clip.l, true, p.clip.t, p.clip.b)
                events += PartitionEvent(p.clip.r, false, p.clip.t, p.clip.b)
            }
            events.sortWith(compareBy<PartitionEvent>({ it.x }, { it.start }, { it.top }, { it.bottom }))
            val active = java.util.TreeSet<Pair<Frac, Frac>>(compareBy<Pair<Frac, Frac>>({ it.first }, { it.second }))
            var previous = zero
            for (e in events) {
                if (e.x != previous) {
                    // 幅のある縦帯は、y=0から1まで重なりも欠落もなく覆う必要がある
                    var covered = zero
                    for ((top, bottom) in active) {
                        if (top != covered) invalid("patches must partition the entire canvas without overlaps")
                        covered = bottom
                    }
                    if (covered != one) invalid("retained field has uncovered coordinates")
                    previous = e.x
                }
                val key = e.top to e.bottom
                if (e.start) {
                    if (!active.add(key)) invalid("retained patches overlap")
                } else if (!active.remove(key)) {
                    invalid("invalid patch partition")
                }
            }
            if (previous != one || active.isNotEmpty()) invalid("retained field does not cover the canvas")
        }

        // {
        //   責務: [PartitionEvent: 被覆検査の掃引で使う、パッチの左右端の1つのイベント]
        //   フィールド: [x: 端の横座標, start: 開始端ならtrue（終了端は false）, top: 縦区間の上端, bottom: 縦区間の下端]
        // }
        private class PartitionEvent(val x: Frac, val start: Boolean, val top: Frac, val bottom: Frac)

        private fun invalid(message: String): Nothing = throw ProjectFormatException(message)

        private fun list(source: Map<*, *>, key: String): List<Any?> {
            if (!source.containsKey(key)) return emptyList()
            return source[key] as? List<Any?> ?: invalid("$key must be an array")
        }
    }
}
