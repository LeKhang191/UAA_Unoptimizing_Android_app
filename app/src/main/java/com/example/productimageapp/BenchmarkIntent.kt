package com.example.productimageapp

import android.content.Intent

/** Translates external ADB parameters into the app's benchmark configuration. */
internal object BenchmarkIntent {
    private const val EXTRA_COUNT = "count"
    private const val LEGACY_COUNT = "IMAGE_COUNT"
    private const val EXTRA_OFFSET = "seedOffset"
    private const val EXTRA_BAD_EVERY = "badEvery"
    private const val EXTRA_MODE = "TEST_MODE"
    private const val EXTRA_VERSION = "cacheVersion"
    const val EXTRA_RUN_ID = "runId"
    const val EXTRA_IMAGE_ID = "id"
    const val EXTRA_IMAGE_URL = "url"

    fun readConfig(intent: Intent): BenchmarkConfig = BenchmarkConfig(
        // Both existing branches use different names for the image count.
        count = intent.getIntExtra(EXTRA_COUNT,
            intent.getIntExtra(LEGACY_COUNT, BenchmarkConfig.DEFAULT_COUNT)),
        offset = intent.getIntExtra(EXTRA_OFFSET, 0),
        badEvery = intent.getIntExtra(EXTRA_BAD_EVERY, 0),
        mode = intent.getStringExtra(EXTRA_MODE) ?: BenchmarkConfig.NORMAL,
        version = intent.getStringExtra(EXTRA_VERSION) ?: ""
    )

    fun readRunId(intent: Intent): String = (intent.getStringExtra(EXTRA_RUN_ID) ?: "manual")
        .replace(Regex("[^a-zA-Z0-9_-]"), "_")
        .take(80)
}
