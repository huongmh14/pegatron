# Tiến độ BangTaiPhanLoai — 2026-12-02

## Trạng thái đã đối chiếu

- [x] Rà checklist V2 với source và nhật ký DBG-10/D-20; cập nhật [kế hoạch](IMPLEMENTATION_PLAN_V2_MSW_RG.md), đặc biệt mục 4 và 10. Đây là rà tài liệu, chưa thực thi V2 trên máy.
- [x] Đối chứng hiện tại: Pico SDK/CMake, VL53L4CD ULD + wrapper đọc burst/chờ boot; budget 25 ms; detector buffer 256, cấu hình băng tải tối thiểu 7 mẫu; T1 đẩy L, T2 đẩy S, M đi thẳng.
- [x] Source đã có FSM, C1, quality gate, FIFO từng trạm, tiêu thụ vé pending/busy và khóa đẩy khi mất đồng bộ. D-20 sửa mất ToF lúc queue rỗng không tự mất SYNC; queue có vé vẫn khóa.
- [~] Nhật ký DBG-10 ngày 01/12 ghi nhận đã nạp bằng BOOTSEL/copy UF2, hai ToF READY, C1 ready và SYNC=(1,1) sau sửa D-20. Thay thế tình trạng “chưa nạp được UF2” trong nhật ký 28/11; không phải kết quả kiểm tra mới ngày 02/12.
- [~] TRAM2 từng STUCK/status=2/raw=0 khoảng 10 s; chưa có phiên có nhãn chứng minh đã hết. Không tiếp tục coi lỗi ID 0xEAAA là bằng chứng nhiễu động cơ: DBG-10 đã sửa chẩn đoán thành đọc ID trước boot.
- [~] Log hiện tại khoảng 500 ms + sự kiện + snapshot `s`; chưa có logger từng frame, bộ dữ liệu độc lập hoặc benchmark MSW-RG. Chưa xác nhận đạt 98% hay độ chính xác dài hạn.

## Điểm dừng và bước tiếp theo

- [x] Bật lưu từng phiên bằng Microsoft Serial Monitor: `logs/serial`, đã kiểm tra workspace lưu `logFileEnabled=1`; thêm Git ignore và cấu hình cho workspace cha/dự án. Hướng dẫn tại mục 10.1.1 của kế hoạch.
- [x] Đọc lại hai phiên COM6 `07.57.15.633`/`07.57.59.140`: 80/87 dòng trạng thái; file riêng và SHA256 ổn định. Chưa kiểm tra đóng/mở lại VS Code.
- [~] 167/167 dòng trạng thái có C1/SYNC=(1,1), Q/SV=(0,0), detector IDLE; không thấy STUCK/NO FRAMES hoặc sự kiện vật/đẩy. C1 lúc boot: H0 T1=98 mm, T2=96 mm, IQR=2 mm, n=30/trạm. Khoảng cách quan sát T1=95–102 mm, T2=93–101 mm. Đây là snapshot định kỳ, không phải mọi frame.
- [~] Người dùng gán `07.57.*` băng dừng dù FSM=RUNNING (OBS-01); trung bình T1/T2=98,25/96,88 mm. Hai phiên chạy ngắn `08.01.55.077`/`08.02.31.106`: 68/53 dòng, khoảng 34,5/27,1 s; trung bình 97,71/97,12 mm; không thấy lỗi, C1/SYNC=(1,1).
- [~] Phiên chạy dài `08.06.01.416`: khoảng 204,4 s theo tên file/mtime, 411 dòng/389 trạng thái. T1 n=385, trung bình 98,00 mm, SD=1,40, khoảng 94–101; T2 n=386, 97,58 mm, SD=1,40, khoảng 94–104. Không có snapshot `s`; giữ mốc H0 C1=98/96 mm, chưa đổi cấu hình.
- [~] **P0 máy sẵn sàng KHÔNG ĐẠT:** phiên dài có NO FRAMES T1=6/T2=4, mỗi lần có READY; IR_NO_TICKET ở dòng 67/127 làm SYNC chuyển (1,1) → (0,1) → (0,0), giữ đến cuối. Q/SV=(0,0), C1=(1,1), detector IDLE toàn bộ snapshot. Đủ bằng chứng xác định lỗi; không cần thu thêm baseline cùng cách để kết luận. Xem DBG-11; chưa xác định nguyên nhân gốc phần cứng/driver.

1. Chốt snapshot source/config đang có thay đổi chưa commit và SHA256 UF2 thực sự đã nạp; SHA HEAD không đủ định danh bản đối chứng.
2. Ưu tiên DBG-11: đối chiếu LM393 với vật thực và kiểm tra đường đọc ToF/nguồn/bus theo từng giả thuyết; không tăng H0, debounce hay timeout để che lỗi. Sau xử lý mới chạy lại cổng P0 và chuỗi thử mục 10.2. `p` là toggle, không dùng làm STOP tuyệt đối.
3. Nếu C1/SYNC hoặc chuỗi vé lỗi, xử lý lỗi tái hiện trước. Khi đạt mới bổ sung logger frame có bộ đếm mất log, không chặn vòng điều khiển; thu nhãn thật và benchmark hiện tại / Median + Calibration / MSW-RG + Calibration.
4. Giữ expiry → mất SYNC, không xóa vé rồi chạy tiếp; mask LM chỉ khi đo thấy cần và có kiểm tra vật thật đi qua. Fusion là P1. Chỉ tích hợp thuật toán khi dữ liệu độc lập chứng minh lợi ích.

Trong lượt rà tài liệu này không mở COM, không nạp firmware, không chạy cơ cấu hoặc kiểm thử phần cứng. Các kết quả build/test cũ là bằng chứng lịch sử, cần chạy lại trên snapshot triển khai tương ứng.

Lịch sử: [bản trước lần rà V2](progress-archive/2026-12-02-before-plan-v2-review.md), [lỗi/đính chính](conflicts-and-bugs.md), [quyết định](decisions.md).
