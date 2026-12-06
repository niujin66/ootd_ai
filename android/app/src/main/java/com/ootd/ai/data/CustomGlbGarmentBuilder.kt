package com.ootd.ai.data

import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.max
import kotlin.math.sqrt

/**
 * 纯 Kotlin + org.json 的二进制 glTF 2.0 (.glb) 烘焙器（零 Android Context 依赖，可供 JVM 单测验证）。
 *
 * 将用户照片合成的 1024x512 双区贴图（左正面 / 右背面）精确投射到标准 3D 版型成衣网格上：
 * - 展开索引三角形并逐面计算法线，确保正/背面 UV 接缝干净；
 * - 输出纯核心 PBR 材质（零 KHR_materials_* 扩展，Filament 1.x 与 Web 端均 100% 兼容）。
 */
object CustomGlbGarmentBuilder {

    private const val MAGIC_GLTF = 0x46546C67 // "glTF"
    private const val MAGIC_JSON = 0x4E4F534A // "JSON"
    private const val MAGIC_BIN = 0x004E4942 // "BIN\0"

    fun bakePhotoOntoTemplateGlb(
        templateGlbBytes: ByteArray,
        bakedAtlasJpeg: ByteArray
    ): ByteArray {
        require(bakedAtlasJpeg.isNotEmpty()) { "贴图数据为空" }
        val (json, bin) = parseGlb(templateGlbBytes)
        val rawPositionsAndIndices = extractTriangles(json, bin)
        val vertexCount = rawPositionsAndIndices.positions.size / 3
        require(vertexCount >= 3) { "模板 GLB 缺少有效三角面" }

        val min = floatArrayOf(Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY)
        val max = floatArrayOf(Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY)
        for (i in 0 until vertexCount) {
            val base = i * 3
            for (k in 0..2) {
                val v = rawPositionsAndIndices.positions[base + k]
                if (v < min[k]) min[k] = v
                if (v > max[k]) max[k] = v
            }
        }
        val spanX = max(max[0] - min[0], 1e-4f)
        val spanY = max(max[1] - min[1], 1e-4f)

        val outPos = FloatArray(vertexCount * 3)
        val outNorm = FloatArray(vertexCount * 3)
        val outUv = FloatArray(vertexCount * 2)

        val triCount = vertexCount / 3
        for (t in 0 until triCount) {
            val i0 = t * 3
            val i1 = i0 + 1
            val i2 = i0 + 2

            val x0 = rawPositionsAndIndices.positions[i0 * 3]
            val y0 = rawPositionsAndIndices.positions[i0 * 3 + 1]
            val z0 = rawPositionsAndIndices.positions[i0 * 3 + 2]

            val x1 = rawPositionsAndIndices.positions[i1 * 3]
            val y1 = rawPositionsAndIndices.positions[i1 * 3 + 1]
            val z1 = rawPositionsAndIndices.positions[i1 * 3 + 2]

            val x2 = rawPositionsAndIndices.positions[i2 * 3]
            val y2 = rawPositionsAndIndices.positions[i2 * 3 + 1]
            val z2 = rawPositionsAndIndices.positions[i2 * 3 + 2]

            val ux = x1 - x0
            val uy = y1 - y0
            val uz = z1 - z0
            val vx = x2 - x0
            val vy = y2 - y0
            val vz = z2 - z0

            var nx = uy * vz - uz * vy
            var ny = uz * vx - ux * vz
            var nz = ux * vy - uy * vx
            val len = sqrt((nx * nx + ny * ny + nz * nz).toDouble()).toFloat()
            if (len > 1e-6f) {
                nx /= len
                ny /= len
                nz /= len
            } else {
                nx = 0f
                ny = 0f
                nz = 1f
            }

            val isFront = nz >= -0.05f
            val verts = intArrayOf(i0, i1, i2)
            for (vi in verts) {
                val px = rawPositionsAndIndices.positions[vi * 3]
                val py = rawPositionsAndIndices.positions[vi * 3 + 1]
                val pz = rawPositionsAndIndices.positions[vi * 3 + 2]

                outPos[vi * 3] = px
                outPos[vi * 3 + 1] = py
                outPos[vi * 3 + 2] = pz

                outNorm[vi * 3] = nx
                outNorm[vi * 3 + 1] = ny
                outNorm[vi * 3 + 2] = nz

                val normX = ((px - min[0]) / spanX).coerceIn(0f, 1f)
                val normY = ((py - min[1]) / spanY).coerceIn(0f, 1f)
                // glTF 2.0 纹理坐标原点在左上角，顶部对应 v=0，底部对应 v=1
                val uvV = 0.03f + (1f - normY) * 0.94f
                val uvU = if (isFront) 0.02f + normX * 0.46f else 0.54f + (1f - normX) * 0.42f
                outUv[vi * 2] = uvU
                outUv[vi * 2 + 1] = uvV
            }
        }

        // 构建新 BIN buffer：pos | normal | uv | jpegImage (每段 4 字节对齐)
        val posBytes = floatsToLeBytes(outPos)
        val normBytes = floatsToLeBytes(outNorm)
        val uvBytes = floatsToLeBytes(outUv)
        val imgPaddedLen = pad4(bakedAtlasJpeg.size)

        val posOffset = 0
        val normOffset = posBytes.size
        val uvOffset = normOffset + normBytes.size
        val imgOffset = uvOffset + uvBytes.size
        val totalBinLen = imgOffset + imgPaddedLen

        val binOut = ByteBuffer.allocate(totalBinLen).order(ByteOrder.LITTLE_ENDIAN)
        binOut.put(posBytes)
        binOut.put(normBytes)
        binOut.put(uvBytes)
        binOut.put(bakedAtlasJpeg)
        while (binOut.position() < totalBinLen) {
            binOut.put(0)
        }
        val binArray = binOut.array()

        val rootJson = JSONObject().apply {
            put("asset", JSONObject().put("version", "2.0").put("generator", "OOTD Atelier Custom Builder"))
            put("scene", 0)
            put("scenes", JSONArray().put(JSONObject().put("nodes", JSONArray().put(0))))
            put("nodes", JSONArray().put(JSONObject().put("mesh", 0)))
            put(
                "meshes",
                JSONArray().put(
                    JSONObject().put(
                        "primitives",
                        JSONArray().put(
                            JSONObject().apply {
                                put(
                                    "attributes",
                                    JSONObject().apply {
                                        put("POSITION", 0)
                                        put("NORMAL", 1)
                                        put("TEXCOORD_0", 2)
                                    }
                                )
                                put("material", 0)
                            }
                        )
                    )
                )
            )
            put(
                "materials",
                JSONArray().put(
                    JSONObject().apply {
                        put("name", "CustomPhotoFabric")
                        put("doubleSided", true)
                        put(
                            "pbrMetallicRoughness",
                            JSONObject().apply {
                                put("baseColorTexture", JSONObject().put("index", 0))
                                put("metallicFactor", 0.02)
                                put("roughnessFactor", 0.86)
                            }
                        )
                    }
                )
            )
            put("textures", JSONArray().put(JSONObject().put("sampler", 0).put("source", 0)))
            put(
                "samplers",
                JSONArray().put(
                    JSONObject().apply {
                        put("magFilter", 9729)
                        put("minFilter", 9987)
                        put("wrapS", 33071)
                        put("wrapT", 33071)
                    }
                )
            )
            put(
                "images",
                JSONArray().put(
                    JSONObject().apply {
                        put("bufferView", 3)
                        put("mimeType", "image/jpeg")
                    }
                )
            )
            put("buffers", JSONArray().put(JSONObject().put("byteLength", totalBinLen)))
            put(
                "bufferViews",
                JSONArray().apply {
                    put(JSONObject().put("buffer", 0).put("byteOffset", posOffset).put("byteLength", posBytes.size).put("target", 34962))
                    put(JSONObject().put("buffer", 0).put("byteOffset", normOffset).put("byteLength", normBytes.size).put("target", 34962))
                    put(JSONObject().put("buffer", 0).put("byteOffset", uvOffset).put("byteLength", uvBytes.size).put("target", 34962))
                    put(JSONObject().put("buffer", 0).put("byteOffset", imgOffset).put("byteLength", bakedAtlasJpeg.size))
                }
            )
            put(
                "accessors",
                JSONArray().apply {
                    put(
                        JSONObject().apply {
                            put("bufferView", 0)
                            put("componentType", 5126)
                            put("count", vertexCount)
                            put("type", "VEC3")
                            put("min", JSONArray(listOf(min[0].toDouble(), min[1].toDouble(), min[2].toDouble())))
                            put("max", JSONArray(listOf(max[0].toDouble(), max[1].toDouble(), max[2].toDouble())))
                        }
                    )
                    put(
                        JSONObject().apply {
                            put("bufferView", 1)
                            put("componentType", 5126)
                            put("count", vertexCount)
                            put("type", "VEC3")
                        }
                    )
                    put(
                        JSONObject().apply {
                            put("bufferView", 2)
                            put("componentType", 5126)
                            put("count", vertexCount)
                            put("type", "VEC2")
                        }
                    )
                }
            )
        }

        val jsonRaw = rootJson.toString().toByteArray(Charsets.UTF_8)
        val jsonPad = pad4(jsonRaw.size)
        val jsonChunk = ByteArray(jsonPad) { 0x20 }
        System.arraycopy(jsonRaw, 0, jsonChunk, 0, jsonRaw.size)

        val totalSize = 12 + 8 + jsonChunk.size + 8 + binArray.size
        val out = ByteBuffer.allocate(totalSize).order(ByteOrder.LITTLE_ENDIAN)
        out.putInt(MAGIC_GLTF)
        out.putInt(2)
        out.putInt(totalSize)
        out.putInt(jsonChunk.size)
        out.putInt(MAGIC_JSON)
        out.put(jsonChunk)
        out.putInt(binArray.size)
        out.putInt(MAGIC_BIN)
        out.put(binArray)
        return out.array()
    }

