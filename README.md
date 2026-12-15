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

## Chạy

Tại một trong hai repo UAA hoặc OAA (cùng script, hỗ trợ Emulator cục bộ và USB, chạy được cả hai app):

```bash
python -m unittest discover -s benchmark -v
# Smoke test (xóa data của hai app thử nghiệm):
python benchmark/run.py --confirm-clear-data --tc TC01 TC06 TC08 --repeat 1 --wait 35
# Toàn bộ kịch bản online; 3 lần lặp, đổi thứ tự UAA/OAA qua mỗi lần:
python benchmark/run.py --confirm-clear-data --repeat 3 --wait 35
# Offline + so sánh, cần Emulator cục bộ hoặc USB và thao tác tắt/bật Wi-Fi + mobile data theo prompt:
python benchmark/run.py --confirm-clear-data --tc TC05 TC08 --repeat 3 --wait 35
# Toàn bộ, gồm offline tương tác:
python benchmark/run.py --confirm-clear-data --tc TC01 TC02 TC03 TC04 TC05 TC06 TC07 TC08 --repeat 3 --wait 35
```

`--app UAA` hoặc `--app OAA` chạy riêng, `--swipes 8` và `--sample-interval 2` là mặc định. `--wait` là cửa sổ quan sát sau khi launch/scroll, không phải timeout của HTTP. Không thao tác điện thoại trong phép đo trừ lúc script yêu cầu. `--confirm-clear-data` chỉ xóa dữ liệu hai package thử nghiệm bằng `pm clear`; không xóa logcat toàn hệ thống. Kết quả lưu trong `benchmark-results/<timestamp>-<id>/`, không commit tự động.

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

- `summary.csv`: mỗi dòng một phase/lần lặp. `requests.csv`: từng request; `samples.csv`: snapshot PSS/CPU; `gfxinfo.txt`, `framestats.txt`, `logcat.txt`, `screen.png`, `launch.txt`, metadata.
- `TC08-comparison.csv` và SVG: median các lần chạy có cặp UAA/OAA cùng TC/phase/count; bỏ run thiếu process/log rõ ràng. Không tự gán PASS. Giá trị trống là không đo được; không thay bằng 0. Tỷ lệ cải thiện cho chỉ số thấp-tốt = `(UAA-OAA)/UAA*100`; cache hit cao-tốt dùng dấu ngược; UAA=0 thì không tính % (dùng điểm phần trăm).
- `first_ready_ms`: từ bắt đầu dựng màn hình tới callback thành công đầu tiên; không phải thời gian pixel xuất hiện trên panel. `ms`: từ tạo listener tới callback. `fetch_ms`, `decode_ms`: stage Coil; decode có thể bao gồm đọc stream mạng, fetch có thể bao gồm ghi disk. `http_ms`: OkHttp call elapsed, gồm queue/redirect/kết nối/đọc body, có thể chồng thời gian với decode/fetch; không cộng ba chỉ số. `http_bytes`: byte body OkHttp quan sát, không phải toàn bộ traffic TCP/TLS. `-1` = không có callback stage/HTTP hoặc chưa hoàn tất khi log. `kb`: allocation của từng bitmap, không phải RAM process.
- `sampled_peak_pss_kb`: max mẫu PSS sau `am start -W`, không phải đỉnh tuyệt đối (có thể bỏ lỡ lúc launch/giữa mẫu); dùng Memory Profiler riêng nếu cần. CPU là snapshot `dumpsys cpuinfo` (cửa sổ đo của hệ thống, có thể vượt 100% đa nhân). Frame/jank lấy từ gfxinfo, không suy ra FPS trực tiếp; xem framestats/Profiler để đánh giá sâu. Instrumentation và ADB sampling cũng có overhead, giống nhau ở hai bản.
- TC07 tạo 100/500/1000 item nhưng RecyclerView tải theo nhu cầu. Với cùng 8 swipes, đây là đo cùng workload nhìn thấy, không phải tải toàn bộ 1000 ảnh. Nếu muốn đo full traversal, thiết kế số swipe khác và báo cáo riêng. Không coi số item là số request.
- Picsum là server/CDN bên ngoài. Cache cold ở đây chỉ là cache app; không đảm bảo CDN lạnh. Ghi rõ Wi-Fi, thiết bị, refresh rate, thời gian, kích thước ảnh, cache source. TC04 dùng cùng URL 4K để giảm khác biệt thumbnail; TC01/TC07 đo tổng thể thumbnail + decode + cache. Cache hit trên TC02/TC05 chứng minh qua `src`, không dựa vào tốc độ đơn thuần. Timeout 30s và mạng chậm có thể khiến cửa sổ đo chưa đủ; tăng `--wait` đồng nhất. Không kết luận nếu server lỗi hoặc mất mẫu.

Đề yêu cầu kết quả thật, APK, báo cáo, video. Chạy trên Emulator hoặc máy thật, ghi rõ môi trường, xem ảnh/log và ghi PASS/FAIL theo `docs/TEST_PLAN.md` trước khi đưa số liệu vào báo cáo. Không có kết quả giả lập trong repository.
