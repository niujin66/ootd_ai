package com.ootd.ai.data

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AuthSessionStoreTest {

    @Test
    fun passwordStrengthRejectsWeakCommonAndAccountContainingPasswords() {
        val shortRes = PasswordStrengthEvaluator.evaluate("Ab1!short")
        assertFalse(shortRes.valid)

        val commonRes = PasswordStrengthEvaluator.evaluate("password123")
        assertFalse(commonRes.valid)

        val containsAcct = PasswordStrengthEvaluator.evaluate("Alice!2026#Vault", "alice@example.com")
        assertFalse(containsAcct.valid)
        assertFalse(containsAcct.noAccountOk)

        val strongRes = PasswordStrengthEvaluator.evaluate("Velvet!2026#Studio", "alice@example.com")
        assertTrue(strongRes.valid)
        assertTrue(strongRes.score >= 80)
        assertEquals("strong", strongRes.level)

        val passphrase = PasswordStrengthEvaluator.evaluate("cloud-velvet-atelier-2026", "alice@example.com")
        assertTrue(passphrase.valid)
    }

    @Test
    fun authJsonCodecParsesMfaAndAuthenticatedPayloadsAndRoundTripsSession() {
        val mfaJson = JSONObject(
            """
            {
              "status": "mfa_required",
              "mfa_challenge_token": "ootd_mfa_abc123",
              "account_masked": "al***e@example.com",
              "expires_in": 300
            }
            """.trimIndent()
        )
        val mfaOutcome = AuthJsonCodec.parseLoginOutcome(mfaJson)
        assertTrue(mfaOutcome is LoginOutcome.MfaRequired)
        assertEquals("ootd_mfa_abc123", (mfaOutcome as LoginOutcome.MfaRequired).challengeToken)

        val authJson = JSONObject(
            """
            {
              "status": "authenticated",
              "user": {
                "user_id": "usr_0123456789abcdef",
                "account_masked": "al***e@example.com",
                "account_type": "email",
                "display_name": "爱丽丝",
                "role": "consumer",
                "mfa_enabled": true,
                "status": "active",
                "privacy": {
                  "allow_ai_preference_memory": false,
                  "allow_weather_location": true,
                  "allow_tryon_analytics": false,
                  "allow_public_share": true,
                  "allow_personal_body_in_share": false,
                  "consent_version": "2026-12-v1"
                },
                "created_at": "2026-12-25T00:00:00Z",
                "password_updated_at": "2026-12-25T00:00:00Z",
                "remaining_recovery_codes": 7
              },
              "session": {
                "session_id": "ses_1122334455667788",
                "access_token": "ootd_at_secret_access",
                "refresh_token": "ootd_rt_secret_refresh",
                "expires_in": 900,
                "refresh_expires_in": 2592000,
                "device_label": "Android · Pixel",
                "ip_masked": "10.20.*.*"
              }
            }
            """.trimIndent()
        )
        val authOutcome = AuthJsonCodec.parseLoginOutcome(authJson) as LoginOutcome.Authenticated
        assertEquals("usr_0123456789abcdef", authOutcome.user.userId)
        assertFalse(authOutcome.user.privacy.allowAiPreferenceMemory)
        assertFalse(authOutcome.user.privacy.allowPersonalBodyInShare)
        assertEquals(7, authOutcome.user.remainingRecoveryCodes)

        val stored = StoredAuthSession("https://api.example.com", authOutcome.user, authOutcome.session)
        val encoded = AuthJsonCodec.encodeStoredSession(stored)
        val decoded = AuthJsonCodec.decodeStoredSession(encoded)
        assertNotNull(decoded)
        assertEquals(stored.baseUrl, decoded!!.baseUrl)
        assertEquals(stored.user.userId, decoded.user.userId)
        assertEquals(stored.session.refreshToken, decoded.session.refreshToken)
    }
}
