package com.ootd.ai.data

import com.ootd.ai.accessibility.OutfitAudioNarrator
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LocalAuthAndBlindAccessibilityTest {

    /** 内存测试用加密器（无 AndroidKeyStore 依赖，纯 JVM 验证密文隔离与解密往返）。 */
    private class MemoryPrefixCipher : SessionTokenCipher {
        override fun encrypt(plaintext: String): String =
            "memenc:" + plaintext.reversed()

        override fun decrypt(ciphertext: String): String? =
            if (ciphertext.startsWith("memenc:")) ciphertext.removePrefix("memenc:").reversed() else null
    }

    @Test
    fun localSecureAccountEngineSupportsFullLifecycleWithoutServer() {
        var blob: String? = null
        val engine = LocalSecureAccountEngine(
            readBlob = { blob },
            writeBlob = { blob = it },
            cipher = MemoryPrefixCipher(),
            pbkdf2Iterations = 2000 // 单测快速迭代，生产默认 120,000 次
        )

        // 1. 注册 + 零明文验证
        val reg = engine.register("studio_user", "Velvet!2026#Safe", "小序", "consumer", true)
        assertTrue(reg.user.userId.startsWith("usr_"))
        assertTrue(blob!!.startsWith("memenc:"))
        assertFalse(blob!!.contains("Velvet!2026#Safe"))

        // 2. 错误密码 5 次触发 429 锁定
        repeat(5) {
            var caught = false
            try {
                engine.login("studio_user", "WrongPass!999#")
            } catch (e: AuthApiException) {
                caught = e.statusCode == 401
            }
            assertTrue(caught)
        }
        var locked = false
        try {
            engine.login("studio_user", "Velvet!2026#Safe")
        } catch (e: AuthApiException) {
            locked = e.statusCode == 429
        }
        assertTrue("Expected 429 progressive lockout after 5 failures", locked)

        // 3. 启用 TOTP 两步验证 + 8 组恢复码 + 隐私开关 + 数据导出 + 永久注销
        val at = reg.session.accessToken
        val setup = engine.setupTotp(at, "Velvet!2026#Safe")
        val (code1, _) = engine.computeTotp(setup.secret)
        val recoveryCodes = engine.enableTotp(at, code1)
        assertEquals(8, recoveryCodes.size)

        val updatedPriv = engine.updatePrivacy(at, AuthPrivacySettings(allowAiPreferenceMemory = false))
        assertFalse(updatedPriv.allowAiPreferenceMemory)

        val exported = engine.exportDataJson(at, "Velvet!2026#Safe")
        assertTrue(exported.contains("ootd-privacy-export-v1"))
        assertFalse(exported.contains("pbkdf2_sha256"))

        engine.deleteAccount(at, "Velvet!2026#Safe", "DELETE", recoveryCodes[0])
        var deletedUnauthorized = false
        try {
            engine.fetchMe(at)
        } catch (e: AuthApiException) {
            deletedUnauthorized = e.statusCode == 401
        }
        assertTrue(deletedUnauthorized)
    }

    @Test
    fun shouldFallbackToLocalDetectsOldServer404() {
        assertTrue(LocalSecureAccountEngine.shouldFallbackToLocal(AuthApiException(404, "not_found", "Not Found")))
        assertFalse(LocalSecureAccountEngine.shouldFallbackToLocal(AuthApiException(401, "invalid_credentials", "密码错误")))
        assertFalse(LocalSecureAccountEngine.shouldFallbackToLocal(AuthApiException(422, "weak_password", "弱口令")))
    }

    @Test
    fun appSettingsCodecAndBlindModeOverridesWork() {
        val raw = AppSettingsCodec.encode(
            AppSettingsState(
                themeMode = "dark",
                fontScale = 1.0f,
                blindModeEnabled = true,
                blindHighContrast = true,
                blindSpeechRate = 0.75f
            )
        )
        val decoded = AppSettingsCodec.decode(raw)
        assertTrue(decoded.blindModeEnabled)
        assertTrue(decoded.effectiveHighContrast)
        assertFalse(decoded.effectiveDarkTheme)
        assertTrue(decoded.effectiveFontScale >= 1.20f)
        assertEquals(0.75f, decoded.blindSpeechRate, 0.01f)
    }

    @Test
    fun blindOutfitNarratorProducesTactileCuesAndHarmonyChecks() {
        val catalog = listOf(
            GarmentOption("top-001", "炭黑短袖", "a.glb", "inner_top", 1),
            GarmentOption("outer-001", "藏青卫衣", "b.glb", "outerwear", 2),
            GarmentOption("bottom-001", "米白工装裤", "c.glb", "bottom", 1)
        )
        val (picked, speech) = OutfitAudioNarrator.recommendPresetForOccasion("warm", catalog)
        assertEquals(3, picked.size)
        assertTrue(speech.contains("天凉保暖"))
        assertTrue(speech.contains("配色体检"))

        val guide = OutfitAudioNarrator.narrateTactileFindingGuide(picked)
        assertTrue(guide.contains("手感特征"))
        assertTrue(guide.contains("帽子"))

        val missingBottomSpeech = OutfitAudioNarrator.narrateCurrentOutfit(listOf(catalog[0]))
        assertTrue(missingBottomSpeech.contains("还没有搭配下装"))
    }
}
