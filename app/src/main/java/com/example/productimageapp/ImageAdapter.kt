package com.example.productimageapp

import android.view.LayoutInflater
import android.view.ViewGroup
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.ListAdapter
import androidx.recyclerview.widget.RecyclerView
import coil.dispose
import com.example.productimageapp.databinding.ItemImageBinding

class ImageAdapter(
    private val runId: String,
    private val screenStart: Long,
    private val onClick: (ImageItem) -> Unit
) : ListAdapter<ImageItem, ImageAdapter.ImageViewHolder>(ImageDiffCallback) {

    class ImageViewHolder(val binding: ItemImageBinding) : RecyclerView.ViewHolder(binding.root)

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): ImageViewHolder {
        val inflater = LayoutInflater.from(parent.context)
        return ImageViewHolder(ItemImageBinding.inflate(inflater, parent, false))
    }

    override fun onBindViewHolder(holder: ImageViewHolder, position: Int) {
        val item = getItem(position)
        holder.binding.apply {
            tvTitle.text = item.title
            // Lazy Loading: chi yeu cau anh khi RecyclerView bind item.
            imageView.loadMeasuredImage(item.listUrl, item.id, runId, "list", screenStart)
            root.setOnClickListener { onClick(item) }
        }
    }

    override fun onViewRecycled(holder: ImageViewHolder) {
        // Request Cancellation: huy request cu khi ViewHolder duoc recycle.
        holder.binding.imageView.dispose()
        super.onViewRecycled(holder)
    }

    // DiffUtil: ID xac dinh cung item, data class so sanh toan bo noi dung.
    private object ImageDiffCallback : DiffUtil.ItemCallback<ImageItem>() {
        override fun areItemsTheSame(oldItem: ImageItem, newItem: ImageItem) = oldItem.id == newItem.id
        override fun areContentsTheSame(oldItem: ImageItem, newItem: ImageItem) = oldItem == newItem
    }
}
