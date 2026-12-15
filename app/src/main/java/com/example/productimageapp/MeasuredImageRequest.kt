package com.example.productimageapp

import android.widget.ImageView
import coil.load
import coil.size.Size

/** Shared loading states and instrumentation for list and detail images. */
internal fun ImageView.loadMeasuredImage(
    url: String?,
    imageId: Int,
    runId: String,
    scope: String,
    screenStart: Long
) {
    val metrics = MetricListener(imageId, runId, scope, screenStart)
    load(url) {
        placeholder(android.R.drawable.ic_menu_gallery)
        error(android.R.drawable.ic_dialog_alert)
        listener(metrics)
        tag(MetricListener::class.java, metrics)
        // The baseline decodes the original image, regardless of view size.
        size(Size.ORIGINAL)
    }
}
