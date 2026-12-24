package dot.editor.embed

// {
//   責務: [Layer: 名前・表示状態・画素・未解釈の保持フィールドを持つ1枚のレイヤー]
//   フィールド: [name, visible, canvas, extras: 読込時のsource内の未知フィールド（書き出し時にそのまま返す）]
//   補足: [作品の履歴に残す編集はDocumentのメソッドで行う。paintはcanvasへの直接編集で作品履歴に残らない]
// }
class Layer(
    var name: String,
    var visible: Boolean,
    val canvas: PixelCanvas,
    internal val extras: Map<String, Any?> = emptyMap(),
) {
    // {
    //   責務: [paint: このレイヤーの1画素を塗る（canvas.paintへの委譲。作品履歴には残らない）]
    //   引数: [x, y: 座標, color: 色]
    // }
    fun paint(x: Int, y: Int, color: Rgba) = canvas.paint(x, y, color)
}

// {
//   責務: [Document: 同じ大きさのレイヤーを下から順に並べた作品。作品単位の取り消し・やり直し履歴を持つ]
//   フィールド: [width, height: 画素数, layers: 下から上の順, activeIndex: 選択中の番号]
//   補足: [履歴は画素配列を共有する版で持つ。編集前に選択中レイヤーだけ複製する]
// }
class Document(width: Int, height: Int) {
    var width = width
        private set
    var height = height
        private set
    private val list = ArrayList<Layer>()
    var activeIndex = 0
        private set

    val layers: List<Layer> get() = list
    val activeLayer: Layer get() = list[activeIndex]

    // {
    //   責務: [LayerState: 履歴に残す1レイヤー分の状態（画素配列は共有）]
    // }
    private class LayerState(
        val name: String,
        val visible: Boolean,
        val pixels: IntArray,
        val retained: Retained,
        val extras: Map<String, Any?>,
    )

    // {
    //   責務: [State: 履歴に残す作品全体の状態]
    // }
    private class State(val width: Int, val height: Int, val layers: List<LayerState>, val active: Int)

    private val undoStack = ArrayList<State>()
    private val redoStack = ArrayList<State>()

    val canUndo: Boolean get() = undoStack.isNotEmpty()
    val canRedo: Boolean get() = redoStack.isNotEmpty()

    init {
        require(width > 0 && height > 0) { "canvas size must be positive" }
        list.add(owned(Layer("Layer 1", true, PixelCanvas(width, height))))
    }

    private fun owned(layer: Layer): Layer {
        layer.canvas.recordHistory = false
        return layer
    }

    private fun snapshot() = State(
        width, height,
        list.map { LayerState(it.name, it.visible, it.canvas.rawPixels(), it.canvas.retained, it.extras) },
        activeIndex,
    )

    private fun restoreState(state: State) {
        width = state.width
        height = state.height
        list.clear()
        for (s in state.layers) {
            val canvas = PixelCanvas(state.width, state.height)
            canvas.restore(s.pixels, s.retained)
            list.add(owned(Layer(s.name, s.visible, canvas, s.extras)))
        }
        activeIndex = state.active
    }

    private fun push(before: State) {
        undoStack.add(before)
        if (undoStack.size > MAX_HISTORY) undoStack.removeAt(0)
        redoStack.clear()
    }

    // {
    //   責務: [editPixels: 選択中レイヤーの画素編集を1回の履歴として記録する]
    //   処理: [編集前の状態を控え、選択中レイヤーの配列を複製してから編集する。変化が無ければ履歴を残さない]
    //   引数: [action: 選択中レイヤーのキャンバスへの編集]
    //   戻り値: [actionの戻り値]
    // }
    private fun <T> editPixels(action: (PixelCanvas) -> T): T {
        val before = snapshot()
        val canvas = activeLayer.canvas
        canvas.detach()
        val revision = canvas.revision
        val result = action(canvas)
        if (canvas.revision != revision) push(before)
        return result
    }

    // {
    //   責務: [paint: 選択中レイヤーの1画素を塗る。重なる保持細部は破棄する（Rust版のDiscardに相当）]
    //   引数: [x, y: 座標, color: 色]
    // }
    fun paint(x: Int, y: Int, color: Rgba) = editPixels { it.paint(x, y, color) }

    // {
    //   責務: [erase: 選択中レイヤーの1画素を完全透明にする]
    //   引数: [x, y: 座標]
    // }
    fun erase(x: Int, y: Int) = editPixels { it.erase(x, y) }

    // {
    //   責務: [fill: 選択中レイヤーでつながる同色領域を塗りつぶす（1回の取り消しで戻る）]
    //   引数: [x, y: 開始座標, color: 色]
    //   戻り値: [変更した画素数]
    // }
    fun fill(x: Int, y: Int, color: Rgba): Int = editPixels { it.fill(x, y, color) }

    // {
    //   責務: [addLayer: 最上段に空のレイヤーを足して選択する（履歴に残る）]
    //   引数: [name: 空でない重複しない名前]
    //   戻り値: [追加したレイヤー]
    // }
    fun addLayer(name: String): Layer {
        require(name.isNotBlank()) { "layer name must not be empty" }
        require(list.none { it.name == name }) { "duplicate layer name" }
        require(list.size < MAX_LAYERS) { "too many layers" }
        require((list.size + 1L) * width * height <= MAX_PROJECT_PIXELS) { "project exceeds pixel budget" }
        val before = snapshot()
        val layer = owned(Layer(name, true, PixelCanvas(width, height)))
        list.add(layer)
        activeIndex = list.size - 1
        push(before)
        return layer
    }

