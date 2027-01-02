package com.ootd.ai.data

import java.io.File
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL

/** 服务端返回了非 2xx。code 对齐接口契约：401/404/409/422/5xx。 */
class ApiException(val code: Int, message: String) : IOException(message)

/**
 * 极简 HTTP 客户端，只用 JDK 自带的 HttpURLConnection，不引额外依赖。
 *
 * 地址与令牌来自 BuildConfig（本地 local.properties 覆盖），不进仓库。
 */
class CatalogApi(
    private val baseUrl: String,
    private val token: String
) {

    internal fun defaultHeaders(): Map<String, String> = buildMap {
        put("Accept", "application/json")
        put("ngrok-skip-browser-warning", "true")
        if (token.isNotBlank()) {
            put("Authorization", "Bearer $token")
        }
    }

    private fun open(path: String, method: String, connectTimeout: Int = 8000): HttpURLConnection {
        val url = URL(if (path.startsWith("http")) path else baseUrl.trimEnd('/') + path)
        val conn = url.openConnection() as HttpURLConnection
        conn.requestMethod = method
        conn.connectTimeout = connectTimeout
        conn.readTimeout = 20000
        defaultHeaders().forEach { (k, v) -> conn.setRequestProperty(k, v) }
        return conn
    }

    private fun readBody(conn: HttpURLConnection): String {
        val code = conn.responseCode
        val stream = if (code in 200..299) conn.inputStream else conn.errorStream
        val text = stream?.bufferedReader()?.use { it.readText() } ?: ""
        if (code !in 200..299) {
            throw ApiException(code, extractMessage(text) ?: "HTTP $code")
        }
        return text
    }

    private fun extractMessage(body: String): String? = try {
        val root = org.json.JSONObject(body)
        root.optJSONObject("error")?.optString("message")?.ifBlank { null }
            ?: root.optString("message").ifBlank { null }
    } catch (_: Exception) {
        null
    }

    /** GET /v1/health */
    fun health() {
        val conn = open("/v1/health", "GET")
        try {
            readBody(conn)
        } finally {
            conn.disconnect()
        }
    }

    /** GET /v1/persons */
    fun persons(): List<RemotePerson> {
        val conn = open("/v1/persons", "GET")
        try {
            return CatalogParser.parsePersons(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** GET /v1/catalog?person_id= */
    fun catalog(personId: String): RemoteCatalog {
        val conn = open("/v1/catalog?person_id=${java.net.URLEncoder.encode(personId, "UTF-8")}", "GET")
        try {
            return CatalogParser.parseCatalog(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** POST /v1/recommendations */
    fun recommend(request: RecommendationRequest): RecommendationResult {
        val root = org.json.JSONObject()
            .put("request_id", request.requestId)
            .put("person_id", request.personId)
            .put("catalog_version", request.catalogVersion)
            .put("scene", request.scene)
            .put("preference", request.preference)
        request.weather?.let { w ->
            root.put(
                "weather",
                org.json.JSONObject()
                    .put("city", w.city)
                    .put("temp_c", w.tempC)
                    .put("temp_min_c", w.tempMinC)
                    .put("temp_max_c", w.tempMaxC)
                    .put("rain_prob", w.rainProb)
                    .put("condition", w.condition)
            )
        }
        request.weatherCity?.takeIf { it.isNotBlank() }?.let { city ->
            root.put("weather_city", city)
        }
        val payload = root.toString()

        val conn = open("/v1/recommendations", "POST")
        try {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.setRequestProperty("X-Request-Id", request.requestId)
            conn.outputStream.use { it.write(payload.toByteArray(Charsets.UTF_8)) }
            return CatalogParser.parseRecommendation(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /**
     * 下载一个资产到 [dest]。返回实际字节数与 sha256 是否与目录一致由调用方判断，
     * 这里只负责把字节完整落盘。
     */
    fun download(assetUrl: String, dest: File) {
        dest.parentFile?.mkdirs()
        val conn = open(assetUrl, "GET")
        try {
            val code = conn.responseCode
            if (code !in 200..299) {
                throw ApiException(code, "下载失败：HTTP $code（${assetUrl}）")
            }
            conn.inputStream.use { input ->
                dest.outputStream().use { output -> input.copyTo(output) }
            }
        } finally {
            conn.disconnect()
        }
    }

    /**
     * POST /v1/assets/upload：上传用户自定义 .glb 模型（人台或成衣），
     * 返回服务端生成的新版本号以及完整最新目录。
     */
    fun uploadAsset(
        personId: String,
        assetType: String,
        displayName: String,
        slot: String = "inner_top",
        tags: List<String> = listOf("custom"),
        glbBytes: ByteArray
    ): RemoteCatalog {
        val enc = { s: String -> java.net.URLEncoder.encode(s, "UTF-8") }
        val query = buildString {
            append("/v1/assets/upload?")
            append("person_id=").append(enc(personId))
            append("&asset_type=").append(enc(assetType))
            append("&display_name=").append(enc(displayName))
            append("&slot=").append(enc(slot))
            append("&tags=").append(enc(tags.joinToString(",")))
        }
        val conn = open(query, "POST", connectTimeout = 12000)
        conn.readTimeout = 45000
        try {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "model/gltf-binary")
            conn.setFixedLengthStreamingMode(glbBytes.size)
            conn.outputStream.use { it.write(glbBytes) }
            val text = readBody(conn)
            val root = org.json.JSONObject(text)
            val catObj = root.optJSONObject("catalog")
                ?: throw IllegalStateException("服务端上传响应缺少 catalog 字段")
            return CatalogParser.parseCatalog(catObj.toString())
        } finally {
            conn.disconnect()
        }
    }

    /** GET /v1/reconstruct/jobs?limit= */
    fun listReconstructJobs(limit: Int = 10): List<ReconstructJobStatus> {
        val conn = open("/v1/reconstruct/jobs?limit=${limit.coerceIn(1, 100)}", "GET")
        try {
            return CatalogParser.parseReconstructJobs(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** GET /v1/reconstruct/jobs/{jobId} */
    fun reconstructJob(jobId: String): ReconstructJobStatus {
        val enc = java.net.URLEncoder.encode(jobId, "UTF-8")
        val conn = open("/v1/reconstruct/jobs/$enc", "GET")
        try {
            return CatalogParser.parseReconstructJob(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** POST /v1/reconstruct/jobs/{jobId}/cancel */
    fun cancelReconstructJob(jobId: String): ReconstructJobStatus {
        val enc = java.net.URLEncoder.encode(jobId, "UTF-8")
        val conn = open("/v1/reconstruct/jobs/$enc/cancel", "POST")
        try {
            conn.doOutput = true
            conn.outputStream.use { /* empty body */ }
            return CatalogParser.parseReconstructJob(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /**
     * POST /v1/reconstruct/jobs：以流式分块上传环拍视频并创建云端 2DGS 重建任务。
     *
     * 严禁对整段 MP4 调用 readBytes()，统一按 64 KiB 分块写入连接输出流以防 OOM。
     */
    fun submitReconstructJob(
        mode: String,
        personId: String,
        displayName: String,
        slot: String = "outerwear",
        tags: List<String> = emptyList(),
        assetId: String? = null,
        fast: Boolean = false,
        contentType: String = "video/mp4",
        contentLengthBytes: Long? = null,
        openStream: () -> InputStream
    ): ReconstructJobStatus {
        validateReconstructParams(
            mode = mode,
            displayName = displayName,
            slot = slot,
            sizeBytes = contentLengthBytes
        )?.let { msg -> throw IllegalArgumentException(msg) }

        val cleanName = displayName.trim()
        val enc = { s: String -> java.net.URLEncoder.encode(s, "UTF-8").replace("+", "%20") }
        val query = buildString {
            append("/v1/reconstruct/jobs?")
            append("mode=").append(enc(mode))
            append("&person_id=").append(enc(personId.ifBlank { "person-001" }))
            append("&display_name=").append(enc(cleanName))
            append("&slot=").append(enc(if (mode == "head") "outerwear" else slot))
            append("&tags=").append(enc(tags.joinToString(",")))
            if (!assetId.isNullOrBlank()) {
                append("&asset_id=").append(enc(assetId.trim()))
            }
            append("&fast=").append(fast)
        }

        val conn = open(query, "POST", connectTimeout = 15000)
        conn.readTimeout = 120000
        try {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", contentType.ifBlank { "video/mp4" })
            if (contentLengthBytes != null && contentLengthBytes > 0L) {
                conn.setFixedLengthStreamingMode(contentLengthBytes)
            } else {
                conn.setChunkedStreamingMode(STREAM_CHUNK_BYTES)
            }

            openStream().use { input ->
                conn.outputStream.use { output ->
                    val buffer = ByteArray(STREAM_CHUNK_BYTES)
                    var totalWritten = 0L
                    while (true) {
                        val n = input.read(buffer)
                        if (n <= 0) break
                        totalWritten += n
                        if (totalWritten > MAX_RECONSTRUCT_VIDEO_BYTES) {
                            throw IllegalArgumentException("视频体积超过 512 MiB 上限，请缩短录制或压缩后重试")
                        }
                        output.write(buffer, 0, n)
                    }
                    output.flush()
                }
            }
            return CatalogParser.parseReconstructJob(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** GET /v1/store/products */
    fun storeProducts(
        slot: String? = null,
        q: String? = null,
        merchantId: String? = null
    ): List<StoreProduct> {
        val enc = { s: String -> java.net.URLEncoder.encode(s, "UTF-8") }
        val params = buildList {
            if (!slot.isNullOrBlank()) add("slot=${enc(slot)}")
            if (!q.isNullOrBlank()) add("q=${enc(q)}")
            if (!merchantId.isNullOrBlank()) add("merchant_id=${enc(merchantId)}")
        }
        val qs = if (params.isEmpty()) "" else "?${params.joinToString("&")}"
        val conn = open("/v1/store/products$qs", "GET")
        try {
            return StoreParser.parseProducts(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** POST /v1/store/products/{product_id}/tryon（带 event_id 幂等去重） */
    fun recordProductTryOn(productId: String, eventId: String? = null): Int {
        val enc = java.net.URLEncoder.encode(productId, "UTF-8")
        val conn = open("/v1/store/products/$enc/tryon", "POST")
        try {
            if (!eventId.isNullOrBlank()) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                val body = org.json.JSONObject().put("event_id", eventId).toString()
                conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            }
            return org.json.JSONObject(readBody(conn)).optInt("tryon_count", 0)
        } finally {
            conn.disconnect()
        }
    }

    /** GET /v1/presets/bodies */
    fun bodyPresets(kind: String = "all"): List<BodyPresetOption> {
        val enc = java.net.URLEncoder.encode(kind, "UTF-8")
        val conn = open("/v1/presets/bodies?kind=$enc", "GET")
        try {
            return StoreParser.parseBodyPresets(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** POST /v1/fit/evaluate */
    fun evaluateFit(
        productId: String,
        presetId: String? = null,
        fitPreference: String? = null
    ): FitEvaluateResponse {
        val payload = org.json.JSONObject().put("product_id", productId)
        if (!presetId.isNullOrBlank()) payload.put("preset_id", presetId)
        if (!fitPreference.isNullOrBlank()) payload.put("fit_preference", fitPreference)
        val conn = open("/v1/fit/evaluate", "POST")
        try {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            return StoreParser.parseFitEvaluation(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** POST /v1/persons/generate-body */
    fun generateCustomBody(req: GenerateBodyRequest): GenerateBodyResponse {
        val payload = org.json.JSONObject()
            .put("height_cm", req.heightCm)
            .put("weight_kg", req.weightKg)
            .put("chest_cm", req.chestCm)
            .put("waist_cm", req.waistCm)
            .put("hip_cm", req.hipCm)
            .put("engine", req.engine)
            .put("register_preset", req.registerPreset)
        if (!req.personId.isNullOrBlank()) payload.put("person_id", req.personId)
        if (!req.displayName.isNullOrBlank()) payload.put("display_name", req.displayName)
        if (req.shoulderCm != null) payload.put("shoulder_cm", req.shoulderCm)

        val conn = open("/v1/persons/generate-body", "POST", connectTimeout = 10000)
        conn.readTimeout = 30000
        try {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            return StoreParser.parseGenerateBody(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** POST /v1/share/outfits */
    fun createOutfitShare(
        personId: String,
        catalogVersion: String,
        garmentIds: List<String>,
        title: String,
        reason: String = ""
    ): OutfitShareResponse {
        val arr = org.json.JSONArray()
        garmentIds.forEach { arr.put(it) }
        val payload = org.json.JSONObject()
            .put("person_id", personId)
            .put("catalog_version", catalogVersion)
            .put("garment_ids", arr)
            .put("title", title)
            .put("reason", reason)
        val conn = open("/v1/share/outfits", "POST")
        try {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            return StoreParser.parseOutfitShare(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** POST /v1/garments/adapt（按体型与尺码生成并缓存适配服装 GLB） */
    fun adaptGarment(req: GarmentAdaptRequest): GarmentAdaptResponse {
        val payload = StoreParser.serializeGarmentAdaptRequest(req)
        val conn = open("/v1/garments/adapt", "POST", connectTimeout = 10000)
        conn.readTimeout = 45000
        try {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.outputStream.use { it.write(payload.toByteArray(Charsets.UTF_8)) }
            return StoreParser.parseGarmentAdaptResponse(readBody(conn))
        } finally {
            conn.disconnect()
        }
    }

    /** 下载二进制 GLB 模型字节并校验魔数（供适配服装 / 预设人台 / 自定义人台 / 商城商品复用） */
    fun downloadGlbBytes(relativeOrFullUrl: String, maxBytes: Long = 80L * 1024L * 1024L): ByteArray {
        val targetPath = if (relativeOrFullUrl.startsWith("http://") || relativeOrFullUrl.startsWith("https://")) {
            relativeOrFullUrl
        } else {
            val clean = if (relativeOrFullUrl.startsWith("/")) relativeOrFullUrl else "/$relativeOrFullUrl"
            clean
        }
        val conn = if (targetPath.startsWith("http://") || targetPath.startsWith("https://")) {
            (java.net.URL(targetPath).openConnection() as java.net.HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = 10000
                readTimeout = 60000
                setRequestProperty("ngrok-skip-browser-warning", "true")
                if (token.isNotBlank()) {
                    setRequestProperty("Authorization", "Bearer $token")
                }
            }
        } else {
            open(targetPath, "GET", connectTimeout = 10000).apply { readTimeout = 60000 }
        }
        try {
            val code = conn.responseCode
            if (code !in 200..299) {
                val errBody = conn.errorStream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
                throw ApiException(code, errBody.ifBlank { "模型下载失败（HTTP $code）" })
            }
            val out = java.io.ByteArrayOutputStream()
            conn.inputStream.use { input ->
                val buf = ByteArray(32 * 1024)
                var total = 0L
                while (true) {
                    val n = input.read(buf)
                    if (n <= 0) break
                    total += n
                    if (total > maxBytes) {
                        throw IllegalStateException("模型文件超过允许上限")
                    }
                    out.write(buf, 0, n)
                }
            }
            val bytes = out.toByteArray()
            if (!AdaptiveAssetCache.hasGlbMagic(bytes)) {
                throw IllegalStateException("服务端返回的数据不是有效的 glTF 2.0 二进制 GLB")
            }
            return bytes
        } finally {
            conn.disconnect()
        }
    }

    companion object {
        const val MAX_RECONSTRUCT_VIDEO_BYTES: Long = 512L * 1024L * 1024L
        private const val STREAM_CHUNK_BYTES = 64 * 1024

        /** 端上提交前前置校验，提前拦截空名称、下装 422 与超大视频。 */
        fun validateReconstructParams(
            mode: String,
            displayName: String,
            slot: String,
            sizeBytes: Long?
        ): String? {
            if (displayName.isBlank()) return "请填写展示名称后再上传重建"
            if (mode != "garment" && mode != "head") return "不支持的重建模式：$mode"
            if (mode == "garment" && slot == "bottom") {
                return "下装暂不支持云端 3D 建模，仅支持上衣内搭或外套"
            }
            if (sizeBytes != null && sizeBytes > MAX_RECONSTRUCT_VIDEO_BYTES) {
                return "视频体积超过 512 MiB 上限，请缩短录制或压缩后重试"
            }
            return null
        }

        /** 将服务端 / 网络异常翻译为端上可直接展示的可读中文提示。 */
        fun readableReconstructError(error: Throwable, isCancel: Boolean = false): String {
            if (error is ApiException) {
                return when (error.code) {
                    409 -> if (isCancel) {
                        "任务已进入最终发布阶段，无法取消，请稍候自动完成"
                    } else {
                        "重建状态冲突（409）：${error.message}"
                    }
                    422 -> "参数或类型校验未通过（下装暂不支持 3D 建模）：${error.message}"
                    503 -> "云端 GPU 重建服务暂不可用（503），请确认后端已挂载 GPU 或稍后重试"
                    413 -> "视频体积超出服务端上传上限（413），请缩短录制后重试"
                    401 -> "鉴权失败（401），请检查服务端令牌配置"
                    else -> error.message?.takeIf { it.isNotBlank() } ?: "服务端返回异常（HTTP ${error.code}）"
                }
            }
            return error.message?.takeIf { it.isNotBlank() } ?: "重建请求失败，请检查网络连接"
        }
    }
}