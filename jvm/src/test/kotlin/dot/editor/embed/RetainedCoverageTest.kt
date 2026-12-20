package dot.editor.embed

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

// {
//   責務: [RetainedCoverageTest: 読込時に保持細部のパッチがCanvas全体を一度ずつ覆うかの検査（Rust版と同じ）を検証する]
//   補足: [穴・重なり・空の retained_field は ProjectFormatException で拒否し、正しい分割は読み込める]
// }
class RetainedCoverageTest {
    // {
    //   責務: [patch: 2x2のCanvas上の矩形1枚ぶんの retained_field 要素（分数は分母2、または1）をJSON文字列にする]
    //   引数: [clip: [左,上,右,下]の分数の文字列, resolution: 格子の幅と高さの文字列, pixels: 行の配列の文字列]
    //   戻り値: [retained_field の1要素のJSON文字列]
    // }
    private fun patch(clip: String, resolution: String, pixels: String): String =
        """{"clip":$clip,"extent":$clip,"offset":[0,0,0,0],"resolution":$resolution,"pixels":$pixels}"""

    private val full = patch("[[0,1],[0,1],[1,1],[1,1]]", "[2,2]", "[[null,null],[null,null]]")
    private val topLeft = patch("[[0,1],[0,1],[1,2],[1,2]]", "[1,1]", "[[null]]")
    private val topRight = patch("[[1,2],[0,1],[1,1],[1,2]]", "[1,1]", "[[null]]")
    private val bottomLeft = patch("[[0,1],[1,2],[1,2],[1,1]]", "[1,1]", "[[null]]")
    private val bottomRight = patch("[[1,2],[1,2],[1,1],[1,1]]", "[1,1]", "[[null]]")
    private val left = patch("[[0,1],[0,1],[1,2],[1,1]]", "[1,2]", "[[null],[null]]")

    // {
    //   責務: [project: 1レイヤーの2x2作品JSONを、与えた retained_field で作る]
    //   引数: [field: retained_field 配列の中身（要素をカンマで並べたJSON文字列）]
    //   戻り値: [作品のJSON文字列]
    // }
    private fun project(field: String): String = """{"version":2,"canvas_size":2,"resolution":[2,2],"active_layer":"a","layers":[
      {"name":"a","visible":true,"source":{"version":2,"canvas_size":2,"resolution":[2,2],
        "pixels":[[null,null],[null,null]],"retained_field":[$field],"retained_splits":[]}}]}"""

    // {
    //   責務: [singleFullPatchLoads: 1枚で全域を覆う保持細部は読み込める]
    //   処理: [作品を読み、レイヤーが1つ読まれることを確かめる]
    //   引数: []
    //   戻り値: [なし。検証に失敗すればテストが失敗する]
    // }
    @Test
    fun singleFullPatchLoads() {
        assertEquals(1, ProjectJson.fromJson(project(full)).layers.size)
    }

    // {
    //   責務: [fourQuadrantsLoad: 4象限が重なりなく全域を覆えば読み込める]
    //   処理: [作品を読み、レイヤーが1つ読まれることを確かめる]
    //   引数: []
    //   戻り値: [なし。検証に失敗すればテストが失敗する]
    // }
    @Test
    fun fourQuadrantsLoad() {
        val text = project("$topLeft,$topRight,$bottomLeft,$bottomRight")
        assertEquals(1, ProjectJson.fromJson(text).layers.size)
    }

    // {
    //   責務: [touchingPartitionWithDifferentBreakpointsLoads: 境界の位置が違っても、重なりと穴がなければ読み込める]
    //   処理: [作品を読み、レイヤーが1つ読まれることを確かめる]
    //   引数: []
    //   戻り値: [なし。検証に失敗すればテストが失敗する]
    // }
    @Test
    fun touchingPartitionWithDifferentBreakpointsLoads() {
        // 左半分は全高、右半分は上下に分かれる。境界の位置が違っても重なりと穴がなければ読める
        assertEquals(1, ProjectJson.fromJson(project("$left,$topRight,$bottomRight")).layers.size)
    }

    // {
    //   責務: [holeIsRejected: 覆われていない穴があれば ProjectFormatException で拒否する]
    //   処理: [不完全な被覆の作品を読み、例外を確かめる]
    //   引数: []
    //   戻り値: [なし。検証に失敗すればテストが失敗する]
    // }
    @Test
    fun holeIsRejected() {
        // 右下の1セルが覆われていない
        assertFailsWith<ProjectFormatException> {
            ProjectJson.fromJson(project("$topLeft,$topRight,$bottomLeft"))
        }
    }

    // {
    //   責務: [overlapIsRejected: パッチが重なれば ProjectFormatException で拒否する]
    //   処理: [重なるパッチの作品を読み、例外を確かめる]
    //   引数: []
    //   戻り値: [なし。検証に失敗すればテストが失敗する]
    // }
    @Test
    fun overlapIsRejected() {
        // 全域のパッチと左上のパッチが重なる
        assertFailsWith<ProjectFormatException> {
            ProjectJson.fromJson(project("$full,$topLeft"))
        }
    }

    // {
    //   責務: [emptyFieldIsRejected: パッチが無ければ ProjectFormatException で拒否する]
    //   処理: [空の retained_field の作品を読み、例外を確かめる]
    //   引数: []
    //   戻り値: [なし。検証に失敗すればテストが失敗する]
    // }
    @Test
    fun emptyFieldIsRejected() {
        // 覆うパッチが1つもない保持細部は、Canvas全体を覆わないので拒否する
        assertFailsWith<ProjectFormatException> { ProjectJson.fromJson(project("")) }
    }
}
