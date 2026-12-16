package com.example.productimageapp

import android.os.SystemClock
import coil.EventListener
import coil.decode.DecodeResult
import coil.decode.Decoder
import coil.fetch.FetchResult
import coil.fetch.Fetcher
import coil.request.ImageRequest
import coil.request.Options

/** Do fetch/decode; cac stage co the chong lan, khong cong truc tiep. */
class StageMetrics(private val metrics: MetricListener?) : EventListener {
    private var fetchStartedAt = 0L
    private var decodeStartedAt = 0L

    override fun fetchStart(request: ImageRequest, fetcher: Fetcher, options: Options) {
        fetchStartedAt = SystemClock.elapsedRealtime()
    }

    override fun fetchEnd(request: ImageRequest, fetcher: Fetcher, options: Options, result: FetchResult?) {
        metrics?.fetchMs = SystemClock.elapsedRealtime() - fetchStartedAt
    }

    override fun decodeStart(request: ImageRequest, decoder: Decoder, options: Options) {
        decodeStartedAt = SystemClock.elapsedRealtime()
    }

    override fun decodeEnd(request: ImageRequest, decoder: Decoder, options: Options, result: DecodeResult?) {
        metrics?.decodeMs = SystemClock.elapsedRealtime() - decodeStartedAt
    }
}
