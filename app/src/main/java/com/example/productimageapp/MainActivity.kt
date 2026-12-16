package com.example.productimageapp

import android.content.Intent
import android.os.Bundle
import android.os.SystemClock
import android.util.Log
import androidx.appcompat.app.AppCompatActivity
import androidx.recyclerview.widget.LinearLayoutManager
import com.example.productimageapp.databinding.ActivityMainBinding

class MainActivity : AppCompatActivity() {
    private lateinit var binding: ActivityMainBinding

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        showList(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        showList(intent)
    }

    private fun showList(input: Intent) {
        val config = BenchmarkIntent.readConfig(input)
        val runId = BenchmarkIntent.readRunId(input)
        val screenStart = SystemClock.elapsedRealtime()
        Log.i(MetricListener.TAG,
            "BENCH|run=$runId|event=start|count=${config.safeCount}" +
                "|mode=${config.safeMode}|elapsed=$screenStart")

        // TC02 bind lai danh sach trong cung process, khong xoa cache cua Coil.
        if (::binding.isInitialized) binding.recyclerView.adapter = null
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)
        setupImageList(config, runId, screenStart)
    }

    private fun setupImageList(config: BenchmarkConfig, runId: String, screenStart: Long) {
        val imageAdapter = ImageAdapter(runId, screenStart) { item ->
            openDetail(item, runId)
        }
        binding.recyclerView.apply {
            layoutManager = LinearLayoutManager(this@MainActivity)
            adapter = imageAdapter
        }
        imageAdapter.submitList(ImageRepository.getImages(config))
    }

    // Callback tu Adapter: truyen URL, ID va runId, khong truyen Bitmap qua Intent.
    private fun openDetail(item: ImageItem, runId: String) {
        val detailIntent = Intent(this, DetailActivity::class.java)
            .putExtra(BenchmarkIntent.EXTRA_IMAGE_URL, item.detailUrl)
            .putExtra(BenchmarkIntent.EXTRA_IMAGE_ID, item.id)
            .putExtra(BenchmarkIntent.EXTRA_RUN_ID, runId)
        startActivity(detailIntent)
    }
}
