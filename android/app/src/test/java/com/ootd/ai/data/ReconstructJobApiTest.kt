package com.ootd.ai.data

import com.sun.net.httpserver.HttpServer
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.net.InetSocketAddress
import java.net.URLDecoder
import java.nio.charset.StandardCharsets
import java.util.concurrent.atomic.AtomicInteger

class ReconstructJobApiTest {

    private fun withServer(
        handler: (path: String, query: String, method: String, auth: String?, body: ByteArray) -> Pair<Int, String>,
        block: (baseUrl: String) -> Unit
    ) {
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            val rawQuery = ex.requestURI.rawQuery.orEmpty()
            val path = ex.requestURI.path
            val method = ex.requestMethod
            val auth = ex.requestHeaders.getFirst("Authorization")
            val body = ex.requestBody.readBytes()
            val (code, resp) = handler(path, rawQuery, method, auth, body)
            val bytes = resp.toByteArray(StandardCharsets.UTF_8)
            ex.responseHeaders.add("Content-Type", "application/json; charset=utf-8")
            ex.sendResponseHeaders(code, bytes.size.toLong())
            ex.responseBody.use { it.write(bytes) }
        }
        server.start()
        try {
            block("http://127.0.0.1:${server.address.port}")
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun submitReconstructJob_fixedAndChunkedStreaming_sendsExactQueryAuthAndBody() {
        val fakeVideo = ByteArray(150_000) { (it % 251).toByte() }
        var seenAuth: String? = null
        var seenQuery: String = ""
        var seenBody: ByteArray = ByteArray(0)
        val callNo = AtomicInteger(0)

        withServer({ path, query, method, auth, body ->
            val n = callNo.incrementAndGet()
            assertEquals("/v1/reconstruct/jobs", path)
            assertEquals("POST", method)
            seenAuth = auth
            seenQuery = query
            seenBody = body
            200 to """
                {
                  "job_id": "job-$n",
                  "mode": "garment",
                  "person_id": "person-002",
                  "asset_id": "outer-005",
                  "display_name": "实拍机能外套",
                  "slot": "outerwear",
                  "status": "queued",
                  "stage": "queued",
                  "progress": 5,
                  "message": "排队中",
                  "catalog_version": null,
                  "published_asset_id": null,
                  "error": null
                }
            """.trimIndent()
        }) { baseUrl ->
            val api = CatalogApi(baseUrl, "secret-token")

            // 1. 已知长度定长流式传输
            val j1 = api.submitReconstructJob(
                mode = "garment",
                personId = "person-002",
                displayName = "实拍机能外套",
                slot = "outerwear",
                tags = listOf("2dgs", "jacket"),
                fast = true,
                contentType = "video/mp4",
                contentLengthBytes = fakeVideo.size.toLong(),
                openStream = { ByteArrayInputStream(fakeVideo) }
            )
            assertEquals("job-1", j1.jobId)
            assertEquals("queued", j1.status)
            assertEquals("Bearer secret-token", seenAuth)
            val decodedQuery = URLDecoder.decode(seenQuery, "UTF-8")
            assertTrue(decodedQuery.contains("mode=garment"))
            assertTrue(decodedQuery.contains("person_id=person-002"))
            assertTrue(decodedQuery.contains("display_name=实拍机能外套"))
            assertTrue(decodedQuery.contains("slot=outerwear"))
            assertTrue(decodedQuery.contains("fast=true"))
            assertArrayEquals(fakeVideo, seenBody)

            // 2. 未知长度 chunked 分块流式传输
            val j2 = api.submitReconstructJob(
                mode = "garment",
                personId = "person-002",
                displayName = "实拍机能外套",
                slot = "inner_top",
                contentLengthBytes = null,
                openStream = { ByteArrayInputStream(fakeVideo) }
            )
            assertEquals("job-2", j2.jobId)
            assertArrayEquals(fakeVideo, seenBody)
        }
    }

    @Test
    fun clientValidation_blocksBottomSlotAndOversizedVideoBeforeHttp() {
        val hitCount = AtomicInteger(0)
        withServer({ _, _, _, _, _ ->
            hitCount.incrementAndGet()
            200 to "{}"
        }) { baseUrl ->
            val api = CatalogApi(baseUrl, "tok")

            val bottomErr = runCatching {
                api.submitReconstructJob(
                    mode = "garment",
                    personId = "person-001",
                    displayName = "工装裤",
                    slot = "bottom",
                    contentLengthBytes = 1024L,
                    openStream = { ByteArrayInputStream(ByteArray(1024)) }
                )
            }.exceptionOrNull()
            assertTrue(bottomErr is IllegalArgumentException)
            assertTrue(bottomErr!!.message!!.contains("下装"))

            val overErr = runCatching {
                api.submitReconstructJob(
                    mode = "garment",
                    personId = "person-001",
                    displayName = "超大视频",
                    slot = "outerwear",
                    contentLengthBytes = CatalogApi.MAX_RECONSTRUCT_VIDEO_BYTES + 1L,
                    openStream = { ByteArrayInputStream(ByteArray(0)) }
                )
            }.exceptionOrNull()
            assertTrue(overErr is IllegalArgumentException)
            assertTrue(overErr!!.message!!.contains("512 MiB"))

            assertNull(CatalogApi.validateReconstructParams("head", "4K 头部", "bottom", 2048L))
            assertEquals(0, hitCount.get())
        }
    }

    @Test
    fun pollingAndCancel_transitionsCorrectly() {
        val pollCount = AtomicInteger(0)
        withServer({ path, _, method, _, _ ->
            when {
                method == "GET" && path == "/v1/reconstruct/jobs/job-9" -> {
                    val step = pollCount.incrementAndGet()
                    when (step) {
                        1 -> 200 to """{"job_id":"job-9","mode":"garment","person_id":"person-002","asset_id":"outer-009","display_name":"外套9","slot":"outerwear","status":"queued","stage":"queued","progress":10,"message":"排队中"}"""
                        2 -> 200 to """{"job_id":"job-9","mode":"garment","person_id":"person-002","asset_id":"outer-009","display_name":"外套9","slot":"outerwear","status":"running","stage":"baking","progress":70,"message":"烘焙中"}"""
                        else -> 200 to """{"job_id":"job-9","mode":"garment","person_id":"person-002","asset_id":"outer-009","display_name":"外套9","slot":"outerwear","status":"succeeded","stage":"published","progress":100,"message":"完成","catalog_version":"v5-pub-9","published_asset_id":"outer-009"}"""
                    }
                }
                method == "POST" && path == "/v1/reconstruct/jobs/job-9/cancel" -> {
                    200 to """{"job_id":"job-9","mode":"garment","person_id":"person-002","asset_id":"outer-009","display_name":"外套9","slot":"outerwear","status":"cancelled","stage":"cancelled","progress":70,"message":"用户取消"}"""
                }
                else -> 404 to """{"error":{"message":"not found"}}"""
            }
        }) { baseUrl ->
            val api = CatalogApi(baseUrl, "tok")
            assertEquals("queued", api.reconstructJob("job-9").status)
            assertEquals("running", api.reconstructJob("job-9").status)
            val done = api.reconstructJob("job-9")
            assertEquals("succeeded", done.status)
            assertEquals("v5-pub-9", done.catalogVersion)
            assertEquals("outer-009", done.publishedAssetId)

            val cancelled = api.cancelReconstructJob("job-9")
            assertEquals("cancelled", cancelled.status)
        }
    }

    @Test
    fun readableReconstructError_maps409And422And503And413And401() {
        val m409 = CatalogApi.readableReconstructError(ApiException(409, "publishing locked"), isCancel = true)
        assertTrue(m409.contains("最终发布阶段"))

        val m422 = CatalogApi.readableReconstructError(ApiException(422, "bottom not supported"))
        assertTrue(m422.contains("下装"))

        val m503 = CatalogApi.readableReconstructError(ApiException(503, "no gpu"))
        assertTrue(m503.contains("503") && m503.contains("GPU"))

        val m413 = CatalogApi.readableReconstructError(ApiException(413, "payload too large"))
        assertTrue(m413.contains("413"))

        val m401 = CatalogApi.readableReconstructError(ApiException(401, "unauthorized"))
        assertTrue(m401.contains("401"))

        assertNotNull(CatalogApi.readableReconstructError(IllegalStateException("network down")))
    }
}
