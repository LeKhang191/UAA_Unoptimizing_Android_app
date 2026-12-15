package com.example.productimageapp

import android.os.SystemClock
import okhttp3.Call
import okhttp3.EventListener as HttpEventListener
import java.io.IOException

/** OkHttp call elapsed time (includes redirects/connection/body; not pure wire time).
 * Tags are local metadata, not HTTP headers. Cache hits have no HTTP measurement.
 */
class HttpMetrics(private val metrics: MetricListener?) : HttpEventListener() {
    private var callStartedAt = 0L
    private var responseBytes = 0L

    override fun callStart(call: Call) {
        callStartedAt = SystemClock.elapsedRealtime()
    }

    override fun responseBodyEnd(call: Call, byteCount: Long) {
        responseBytes += byteCount
    }

    override fun callEnd(call: Call) {
        recordResult()
    }

    override fun callFailed(call: Call, ioe: IOException) {
        recordResult()
    }
    private fun recordResult() {
        metrics?.httpBytes = responseBytes
        metrics?.httpMs = SystemClock.elapsedRealtime() - callStartedAt
    }
}
