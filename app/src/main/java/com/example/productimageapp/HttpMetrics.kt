package com.example.productimageapp

import android.os.SystemClock
import okhttp3.Call
import okhttp3.EventListener as HttpEventListener
import java.io.IOException

/** Do HTTP call (redirect/ket noi/body), khong phai thoi gian truyen thuan tuy.
 * Tag la metadata cuc bo; cache hit khong can HTTP call moi.
 */
class HttpMetrics(private val metrics: MetricListener?) : HttpEventListener() {
    private var callStartedAt = 0L
    private var responseBytes = 0L

    override fun callStart(call: Call) {
        callStartedAt = SystemClock.elapsedRealtime()
    }

    // Cong byte response body do OkHttp bao cao, khong tinh toan bo TCP/TLS.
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
