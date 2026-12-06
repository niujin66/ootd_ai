package com.ootd.ai.data

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import android.graphics.Shader
import java.io.ByteArrayOutputStream
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

data class BakedPhotoAtlasResult(
    val atlasJpegBytes: ByteArray,
    val thumbnailPngBytes: ByteArray,
    val primaryColorArgb: Long
)

/**
 * 将用户选择的一张衣服照片离线自动去背、提取面料主色，并合成 1024x512 双区影棚贴图（JPEG）与 320x360 透明抠图缩略图（PNG）。
 */
object GarmentPhotoAtlasBaker {

    fun bakeFromPhoto(
        source: Bitmap,
        chestPrintOnly: Boolean = false
    ): BakedPhotoAtlasResult {
        val maxDim = 512f
        val scale = min(1f, maxDim / max(source.width, source.height).coerceAtLeast(1))
        val w = max(32, (source.width * scale).toInt())
        val h = max(32, (source.height * scale).toInt())
        val scaled = Bitmap.createScaledBitmap(source, w, h, true)

        val pixels = IntArray(w * h)
        scaled.getPixels(pixels, 0, w, 0, 0, w, h)

        val hasAlphaEdges = detectAlphaEdges(pixels, w, h)
        val cornerBg = sampleCornerBackground(pixels, w, h)
        val bgBrightness = (cornerBg[0] + cornerBg[1] + cornerBg[2]) / 3f

        var minX = w
        var minY = h
        var maxX = 0
        var maxY = 0
        var sumR = 0L
        var sumG = 0L
        var sumB = 0L
        var fgCount = 0

        val tolHard = 24f
        val tolSoft = 48f

        for (y in 0 until h) {
            for (x in 0 until w) {
                val idx = y * w + x
                val px = pixels[idx]
                var a = (px ushr 24) and 0xFF
                val r = (px ushr 16) and 0xFF
                val g = (px ushr 8) and 0xFF
                val b = px and 0xFF

                if (!hasAlphaEdges && bgBrightness > 205f) {
                    val dr = r - cornerBg[0]
                    val dg = g - cornerBg[1]
                    val db = b - cornerBg[2]
                    val dist = sqrt((dr * dr + dg * dg + db * db).toDouble()).toFloat()
                    a = when {
                        dist < tolHard -> 0
                        dist < tolSoft -> (((dist - tolHard) / (tolSoft - tolHard)) * a).toInt().coerceIn(0, 255)
                        else -> a
                    }
                    pixels[idx] = (a shl 24) or (r shl 16) or (g shl 8) or b
                }

                if (a > 64) {
                    if (x < minX) minX = x
                    if (x > maxX) maxX = x
                    if (y < minY) minY = y
                    if (y > maxY) maxY = y
                    if (x > w * 0.22f && x < w * 0.78f && y > h * 0.2f && y < h * 0.8f) {
                        sumR += r
                        sumG += g
                        sumB += b
                        fgCount++
                    }
                }
            }
        }

        val cutout = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        cutout.setPixels(pixels, 0, w, 0, 0, w, h)

        if (fgCount == 0) {
            for (y in (h * 0.3).toInt() until (h * 0.7).toInt() step 2) {
                for (x in (w * 0.3).toInt() until (w * 0.7).toInt() step 2) {
                    val px = pixels[y * w + x]
                    sumR += (px ushr 16) and 0xFF
                    sumG += (px ushr 8) and 0xFF
                    sumB += px and 0xFF
                    fgCount++
                }
            }
        }

        val avgR = if (fgCount > 0) (sumR / fgCount).toInt().coerceIn(0, 255) else 120
        val avgG = if (fgCount > 0) (sumG / fgCount).toInt().coerceIn(0, 255) else 120
        val avgB = if (fgCount > 0) (sumB / fgCount).toInt().coerceIn(0, 255) else 128
        val primaryArgb = (0xFFL shl 24) or (avgR.toLong() shl 16) or (avgG.toLong() shl 8) or avgB.toLong()
        val darkInt = android.graphics.Color.rgb(
            (avgR * 0.84f).toInt(),
            (avgG * 0.84f).toInt(),
            (avgB * 0.84f).toInt()
        )
        val primaryInt = android.graphics.Color.rgb(avgR, avgG, avgB)

        if (maxX <= minX || maxY <= minY) {
            minX = 0
            minY = 0
            maxX = w - 1
            maxY = h - 1
        }
        val subjRect = Rect(minX, minY, maxX + 1, maxY + 1)

        // 1. 生成 1024x512 双区影棚纹理贴图
        val atlasW = 1024
        val atlasH = 512
        val halfW = atlasW / 2
        val atlasBmp = Bitmap.createBitmap(atlasW, atlasH, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(atlasBmp)

        val bgPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            shader = LinearGradient(0f, 0f, 0f, atlasH.toFloat(), primaryInt, darkInt, Shader.TileMode.CLAMP)
        }
        canvas.drawRect(0f, 0f, atlasW.toFloat(), atlasH.toFloat(), bgPaint)

        val drawPaint = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)
        if (chestPrintOnly) {
            val targetW = halfW * 0.44f
            val targetH = targetW * (subjRect.height().toFloat() / max(subjRect.width(), 1))
            val left = halfW * 0.5f - targetW * 0.5f
            val top = atlasH * 0.22f
            canvas.drawBitmap(cutout, subjRect, RectF(left, top, left + targetW, top + targetH), drawPaint)
        } else {
            canvas.save()
            canvas.clipRect(0, 0, halfW, atlasH)
            val dw = halfW * 0.94f
            val dh = atlasH * 0.94f
            val dl = halfW * 0.5f - dw * 0.5f
            val dt = atlasH * 0.5f - dh * 0.5f
            canvas.drawBitmap(cutout, subjRect, RectF(dl, dt, dl + dw, dt + dh), drawPaint)
            canvas.restore()

            val midRect = Rect(
                subjRect.left + subjRect.width() / 4,
                subjRect.top + subjRect.height() / 4,
                subjRect.right - subjRect.width() / 4,
                subjRect.bottom - subjRect.height() / 4
            )
            if (midRect.width() > 4 && midRect.height() > 4) {
                val backPaint = Paint(Paint.FILTER_BITMAP_FLAG).apply { alpha = 165 }
                canvas.save()
                canvas.clipRect(halfW, 0, atlasW, atlasH)
                canvas.drawBitmap(cutout, midRect, RectF(halfW.toFloat(), 0f, atlasW.toFloat(), atlasH.toFloat()), backPaint)
                canvas.restore()
            }
        }

