# Tiến độ BangTaiPhanLoai — 2026-12-02

## Khởi động lại sau E-STOP — 2026-12-02 (D-19..D-21)

- [x] Log quyết định size và FIFO đã push tại `56eabdc`; chưa nạp Pico.
- [x] Lệnh PWM đẩy/thu về chạy trước log chuyển trạng thái; thời gian giữ tính từ sau lệnh PWM. Dùng chung hai servo, giữ nguyên góc và thời gian cấu hình.
- [x] START thu cả hai servo 600 ms khi băng tải dừng rồi mới chạy. E-STOP hủy thu; START vật lý sau khi nhả reset và bắt đầu một chu kỳ thu mới. Chặn TEST/START lặp trong lúc thu.
- [x] Build ELF/BIN và C++17 static_assert core, gate, FSM đạt. UF2 mới 249.344 byte đã đối chiếu toàn bộ payload với ELF/BIN bằng `python build/package_uf2.py` (script cục bộ trong build).
- [~] Người dùng xác nhận servo có nguồn riêng, độc lập START; chỉ LM393 báo vật. Nguồn 5 V, dòng 2 A là ước lượng; chưa đo lực/sụt áp hoặc xác nhận hết kẹt.

## Nhật ký build và nạp — cập nhật 2026-12-02

- Người dùng xác nhận nối IN của module relay xuống GND làm relay hút. Firmware đặt `RELAY_ACTIVE_LEVEL=0`; tiếp điểm NC của module điều khiển cuộn MY4. E-STOP có tiếp điểm NC độc lập cắt cuộn MY4 theo xác nhận của người dùng.
- Target `BangTaiPhanLoai` build thành công với `PICO_NO_PICOTOOL=1`. App Control vẫn chặn picotool; đóng gói UF2 RP2350 ARM-S/E10 bằng Python theo ENV-02, đã kiểm tra header/địa chỉ/payload. Chưa nạp Pico.
- Pico xuất hiện ở COM6, không thấy ổ BOOTSEL. Dashboard kết nối broker nhưng báo Pico offline; log USB gần nhất ghi thử GP10/GP11 servo, chưa xác nhận firmware phân loại đang chạy.
- Cấu hình firmware được sinh ra có SSID Wi-Fi, mật khẩu Wi-Fi, IP broker và mật khẩu MQTT đều rỗng; không ghi thông tin bí mật vào nhật ký.
- Tiếp theo: cấu hình mạng theo `dashboard/firmware/README.md` nếu cần. Ngắt nguồn động lực khi nạp; xác minh relay và START/STOP/E-STOP trên phần cứng.

## Đo liên tục và phân loại L/S/M (D-16..D-18)

- [x] ToF đo trọn lượt; cắt đầu/cuối theo thời gian 20/60/20 rồi trung vị, giữ vị trí mẫu lỗi, kiểm tra thiếu mẫu/timeout/tràn bộ đệm.
- [x] Trạm 1 đẩy L, trạm 2 đẩy S, M đi thẳng; ngoài khoảng/khe đệm không được đẩy như S.
- [x] FIFO giữ vé từ đầu phiên; chốt đúng vé, bỏ kết quả muộn, tiêu thụ cả vé 0/pending/busy. Quá hạn/tràn/không có vé/mất ToF khóa đẩy đến khi dừng và dọn băng tải.
- [x] Tích hợp firmware chính và bản thử trạm 1; sửa ánh xạ bộ đếm S/M, chỉ nhận đổi ngưỡng khi IDLE. Có tài liệu [thuật toán](thuat-toan-phan-loai.md), README và kiểm tra hồi quy.
- [x] Kiểm tra C++17 static_assert bằng g++ native và ARM với `-Wall -Wextra -Werror -fsyntax-only`: sorter_core, station1_servo_trial, sorter_fsm. Native cần thêm `C:/msys64/ucrt64/bin` vào PATH để compiler con tìm được DLL.
- [x] Pico SDK biên dịch hai target và liên kết ra ELF.
- [x] Tránh sao chép mảng 256 double lên stack 2 KB: median tại chỗ, detector thử static, cập nhật cấu hình không dựng detector tạm; có kiểm tra trung vị 256 mẫu.
- [x] UF2 mới được đóng gói và kiểm tra ngày 02/12; tự động tạo UF2 qua picotool vẫn bị chặn.
- [~] Chưa nạp firmware hoặc chạy cơ cấu trong đợt sửa này. Servo trạm 1 không quay ở lần thử trước vẫn chưa rõ nguyên nhân phần cứng.

## Điểm dừng và việc tiếp theo

Sửa PWM/khởi động lại đã build UF2, chưa commit/nạp. Thử E-STOP giữa hành trình, nhả rồi START: relay tắt suốt HOME 600 ms; thử E-STOP lần nữa khi thu và LM393 còn vật. Đo xung/nguồn servo, hiệu chỉnh thời gian thu thực tế; muốn xác nhận hết kẹt cần cảm biến gốc. Hiệu chỉnh H0/ngưỡng/nhịp ToF; driver bỏ qua `period_ms`, không giả định 15 ms/mẫu. Tối thiểu 10 mẫu/vé 1.500 ms cần khớp tốc độ thật; FIFO vẫn có thể lệch khi bỏ sót/đếm đôi.

Lịch sử trước đợt này: [bản lưu](progress-archive/2026-11-27-before-continuous-sorter.md). Các tuyến L/M/S và trạng thái build trong lịch sử đã được thay thế bởi nội dung trên.