    private fun indexOf(name: String?): Int {
        if (name == null) return activeIndex
        val i = list.indexOfFirst { it.name == name }
        if (i < 0) throw NoSuchElementException(name)
        return i
    }

    // {
    //   責務: [removeLayer: レイヤーを削除する（履歴に残る）。選択中を消したら最下段を選択する]
    //   引数: [name: 対象名。省略時は選択中]
    //   エラー: [存在しない名前はNoSuchElementException、最後の1枚はIllegalStateException]
    // }
    fun removeLayer(name: String? = null) {
        val i = indexOf(name)
        check(list.size > 1) { "at least one layer is required" }
        val before = snapshot()
        list.removeAt(i)
        activeIndex = when {
            i == activeIndex -> 0
            i < activeIndex -> activeIndex - 1
            else -> activeIndex
        }
        push(before)
    }

    // {
    //   責務: [setLayerVisibility: 表示・非表示を切り替える（履歴に残る）]
    //   引数: [visible: 新しい状態, name: 対象名。省略時は選択中]
    //   戻り値: [変化したらtrue]
    // }
    fun setLayerVisibility(visible: Boolean, name: String? = null): Boolean {
        val layer = list[indexOf(name)]
        if (layer.visible == visible) return false
        val before = snapshot()
        layer.visible = visible
        push(before)
        return true
    }

    // {
    //   責務: [setActive: 選択レイヤーを変える（履歴に残さない）]
    //   引数: [index: 下からの番号]
    // }
    fun setActive(index: Int) {
        require(index in list.indices) { "layer index out of range" }
        activeIndex = index
    }

    // {
    //   責務: [setResolution: 全レイヤーの解像度を一括で変える（最近傍法、履歴に1回残る）]
    //   処理: [PRESERVEは細部・分割記録を残し導出の展開セルだけ捨てる。DISCARDは細部を全て捨てる]
    //   引数: [newWidth, newHeight: 新しい大きさ, policy: 細部の方針]
    //   戻り値: [変更したらtrue。同じ大きさのPRESERVEはfalse]
    //   エラー: [正でない大きさ・画素数の上限超過はIllegalArgumentException]
    // }
    fun setResolution(newWidth: Int, newHeight: Int, policy: DetailPolicy = DetailPolicy.PRESERVE): Boolean {
        require(newWidth > 0 && newHeight > 0) { "canvas size must be positive" }
        require(list.size.toLong() * newWidth * newHeight <= MAX_PROJECT_PIXELS) { "resolution exceeds limit" }
        if (newWidth == width && newHeight == height && policy == DetailPolicy.PRESERVE) return false
        val before = snapshot()
        val resized = list.map {
            Layer(it.name, it.visible, it.canvas.resampled(newWidth, newHeight, policy), it.extras)
        }
        list.clear()
        resized.forEach { list.add(owned(it)) }
        width = newWidth
        height = newHeight
        push(before)
        return true
    }

    // {
    //   責務: [upscale: 縦横を2倍にする]
    //   戻り値: [変更したらtrue。上限超過はIllegalArgumentException]
    // }
    fun upscale(): Boolean {
        require(width <= Int.MAX_VALUE / 2 && height <= Int.MAX_VALUE / 2) { "resolution exceeds limit" }
        return setResolution(width * 2, height * 2)
    }

    // {
    //   責務: [halve: 縦横を2で割って切り捨てる（最小1）]
    //   戻り値: [変更したらtrue]
    // }
    fun halve(): Boolean = setResolution(maxOf(width / 2, 1), maxOf(height / 2, 1))

    // {
    //   責務: [undo / redo: 作品単位の履歴を1つ戻す・進める]
    //   戻り値: [実行できたらtrue]
    //   補足: [復元するとLayerとPixelCanvasの実体は作り直される。以前の参照は使えない]
    // }
    fun undo(): Boolean {
        val state = undoStack.removeLastOrNull() ?: return false
        redoStack.add(snapshot())
        restoreState(state)
        return true
    }

    fun redo(): Boolean {
        val state = redoStack.removeLastOrNull() ?: return false
        undoStack.add(snapshot())
        restoreState(state)
        return true
    }

    // {
    //   責務: [composite: 表示中のレイヤーを下から重ねた1枚を作る]
    //   戻り値: [合成結果のキャンバス（履歴は空）]
    // }
    fun composite(): PixelCanvas {
        val out = PixelCanvas(width, height)
        for (y in 0 until height) for (x in 0 until width) {
            var c = Rgba.TRANSPARENT
            for (layer in list) if (layer.visible) c = Rgba.over(layer.canvas.get(x, y), c)
            out.loadPixel(x, y, c)
        }
        return out
    }

    internal fun replaceLayers(layers: List<Layer>, active: Int) {
        list.clear()
        layers.forEach { list.add(owned(it)) }
        activeIndex = active
        undoStack.clear()
        redoStack.clear()
    }

    companion object {
        // {
        //   責務: [MAX_LAYERS: レイヤー数の上限（Rust版と同じ256）]
        // }
        const val MAX_LAYERS = 256

        // {
        //   責務: [MAX_PROJECT_PIXELS: 作品全体（全レイヤーの合計）の画素数の上限。Rust版のDEFAULT_MAX_PIXELSと同じ（4160 MiB ÷ 4バイト/画素 = 1,090,519,040）]
        //   補足: [単一キャンバスの上限PixelCanvas.MAX_PIXELSとは別。作品全体の上限をこの値で判定する]
        // }
        const val MAX_PROJECT_PIXELS = 1_090_519_040L

        // {
        //   責務: [MAX_HISTORY: 作品履歴に残す最大の段数]
        // }
        const val MAX_HISTORY = 256
    }
}
