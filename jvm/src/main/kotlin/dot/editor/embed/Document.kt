package dot.editor.embed

// {
//   責務: [Layer: 名前・表示状態・画素・未解釈の保持フィールドを持つ1枚のレイヤー]
//   フィールド: [name, visible, canvas, extras: 読込時のsource内の未知・保持フィールド（書き出し時にそのまま返す）]
// }
class Layer(
    var name: String,
    var visible: Boolean,
    val canvas: PixelCanvas,
    internal val extras: Map<String, Any?> = emptyMap(),
) {
    // {
    //   責務: [paint: このレイヤーの1画素を塗る（canvas.paintへの委譲）]
    //   引数: [x, y: 座標, color: 色]
    // }
    fun paint(x: Int, y: Int, color: Rgba) = canvas.paint(x, y, color)
}

// {
//   責務: [Document: 同じ大きさのレイヤーを下から順に並べた作品]
//   フィールド: [width, height: 画素数, layers: 下から上の順, activeIndex: 選択中の番号]
// }
class Document(val width: Int, val height: Int) {
    private val list = ArrayList<Layer>()
    var activeIndex = 0
        private set

    val layers: List<Layer> get() = list
    val activeLayer: Layer get() = list[activeIndex]

    init {
        list.add(Layer("Layer 1", true, PixelCanvas(width, height)))
    }

    // {
    //   責務: [addLayer: 最上段に空のレイヤーを足して選択する]
    //   引数: [name: 空でない重複しない名前]
    //   戻り値: [追加したレイヤー]
    // }
    fun addLayer(name: String): Layer {
        require(name.isNotBlank()) { "layer name must not be empty" }
        require(list.none { it.name == name }) { "duplicate layer name" }
        require(list.size < MAX_LAYERS) { "too many layers" }
        val layer = Layer(name, true, PixelCanvas(width, height))
        list.add(layer)
        activeIndex = list.size - 1
        return layer
    }

    // {
    //   責務: [setActive: 選択レイヤーを変える]
    //   引数: [index: 下からの番号]
    // }
    fun setActive(index: Int) {
        require(index in list.indices) { "layer index out of range" }
        activeIndex = index
    }

    // {
    //   責務: [undo / redo: 選択中レイヤーの操作を取り消し・やり直す]
    //   戻り値: [実行できたらtrue]
    // }
    fun undo(): Boolean = activeLayer.canvas.undo()
    fun redo(): Boolean = activeLayer.canvas.redo()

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
        list.addAll(layers)
        activeIndex = active
    }

    companion object {
        // {
        //   責務: [MAX_LAYERS: レイヤー数の上限（Rust版と同じ256）]
        // }
        const val MAX_LAYERS = 256
    }
}
