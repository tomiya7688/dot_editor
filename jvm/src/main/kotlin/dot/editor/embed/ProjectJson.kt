package dot.editor.embed

// {
//   責務: [ProjectJson: 作品JSON（version 1/2）の読込と version 2 の書出しを行う]
//   補足: [画素（pixels）を表示の正本とし、保持情報は形を検証して持つ。画素編集で重なる部分はDiscard相当で失効させる（詳細はdocs/design/jvm-version.md）]
// }
object ProjectJson {
    private val SOURCE_OWN_KEYS = setOf(
        "version", "canvas_size", "resolution", "pixels", "retained_field", "retained_splits", "refined_cells",
    )

    private fun invalid(message: String): Nothing = throw ProjectFormatException(message)

    // {
    //   責務: [fromJson: 作品JSONを読み込む]
    //   処理: [layersがあれば複数レイヤー、無ければ単一キャンバスを1レイヤーとして復元する。全体を検証してから返す]
    //   引数: [text: JSON文字列]
    //   戻り値: [履歴のない作品。不正ならProjectFormatException]
    // }
    fun fromJson(text: String): Document {
        val root = Json.parse(text) as? Map<*, *> ?: invalid("project must be an object")
        val version = when (val v = root["version"]) {
            null -> 1L
            is Long -> if (v == 1L || v == 2L) v else invalid("unsupported project version")
            else -> invalid("unsupported project version")
        }
        val entries: List<Pair<String, Layer>>
        var activeName: String? = null
        if (root.containsKey("layers")) {
            val raw = root["layers"] as? List<*>
            if (raw == null || raw.size !in 1..Document.MAX_LAYERS) invalid("layer source must contain 1..256 layers")
            entries = raw.map { layerEntry(it) }.map { it.name to it }
            if (root.containsKey("active_layer")) {
                activeName = root["active_layer"] as? String
                    ?: invalid("active_layer must reference an existing layer")
            }
        } else {
            entries = listOf("Layer 1" to canvasLayer("Layer 1", true, root))
        }
        val first = entries[0].second.canvas
        val names = HashSet<String>()
        for ((name, layer) in entries) {
            if (!names.add(name)) invalid("duplicate layer name")
            if (layer.canvas.width != first.width || layer.canvas.height != first.height) {
                invalid("all layers must use the same canvas size and resolution")
            }
        }
        checkShape(root, version == 2L && root.containsKey("layers"), first.width, first.height)
        val active = if (activeName == null) 0 else entries.indexOfFirst { it.first == activeName }
        if (active < 0) invalid("active_layer must reference an existing layer")
        val total = entries.size.toLong() * first.width * first.height
        if (total > PixelCanvas.MAX_PIXELS) invalid("project exceeds pixel budget")
        return Document(first.width, first.height).also { it.replaceLayers(entries.map { e -> e.second }, active) }
    }

    private fun layerEntry(entry: Any?): Layer {
        val map = entry as? Map<*, *> ?: invalid("invalid layer entry")
        val name = (map["name"] as? String)?.takeIf { it.isNotBlank() } ?: invalid("layer name must not be empty")
        val visible = when (val v = map["visible"]) {
            null -> true
            is Boolean -> v
            else -> invalid("layer visible must be a boolean")
        }
        val source = map["source"] as? Map<*, *> ?: invalid("layer source must be an object")
        return canvasLayer(name, visible, source)
    }

    private fun canvasLayer(name: String, visible: Boolean, source: Map<*, *>): Layer {
        val rows = source["pixels"] as? List<*> ?: invalid("pixels must be an array")
        if (rows.isEmpty()) invalid("pixels must not be empty")
        val width = (rows[0] as? List<*>)?.size ?: invalid("pixels row must be an array")
        if (width == 0) invalid("pixels row must not be empty")
        if (rows.size.toLong() * width > PixelCanvas.MAX_PIXELS) invalid("project exceeds pixel budget")
        val canvas = PixelCanvas(width, rows.size)
        rows.forEachIndexed { y, row ->
            val cells = row as? List<*> ?: invalid("pixels row must be an array")
            if (cells.size != width) invalid("pixels rows must have equal length")
            cells.forEachIndexed { x, cell ->
                if (cell != null && cell !is String) invalid("invalid color string")
                canvas.loadPixel(x, y, Rgba.fromHex(cell as String?))
            }
        }
        checkShape(source, source["version"] == 2L, width, rows.size)
        @Suppress("UNCHECKED_CAST")
        val extras = (source as Map<String, Any?>).filterKeys { it !in SOURCE_OWN_KEYS }
        canvas.retained = Retained.parse(source, canvas)
        return Layer(name, visible, canvas, extras)
    }

    private fun checkShape(source: Map<*, *>, requireResolution: Boolean, width: Int, height: Int) {
        val declared = source["canvas_size"]
        if (declared != null && declared != width.toLong()) invalid("canvas_size does not match layer size")
        val res = source["resolution"]
        if (res == null) {
            if (requireResolution) invalid("resolution does not match layer resolution")
        } else if (res != listOf(width.toLong(), height.toLong())) {
            invalid("resolution does not match layer resolution")
        }
    }

    // {
    //   責務: [toJson: 作品を version 2 の複数レイヤーJSONに書き出す]
    //   処理: [全レイヤー（非表示を含む）を下から順に書く。履歴は保存しない]
    //   引数: [doc: 書き出す作品]
    //   戻り値: [JSON文字列]
    // }
    fun toJson(doc: Document): String {
        val layers = doc.layers.map { layer ->
            val source = LinkedHashMap<String, Any?>()
            source["version"] = 2L
            source["canvas_size"] = doc.width.toLong()
            source["resolution"] = listOf(doc.width.toLong(), doc.height.toLong())
            source["pixels"] = (0 until doc.height).map { y -> (0 until doc.width).map { x -> layer.canvas.get(x, y).toHex() } }
            source["retained_field"] = layer.canvas.retained.fieldJson()
            source["retained_splits"] = layer.canvas.retained.splits
            if (layer.canvas.retained.refined.isNotEmpty()) source["refined_cells"] = layer.canvas.retained.refined
            source.putAll(layer.extras)
            mapOf("name" to layer.name, "visible" to layer.visible, "source" to source)
        }
        val root = linkedMapOf<String, Any?>(
            "version" to 2L,
            "canvas_size" to doc.width.toLong(),
            "resolution" to listOf(doc.width.toLong(), doc.height.toLong()),
            "active_layer" to doc.activeLayer.name,
            "layers" to layers,
        )
        return Json.stringify(root)
    }
}
