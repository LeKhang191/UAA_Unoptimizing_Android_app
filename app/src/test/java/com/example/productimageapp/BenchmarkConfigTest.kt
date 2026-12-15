package com.example.productimageapp

import org.junit.Assert.*
import org.junit.Test

class BenchmarkConfigTest {
    @Test fun countAndOffset() {
        val items = ImageRepository.getImages(BenchmarkConfig(count = 1000, offset = 40))
        assertEquals(1000, items.size)
        assertEquals(41, items.first().id)
        assertEquals(1040, items.last().id)
        assertEquals(1, ImageRepository.getImages(-4).size)
    }
    @Test fun normalModeUsesOriginalImages() {
        val item = ImageRepository.getImages(BenchmarkConfig()).first()
        assertTrue(item.listUrl.endsWith("4000/2700"))
        assertEquals(item.listUrl, item.detailUrl)
    }
    @Test fun highResolutionAndVersion() {
        val item = ImageRepository.getImages(BenchmarkConfig(mode = "high_res", version = "v2")).first()
        assertTrue(item.listUrl.endsWith("3840/2160?v=v2"))
        assertTrue(item.detailUrl.endsWith("3840/2160?v=v2"))
    }
    @Test fun brokenUrlsAndOverride() {
        val items = ImageRepository.getImages(BenchmarkConfig(mode = "BROKEN_URL", count = 4))
        assertTrue(items[0].listUrl.contains("picsum.photos"))
        assertTrue(items[1].listUrl.contains("invalid.invalid"))
        val custom = ImageRepository.getImages(BenchmarkConfig(count = 3, badEvery = 3))
        assertTrue(custom[2].listUrl.contains("invalid.invalid"))
    }
}