        val jpegOut = ByteArrayOutputStream()
        atlasBmp.compress(Bitmap.CompressFormat.JPEG, 90, jpegOut)

        // 2. 生成 320x360 透明底缩略图 PNG（供 Android 卡片展示）
        val thumbW = 320
        val thumbH = 360
        val thumbBmp = Bitmap.createBitmap(thumbW, thumbH, Bitmap.Config.ARGB_8888)
        val thumbCanvas = Canvas(thumbBmp)
        val pad = 26f
        val thumbScale = min((thumbW - pad * 2f) / subjRect.width(), (thumbH - pad * 2f) / subjRect.height())
        val tw = subjRect.width() * thumbScale
        val th = subjRect.height() * thumbScale
        val tl = (thumbW - tw) * 0.5f
        val tt = (thumbH - th) * 0.5f
        thumbCanvas.drawBitmap(cutout, subjRect, RectF(tl, tt, tl + tw, tt + th), drawPaint)

        val pngOut = ByteArrayOutputStream()
        thumbBmp.compress(Bitmap.CompressFormat.PNG, 100, pngOut)

        if (scaled !== source) scaled.recycle()
        cutout.recycle()
        atlasBmp.recycle()
        thumbBmp.recycle()

        return BakedPhotoAtlasResult(
            atlasJpegBytes = jpegOut.toByteArray(),
            thumbnailPngBytes = pngOut.toByteArray(),
            primaryColorArgb = primaryArgb
        )
    }

    private fun detectAlphaEdges(pixels: IntArray, w: Int, h: Int): Boolean {
        for (x in 0 until w step 8) {
            val topA = (pixels[x] ushr 24) and 0xFF
            val botA = (pixels[(h - 1) * w + x] ushr 24) and 0xFF
            if (topA < 200 || botA < 200) return true
        }
        return false
    }

    private fun sampleCornerBackground(pixels: IntArray, w: Int, h: Int): FloatArray {
        val pts = listOf(Pair(2, 2), Pair(w - 3, 2), Pair(2, h - 3), Pair(w - 3, h - 3))
        var r = 0f
        var g = 0f
        var b = 0f
        var cnt = 0
        for ((cx, cy) in pts) {
            val x = cx.coerceIn(0, w - 1)
            val y = cy.coerceIn(0, h - 1)
            val px = pixels[y * w + x]
            if (((px ushr 24) and 0xFF) > 20) {
                r += (px ushr 16) and 0xFF
                g += (px ushr 8) and 0xFF
                b += px and 0xFF
                cnt++
            }
        }
        return if (cnt == 0) floatArrayOf(245f, 245f, 245f) else floatArrayOf(r / cnt, g / cnt, b / cnt)
    }
}
