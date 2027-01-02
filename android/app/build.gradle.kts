import java.io.File
import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

// 联调地址与令牌从 local.properties 读，不进仓库。
// 缺省指向 adb reverse 的本机端口，令牌留空（服务端未配置令牌时可用）。
val localProps = Properties().apply {
    val f = rootProject.file("local.properties")
    if (f.isFile) f.inputStream().use { load(it) }
}
val ootdApiBaseUrl: String = localProps.getProperty("ootd.apiBaseUrl") ?: "http://127.0.0.1:8000"
val ootdApiToken: String = localProps.getProperty("ootd.apiToken") ?: ""

// 自动将仓库最新 V5 8-SKU 协调人台与成衣（叠加 V2.3.3 验收视觉修复候选）同步到 .gitignore 的 assets/local-demo/，
// 防止新安装、清空缓存或旧目录残留导致人台和衣物退回早期测试版本；若 CI 未拉取 Git LFS 实体文件则自动安全跳过。
val syncLatestLocalDemoAssets = tasks.register("syncLatestLocalDemoAssets") {
    val baseModelDir = rootProject.file("../shared-models/fullbody-2dgs-v5-ecommerce-8sku")
    val visualFixDir = rootProject.file("../shared-models/candidates/v23-visual-fixes")
    val targetDir = file("src/main/assets/local-demo")

    doLast {
        fun isRealGlbBinary(f: File): Boolean {
            if (!f.isFile || f.length() < 100_000L) return false
            val head = ByteArray(4)
            f.inputStream().use { if (it.read(head) < 4) return false }
            return head[0] == 'g'.code.toByte() &&
                head[1] == 'l'.code.toByte() &&
                head[2] == 'T'.code.toByte() &&
                head[3] == 'F'.code.toByte()
        }

        val manifestSrc = File(baseModelDir, "manifest.json")
        val personSrc = File(baseModelDir, "person-001.glb")
        if (!manifestSrc.isFile || !isRealGlbBinary(personSrc)) {
            logger.lifecycle("syncLatestLocalDemoAssets: skipped (LFS V5 8-SKU binaries not present in shared-models).")
            return@doLast
        }

        targetDir.mkdirs()
        val requiredFiles = listOf(
            "manifest.json",
            "person-001.glb",
            "top-001.glb",
            "top-002.glb",
            "top-003.glb",
            "outer-001.glb",
            "outer-002.glb",
            "bottom-001.glb",
            "bottom-002.glb",
            "bottom-003.glb"
        )
        val visualFixAllow = setOf("top-002.glb", "top-003.glb", "outer-002.glb", "bottom-003.glb")

        var copiedCount = 0
        requiredFiles.forEach { name ->
            val candidateFile = if (name in visualFixAllow) File(visualFixDir, name) else null
            val src = if (candidateFile != null && isRealGlbBinary(candidateFile)) {
                candidateFile
            } else {
                File(baseModelDir, name)
            }
            if (!src.isFile || (name.endsWith(".glb") && !isRealGlbBinary(src))) return@forEach
            val dst = File(targetDir, name)
            val needsCopy = !dst.isFile ||
                dst.length() != src.length() ||
                dst.lastModified() < src.lastModified()
            if (needsCopy) {
                src.copyTo(dst, overwrite = true)
                dst.setLastModified(src.lastModified())
                copiedCount++
            }
        }
        if (copiedCount > 0) {
            logger.lifecycle("syncLatestLocalDemoAssets: synced $copiedCount latest V5 8-SKU + v23-visual-fixes files into assets/local-demo/.")
        }
    }
}

tasks.configureEach {
    if (name == "preBuild") {
        dependsOn(syncLatestLocalDemoAssets)
    }
}

android {
    namespace = "com.ootd.ai"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "com.ootd.ai"
        minSdk = 24
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"

        buildConfigField("String", "OOTD_API_BASE_URL", "\"$ootdApiBaseUrl\"")
    }

    // ---- ABI 分包：按 CPU 架构拆分 APK。arm64 真机包与 x86_64 模拟器验证包分开产出，
    //      不再把两套原生库打进同一个包（face_detector/gltfio/filament 每套约 15–17 MB）。----
    splits {
        abi {
            isEnable = true
            reset()
            include("arm64-v8a", "x86_64")
            isUniversalApk = false
        }
    }

    buildTypes {
        debug {
            // 联调令牌仅允许注入 Debug 包，防止打包进 Release APK 反编译泄露
            buildConfigField("String", "OOTD_API_TOKEN", "\"$ootdApiToken\"")
        }
        release {
            buildConfigField("String", "OOTD_API_TOKEN", "\"\"")
            optimization {
                enable = true
                packageScope = setOf("androidx.**", "kotlin.**", "kotlinx.**")
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_21
        targetCompatibility = JavaVersion.VERSION_21
    }
    kotlin {
        compilerOptions {
            jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_21
        }
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.sceneview)
    // 实时采集引导：CameraX 预览/录像/帧分析 + ML Kit 端侧人脸眼距检测
    val cameraxVersion = "1.4.1"
    implementation("androidx.camera:camera-core:$cameraxVersion")
    implementation("androidx.camera:camera-camera2:$cameraxVersion")
    implementation("androidx.camera:camera-lifecycle:$cameraxVersion")
    implementation("androidx.camera:camera-view:$cameraxVersion")
    implementation("androidx.camera:camera-video:$cameraxVersion")
    implementation("com.google.mlkit:face-detection:16.1.7")
    testImplementation(libs.junit)
    // GlbProbe 在单元测试里要真解析 JSON；Android 的 org.json 只是抛 not-mocked 的桩，
    // 跑 JVM 测试必须换成真实实现。只在测试源集里加，不进 APK。
    testImplementation("org.json:json:20240303")
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
    debugImplementation(libs.androidx.compose.ui.tooling)
}