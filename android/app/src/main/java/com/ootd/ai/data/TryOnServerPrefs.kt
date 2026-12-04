package com.ootd.ai.data

import android.content.Context
import com.ootd.ai.BuildConfig

/**
 * 试衣页服务端地址的运行时覆盖（存应用私有 SharedPreferences，不进仓库）。
 *
 * 背景：服务端地址原本是编译期写进 BuildConfig 的，换一次地址就得重新打包。
 * 联调现场如果隧道域名变了，出包的人不在旁边就抓瞎。所以这里存一份可改的地址，
 * 默认值仍然是打包时填的 BuildConfig.OOTD_API_BASE_URL —— 没改过就等于没这个功能。
 *
 * 只覆盖地址，token 还是跟包走：改地址是为了连另一台机器，不是为了让谁随便填 token。
 */
object TryOnServerPrefs {
    private const val PREFS_NAME = "ootd_tryon_server"
    private const val KEY_BASE_URL = "server_base_url"

    /** 当前生效的地址：存过就用存的，没存过（或存的是空串）就回落到打包时那个。 */
    fun load(context: Context): String {
        val saved = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .getString(KEY_BASE_URL, "") ?: ""
        return saved.trim().ifBlank { BuildConfig.OOTD_API_BASE_URL }
    }

    fun save(context: Context, url: String) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_BASE_URL, url.trim())
            .apply()
    }

    /** 恢复成打包时的默认地址。 */
    fun reset(context: Context) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .remove(KEY_BASE_URL)
            .apply()
    }

    /** 打包默认值，用于在设置框里提示「默认是多少」。 */
    fun defaultUrl(): String = BuildConfig.OOTD_API_BASE_URL
}
