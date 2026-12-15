package com.example.productimageapp

import android.os.Bundle
import android.os.SystemClock
import androidx.appcompat.app.AppCompatActivity
import com.example.productimageapp.databinding.ActivityDetailBinding

class DetailActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val binding = ActivityDetailBinding.inflate(layoutInflater)
        setContentView(binding.root)

        binding.ivDetail.loadMeasuredImage(
            url = intent.getStringExtra(BenchmarkIntent.EXTRA_IMAGE_URL),
            imageId = intent.getIntExtra(BenchmarkIntent.EXTRA_IMAGE_ID, -1),
            runId = BenchmarkIntent.readRunId(intent),
            scope = "detail",
            screenStart = SystemClock.elapsedRealtime()
        )
    }
}
