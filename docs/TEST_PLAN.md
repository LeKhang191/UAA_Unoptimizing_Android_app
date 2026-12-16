# Test plan — Đề tài 02

Thực hiện cùng thiết bị, phiên bản OS, debug build, độ sáng, refresh rate, mạng, bộ seed, thời gian quan sát và số swipe. Ghi nhận cả UAA và OAA, tối thiểu 3 lần; tránh thiết bị quá nóng. Mặc định Lite chạy 3 vòng (84 phase), chờ 15 giây; nếu request chưa hoàn thành thì tăng thời gian đồng nhất. Chỉ lưu 2 CSV và 3 SVG; nếu cần bằng chứng log/screenshot, thu riêng. Mỗi run ghi PASS/FAIL/BLOCKED kèm minh chứng, không đánh đồng thiếu log với PASS.

| TC | Kịch bản | Điều kiện kiểm tra thủ công / minh chứng |
|---|---|---|
| TC01 | `pm clear`, mở 100 ảnh | Ảnh đúng, placeholder rồi ảnh thật; ít nhất một thành công, log first-ready, PSS. Mở detail, kiểm tra log `scope=detail` và quay lại. |
| TC02 | Cold-prime, mở lại cùng process, force-stop rồi mở | Xác nhận PID giữ nguyên ở memory-warm và đổi ở disk-restart; so sánh `MEMORY_CACHE`, `DISK`, `NETWORK`; UAA không có memory/disk hit. |
| TC03 | 8 swipe nhanh | Quan sát ảnh không gán nhầm item, UI phản hồi; số cancel, request trùng, jank/số frames. Nếu cần quay video riêng để kiểm tra ảnh sai. |
| TC04 | Ảnh 3840×2160 cùng seed ở hai app | Bitmap OAA nhỏ hơn theo view, so decode/HTTP Data/Bitmap Memory/PSS, kiểm tra cả detail. |
| TC05 | Prime online; tắt cả Wi-Fi và data, warm/restart, offset 10000 | Emulator tự tắt/khôi phục Wi-Fi và data; USB ADB dùng --manual-network, xác minh default network và prime online; ảnh OAA đã cache hiển thị, ảnh mới lỗi có placeholder/error; UAA không cache. Khôi phục mạng. |
| TC06 | URL `.invalid` xen kẽ URL đúng | Ảnh lỗi hiện fallback, ảnh đúng vẫn hiển thị; cuộn và mở detail không treo; log error; timeout đã cấu hình. Đây là nhánh URL lỗi của yêu cầu “URL lỗi hoặc máy chủ chậm”. |
| TC07 | 100, 500, 1000, cùng swipe | Kiểm tra count từ BENCH marker; không coi toàn bộ item đã tải; so latency/PSS/jank. Cuộn đến cuối riêng để kiểm tra dataset nếu cần. |
| TC08 | Tổng hợp cặp TC01–07 | Kiểm tra CSV/SVG, loại run không hợp lệ có giải thích, phân tích median, biến động, đánh đổi: disk cache tốn storage, thumbnail giảm chi tiết, cache có nguy cơ stale. |

## Bảng ghi nhận thực tế (điền sau khi chạy)

| TC | App | Run | PASS/FAIL/BLOCKED | Lý do | Đường dẫn bằng chứng |
|---|---|---|---|---|---|
| TC01 | UAA | 1 | | | |

## Phân tích bổ sung cho YC3/YC4/YC5

1. Kiểm tra invalidation: OAA mở seed cũ, mở lại cùng URL, sau đó truyền `cacheVersion=v2`; kiểm tra source NETWORK ở lần đổi key. Không tuyên bố nội dung server thay đổi nếu chỉ đổi query.
2. Tách tác động: TC04 cùng URL 4K, cold, đối chiếu bitmap/decode; TC02 so cold/warm trong từng app; TC01 đo hiệu quả tổng thể. Không suy diễn tác động chính xác của từng kỹ thuật từ TC01 vì nhiều biến cùng đổi.
3. Định dạng JPEG/PNG/WebP: đề yêu cầu phân tích. Picsum không bảo đảm cung cấp cùng ảnh ở 3 định dạng; muốn thực nghiệm định dạng cần bộ fixture cố định và server kiểm soát được. Ghi hạn chế này hoặc làm thêm phép đo riêng, không dùng số giả.
4. Android Studio Profiler: ghi CPU/Memory timeline, tìm peak, GC và allocation bitmap; dùng System Trace xem jank khi swipe, cùng workload. Chụp minh chứng riêng, không gộp kết quả khi profiler gây overhead.
