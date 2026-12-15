package com.example.productimageapp

import android.os.SystemClock
import coil.EventListener
import coil.decode.DecodeResult
import coil.decode.Decoder
import coil.fetch.FetchResult
import coil.fetch.Fetcher
import coil.request.ImageRequest
import coil.request.Options

/** Coil 2.7 EventListener: fetch may read disk or network; decode may include streamed I/O. */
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
