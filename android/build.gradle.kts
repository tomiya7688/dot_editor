// Android SDK が無い環境でも論理を試せるよう、JVM モジュールとして構成する。
// 画素の本体は jvm/ のソースを共有する。Activity 等は SDK のある環境で別モジュールに足す。
plugins {
    kotlin("jvm") version "2.0.21"
}

group = "dot.editor"
version = "0.1.0"

repositories {
    mavenCentral()
}

dependencies {
    testImplementation(kotlin("test"))
}

sourceSets {
    main {
        kotlin.srcDir("../jvm/src/main/kotlin")
    }
}

kotlin {
    jvmToolchain(21)
}

tasks.test {
    useJUnitPlatform()
}
