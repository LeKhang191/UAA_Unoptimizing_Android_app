# Android image optimization — benchmark (TC01–TC08)

Hai repository độc lập: UAA (`com.example.productimageapp`) và OAA (`com.example.productimageappoptimizever`). Cài cả hai APK debug trên cùng một thiết bị. Hai bản dùng cùng UI, danh sách seed, thao tác, timeout (connect 10s, read 15s, call 30s) và instrumentation. UAA vẫn tắt memory/disk cache, decode `Size.ORIGINAL`; OAA giữ thumbnail, downsampling và cache 25% heap / 100 MiB disk. Không dùng kết quả debug để khẳng định hiệu năng tuyệt đối của release.

## Build

Giữ nguyên cấu hình gốc: AGP 9.4.1, Gradle Wrapper 9.6.0, compile/target SDK 37, min SDK 24. Cài Android Studio hỗ trợ AGP này, JDK 21 (hoặc JBR tương thích), Android SDK Platform 37 và Platform Tools. Kiểm tra SDK Manager / `sdkmanager --list` trước khi cài, không hạ SDK/AGP tùy tiện. Trong từng repo:

```bash
bash gradlew --version
bash gradlew :app:testDebugUnitTest :app:assembleDebug
adb devices -l
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Nếu nhiều thiết bị kết nối, đặt `ANDROID_SERIAL` hoặc ngắt các thiết bị khác. Giữ màn hình sáng, mở khóa, hướng dọc, tắt Battery Saver, cùng refresh rate và cùng mạng. TC05 dùng Emulator cục bộ hoặc USB ADB; wireless debugging sẽ mất kết nối khi tắt Wi-Fi. Với Emulator, chỉ tắt mạng bên trong Android, không tắt mạng laptop. Không chạy Profiler đồng thời với benchmark trừ khi thực hiện phép đo Profiler riêng.

## Chạy benchmark Lite (TC01–TC08)

Tại một trong hai repo UAA hoặc OAA (chỉ cần chạy một lần, script chung đo cả hai APK):

```bash
python -m unittest discover -s benchmark -v
# Mặc định: 3 vòng, đủ 84 phase, 15 giây/phase, 8 swipe, chu kỳ ngủ lấy mẫu 2 giây.
python benchmark/run.py --confirm-clear-data
# Smoke test (4 phase, không thay đổi mạng):
python benchmark/run.py --confirm-clear-data --tc TC01 TC06 TC08 --repeat 1
# USB ADB hoặc Emulator không hỗ trợ tự động bật/tắt radio:
python benchmark/run.py --confirm-clear-data --manual-network
# Chỉ chạy online (không TC05):
python benchmark/run.py --confirm-clear-data --tc TC01 TC02 TC03 TC04 TC06 TC07 TC08
# Tổng hợp lại CSV cũ hoặc Lite, không cần ADB (thư mục đích mới):
python benchmark/run.py --from-summary /path/to/summary.csv --out benchmark-lite-converted
```

TC05 mặc định tự tắt Wi-Fi và mobile data **bên trong Emulator**, kiểm tra default network và khôi phục trạng thái radio ban đầu trong finally. USB dùng `--manual-network`; wireless ADB không hỗ trợ TC05. Nếu không đọc được trạng thái radio, dùng manual; nếu không xác minh được default network hoặc prime online thất bại, dừng thay vì ghi kết quả offline sai. Ctrl+C một lần cho phép khôi phục mạng và tổng hợp các phase đã hoàn thành; kill -9/mất ADB không thể bảo đảm khôi phục.

`--app UAA` hoặc `--app OAA` chạy riêng (không có cặp so sánh); `--repeat 3 --wait 15 --swipes 8 --sample-interval 2` là mặc định. Cửa sổ quan sát 15s bắt đầu sau launch/scroll, chưa tính thời gian ADB và thao tác. HTTP call timeout vẫn là 30s; nếu nhiều request chưa hoàn tất, tăng `--wait 35` đồng nhất. `--confirm-clear-data` cho phép xóa data các app được chọn; không gỡ APK và không xóa kết quả cũ. Kết quả lưu trong `benchmark-lite/<timestamp>-<id>/`.

## Tham số ADB (tương thích cả hai nhánh cũ)

```bash
adb shell am start -n com.example.productimageapp/.MainActivity --ei count 1000 --es TEST_MODE HIGH_RES --es runId manual4
adb shell am start -n com.example.productimageappoptimizever/.MainActivity --ei IMAGE_COUNT 100 --es TEST_MODE BROKEN_URL --es runId manual6
adb logcat -s ImgMetric:I
```

- `count` ưu tiên hơn `IMAGE_COUNT`; 1–1000; mặc định 100.
- `seedOffset`: 0–100000; để lấy seed chưa cache trong TC05.
- `badEvery`: lỗi mỗi N ảnh; `BROKEN_URL` mặc định lỗi mỗi 2 ảnh (domain `.invalid` được dành cho tên không hợp lệ).
- `TEST_MODE`: NORMAL / HIGH_RES (3840×2160 cả hai app) / BROKEN_URL.
- `cacheVersion`: đổi URL và khóa cache của ảnh Picsum (ví dụ `--es cacheVersion v2`). Chỉ minh họa versioned URL; không đảm bảo server đã đổi nội dung. OAA giữ `respectCacheHeaders(false)` để cache ổn định trong demo offline; ứng dụng production nên tôn trọng HTTP freshness hoặc version/invalidate theo dữ liệu server.
- `runId`: ID phép đo. Cờ `-f 0x20000000` mở lại MainActivity bằng single-top; `onNewIntent` dựng lại danh sách để thử memory cache trong cùng process. So sánh PID trước/sau để xác nhận.

## Kết quả và giới hạn

Chỉ xuất đúng năm file (không lưu screenshot, log thô, metadata JSON, samples, requests hay framestats riêng):

- `summary.csv`: từng phase/lần lặp, UAA và OAA chia thành hai nhóm; giữ định danh run, PID, số mẫu và trạng thái Review để đối chứng.
- `TC08-comparison.csv`: cột UAA/OAA cạnh nhau, đơn vị riêng; tối đa 68 dòng chỉ số chọn lọc nếu chạy tất cả TC01–07.
- `TC08-first_ready_ms.svg`, `TC08-sampled_peak_pss_kb.svg` (hiển thị MiB), `TC08-jank_pct.svg`: biểu đồ so sánh median theo cặp cùng repetition/phase/cấu hình.

14 chỉ số: First Image Ready, Median Image Ready, Decode Time (ms), HTTP Data (KiB), Bitmap Memory và Peak RAM (PSS) (MiB), Peak CPU và Jank Rate (%), Total Frames, Cache Hit Rate (%), Memory Cache Hits, Disk Cache Hits, Successful Requests và Failed Requests (requests). HTTP Data và Bitmap Memory là trung vị trên ảnh tải thành công; không phải tổng traffic/RAM process.

Paired Runs là số cặp có dữ liệu cho chỉ số đó, không mặc định là 3. Ô trống là thiếu dữ liệu, không thay bằng 0. Improvement (%) cho chỉ số thấp-tốt = (UAA−OAA)/UAA×100; baseline 0 để trống. Cache Hit dùng Difference (pp) = OAA−UAA. Số request và frame chỉ mô tả workload, không gán phần trăm cải thiện. Jank cần xem số frames thực tế. Peak RAM/CPU là đỉnh **ghi nhận được**, không phải đỉnh tuyệt đối. CPU sử dụng khoảng cuối 1 giây của Android top (có thể vượt 100% trên đa nhân).

First Image Ready tính đến callback thành công đầu tiên, không phải thời gian pixel xuất hiện; Decode có thể gồm đọc stream; HTTP Data chỉ body được OkHttp quan sát. TC07 tạo 100/500/1000 item, không đồng nghĩa tải tất cả ảnh. TC04 giữ cùng URL 4K để so downsampling; TC01/TC07 đo hiệu quả tổng thể. Picsum là CDN ngoài, cache cold chỉ là cache app.

Không tự gán PASS. Review cần kiểm tra thủ công; mất PID/log, sai marker hoặc kết nối lại khi offline bị loại khỏi so sánh. Lite không lưu bằng chứng thô nên quay video/chụp hoặc dùng Profiler riêng khi cần điều tra sâu. Không chạy Profiler đồng thời với benchmark. Xem `docs/TEST_PLAN.md` để kiểm chứng thực nghiệm. Không có số liệu giả trong repository.
