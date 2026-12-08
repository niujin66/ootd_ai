package com.ootd.ai.data

import com.ootd.ai.ui.GarmentUiCatalog
import com.ootd.ai.ui.LayeredOutfitState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.nio.file.Files

class MultiPersonAndV5CatalogTest {

    @Test
    fun `parsePersons 解析多模特列表并拒绝非法 person_id`() {
        val validJson = """
            {
              "persons": [
                {
                  "person_id": "person-001",
                  "catalog_version": "fullbody-2dgs-v5",
                  "pose_id": "standing-001",
                  "published_at": "2026-12-07T10:00:00Z",
                  "garment_count": 12
                },
                {
                  "person_id": "person-002",
                  "catalog_version": "fullbody-2dgs-v5",
                  "pose_id": "standing-001",
                  "published_at": "2026-12-07T10:05:00Z",
                  "garment_count": 12
                }
              ]
            }
        """.trimIndent()

        val list = CatalogParser.parsePersons(validJson)
        assertEquals(2, list.size)
        assertEquals("person-001", list[0].personId)
        assertEquals(12, list[0].garmentCount)
        assertEquals("person-002", list[1].personId)
        assertEquals("fullbody-2dgs-v5", list[1].catalogVersion)

        val badJson = """{"persons": [{"person_id": "../bad", "catalog_version": "v5"}]}"""
        try {
            CatalogParser.parsePersons(badJson)
            fail("应该拒绝含非法路径字符的 person_id")
        } catch (_: IllegalArgumentException) {
            // expected
        }
    }

    @Test
    fun `parseReconstructJob 与 parseReconstructJobs 支持全状态流转`() {
        val singleJson = """
            {
              "job_id": "job-1207-01",
              "mode": "garment",
              "person_id": "person-002",
              "asset_id": "outer-003",
              "display_name": "2DGS 重建卫衣",
              "slot": "outerwear",
              "status": "succeeded",
              "stage": "done",
              "progress": 100,
              "message": "重建完成",
              "catalog_version": "fullbody-2dgs-v5",
              "published_asset_id": "outer-003",
              "error": null
            }
        """.trimIndent()
        val job = CatalogParser.parseReconstructJob(singleJson)
        assertEquals("job-1207-01", job.jobId)
        assertEquals("person-002", job.personId)
        assertEquals("succeeded", job.status)
        assertEquals(100, job.progress)
        assertEquals("outer-003", job.publishedAssetId)
        assertNull(job.error)

        val listJson = """
            {
              "jobs": [
                {"job_id": "j1", "status": "queued", "progress": 0, "message": "排队中"},
                {"job_id": "j2", "status": "running", "progress": 55, "message": "2DGS 训练中"},
                {"job_id": "j3", "status": "failed", "progress": 40, "message": "中断", "error": "CUDA OOM"},
                {"job_id": "j4", "status": "cancelled", "progress": 20, "message": "已取消"}
              ]
            }
        """.trimIndent()
        val jobs = CatalogParser.parseReconstructJobs(listJson)
        assertEquals(listOf("queued", "running", "failed", "cancelled"), jobs.map { it.status })
        assertEquals("CUDA OOM", jobs[2].error)
    }

    @Test
    fun `v5 十二件衣物与任意新 ID 均映射完整中文视觉元数据`() {
        val v5Ids = listOf(
            "top-001" to LayeredOutfitState.SLOT_INNER_TOP,
            "top-002" to LayeredOutfitState.SLOT_INNER_TOP,
            "top-003" to LayeredOutfitState.SLOT_INNER_TOP,
            "top-004" to LayeredOutfitState.SLOT_INNER_TOP,
            "outer-001" to LayeredOutfitState.SLOT_OUTERWEAR,
            "outer-002" to LayeredOutfitState.SLOT_OUTERWEAR,
            "outer-003" to LayeredOutfitState.SLOT_OUTERWEAR,
            "outer-004" to LayeredOutfitState.SLOT_OUTERWEAR,
            "bottom-001" to LayeredOutfitState.SLOT_BOTTOM,
            "bottom-002" to LayeredOutfitState.SLOT_BOTTOM,
            "bottom-003" to LayeredOutfitState.SLOT_BOTTOM,
            "bottom-004" to LayeredOutfitState.SLOT_BOTTOM
        )
        v5Ids.forEach { (id, slot) ->
            val meta = GarmentUiCatalog.resolveVisualMeta(GarmentOption(id, id, "", slot = slot))
            assertTrue("$id shortName 不应为空", meta.shortName.isNotBlank())
            assertTrue("$id miniName 不应为空", meta.miniName.isNotBlank())
            assertTrue("$id fabricNote 不应为空", meta.fabricNote.isNotBlank())
            assertTrue("$id styleTag 不应为空", meta.styleTag.isNotBlank())
        }

        val dynamic = GarmentUiCatalog.resolveVisualMeta(
            GarmentOption("outer-999", "橄榄绿冲锋夹克", "", slot = LayeredOutfitState.SLOT_OUTERWEAR)
        )
        assertEquals("橄榄绿冲锋夹克", dynamic.shortName)
        assertEquals("机能风", dynamic.styleTag)
        assertEquals(0xFF435346, dynamic.primaryColorArgb)
    }

    @Test
    fun `personDisplayName 友好映射多模特编号`() {
        assertEquals("模特 01", GarmentUiCatalog.personDisplayName("person-001"))
        assertEquals("模特 02", GarmentUiCatalog.personDisplayName("person-002"))
        assertEquals("模特 12", GarmentUiCatalog.personDisplayName("person-12"))
        assertEquals("custom-lead", GarmentUiCatalog.personDisplayName("custom-lead"))
    }

    @Test
    fun `PersistentCatalogStore 多模特缓存目录互不覆盖`() {
        val root = Files.createTempDirectory("multi-person-store-").toFile()
        try {
            val store = PersistentCatalogStore(root)
            val sha = "b".repeat(64)
            fun mkCatalog(pid: String, gId: String) = RemoteCatalog(
                personId = pid,
                catalogVersion = "fullbody-2dgs-v5",
                poseId = "standing-001",
                assets = listOf(
                    RemoteAsset(pid, "person", pid, listOf("base"), true, "/v1/a/$pid", 10L, sha, "body", 0, emptyList()),
                    RemoteAsset(gId, "garment", gId, listOf("outerwear"), true, "/v1/a/$gId", 20L, sha, "outerwear", 2, listOf("inner_top"))
                )
            )

            store.saveManifest(mkCatalog("person-001", "outer-003"))
            store.saveManifest(mkCatalog("person-002", "outer-004"))
            store.saveActive("person-002", "fullbody-2dgs-v5")

            assertEquals(setOf("person-001", "person-002"), store.listPersons().toSet())
            val p1 = store.readManifest("person-001", "fullbody-2dgs-v5")
            val p2 = store.readManifest("person-002", "fullbody-2dgs-v5")
            assertNotNull(p1)
            assertNotNull(p2)
            assertEquals("outer-003", p1!!.garments.single().assetId)
            assertEquals("outer-004", p2!!.garments.single().assetId)
            assertEquals("person-002" to "fullbody-2dgs-v5", store.readActive())
        } finally {
            root.deleteRecursively()
        }
    }
}