    private data class TriangleStream(val positions: FloatArray)

    private fun parseGlb(bytes: ByteArray): Pair<JSONObject, ByteArray> {
        require(bytes.size >= 20) { "模板 GLB 文件太小" }
        val hdr = ByteBuffer.wrap(bytes, 0, 12).order(ByteOrder.LITTLE_ENDIAN)
        require(hdr.int == MAGIC_GLTF) { "非 glTF 二进制文件" }
        require(hdr.int == 2) { "仅支持 glTF 2.0" }
        hdr.int

        var offset = 12
        var json: JSONObject? = null
        var bin: ByteArray? = null
        while (offset + 8 <= bytes.size) {
            val ch = ByteBuffer.wrap(bytes, offset, 8).order(ByteOrder.LITTLE_ENDIAN)
            val len = ch.int
            val type = ch.int
            val start = offset + 8
            require(len >= 0 && start + len <= bytes.size) { "GLB chunk 长度越界" }
            if (type == MAGIC_JSON && json == null) {
                val text = String(bytes, start, len, Charsets.UTF_8).trim().trimEnd('\u0000')
                json = JSONObject(text)
            } else if (type == MAGIC_BIN && bin == null) {
                bin = bytes.copyOfRange(start, start + len)
            }
            offset = start + len
        }
        return Pair(
            json ?: throw IllegalArgumentException("模板缺少 JSON chunk"),
            bin ?: throw IllegalArgumentException("模板缺少 BIN chunk")
        )
    }

