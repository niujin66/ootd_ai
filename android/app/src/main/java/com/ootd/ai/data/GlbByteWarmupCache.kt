package com.ootd.ai.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

/**
 * 视口可见 `.glb` 原始字节流轻量内存 LRU 预热器：
 * - 仅在后台 IO 线程预读当前滚入视口的 4–6 件成衣原始 `.glb` 文件字节（同时预热内核页缓存），
 *   绝不提前创建 GPU 纹理或 Filament Asset 占满显存；
 * - 严格限流（默认最多 6 条、总上限 24 MiB），淘汰时立即释放引用。
 */
class GlbByteLruBuffer(
    private val maxEntries: Int = 6,
    private val maxTotalBytes: Long = 24L * 1024L * 1024L
) {
    private val map = LinkedHashMap<String, ByteArray>(maxEntries + 2, 0.75f, true)
    private var totalBytes: Long = 0L

    @Synchronized
    fun contains(key: String): Boolean = map.containsKey(key)

    @Synchronized
    fun get(key: String): ByteArray? = map[key]

    @Synchronized
    fun put(key: String, bytes: ByteArray) {
        if (bytes.isEmpty() || bytes.size.toLong() > maxTotalBytes) return
        map.remove(key)?.let { old -> totalBytes -= old.size.toLong() }
        map[key] = bytes
        totalBytes += bytes.size.toLong()
        evictIfNeeded()
    }

    @Synchronized
    fun entryCount(): Int = map.size

    @Synchronized
    fun totalCachedBytes(): Long = totalBytes

    @Synchronized
    fun clear() {
        map.clear()
        totalBytes = 0L
    }

    private fun evictIfNeeded() {
        val iter = map.entries.iterator()
        while (iter.hasNext() && (map.size > maxEntries || totalBytes > maxTotalBytes)) {
            val eldest = iter.next()
            totalBytes -= eldest.value.size.toLong()
            iter.remove()
        }
    }
}

object GlbByteWarmupCache {
    private val buffer = GlbByteLruBuffer(maxEntries = 6, maxTotalBytes = 24L * 1024L * 1024L)

    fun isWarmed(path: String): Boolean = buffer.contains(path)

    /** 后台预热最多 6 个本地/APK 相对路径 `.glb` 的原始字节流。 */
    suspend fun warmPaths(context: Context, paths: List<String>) {
        val candidates = paths
            .asSequence()
            .filter { it.isNotBlank() && !it.startsWith("http", ignoreCase = true) }
            .distinct()
            .take(6)
            .filterNot { buffer.contains(it) }
            .toList()
        if (candidates.isEmpty()) return

        val appCtx = context.applicationContext
        withContext(Dispatchers.IO) {
            for (path in candidates) {
                runCatching {
                    val bytes = if (path.startsWith("/")) {
                        val f = File(path)
                        if (f.isFile && f.length() in 1L..(12L * 1024L * 1024L)) f.readBytes() else null
                    } else {
                        appCtx.assets.open(path).use { it.readBytes() }
                    }
                    if (bytes != null && bytes.isNotEmpty()) {
                        buffer.put(path, bytes)
                    }
                }
            }
        }
    }
}
