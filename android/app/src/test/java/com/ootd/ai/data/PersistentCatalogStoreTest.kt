package com.ootd.ai.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test
import java.io.File
import java.nio.file.Files

class PersistentCatalogStoreTest {

    private fun tempDir(prefix: String): File =
        Files.createTempDirectory(prefix).toFile()

    @Test
    fun `saveManifest 和 readManifest 往返保留 slot layer coversSlots`() {
        val root = tempDir("catalog-store-")
        try {
            val store = PersistentCatalogStore(root)
            val sha = "a".repeat(64)
            val catalog = RemoteCatalog(
                personId = "person-001",
                catalogVersion = "fullbody-real-03-refined",
                poseId = "standing-001",
                assets = listOf(
                    RemoteAsset(
                        assetId = "person-001",
                        assetType = "person",
                        displayName = "人物",
                        tags = listOf("base"),
                        available = true,
                        assetUrl = "/v1/assets/person-001/fullbody-real-03-refined/person-001",
                        sizeBytes = 100L,
                        sha256 = sha,
                        slot = "body",
                        layer = 0,
                        coversSlots = emptyList()
                    ),
                    RemoteAsset(
                        assetId = "top-001",
                        assetType = "garment",
                        displayName = "原版炭黑短袖",
                        tags = listOf("dark"),
                        available = true,
                        assetUrl = "/v1/assets/person-001/fullbody-real-03-refined/top-001",
                        sizeBytes = 200L,
                        sha256 = sha,
                        slot = "inner_top",
                        layer = 1,
                        coversSlots = emptyList()
                    ),
                    RemoteAsset(
                        assetId = "bottom-002",
                        assetType = "garment",
                        displayName = "深蓝直筒牛仔裤",
                        tags = listOf("denim"),
                        available = true,
                        assetUrl = "/v1/assets/person-001/fullbody-real-03-refined/bottom-002",
                        sizeBytes = 300L,
                        sha256 = sha,
                        slot = "bottom",
                        layer = 1,
                        coversSlots = emptyList()
                    ),
                    RemoteAsset(
                        assetId = "outer-001",
                        assetType = "garment",
                        displayName = "藏青开襟休闲外套",
                        tags = listOf("outerwear"),
                        available = true,
                        assetUrl = "/v1/assets/person-001/fullbody-real-03-refined/outer-001",
                        sizeBytes = 400L,
                        sha256 = sha,
                        slot = "outerwear",
                        layer = 2,
                        coversSlots = listOf("inner_top")
                    )
                )
            )

            store.saveManifest(catalog)
            val restored = store.readManifest("person-001", "fullbody-real-03-refined")

            assertNotNull(restored)
            val byId = restored!!.assets.associateBy { it.assetId }
            assertEquals("body", byId.getValue("person-001").slot)
            assertEquals(0, byId.getValue("person-001").layer)
            assertEquals("inner_top", byId.getValue("top-001").slot)
            assertEquals(1, byId.getValue("top-001").layer)
            assertEquals("bottom", byId.getValue("bottom-002").slot)
            assertEquals(1, byId.getValue("bottom-002").layer)
            assertEquals("outerwear", byId.getValue("outer-001").slot)
            assertEquals(2, byId.getValue("outer-001").layer)
            assertEquals(listOf("inner_top"), byId.getValue("outer-001").coversSlots)
        } finally {
            root.deleteRecursively()
        }
    }
}
