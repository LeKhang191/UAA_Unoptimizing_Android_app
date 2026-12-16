package com.example.productimageapp

// Model: chi giu ID, tieu de va URL; khong giu Bitmap.
data class ImageItem(
    val id: Int,
    val title: String,
    val listUrl: String,
    val detailUrl: String
)