package com.ootd.ai.data

import android.content.Context

/** 本地持久化商品收藏（SharedPreferences，仅保存 productId 集合）。 */
class StoreFavoriteStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun loadAll(): Set<String> = prefs.getStringSet(KEY_IDS, emptySet())?.toSet().orEmpty()

    fun toggle(productId: String): Set<String> {
        val next = loadAll().toMutableSet()
        if (!next.add(productId)) {
            next.remove(productId)
        }
        prefs.edit().putStringSet(KEY_IDS, next).apply()
        return next.toSet()
    }

    companion object {
        private const val PREFS_NAME = "ootd_store_favorites"
        private const val KEY_IDS = "favorite_product_ids"
    }
}
