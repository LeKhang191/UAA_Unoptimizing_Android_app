package com.example.productimageapp

import android.graphics.drawable.BitmapDrawable
import android.os.SystemClock
import android.util.Log
import coil.request.ErrorResult
import coil.request.ImageRequest
import coil.request.SuccessResult

/** Per-request timings; ready is not a physical display timestamp. */
class MetricListener(
    private val imageId: Int,
    private val runId: String,
    private val scope: String,
    private val screenStart: Long
) : ImageRequest.Listener {
    private val requestStart = SystemClock.elapsedRealtime()
    @Volatile
    var fetchMs = -1L
    @Volatile
    var decodeMs = -1L
    @Volatile
    var httpMs = -1L
    @Volatile
    var httpBytes = -1L

    private fun logPrefix(): String {
        val now = SystemClock.elapsedRealtime()
        return "IMGM|run=$runId|id=$imageId|scope=$scope|t=${now - screenStart}|ms=${now - requestStart}" +
            "|fetch_ms=$fetchMs|decode_ms=$decodeMs|http_ms=$httpMs|http_bytes=$httpBytes"
    }

    override fun onSuccess(request: ImageRequest, result: SuccessResult) {
        val bitmap = (result.drawable as? BitmapDrawable)?.bitmap
        Log.i(TAG, logPrefix() + "|src=${result.dataSource.name}|w=${bitmap?.width ?: -1}" +
            "|h=${bitmap?.height ?: -1}|kb=${bitmap?.allocationByteCount?.div(1024) ?: -1}|ok=1")
    }

    override fun onError(request: ImageRequest, result: ErrorResult) {
        val message = (result.throwable.message ?: "").replace('|', ' ').replace('\n', ' ').take(100)
        Log.i(TAG, logPrefix() + "|ok=0|err=${result.throwable.javaClass.simpleName}|msg=$message")
    }

    override fun onCancel(request: ImageRequest) {
        Log.i(TAG, logPrefix() + "|ok=cancel")
    }
    companion object {
        const val TAG = "ImgMetric"
    }
}
