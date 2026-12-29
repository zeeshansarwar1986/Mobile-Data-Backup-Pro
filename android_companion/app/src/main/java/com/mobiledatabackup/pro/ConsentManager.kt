package com.mobiledatabackup.pro

import android.content.Context
import android.content.SharedPreferences

class ConsentManager(context: Context) {
    private val prefs: SharedPreferences =
        context.getSharedPreferences("mdbp_consent", Context.MODE_PRIVATE)

    var isBackupAuthorized: Boolean
        get() = prefs.getBoolean("authorized", false)
        set(value) = prefs.edit().putBoolean("authorized", value).apply()

    var operatorName: String
        get() = prefs.getString("operator", "Desktop Operator") ?: "Desktop Operator"
        set(value) = prefs.edit().putString("operator", value).apply()

    var lastUpdatedMs: Long
        get() = prefs.getLong("updated_ms", 0L)
        set(value) = prefs.edit().putLong("updated_ms", value).apply()

    fun setAuthorizedCategories(categories: Set<String>) {
        prefs.edit()
            .putStringSet("categories", categories)
            .putLong("updated_ms", System.currentTimeMillis())
            .apply()
    }

    fun getAuthorizedCategories(): Set<String> {
        return prefs.getStringSet("categories", emptySet()) ?: emptySet()
    }

    fun isCategoryAllowed(category: String): Boolean {
        return isBackupAuthorized && (getAuthorizedCategories().isEmpty() || getAuthorizedCategories().contains(category))
    }
}
