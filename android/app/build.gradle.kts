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