# Architecture

```mermaid
flowchart LR
    A[MainActivity / BenchmarkIntent / BenchmarkConfig] --> B[ImageRepository: seed + count + mode]
    B --> C[RecyclerView / ListAdapter]
    C --> D[ImageView + loadMeasuredImage]
    C --> E[DetailActivity + loadMeasuredImage]
    D --> F[ImageLoader singleton]
    E --> F
    F --> I[OkHttp / remote URL; cache disabled]
    I --> J[Decode original bitmap on background dispatcher]
    J --> K[ImageView result]
    F --> L[MetricListener / StageMetrics / HttpMetrics]
    L --> M[Logcat]
    M --> N[ADB Python runner / CSV / SVG]
```

Memory/disk cache lookup is enabled only in OAA; UAA requests original bitmap size. Both use Coil async pipeline and lifecycle-managed ImageView target. Recycled holders explicitly dispose requests, with cancellation logged, to keep cancellation behavior comparable. OAA enables fixed-size RecyclerView and detail crossfade (as in original). `HttpMetrics` uses local request tags propagated by Coil 2.7 to OkHttp, without transmitting metadata as headers. Cache version changes URL keys; in OAA, disk cache remains across force-stop and is cleared by `pm clear`.

`MeasuredImageRequest.kt` centralizes placeholder, error state and instrumentation. `ImageMetrics.kt` records request outcomes; `StageMetrics.kt` records Coil stages; `HttpMetrics.kt` records OkHttp calls. The log schema is unchanged.
