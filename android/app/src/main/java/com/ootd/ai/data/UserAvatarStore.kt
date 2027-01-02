package com.ootd.ai.data

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import java.io.File
import java.io.FileOutputStream

sealed interface UserAvatarSpec {
    data object DefaultMonogram : UserAvatarSpec
    data object MascotPreset : UserAvatarSpec
    data class CustomFile(val filePath: String) : UserAvatarSpec
}

/**
 * 本地用户头像持久化仓库（按账号 userId 隔离，游客使用 "guest"）：
 * - 支持相册选图中心裁切为 512×512 高清 JPG 存入应用私有目录（零外存权限，自动防 OOM）；
 * - 支持一键切换「衣序小蓝兔」官方预设头像或恢复默认字母头像。
 */
class UserAvatarStore(private val context: Context) {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    private val avatarDir: File
        get() = File(context.filesDir, "user_avatars").apply { if (!exists()) mkdirs() }

    private fun safeKey(userId: String?): String {
        val raw = userId?.trim().orEmpty().ifBlank { "guest" }
        return raw.replace(Regex("[^a-zA-Z0-9_-]"), "_").take(48)
    }

    fun load(userId: String?): UserAvatarSpec {
        val v = prefs.getString("avatar_${safeKey(userId)}", null)?.trim().orEmpty()
        return when {
            v == PRESET_MASCOT -> UserAvatarSpec.MascotPreset
            v.startsWith(FILE_PREFIX) -> {
                val p = v.removePrefix(FILE_PREFIX)
                if (File(p).isFile) UserAvatarSpec.CustomFile(p) else UserAvatarSpec.DefaultMonogram
            }
            else -> UserAvatarSpec.DefaultMonogram
        }
    }

    fun setMascotPreset(userId: String?): UserAvatarSpec {
        val key = safeKey(userId)
        deleteCustomFile(key)
        prefs.edit().putString("avatar_$key", PRESET_MASCOT).apply()
        return UserAvatarSpec.MascotPreset
    }

    fun resetToDefault(userId: String?): UserAvatarSpec {
        val key = safeKey(userId)
        deleteCustomFile(key)
        prefs.edit().remove("avatar_$key").apply()
        return UserAvatarSpec.DefaultMonogram
    }

    fun saveFromGalleryUri(userId: String?, uri: Uri): Result<UserAvatarSpec> = runCatching {
        val key = safeKey(userId)
        val decoded = decodeSampledSquareBitmap(uri, targetSize = 512)
            ?: throw IllegalStateException("无法读取所选图片，请重新选择常见格式（JPG / PNG / WebP）")
        val outFile = File(avatarDir, "avatar_${key}_${System.currentTimeMillis()}.jpg")
        FileOutputStream(outFile).use { fos ->
            decoded.compress(Bitmap.CompressFormat.JPEG, 90, fos)
        }
        decoded.recycle()
        deleteCustomFile(key, keepPath = outFile.absolutePath)
        prefs.edit().putString("avatar_$key", "$FILE_PREFIX${outFile.absolutePath}").apply()
        UserAvatarSpec.CustomFile(outFile.absolutePath)
    }

    private fun deleteCustomFile(key: String, keepPath: String? = null) {
        val prev = prefs.getString("avatar_$key", null)?.trim().orEmpty()
        if (prev.startsWith(FILE_PREFIX)) {
            val oldPath = prev.removePrefix(FILE_PREFIX)
            if (oldPath != keepPath) {
                runCatching { File(oldPath).delete() }
            }
        }
    }

    private fun decodeSampledSquareBitmap(uri: Uri, targetSize: Int): Bitmap? {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null

        var sample = 1
        while (bounds.outWidth / (sample * 2) >= targetSize && bounds.outHeight / (sample * 2) >= targetSize) {
            sample *= 2
        }
        val opts = BitmapFactory.Options().apply { inSampleSize = sample }
        val raw = context.contentResolver.openInputStream(uri)?.use {
            BitmapFactory.decodeStream(it, null, opts)
        } ?: return null

        val side = minOf(raw.width, raw.height).coerceAtLeast(1)
        val x0 = (raw.width - side) / 2
        val y0 = (raw.height - side) / 2
        val cropped = Bitmap.createBitmap(raw, x0, y0, side, side)
        if (cropped != raw) raw.recycle()
        val scaled = if (side != targetSize) {
            Bitmap.createScaledBitmap(cropped, targetSize, targetSize, true).also {
                if (it != cropped) cropped.recycle()
            }
        } else {
            cropped
        }
        return scaled
    }

    companion object {
        private const val PREFS_NAME = "ootd_user_avatar_v1"
        private const val PRESET_MASCOT = "preset:mascot"
        private const val FILE_PREFIX = "file:"
    }
}
