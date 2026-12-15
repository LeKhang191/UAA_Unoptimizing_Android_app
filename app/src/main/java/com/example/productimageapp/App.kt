package com.example.productimageapp

import android.app.Application
import coil.EventListener
import coil.ImageLoader
import coil.ImageLoaderFactory
import coil.request.CachePolicy
import okhttp3.OkHttpClient
import java.util.concurrent.TimeUnit

class App : Application(), ImageLoaderFactory {
    override fun newImageLoader(): ImageLoader = ImageLoader.Builder(this)
        .okHttpClient(createHttpClient())
        .eventListenerFactory(EventListener.Factory { request ->
            StageMetrics(request.listener as? MetricListener)
        })
        // Keep both caches disabled for a reproducible baseline.
        .memoryCachePolicy(CachePolicy.DISABLED)
        .diskCachePolicy(CachePolicy.DISABLED)
        .build()

    private fun createHttpClient(): OkHttpClient = OkHttpClient.Builder()
        .eventListenerFactory { call ->
            HttpMetrics(call.request().tag(MetricListener::class.java))
        }
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .callTimeout(30, TimeUnit.SECONDS)
        .build()
}
