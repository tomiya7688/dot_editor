package dot.editor.embed

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

// {
//   責務: [RatioPresetTest: 比率プリセットの大きさが設計書の表と一致し、上限内に収まることを検証する]
// }
class RatioPresetTest {
    @Test
    fun presetsMatchDesignTable() {
        val expected = mapOf(
            "1:1" to Pair(5760, 5760),
            "16:9" to Pair(7680, 4320),
            "9:16" to Pair(4320, 7680),
            "3:2" to Pair(7053, 4702),
            "2:3" to Pair(4702, 7053),
        )
        assertEquals(expected.keys.toList(), ratioPresets().map { it.name })
        for ((name, size) in expected) {
            val preset = findRatioPreset(name)
            assertEquals(size.first, preset?.width, name)
            assertEquals(size.second, preset?.height, name)
        }
    }

    @Test
    fun pixelCountsMatchDesignTable() {
        assertEquals(33_177_600L, findRatioPreset("1:1")?.pixels)
        assertEquals(33_177_600L, findRatioPreset("16:9")?.pixels)
        assertEquals(33_177_600L, findRatioPreset("9:16")?.pixels)
        assertEquals(33_163_206L, findRatioPreset("3:2")?.pixels)
        assertEquals(33_163_206L, findRatioPreset("2:3")?.pixels)
    }

    @Test
    fun presetsStayWithinLimits() {
        assertEquals(8192, RatioPresets.MAX_DIMENSION)
        assertEquals(33_177_600L, RatioPresets.MAX_PIXELS)
        for (preset in ratioPresets()) {
            assertTrue(preset.width in 1..RatioPresets.MAX_DIMENSION, preset.name)
            assertTrue(preset.height in 1..RatioPresets.MAX_DIMENSION, preset.name)
            assertTrue(preset.pixels <= RatioPresets.MAX_PIXELS, preset.name)
        }
    }

    @Test
    fun presetsKeepTheirRatio() {
        for (preset in ratioPresets()) {
            val (a, b) = preset.name.split(":").map { it.toLong() }
            // 幅:高さ = a:b を、掛け算で厳密に比べる
            assertEquals(a * preset.height, b * preset.width, preset.name)
        }
    }

    @Test
    fun unknownNameReturnsNull() {
        assertNull(findRatioPreset("4:3"))
        assertNull(findRatioPreset(""))
    }
}
