package com.ootd.ai.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ServerEndpointConfigTest {
    @Test
    fun normalizeTrimsSpacesAndTrailingSlashes() {
        assertEquals(
            "https://demo.ngrok-free.dev",
            ServerEndpointConfig.normalizeBaseUrl("  https://demo.ngrok-free.dev///  ")
        )
        assertEquals("", ServerEndpointConfig.normalizeBaseUrl("   "))
    }

    @Test
    fun validateAllowsBlankOrValidHttpHttpsUrls() {
        assertNull(ServerEndpointConfig.validateBaseUrl(""))
        assertNull(ServerEndpointConfig.validateBaseUrl("   "))
        assertNull(ServerEndpointConfig.validateBaseUrl("https://demo.ngrok-free.dev"))
        assertNull(ServerEndpointConfig.validateBaseUrl("http://192.168.1.10:8000/"))
        assertNotNull(ServerEndpointConfig.validateBaseUrl("demo.ngrok-free.dev"))
        assertNotNull(ServerEndpointConfig.validateBaseUrl("ftp://example.com"))
        assertNotNull(ServerEndpointConfig.validateBaseUrl("https://"))
        assertNotNull(ServerEndpointConfig.validateBaseUrl("https://bad host.com"))
    }

    @Test
    fun resolvePrefersSavedThenFallbackThenBuildConfigDefault() {
        val fromDefault = ServerEndpointConfig.resolve(
            savedUrl = "",
            savedToken = "",
            defaultUrl = "http://127.0.0.1:8000/",
            defaultToken = "def-tok"
        )
        assertEquals("http://127.0.0.1:8000", fromDefault.baseUrl)
        assertEquals("def-tok", fromDefault.token)
        assertFalse(fromDefault.isCustomUrl)
        assertFalse(fromDefault.isCustomToken)

        val fromFallback = ServerEndpointConfig.resolve(
            savedUrl = null,
            savedToken = null,
            defaultUrl = "http://127.0.0.1:8000",
            defaultToken = "def-tok",
            fallbackCustomUrl = "https://shared.ngrok-free.dev/"
        )
        assertEquals("https://shared.ngrok-free.dev", fromFallback.baseUrl)
        assertTrue(fromFallback.isCustomUrl)
        assertEquals("def-tok", fromFallback.token)

        val fromSaved = ServerEndpointConfig.resolve(
            savedUrl = "https://custom.example.com/",
            savedToken = "  custom-tok ",
            defaultUrl = "http://127.0.0.1:8000",
            defaultToken = "def-tok",
            fallbackCustomUrl = "https://shared.ngrok-free.dev/"
        )
        assertEquals("https://custom.example.com", fromSaved.baseUrl)
        assertEquals("custom-tok", fromSaved.token)
        assertTrue(fromSaved.isCustomUrl)
        assertTrue(fromSaved.isCustomToken)
    }
}
