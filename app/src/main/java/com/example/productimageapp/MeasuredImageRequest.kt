package com.example.productimageapp

import android.widget.ImageView
import coil.load
import coil.size.Size

/** Extension Function dung chung pipeline tai anh va do hieu nang cho list/detail. */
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
        // Listener nhan ket qua Coil; tag lien ket cung metrics voi tang HTTP.
        listener(metrics)
        tag(MetricListener::class.java, metrics)
        // Baseline: yeu cau decode kich thuoc goc, khong downsample theo ImageView.
        size(Size.ORIGINAL)
    }
}