    private fun extractTriangles(json: JSONObject, bin: ByteArray): TriangleStream {
        val meshes = json.optJSONArray("meshes") ?: throw IllegalArgumentException("模板缺少 meshes")
        val accessors = json.optJSONArray("accessors") ?: throw IllegalArgumentException("模板缺少 accessors")
        val bufferViews = json.optJSONArray("bufferViews") ?: throw IllegalArgumentException("模板缺少 bufferViews")

        val outFloats = ByteArrayOutputStream()
        val buf = ByteBuffer.allocate(12).order(ByteOrder.LITTLE_ENDIAN)

        for (m in 0 until meshes.length()) {
            val prims = meshes.getJSONObject(m).optJSONArray("primitives") ?: continue
            for (p in 0 until prims.length()) {
                val prim = prims.getJSONObject(p)
                val attrs = prim.optJSONObject("attributes") ?: continue
                val posIdx = attrs.optInt("POSITION", -1)
                if (posIdx < 0) continue

                val positions = readVec3Accessor(accessors.getJSONObject(posIdx), bufferViews, bin)
                val indIdx = prim.optInt("indices", -1)
                if (indIdx >= 0) {
                    val indices = readScalarIntAccessor(accessors.getJSONObject(indIdx), bufferViews, bin)
                    val triVerts = (indices.size / 3) * 3
                    for (k in 0 until triVerts) {
                        val vi = indices[k]
                        val pOff = vi * 3
                        if (pOff + 2 >= positions.size) continue
                        buf.clear()
                        buf.putFloat(positions[pOff])
                        buf.putFloat(positions[pOff + 1])
                        buf.putFloat(positions[pOff + 2])
                        outFloats.write(buf.array())
                    }
                } else {
                    val vertCount = ((positions.size / 3) / 3) * 3
                    for (vi in 0 until vertCount) {
                        val pOff = vi * 3
                        buf.clear()
                        buf.putFloat(positions[pOff])
                        buf.putFloat(positions[pOff + 1])
                        buf.putFloat(positions[pOff + 2])
                        outFloats.write(buf.array())
                    }
                }
            }
        }

        val rawBytes = outFloats.toByteArray()
        val floatCount = rawBytes.size / 4
        val result = FloatArray(floatCount)
        ByteBuffer.wrap(rawBytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer().get(result)
        return TriangleStream(result)
    }

    private fun readVec3Accessor(accessor: JSONObject, bufferViews: JSONArray, bin: ByteArray): FloatArray {
        val bvIdx = accessor.getInt("bufferView")
        val bv = bufferViews.getJSONObject(bvIdx)
        val baseOffset = bv.optInt("byteOffset", 0) + accessor.optInt("byteOffset", 0)
        val count = accessor.getInt("count")
        val stride = max(bv.optInt("byteStride", 12), 12)
        val out = FloatArray(count * 3)
        val bb = ByteBuffer.wrap(bin).order(ByteOrder.LITTLE_ENDIAN)
        for (i in 0 until count) {
            val pos = baseOffset + i * stride
            out[i * 3] = bb.getFloat(pos)
            out[i * 3 + 1] = bb.getFloat(pos + 4)
            out[i * 3 + 2] = bb.getFloat(pos + 8)
        }
        return out
    }

    private fun readScalarIntAccessor(accessor: JSONObject, bufferViews: JSONArray, bin: ByteArray): IntArray {
        val bvIdx = accessor.getInt("bufferView")
        val bv = bufferViews.getJSONObject(bvIdx)
        val baseOffset = bv.optInt("byteOffset", 0) + accessor.optInt("byteOffset", 0)
        val count = accessor.getInt("count")
        val compType = accessor.getInt("componentType")
        val elemSize = when (compType) {
            5121 -> 1
            5123 -> 2
            5125 -> 4
            else -> throw IllegalArgumentException("不支持的索引 componentType=$compType")
        }
        val stride = max(bv.optInt("byteStride", elemSize), elemSize)
        val bb = ByteBuffer.wrap(bin).order(ByteOrder.LITTLE_ENDIAN)
        val out = IntArray(count)
        for (i in 0 until count) {
            val pos = baseOffset + i * stride
            out[i] = when (compType) {
                5121 -> bb.get(pos).toInt() and 0xFF
                5123 -> bb.getShort(pos).toInt() and 0xFFFF
                else -> bb.getInt(pos)
            }
        }
        return out
    }

    private fun floatsToLeBytes(values: FloatArray): ByteArray {
        val bb = ByteBuffer.allocate(values.size * 4).order(ByteOrder.LITTLE_ENDIAN)
        for (v in values) bb.putFloat(v)
        return bb.array()
    }

    private fun pad4(value: Int): Int = (value + 3) and 3.inv()
}
