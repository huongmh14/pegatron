# Tiến độ BangTaiPhanLoai — 2026-12-03

## Dashboard: tắt và lần chạy mới

- [x] **Lần chạy mới** đóng lần chạy cũ và mở lần chạy mới nguyên tử; giữ lịch sử và bộ đếm Pico (D-19).
- [x] UI/UX thẻ lần chạy: nút chính xanh **Lần chạy mới**, nút phụ **Kết thúc**, chỉ hiện một nút tạo mới; nhãn và lịch sử dùng “lần chạy” (D-20). Chrome đã cập nhật giao diện, 30 test đạt.
- [~] Tên mặc định backend “Lần chạy…” chờ mở lại dashboard; lệnh khởi động lại bị duyệt tự động chặn. Chưa xác nhận viewport điện thoại (DBG-09).
- [x] **Tắt dashboard** có xác nhận; dừng web/MQTT/USB, không giữ cổng điều khiển chạy nền. Mở `run-dashboard.bat` để chạy lại.
- [x] 30 test Python đạt; kiểm tra cú pháp JavaScript và `git diff --check` đạt. Test launcher tắt/mở hai lần trên cùng cổng bằng Python venv Windows.
- [x] Kiểm tra nút trên Chrome: S/M/L = 0; tắt giải phóng cổng 8000, 1883 và COM6 (mở độc quyền được). Mở lại `--pico --com COM6`: Pico và broker online, buổi mới vẫn còn, S/M/L = 0.
- [~] Máy đang khóa ESTOP; log ToF trạm 2 báo `NO_ACK_OR_BUS_ERROR`. Không gửi lệnh bật máy. Tạo buổi mới không điều khiển băng tải.

## Firmware và điểm dừng

- [~] Build/nạp mới vẫn bị Windows Device Guard chặn `picotool.exe` và `pioasm.exe`, mã 4551 (ENV-02). Chưa tạo/nạp UF2 mới; Pico online không chứng minh firmware hiện tại trùng source.
- Bản bàn giao trên nhánh `finalCodeAndServo` của `huongmh14/pegatron`: firmware sửa phục hồi I2C ở commit `603fd36`, dashboard gồm điều khiển vòng đời và UI lần chạy. Không đưa dữ liệu chạy, log hoặc build artifact vào commit.
- [x] Trước khi bàn giao: 30 test dashboard, kiểm tra cú pháp JavaScript, `git diff --check` và biên dịch object `main.cpp` cho Pico 2 W đạt. Dashboard đang chạy tại http://127.0.0.1:8000, Pico COM6, broker Wi-Fi 192.168.0.119:1883.
- Tiếp theo: quản trị viên cho phép công cụ build; build/nạp, kiểm tra ToF trạm 2, relay 3,3 V, servo/LM393 và START/STOP/E-STOP tại máy. Hiệu chỉnh H0, ngưỡng, nhịp ToF, tối thiểu 10 mẫu và thời hạn vé 1.500 ms trên băng tải thật.
- Trạng thái thuật toán D-16..D-18 và lịch sử build/nạp: [bản lưu trước thay đổi dashboard](progress-archive/2026-12-03-before-dashboard-controls.md).
