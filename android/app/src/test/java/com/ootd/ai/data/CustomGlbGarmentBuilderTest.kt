package com.ootd.ai.data

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

class CustomGlbGarmentBuilderTest {

    private fun buildMinimalIndexedTriangleGlb(): ByteArray {
        val positions = floatArrayOf(
            -0.3f, 0.8f, 0.1f,
            0.3f, 0.8f, 0.1f,
            0.0f, 1.3f, 0.12f
        )
        val indices = shortArrayOf(0, 1, 2)
        val posBytes = ByteBuffer.allocate(positions.size * 4).order(ByteOrder.LITTLE_ENDIAN).apply {
            positions.forEach { putFloat(it) }
        }.array()
        val idxBytes = ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).apply {
            indices.forEach { putShort(it) }
            putShort(0) // 4-byte align
        }.array()
        val bin = posBytes + idxBytes

        val root = JSONObject().apply {
            put("asset", JSONObject().put("version", "2.0"))
            put(
                "meshes",
                JSONArray().put(
                    JSONObject().put(
                        "primitives",
                        JSONArray().put(
                            JSONObject().apply {
                                put("attributes", JSONObject().put("POSITION", 0))
                                put("indices", 1)
                            }
                        )
                    )
                )
            )
            put("buffers", JSONArray().put(JSONObject().put("byteLength", bin.size)))
            put(
                "bufferViews",
                JSONArray().apply {
                    put(JSONObject().put("buffer", 0).put("byteOffset", 0).put("byteLength", posBytes.size))
                    put(JSONObject().put("buffer", 0).put("byteOffset", posBytes.size).put("byteLength", 6))
                }
            )
            put(
                "accessors",
                JSONArray().apply {
                    put(JSONObject().put("bufferView", 0).put("componentType", 5126).put("count", 3).put("type", "VEC3"))
                    put(JSONObject().put("bufferView", 1).put("componentType", 5123).put("count", 3).put("type", "SCALAR"))
                }
            )
        }
        val jsonRaw = root.toString().toByteArray(Charsets.UTF_8)
        val jsonPad = (jsonRaw.size + 3) and 3.inv()
        val jsonChunk = ByteArray(jsonPad) { 0x20 }
        System.arraycopy(jsonRaw, 0, jsonChunk, 0, jsonRaw.size)

        val total = 12 + 8 + jsonChunk.size + 8 + bin.size
        return ByteBuffer.allocate(total).order(ByteOrder.LITTLE_ENDIAN).apply {
            putInt(0x46546C67)
            putInt(2)
            putInt(total)
            putInt(jsonChunk.size)
            putInt(0x4E4F534A)
            put(jsonChunk)
            putInt(bin.size)
            putInt(0x004E4942)
            put(bin)
        }.array()
    }

    @Test
    fun `bakePhotoOntoTemplateGlb outputs valid 4-byte aligned glTF 2 with texture and UVs`() {
        val template = buildMinimalIndexedTriangleGlb()
        val fakeJpeg = byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 0xFF.toByte(), 0xD9.toByte())

        val outBytes = CustomGlbGarmentBuilder.bakePhotoOntoTemplateGlb(template, fakeJpeg)
        assertEquals(0, outBytes.size % 4)

        val tmpFile = File.createTempFile("custom_garment_test", ".glb")
        try {
            tmpFile.writeBytes(outBytes)
            GlbProbe.probe(tmpFile)

            val hdr = ByteBuffer.wrap(outBytes, 0, 20).order(ByteOrder.LITTLE_ENDIAN)
            assertEquals(0x46546C67, hdr.int)
            assertEquals(2, hdr.int)
            assertEquals(outBytes.size, hdr.int)
            val jsonLen = hdr.int
            val jsonType = hdr.int
            assertEquals(0x4E4F534A, jsonType)

            val jsonStr = String(outBytes, 20, jsonLen, Charsets.UTF_8).trim().trimEnd('\u0000')
            val json = JSONObject(jsonStr)
            val attrs = json.getJSONArray("meshes").getJSONObject(0)
                .getJSONArray("primitives").getJSONObject(0)
                .getJSONObject("attributes")
            assertTrue(attrs.has("POSITION"))
            assertTrue(attrs.has("NORMAL"))
            assertTrue(attrs.has("TEXCOORD_0"))
            assertEquals(1, json.getJSONArray("images").length())
            assertEquals("image/jpeg", json.getJSONArray("images").getJSONObject(0).getString("mimeType"))
            assertEquals(false, json.has("extensionsUsed"))
        } finally {
            tmpFile.delete()
        }
    }
}
