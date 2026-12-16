package com.example.productimageapp

import java.util.Locale

data class BenchmarkConfig(
    val count: Int = DEFAULT_COUNT,
    val offset: Int = 0,
    val badEvery: Int = 0,
    val mode: String = NORMAL,
    val version: String = ""
) {
    val safeCount = count.coerceIn(1, MAX_COUNT)
    val safeOffset = offset.coerceIn(0, 100000)
    val safeMode = mode.uppercase(Locale.ROOT).let { normalized ->
        if (normalized in SUPPORTED_MODES) normalized else NORMAL
    }
    val safeVersion = version.filter { it.isLetterOrDigit() || it == '-' || it == '_' }.take(40)
    // Fault Injection: uu tien badEvery, neu BROKEN_URL thi mac dinh loi moi 2 ID.
    val errorInterval = when {
        badEvery > 0 -> badEvery
        safeMode == BROKEN_URL -> 2
        else -> 0
    }

    companion object {
        const val DEFAULT_COUNT = 100
        const val MAX_COUNT = 1000
        const val NORMAL = "NORMAL"
        const val HIGH_RES = "HIGH_RES"
        const val BROKEN_URL = "BROKEN_URL"
        private val SUPPORTED_MODES = setOf(NORMAL, HIGH_RES, BROKEN_URL)
    }
}
