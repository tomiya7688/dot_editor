package dot.editor.embed

// {
//   責務: [DetailPolicy: 解像度変更時に保持細部を残すか破棄するかを表す]
//   補足: [画素編集は常にDISCARD相当で扱う（Rust版のDetailPolicy::Discardに対応）。PRESERVE編集は未対応]
// }
enum class DetailPolicy { PRESERVE, DISCARD }

// {
//   責務: [Retained: 1レイヤーの保持細部（retained_field・retained_splits・refined_cells）を不変値として持つ]
//   フィールド: [patches: 細部パッチ, splits: 分割記録, refined: 現在解像度の展開セル（導出値）]
//   補足: [中身は検証済みのJSON値。画素編集で重なる部分だけを失効させ、描画には使わない]
// }
class Retained(val patches: List<Any?>, val splits: List<Any?>, val refined: List<Any?>) {
    // {
    //   責務: [equals / hashCode: 内容が同じなら等しいとする（履歴で変更有無を判定するため）]
    // }
    override fun equals(other: Any?) =
        other is Retained && patches == other.patches && splits == other.splits && refined == other.refined

    override fun hashCode() = (patches.hashCode() * 31 + splits.hashCode()) * 31 + refined.hashCode()

    val isEmpty: Boolean
        get() = patches.isEmpty() && splits.isEmpty() && refined.isEmpty()

    // {
    //   責務: [Frac: 単位区間内の有理数（分子・分母）]
    // }
    private class Frac(val n: Long, val d: Long) : Comparable<Frac> {
        override fun compareTo(other: Frac) = (n * other.d).compareTo(other.n * d)
    }

    // {
    //   責務: [Box: 単位正方形内の矩形（左・上・右・下）]
    // }
    private class Box(val l: Frac, val t: Frac, val r: Frac, val b: Frac) {
        fun overlaps(o: Box) = maxOf(l, o.l) < minOf(r, o.r) && maxOf(t, o.t) < minOf(b, o.b)
        fun inside(o: Box) = l >= o.l && t >= o.t && r <= o.r && b <= o.b
        fun containsPoint(x: Frac, y: Frac) = x >= l && x < r && y >= t && y < b
    }

    // {
    //   責務: [discardCell: 1セルの編集で重なる保持細部を失効させる（Rust版Discardの規則に揃える）]
    //   処理: [
    //     1: セルと正の面積で重なる細部パッチを取り除く（部分重なりのパッチも丸ごと取り除く保守的な扱い）
    //     2: 分割記録は、セルに完全に含まれるものを取り除き、はみ出すものは中心がセル内なら親色を置換色に変える
    //     3: 同じセルの展開セル（導出値）を取り除く
    //   ]
    //   引数: [x, y: セル座標, width, height: 現在の解像度, replacement: 塗った色]
    //   戻り値: [変更が無ければthis、あれば新しい値]
    // }
    fun discardCell(x: Int, y: Int, width: Int, height: Int, replacement: Rgba): Retained {
        if (isEmpty) return this
        val target = Box(
            Frac(x.toLong(), width.toLong()), Frac(y.toLong(), height.toLong()),
            Frac(x + 1L, width.toLong()), Frac(y + 1L, height.toLong()),
        )
        val newField = patches.filter { !clipBox(it).overlaps(target) }
        val newSplits = ArrayList<Any?>()
        for (entry in splits) {
            val split = entry as Map<*, *>
            val sw = (split["resolution"] as List<*>)[0] as Long
            val sh = (split["resolution"] as List<*>)[1] as Long
            val sx = split["x"] as Long
            val sy = split["y"] as Long
            val box = Box(Frac(sx, sw), Frac(sy, sh), Frac(sx + 1, sw), Frac(sy + 1, sh))
            if (!box.overlaps(target)) {
                newSplits.add(entry)
                continue
            }
            if (box.inside(target)) continue
            val centerInside = target.containsPoint(Frac(2 * sx + 1, 2 * sw), Frac(2 * sy + 1, 2 * sh))
            if (centerInside && split["base"] != replacement.toHex()) {
                val copy = LinkedHashMap<Any?, Any?>(split)
                copy["base"] = replacement.toHex()
                newSplits.add(copy)
            } else {
                newSplits.add(entry)
            }
        }
        val newRefined = refined.filter {
            val cell = it as Map<*, *>
            val same = cell["x"] == x.toLong() && cell["y"] == y.toLong()
            !same
        }
        val result = Retained(newField, newSplits, newRefined)
        return if (result == this) this else result
    }

    // {
    //   責務: [forResolutionChange: 解像度変更後の保持細部を返す]
    //   処理: [PRESERVEは単位座標なので細部と分割記録を保ち、導出値の展開セルだけ捨てる。DISCARDは全て捨てる]
    //   引数: [policy: 保持か破棄か]
    //   戻り値: [新しい保持細部]
    // }
    fun forResolutionChange(policy: DetailPolicy): Retained =
        if (policy == DetailPolicy.DISCARD) EMPTY else Retained(patches, splits, emptyList())

    private fun clipBox(patch: Any?): Box {
        val clip = (patch as Map<*, *>)["clip"] as List<*>
        fun f(i: Int): Frac {
            val p = clip[i] as List<*>
            return Frac(p[0] as Long, p[1] as Long)
        }
        return Box(f(0), f(1), f(2), f(3))
    }

    companion object {
        // {
        //   責務: [EMPTY: 保持細部が無い状態]
        // }
        val EMPTY = Retained(emptyList(), emptyList(), emptyList())

        private fun invalid(message: String): Nothing = throw ProjectFormatException(message)

        private fun fraction(value: Any?) {
            val p = value as? List<*> ?: invalid("retained coordinate must be a fraction")
            val n = p.getOrNull(0) as? Long
            val d = p.getOrNull(1) as? Long
            if (p.size != 2 || n == null || d == null || d <= 0 || n < 0 || n > d || d > MAX_DENOMINATOR) {
                invalid("retained coordinate must be a fraction")
            }
        }

        private const val MAX_DENOMINATOR = 1L shl 30

        // {
        //   責務: [parse: 作品のsourceから保持細部を取り出し、形を検証する]
        //   引数: [source: レイヤーまたは単一キャンバスのsource]
        //   戻り値: [検証済みの保持細部。形が不正ならProjectFormatException]
        // }
        fun parse(source: Map<*, *>): Retained {
            val field = list(source, "retained_field")
            for (patch in field) {
                val clip = (patch as? Map<*, *>)?.get("clip") as? List<*>
                if (clip == null || clip.size != 4) invalid("retained_field patch needs a clip")
                clip.forEach { fraction(it) }
            }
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
            return Retained(field, splits, refined)
        }

        private fun list(source: Map<*, *>, key: String): List<Any?> {
            if (!source.containsKey(key)) return emptyList()
            return source[key] as? List<Any?> ?: invalid("$key must be an array")
        }
    }
}
