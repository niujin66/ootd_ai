package com.ootd.ai.data

import java.io.File
import java.io.IOException
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest

/**
 * 衣序 2.1 端侧派生 GLB 本地原子缓存：
 * - `adaptive_cache/`: 服务端按体型+尺码生成的服装适配 GLB（按 cacheKey 命名）
 * - `body_cache/`: 标准预设与自定义人体 GLB（按 bodyId + 摘要命名）
 * - `store_garments/`: 跨店商城商品原始 GLB（按 productId + assetId 命名）
 *
 * 读取前严格校验非空与 `glTF` 二进制魔数（可选校验 SHA-256），
 * 损坏条目自动清理，写入统一经由 `.tmp` 原子替换避免半截文件。
 */
class AdaptiveAssetCache(
    baseDir: File,
    private val maxAdaptiveBytes: Long = 120L * 1024L * 1024L
) {
    val adaptiveDir: File = File(baseDir, "adaptive_cache")
    val bodyDir: File = File(baseDir, "body_cache")
    val storeGarmentsDir: File = File(baseDir, "store_garments")

    init {
        adaptiveDir.mkdirs()
        bodyDir.mkdirs()
        storeGarmentsDir.mkdirs()
    }

    private fun safeKey(raw: String): String =
        raw.trim().replace(Regex("[^A-Za-z0-9._-]"), "_").ifBlank { "default" }

    fun adaptiveFile(cacheKey: String): File = File(adaptiveDir, "${safeKey(cacheKey)}.glb")

    fun bodyFile(bodyId: String, digestHint: String? = null): File {
        val suffix = digestHint?.take(12)?.takeIf { it.isNotBlank() }?.let { "_${safeKey(it)}" }.orEmpty()
        return File(bodyDir, "${safeKey(bodyId)}$suffix.glb")
    }

    fun storeGarmentFile(productId: String, assetId: String): File =
        File(storeGarmentsDir, "${safeKey(productId)}__${safeKey(assetId)}.glb")

    fun getValidFile(file: File, expectedSha256: String? = null): File? {
        if (!file.isFile || file.length() < 12L) return null
        return if (isValidGlbFile(file, expectedSha256)) {
            runCatching { file.setLastModified(System.currentTimeMillis()) }
            file
        } else {
            runCatching { file.delete() }
            null
        }
    }

    fun commitAtomic(target: File, bytes: ByteArray, expectedSha256: String? = null): File {
        if (bytes.size < 12 || !hasGlbMagic(bytes)) {
            throw IllegalArgumentException("下载的模型不是有效的 glTF 2.0 二进制 GLB")
        }
        val actualSha = sha256Hex(bytes)
        if (!expectedSha256.isNullOrBlank() && !actualSha.equals(expectedSha256.trim(), ignoreCase = true)) {
            throw IllegalStateException("GLB 摘要校验失败：期望 ${expectedSha256.take(10)}，实际 ${actualSha.take(10)}")
        }
        target.parentFile?.mkdirs()
        val tmp = File(target.parentFile, "${target.name}.${System.nanoTime()}.tmp")
        try {
            tmp.writeBytes(bytes)
            runCatching {
                Files.move(
                    tmp.toPath(),
                    target.toPath(),
                    StandardCopyOption.REPLACE_EXISTING,
                    StandardCopyOption.ATOMIC_MOVE
                )
            }.recoverCatching { e ->
                if (e is AtomicMoveNotSupportedException) {
                    Files.move(tmp.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
                } else {
                    throw e
                }
            }.getOrThrow()
        } catch (t: Throwable) {
            runCatching { tmp.delete() }
            throw IOException("原子写入缓存文件 ${target.name} 失败", t)
        }
        if (target.parentFile == adaptiveDir) {
            trimAdaptiveCacheIfNeeded()
        }
        return target
    }

    private fun trimAdaptiveCacheIfNeeded() {
        val files = adaptiveDir.listFiles { f -> f.isFile && f.name.endsWith(".glb") }?.toList().orEmpty()
        var total = files.sumOf { it.length() }
        if (total <= maxAdaptiveBytes) return
        val sorted = files.sortedBy { it.lastModified() }
        for (f in sorted) {
            if (total <= maxAdaptiveBytes) break
            val len = f.length()
            if (runCatching { f.delete() }.getOrDefault(false)) {
                total -= len
            }
        }
    }

    companion object {
        private val GLB_MAGIC = byteArrayOf('g'.code.toByte(), 'l'.code.toByte(), 'T'.code.toByte(), 'F'.code.toByte())

        fun hasGlbMagic(bytes: ByteArray): Boolean =
            bytes.size >= 4 &&
                bytes[0] == GLB_MAGIC[0] &&
                bytes[1] == GLB_MAGIC[1] &&
                bytes[2] == GLB_MAGIC[2] &&
                bytes[3] == GLB_MAGIC[3]

        fun isValidGlbFile(file: File, expectedSha256: String? = null): Boolean {
            if (!file.isFile || file.length() < 12L) return false
            val header = ByteArray(4)
            file.inputStream().use { ins ->
                if (ins.read(header) != 4) return false
            }
            if (!hasGlbMagic(header)) return false
            if (!expectedSha256.isNullOrBlank()) {
                val md = MessageDigest.getInstance("SHA-256")
                file.inputStream().use { ins ->
                    val buf = ByteArray(32 * 1024)
                    while (true) {
                        val n = ins.read(buf)
                        if (n <= 0) break
                        md.update(buf, 0, n)
                    }
                }
                val digest = md.digest().joinToString("") { "%02x".format(it) }
                if (!digest.equals(expectedSha256.trim(), ignoreCase = true)) return false
            }
            return true
        }

        fun sha256Hex(bytes: ByteArray): String {
            val md = MessageDigest.getInstance("SHA-256")
            return md.digest(bytes).joinToString("") { "%02x".format(it) }
        }
    }
}
